"""`/api/v1/sources/{key}/search`, `/api/v1/sources/{key}/filters`, `/api/v1/acquire` (EF-SRC-015,
EF-SRC-004): look for a book in a source and ask for it, or paste its URL.

`search` and `filters` only read. `POST /acquire` takes a URL (the first active source that
recognises it, 422 `source.no_match` otherwise) or a source and a series; it answers `202` with the
job of the `request` class that downloads the file, or `200` when the file is already in the
library. Admin only; a session needs its CSRF token like every state-changing route. Not reserved
actions: they ask for a file, they delete nothing.

`POST /sources/{source_key}/migrate-ids` (M3 L27, EF-SRC-022) is the one that is reserved: the bulk
migration of the identity of a source's series, the twin of `source migrate-ids`. A fresh admin
session, never a key, a member or a child; the preview (no `confirm`) opens the tombstones and
writes nothing, `confirm` is the fingerprint of a preview and applies exactly that plan.
"""

import json
from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from shelfhold.headless.actor import Actor
from shelfhold.identity.public import RESERVED_ACTIONS, Principal, audit_actor
from shelfhold.interfaces.http_api.accepted import JobAccepted, accepted_job
from shelfhold.interfaces.http_api.auth import reserved_action
from shelfhold.interfaces.http_api.ops import refusals
from shelfhold.interfaces.http_api.problems import ProblemError
from shelfhold.interfaces.http_api.stats import require_admin
from shelfhold.ops import OpsServices, user_of

__all__ = ["build_sources_router"]

Admin = Annotated[Principal, Depends(require_admin)]
# the guard writes no line (`audit=False`): the ops layer writes it, in the transaction that moves
# the rows; a preview or a refusal leaves none
_MIGRATE_IDS = reserved_action(RESERVED_ACTIONS["source.migrate_ids"], audit=False)
# switching a source on, adding a catalogue or changing its address is the admission the admin
# vouches for, like marking it family: the same reserved action (a fresh admin session, never a
# key), no new permission. The ops layer writes the audit line, with the source it names.
_SWITCH = reserved_action(RESERVED_ACTIONS["source.mark_family"], audit=False)
# a catalogue's sealed secret goes with it: deleting one is the action that touches source secrets
_SECRET = reserved_action(RESERVED_ACTIONS["source.set_secret"], audit=False)


class SeriesOut(BaseModel):
    source_key: str
    remote_id: str
    title: str


class SourceStateOut(BaseModel):
    """One source of the instance: what it is, whether it is on, whether it answers."""

    key: str
    kind: Literal["service", "library", "catalog", "builtin", "module"]
    state: Literal["ok", "degraded", "paused", "off", "not_loaded"]
    code: str | None = None  # the closed code of a degraded, paused or unloaded state
    since: str | None = None
    loaded: bool
    active: bool  # switched on by the admin (`active_sources`, or added: Suwayomi)
    family: bool  # open to the family search of a child (D13)
    family_proposed: bool  # one of the free libraries a child may be given
    reason: str | None = None  # why a module is not loaded, as the guard words it
    auth_mode: str | None = None  # Suwayomi: how it asks to sign in
    base_url: str | None = None  # Suwayomi: the address the admin gave
    roles_unverified: bool = False  # Suwayomi: the rights of the service account are not confirmed
    has_settings: bool
    configured: bool = True  # False: a required setting has no value yet ("à régler")


class SourceActiveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: bool


class SourceActiveOut(BaseModel):
    key: str
    active: bool


class CatalogueIn(BaseModel):
    """What the admin gives of an OPDS catalogue: no secret here, it is set on its own."""

    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, max_length=120)
    base_url: str = Field(min_length=1, max_length=2000)
    auth: Literal["none", "basic", "api_key_header", "api_key_query", "api_key_path"] = "none"
    username: str | None = Field(default=None, max_length=200)


class CatalogueOut(BaseModel):
    key: str
    label: str | None
    base_url: str
    auth: str
    username: str | None
    secret_set: bool  # yes or no: the secret itself is never returned
    active: bool
    state: Literal["ok", "degraded", "paused", "off", "not_loaded"]
    code: str | None = None
    since: str | None = None


class CataloguesOut(BaseModel):
    items: list[CatalogueOut]


class SourcesOut(BaseModel):
    items: list[SourceStateOut]


class SearchOut(BaseModel):
    items: list[SeriesOut]
    next: str | None


class AcquireIn(BaseModel):
    url: str | None = None
    source_key: str | None = None
    remote_id: str | None = None
    unit: str | None = None


class StoredOut(BaseModel):
    state: str


class MigrateIdsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_scheme: str = Field(min_length=1, max_length=64)
    to_scheme: str = Field(min_length=1, max_length=64)
    confirm: str | None = Field(
        default=None, min_length=1, max_length=128
    )  # a preview's fingerprint

    @model_validator(mode="after")
    def _schemes_differ(self) -> "MigrateIdsIn":
        if self.from_scheme == self.to_scheme:
            raise ValueError("schemes_must_differ")
        return self


class MigrationRowOut(BaseModel):
    id: str
    old: str
    new: str  # empty for a series a tombstone holds: where it would have gone is never said
    reason: str


class MigrateIdsOut(BaseModel):
    source_key: str
    from_scheme: str
    to_scheme: str
    migrate: list[MigrationRowOut]
    blocked: list[MigrationRowOut]
    unresolved: list[MigrationRowOut]
    new_forms: int  # forms of erased series still to seal (a number, never a value)
    fingerprint: str
    applied: int | None  # None for a preview


