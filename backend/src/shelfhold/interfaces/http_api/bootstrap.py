"""The first account, made in the first-run wizard (M3 ENF-UX-001, EF-UX-001).

Two anonymous routes, both closed by the facts of the instance and not by a session:

- `GET /api/v1/setup/status`: does a new instance still wait for its first account, did the
  installer put a secret in the compose, and is there a code in the log of the container instead.
  It tells nothing else (no name, no count, never a secret), but the language of the instance:
  the screens that come before any sign-in speak it (ENF-I18N-001).
- `POST /api/v1/setup/admin`: makes the first administrator and signs in. It needs the secret of
  the compose (`SHELFHOLD_SETUP_TOKEN`) or, when the compose has none, the one-time code the
  server wrote to its log at start-up. It counts a wrong one like a wrong password, and it makes
  nothing once an administrator exists, from the wizard or from the host command.
"""

from collections.abc import Callable

import structlog
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field, SecretStr

from shelfhold.i18n import instance_language
from shelfhold.identity.public import (
    MAX_PASSWORD_LENGTH,
    AdminExistsError,
    SetupCode,
    SetupTokenInvalidError,
    SetupTokenNotConfiguredError,
    ThrottledError,
)
from shelfhold.interfaces.http_api.auth import SETUP_ADMIN_PATH, gate_of, set_session_cookies
from shelfhold.interfaces.http_api.login import CsrfToken
from shelfhold.interfaces.http_api.problems import ProblemError
from shelfhold.interfaces.http_api.ratelimit import client_ip_of

__all__ = ["build_bootstrap_router"]

_log = structlog.get_logger(__name__)


class SetupStatusOut(BaseModel):
    needs_admin: bool
    token_configured: bool  # the secret of the compose
    code_in_logs: bool  # no secret in the compose: a code was written to the log of the server
    language: str  # the language of the instance: what the screens speak before anyone signs in


class FirstAdminIn(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD_LENGTH)
    setup_token: str = Field(max_length=256)  # the secret of the compose, never stored or answered


def build_bootstrap_router(
    setup_token: SecretStr | None,
    setup_code: SetupCode | None = None,
    after_first_admin: Callable[[], None] | None = None,
    *,
    language: str | None = None,
) -> APIRouter:
    router = APIRouter()
    composed = setup_token.get_secret_value() if setup_token is not None else None
    code = setup_code if setup_code is not None else SetupCode()
    spoken = language or instance_language()

    def expected_secret() -> str | None:
        """The secret of the compose first; without one, the code of this start (if any)."""
        return composed or code.current()

    @router.get("/api/v1/setup/status", response_model=SetupStatusOut)
    def first_run_status(request: Request) -> SetupStatusOut:
        needs_admin = gate_of(request).auth.needs_admin()
        if not needs_admin:
            code.clear()  # an account exists, from the wizard or from the host: the code is spent
        return SetupStatusOut(
            needs_admin=needs_admin,
            token_configured=bool(composed),
            code_in_logs=not composed and needs_admin and code.active(),
            language=spoken,
        )

    @router.post(SETUP_ADMIN_PATH, response_model=CsrfToken, status_code=201)
    def make_first_admin(body: FirstAdminIn, request: Request) -> Response:
        gate = gate_of(request)
        names = gate.cookies_for(request.scope)
        try:
            issued = gate.auth.bootstrap_admin(
                body.username,
                body.password,
                presented_token=body.setup_token,
                expected_token=expected_secret(),
                ip=client_ip_of(request.scope),
                user_agent=request.headers.get("user-agent"),
            )
        except AdminExistsError:
            code.clear()
            raise ProblemError("setup_closed") from None
        except SetupTokenNotConfiguredError:
            raise ProblemError("setup_token_not_configured") from None
        except SetupTokenInvalidError:
            raise ProblemError("setup_token_invalid") from None
        except ThrottledError as error:
            raise ProblemError(
                "too_many_attempts",
                extensions={"retry_after_s": error.retry_after_s},
                headers={"Retry-After": str(error.retry_after_s)},
            ) from None
        except ValueError as error:  # a name or a password that is not one: nothing was made
            raise ProblemError("profile_refused", extensions={"reason": str(error)}) from None
        code.clear()  # spent with the account it made
        if after_first_admin is not None:
            try:
                after_first_admin()  # the shelves a new instance starts with: a help, never a gate
            except Exception:
                _log.warning("setup.starting_shelves_failed")
        response = JSONResponse({"csrf_token": issued.csrf_secret}, status_code=201)
        set_session_cookies(response, names, issued)
        return response

    return router
