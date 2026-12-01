"""`/healthz` (liveness, migration progress) and `/readyz` (readiness), ENF-OPS-003.

Anonymous callers get the state only (O12, A7). A session or an API key also gets the version and
the paused queues on `/healthz`, and the check names on `/readyz` (L05).
"""

import tempfile
from collections.abc import Callable, Collection, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol

import structlog
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import Engine
from starlette.concurrency import run_in_threadpool

from shelfhold.config import ResolvedSettings, Settings
from shelfhold.identity.public import Principal
from shelfhold.infrastructure.http_headers import attachment_disposition
from shelfhold.interfaces.cli import status as status_cli
from shelfhold.interfaces.http_api.auth import holds_admin_power
from shelfhold.interfaces.http_api.stats import require_admin
from shelfhold.ops.diagnostic import build_bundle
from shelfhold.ops.health import build_health_page


class MigrationProgress(BaseModel):
    done: int
    total: int


class PausedQueue(BaseModel):
    queue: str
    reason: str  # the waiting state, or the error code of a job paused by the window


class HealthzResponse(BaseModel):
    state: Literal["ok", "migrating"]  # anonymous: no names, no version (O12, A7)
    progress: MigrationProgress | None = None
    version: str | None = None  # authenticated callers only
    paused_queues: list[str] | None = None  # authenticated callers only
    paused: list[PausedQueue] | None = None  # administrators only: the queues with their reason
    paused_reasons: dict[str, str] | None = None  # why: job kind -> code (ENF-OPS-011, D11)


class ReadyzResponse(BaseModel):
    state: Literal["ready", "not_ready"]
    checks: dict[str, bool] | None = None  # authenticated callers only


class HealthPort(Protocol):
    def migration_progress(self) -> tuple[int, int] | None:
        """`(done, total)` while a migration runs, else None."""
        ...

    def readiness(self) -> Mapping[str, bool]: ...


def _authenticated(request: Request) -> bool:
    return request.scope.get("state", {}).get("principal") is not None


async def _paused_state(
    health: HealthPort,
) -> tuple[list[str], dict[str, str], list[dict[str, str]]]:
    """Names, reasons by job kind and queues with their reason, the same for every caller (the
    route chooses what each one sees). The shared list comes from the cache of the port without
    a thread of the pool; only the first read, or a port without a cache, goes through one."""
    nowait = getattr(health, "queues_nowait", None)
    queues = nowait() if callable(nowait) else None
    first = getattr(health, "queues_first", None)
    if queues is None and callable(first):
        queues = await first()  # a thread of its own: never the pool, which may be full
    elif queues is None and callable(getattr(health, "queues", None)):
        queues = await run_in_threadpool(health.queues)  # type: ignore[attr-defined]
    if queues is not None:
        names = sorted(q.queue for q in queues)
        paused = [{"queue": q.queue, "reason": q.reason} for q in queues]
    else:
        names = await run_in_threadpool(_paused_queues, health)
        paused = await run_in_threadpool(_paused, health)
    reasons = (
        await run_in_threadpool(_paused_reasons, health) if _has(health, "paused_reasons") else {}
    )
    return names, reasons, paused


def _has(health: HealthPort, name: str) -> bool:
    return callable(getattr(health, name, None))


def _paused_queues(health: HealthPort) -> list[str]:
    probe = getattr(health, "paused_queues", None)
    return sorted(probe()) if callable(probe) else []


def _paused_reasons(health: HealthPort) -> dict[str, str]:
    probe = getattr(health, "paused_reasons", None)
    return dict(sorted(probe().items())) if callable(probe) else {}


def _paused(health: HealthPort) -> list[dict[str, str]]:
    probe = getattr(health, "paused", None)
    return list(probe()) if callable(probe) else []


def _is_admin(request: Request) -> bool:
    principal = request.scope.get("state", {}).get("principal")
    return isinstance(principal, Principal) and holds_admin_power(principal)