def _actor(principal: Principal) -> Actor:
    return Actor(audit_actor(principal), principal.session_id, principal.auth_time)


def build_sources_router(get_ops: Callable[[], OpsServices]) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["sources"])

    @router.get("/sources")
    def list_sources(_admin: Admin) -> SourcesOut:
        """Every source of the instance with its state: the screen "Sources" (admin only)."""
        with refusals():
            return SourcesOut(items=[SourceStateOut(**s) for s in get_ops().sources.listed()])

    @router.put("/sources/{source_key}/active")
    def switch_source(
        source_key: str,
        body: SourceActiveIn,
        admin: Annotated[Principal, Depends(_SWITCH)],
    ) -> SourceActiveOut:
        """Switch a free library, an OPDS catalogue or Suwayomi on or off (any other key: 422)."""
        with refusals():
            return SourceActiveOut(
                key=source_key,
                active=get_ops().sources.set_active(source_key, body.active, _actor(admin)),
            )

    @router.get("/sources/opds/catalogues")
    def list_catalogues(_admin: Admin) -> CataloguesOut:
        """The OPDS catalogues of the admin, each with its switch and state (admin only)."""
        with refusals():
            return CataloguesOut(
                items=[CatalogueOut(**c) for c in get_ops().sources.catalogues.listed()]
            )

    @router.post("/sources/opds/catalogues", status_code=201)
    def add_catalogue(
        body: CatalogueIn, admin: Annotated[Principal, Depends(_SWITCH)]
    ) -> CatalogueOut:
        """A new catalogue, switched off: a fresh admin session, like the switch. Plain values
        only; its secret is set by `PUT /sources/{key}/secrets/{name}`, then it is switched on."""
        with refusals():
            return CatalogueOut(
                **get_ops().sources.catalogues.add(**body.model_dump(), actor=_actor(admin))
            )

    @router.patch("/sources/opds/catalogues/{key}")
    def edit_catalogue(
        key: str, body: CatalogueIn, admin: Annotated[Principal, Depends(_SWITCH)]
    ) -> CatalogueOut:
        """Name, address or sign-in of a catalogue; a new host or way drops its sealed secret."""
        with refusals():
            return CatalogueOut(
                **get_ops().sources.catalogues.update(key, **body.model_dump(), actor=_actor(admin))
            )

    @router.delete("/sources/opds/catalogues/{key}", status_code=204)
    def delete_catalogue(key: str, admin: Annotated[Principal, Depends(_SECRET)]) -> Response:
        """Delete a catalogue with its sealed secret: the reserved action of a source secret."""
        with refusals():
            get_ops().sources.catalogues.remove(key, actor=_actor(admin))
        return Response(status_code=204)

    @router.get("/sources/{source_key}/filters")
    def filters(source_key: str, _admin: Admin) -> dict[str, Any]:
        with refusals():
            return {"filters": get_ops().acquire.filters(source_key)}

    @router.get("/sources/{source_key}/search")
    def search(
        source_key: str,
        _admin: Admin,
        q: Annotated[str, Query(max_length=200)] = "",
        cursor: Annotated[str | None, Query(max_length=512)] = None,
        filters: Annotated[str | None, Query(max_length=2000)] = None,
    ) -> SearchOut:
        try:
            wanted = json.loads(filters) if filters else None
        except ValueError:
            wanted = None
        if filters and not isinstance(wanted, dict):
            raise ProblemError("source.filter_invalid")
        with refusals():
            return SearchOut(
                **get_ops().acquire.search(source_key, q, filters=wanted, cursor=cursor)
            )

    @router.post("/acquire", status_code=202, response_model=JobAccepted | StoredOut)
    def acquire(body: AcquireIn, admin: Admin) -> JSONResponse:
        with refusals():
            answer = get_ops().acquire.acquire(
                url=body.url, source_key=body.source_key, remote_id=body.remote_id,
                unit=body.unit, requester_user_id=user_of(admin),
            )  # fmt: skip
        if answer["job_id"] is None:
            return JSONResponse(StoredOut(state=answer["state"]).model_dump(), status_code=200)
        return accepted_job(answer["job_id"])

    @router.get("/sources/{source_key}/series/{remote_id:path}/estimate")
    def estimate(
        source_key: str,
        remote_id: str,
        _admin: Admin,
        mode: Annotated[str, Query()] = "all",
        from_number: Annotated[str | None, Query(max_length=64)] = None,
    ) -> dict[str, Any]:
        if mode not in {"all", "from_number", "new_only"}:
            raise ProblemError("validation_failed")
        if mode == "from_number":
            if not from_number:
                raise ProblemError("validation_failed")
        else:
            if from_number is not None:
                raise ProblemError("validation_failed")
        with refusals():
            return get_ops().acquire.series_estimate(
                source_key, remote_id, mode, from_number=from_number
            )

    @router.post("/sources/{source_key}/migrate-ids")
    def migrate_ids(
        source_key: str,
        body: MigrateIdsIn,
        principal: Annotated[Principal, Depends(_MIGRATE_IDS)],
    ) -> MigrateIdsOut:
        with refusals():
            done = get_ops().source_migration.migrate_ids(
                source_key, from_scheme=body.from_scheme, to_scheme=body.to_scheme,
                confirm=body.confirm, principal=principal,
            )  # fmt: skip
        return MigrateIdsOut(**done)

    return router
