"""`/api/v1/admin/keys`: the API keys of the instance, from the settings (EF-USR-003, EF-USR-024).

The twin of `shelfhold admin keys create|list|revoke|rotate`, by the same identity service: the
same scopes, the same subject rule, the same expiry cap of the hardened profile, the same audit
lines. Creating, rotating and revoking are the reserved actions `keys.create`, `keys.rotate` and
`keys.revoke`: an admin's own session, never a key, a member or a child. The list is the admin's
session too (a key reads no list of keys).

The secret is in the answer of a creation or a rotation, once, with `Cache-Control: no-store`:
never in a list, never in a URL, never in the audit, and the reserved guard keeps the answer out of
the replay store of `Idempotency-Key`. A key is named by its prefix (eight hex characters), which
is not a secret.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from shelfhold.identity.public import (
    RESERVED_ACTIONS,
    ApiKeyRecord,
    Principal,
    UnknownUserError,
)
from shelfhold.interfaces.http_api.auth import gate_of, require_session, reserved_action
from shelfhold.interfaces.http_api.problems import ProblemError

__all__ = ["KEYS_PATH", "build_api_keys_router"]

KEYS_PATH = "/api/v1/admin/keys"
Scope = Literal["read", "request", "admin", "metrics"]
_PREFIX = Path(pattern=r"^[0-9a-f]{8}$")
# the service writes the audit line (`api_key.created`, `.rotated`, `.revoked`), with the prefix
_CREATE = reserved_action(RESERVED_ACTIONS["keys.create"], audit=False)
_ROTATE = reserved_action(RESERVED_ACTIONS["keys.rotate"], audit=False)
_REVOKE = reserved_action(RESERVED_ACTIONS["keys.revoke"], audit=False)
_KEY_REFUSALS = {
    "key_scope_read_only_conflict": "key_scope_read_only_conflict",
}


class ApiKeyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=80)
    scope: Scope = "read"
    subject: str | None = Field(default=None, min_length=1, max_length=128)  # a `request` key's
    expires_days: StrictInt | None = Field(default=None, ge=1, le=3650)


class ApiKeyRotateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expires_days: StrictInt | None = Field(default=None, ge=1, le=3650)


class ApiKeyOut(BaseModel):
    """What a list shows of a key: never the secret, never what verifies it."""

    prefix: str
    name: str | None
    scopes: list[str]
    read_only: bool
    owner: str
    subject: str | None  # who it acts as, when that is not its owner
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None


class ApiKeyList(BaseModel):
    items: list[ApiKeyOut]


class ApiKeyCreated(BaseModel):
    """What is shown once. `value` is the whole key, to be copied now."""

    prefix: str
    value: str
    expires_at: datetime | None


def _admin(principal: Annotated[Principal, Depends(require_session)]) -> Principal:
    if principal.role != "admin":
        raise ProblemError("forbidden")
    return principal


def _out(record: ApiKeyRecord) -> ApiKeyOut:
    acts_as = record.subject.username if record.subject is not None else None
    return ApiKeyOut(
        prefix=record.prefix,
        name=record.name,
        scopes=list(record.scopes),
        read_only=record.read_only,
        owner=record.user.username,
        subject=acts_as if acts_as != record.user.username else None,
        created_at=record.created_at,
        expires_at=record.expires_at,
        last_used_at=record.last_used_at,
        revoked_at=record.revoked_at,
    )


def _refused(error: ValueError) -> ProblemError:
    reason = str(error)
    if reason in _KEY_REFUSALS:
        return ProblemError(_KEY_REFUSALS[reason])
    return ProblemError("api_key_refused", extensions={"reason": reason})


def build_api_keys_router() -> APIRouter:
    router = APIRouter(prefix=KEYS_PATH, tags=["api-keys"])

    @router.get("", response_model=ApiKeyList, operation_id="api_keys_list")
    def key_list(request: Request, _admin: Annotated[Principal, Depends(_admin)]) -> Any:
        records = gate_of(request).auth.api_keys()
        return ApiKeyList(items=[_out(r) for r in records])

    @router.post("", status_code=201, response_model=ApiKeyCreated, operation_id="api_keys_create")
    def key_create(
        request: Request,
        body: ApiKeyIn,
        response: Response,
        principal: Annotated[Principal, Depends(_CREATE)],
    ) -> Any:
        if body.scope == "request" and body.subject is None:
            raise ProblemError("api_key_refused", extensions={"reason": "subject_required"})
        try:
            created = gate_of(request).auth.create_api_key(
                name=(body.name or "").strip() or None,
                expires_days=body.expires_days,
                username=principal.username,
                scope=body.scope,
                subject_username=body.subject,
                by=principal,
            )
        except UnknownUserError:
            raise ProblemError("profile_not_found") from None
        except ValueError as error:
            raise _refused(error) from None
        response.headers["Cache-Control"] = "no-store"
        return ApiKeyCreated(
            prefix=created.prefix, value=created.value, expires_at=created.expires_at
        )

    @router.post("/{prefix}/rotate", response_model=ApiKeyCreated, operation_id="api_keys_rotate")
    def key_rotate(
        request: Request,
        prefix: Annotated[str, _PREFIX],
        response: Response,
        principal: Annotated[Principal, Depends(_ROTATE)],
        body: ApiKeyRotateIn | None = None,
    ) -> Any:
        try:
            created = gate_of(request).auth.rotate_api_key(
                prefix, expires_days=body.expires_days if body else None, by=principal
            )
        except ValueError as error:
            raise _refused(error) from None
        except RuntimeError:  # the new prefix collided three times: nothing was changed
            raise ProblemError(
                "api_key_refused", extensions={"reason": "rotation_failed"}
            ) from None
        if created is None:
            raise ProblemError("api_key_not_found")
        response.headers["Cache-Control"] = "no-store"
        return ApiKeyCreated(
            prefix=created.prefix, value=created.value, expires_at=created.expires_at
        )

    @router.delete("/{prefix}", status_code=204, operation_id="api_keys_revoke")
    def key_revoke(
        request: Request,
        prefix: Annotated[str, _PREFIX],
        principal: Annotated[Principal, Depends(_REVOKE)],
    ) -> Response:
        if not gate_of(request).auth.revoke_api_key(prefix, by=principal):
            raise ProblemError("api_key_not_found")
        return Response(status_code=204)

    return router