def build_health_router(health: HealthPort, *, version: str | None = None) -> APIRouter:
    router = APIRouter()

    @router.head("/healthz", include_in_schema=False)
    @router.get(
        "/healthz",
        response_model=HealthzResponse,
        response_model_exclude_none=True,
    )
    async def healthz(request: Request) -> JSONResponse:
        progress = health.migration_progress()  # a small file: no thread of the pool
        if progress is not None:
            body: dict[str, object] = {
                "state": "migrating",
                "progress": {"done": progress[0], "total": progress[1]},
            }
        else:
            body = {"state": "ok"}
        structlog.get_logger().debug("liveness.checked", migrating=progress is not None)
        if _authenticated(request):
            names, reasons, paused = (
                await _paused_state(health) if progress is None else ([], {}, [])
            )
            body["version"] = version
            body["paused_queues"] = names
            body["paused_reasons"] = reasons
            if _is_admin(request):  # the reason of each queue is for administrators (D11)
                body["paused"] = paused
        return JSONResponse(body)

    @router.head("/readyz", include_in_schema=False)
    @router.get(
        "/readyz",
        response_model=ReadyzResponse,
        responses={503: {"model": ReadyzResponse}},
    )
    def readyz(request: Request) -> JSONResponse:
        checks = dict(health.readiness())
        failed = sorted(name for name, passed in checks.items() if not passed)
        if failed:
            structlog.get_logger().warning("readiness_failed", checks=failed)
        ready = not failed
        structlog.get_logger().debug("readiness.checked", ready=ready, checks=len(checks))
        body: dict[str, object] = {"state": "ready" if ready else "not_ready"}
        if _authenticated(request):
            body["checks"] = checks
        return JSONResponse(body, status_code=200 if ready else 503)

    return router


class ActionOut(BaseModel):
    command: str  # a command of the CLI that exists
    reserved: bool
    text: str


class SourceHealthOut(BaseModel):
    plugin_id: str
    state: Literal["ok", "paused", "degraded", "off"]
    code: str | None  # stable; None when the source is well
    since: str | None
    action: ActionOut | None


class HealthPageOut(BaseModel):
    """The Health page (EF-SRC-014, EF-BIB-031, EF-BIB-051, EF-INT-015, EF-INT-025). The nested
    documents are typed by the code of their entries; none holds a secret, a phrase or a path."""

    generated_at: str
    sources: list[SourceHealthOut]
    irreplaceable: dict[str, Any]
    lost_originals: list[dict[str, Any]]
    withdrawal_pending: dict[str, Any]
    kavita_audit: list[dict[str, Any]]  # the accounts of a Kavita that see more than allowed
    write_access: list[dict[str, Any]]  # a destination folder that refused a write
    destinations: list[dict[str, Any]]  # the readers and folders connected: id, kind, name
    getting_started: dict[str, Any]  # `remaining`: the steps of the checklist still to do
    library_type_changes: list[dict[str, Any]]
    jurisdiction: dict[str, Any] | None
    page_map_warnings: list[
        dict[str, Any]
    ]  # M4 L50 and L53: chapters of a block not relayed to Kavita, chapters set aside for a page
    unreadable_webhooks: list[dict[str, Any]]  # M4 L24: a sealed address that cannot be opened
    kosync_unknown: list[dict[str, Any]]  # M4 L47: what the e-readers sent that was not taken
    caches: list[dict[str, Any]]  # M6 L12 (EF-BIB-018): the use and the quota of each derived cache
    backup: dict[str, Any]
    stats: dict[str, Any]


def build_health_page_router(
    get_engine: Callable[[], Engine],
    settings: Settings,
    now: Callable[[], datetime],
    steps_remaining: Callable[[], int | None] | None = None,
    switched_off_sources: Callable[[], Collection[str]] | None = None,
) -> APIRouter:
    """`GET /api/v1/health/page`: for the administrator alone (a member, a child or a key of
    either is refused before anything is read). Read only, from the database."""
    router = APIRouter(prefix="/api/v1", tags=["health"])

    @router.get("/health/page", response_model=HealthPageOut)
    def health_page(
        request: Request, _admin: Annotated[Principal, Depends(require_admin)]
    ) -> HealthPageOut:
        counter = getattr(request.app.state, "kosync_unknown", None)
        return HealthPageOut.model_validate(
            build_health_page(
                get_engine(),
                settings,
                now(),
                kosync_unknown=None if counter is None else counter.snapshot(),
                steps_remaining=None if steps_remaining is None else steps_remaining(),
                switched_off_sources=() if switched_off_sources is None else switched_off_sources(),
            )
        )

    @router.get("/diagnostic/bundle", operation_id="diagnostic_bundle_download")
    def diagnostic_bundle(_admin: Annotated[Principal, Depends(require_admin)]) -> Response:
        """The diagnostic bundle as a download (M3 L46): admin only, written to a temporary
        file, never to a content root, and served as an attachment."""
        resolved = ResolvedSettings(values=settings, fields={}, schema_version="")
        with tempfile.TemporaryDirectory(prefix="shelfhold-diag-") as tmp:
            out = Path(tmp) / "diagnostic.zip"
            build_bundle(
                resolved,
                out,
                status=lambda: status_cli.report(resolved),
                now=datetime.now(UTC),
            )
            data = out.read_bytes()
        return Response(
            content=data,
            media_type="application/zip",
            headers={
                "Cache-Control": "no-store",
                "Content-Disposition": attachment_disposition("diagnostic-bundle.zip"),
            },
        )

    return router
