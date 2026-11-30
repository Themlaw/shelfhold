"""The security and advanced screens (L6): the backup, the keyring status, the update, the
periodic jobs.

- `GET /api/v1/backup`: what is set, the runs, the archives, the warnings. Admin only; it names no
  path and no secret.
- `POST /api/v1/backup/run` and `POST /api/v1/backup/verify`: the CLI's `backup run` and `backup
  verify` as a job (`202`, the job to poll). Reserved actions `backup.run` and `backup.verify`: a
  fresh admin session or the host CLI, never a key. `backup restore` has no route on purpose: it
  needs a host where Shelfhold does not run (docs/admin/sauvegarde.md).
- `GET /api/v1/secrets/status`: `secrets status`, as codes the screen turns into sentences.
- `GET /api/v1/schedule` and `POST /api/v1/jobs/run`: the periodic jobs, and `jobs run`.
- `POST /api/v1/update/check`: `update check`. A POST because it is the one request that may leave
  the house, and only when someone asks; with no address configured it makes none.
"""

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from shelfhold.identity.public import RESERVED_ACTIONS, Principal
from shelfhold.interfaces.http_api.accepted import JobAccepted, accepted_job
from shelfhold.interfaces.http_api.auth import reserved_action
from shelfhold.interfaces.http_api.ops import Done, refusals
from shelfhold.interfaces.http_api.stats import require_admin
from shelfhold.ops import OpsServices
from shelfhold.ops.backup import ARCHIVE_PATTERN, BACKUP_KIND, VERIFY_KIND

__all__ = ["build_security_router"]

_BACKUP_RUN = reserved_action(RESERVED_ACTIONS["backup.run"])
_BACKUP_VERIFY = reserved_action(RESERVED_ACTIONS["backup.verify"])
Admin = Annotated[Principal, Depends(require_admin)]


class BackupRunOut(BaseModel):
    id: str
    state: str  # running | ok | failed
    cause: str | None  # a cause of `backup.failed` (closed list), never a message
    file_name: str | None
    size: int | None
    started_at: str | None
    finished_at: str | None


class BackupVerifiedOut(BaseModel):
    ok: bool
    at: str
    name: str | None = None
    members: int | None = None
    cause: str | None = None  # a cause of `backup.failed`, `too_costly` or `damaged`


class BackupOut(BaseModel):
    dir_set: bool
    passphrase_set: bool
    passphrase_readable: bool
    folder: str  # ok | not_set | not_distinct | unavailable
    retention: int
    stale_hours: int
    last_ok_at: str | None
    next_due_at: str | None
    running: bool
    colocated_accepted: bool
    warnings: list[str]  # codes of `backup_warnings`
    last_verified: BackupVerifiedOut | None
    archives: list[str]
    runs: list[BackupRunOut]


class BackupRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accept_colocated: bool = False  # `--accept-colocated-passphrase`
    with_manifests: bool = False  # `--with-manifests`


class BackupVerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=64, pattern=ARCHIVE_PATTERN)


class SecretWarningOut(BaseModel):
    code: str
    detail: str  # a count or a key identifier; never a path or material


class SecretsStatusOut(BaseModel):
    warnings: list[SecretWarningOut]


class ScheduledJobOut(BaseModel):
    kind: str
    cron: str
    enabled: bool
    last_run_at: str | None
    next_due_at: str | None


class ScheduleOut(BaseModel):
    items: list[ScheduledJobOut]


class JobRunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(min_length=1, max_length=64)


class UpdateCheckOut(BaseModel):
    state: str  # off | ok | failed
    current: str
    latest: str | None
    newer: bool


def build_security_router(get_ops: Callable[[], OpsServices]) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["operations"])

    @router.get("/backup", response_model=BackupOut)
    def backup_state(_admin: Admin) -> BackupOut:
        with refusals():
            return BackupOut(**get_ops().security.backup_state())

    @router.post("/backup/run", status_code=202, responses={202: {"model": JobAccepted}})
    def backup_run(
        body: BackupRunIn, _principal: Annotated[Principal, Depends(_BACKUP_RUN)]
    ) -> Any:
        """Queue one backup now; the job is the CLI's `backup run`, read from the same settings."""
        with refusals():
            job_id = get_ops().security.backup_run(
                accept_colocated=body.accept_colocated, with_manifests=body.with_manifests
            )
        return accepted_job(job_id)

    @router.post("/backup/verify", status_code=202, responses={202: {"model": JobAccepted}})
    def backup_verify(
        body: BackupVerifyIn, _principal: Annotated[Principal, Depends(_BACKUP_VERIFY)]
    ) -> Any:
        """Queue the check of one archive of the folder (the newest when none is named)."""
        with refusals():
            job_id = get_ops().security.backup_verify(body.name)
        return accepted_job(job_id)

    @router.get("/secrets/status", response_model=SecretsStatusOut)
    def secrets_status(_admin: Admin) -> SecretsStatusOut:
        with refusals():
            return SecretsStatusOut(**get_ops().security.secrets_status())

    @router.get("/schedule", response_model=ScheduleOut)
    def schedule(_admin: Admin) -> ScheduleOut:
        with refusals():
            return ScheduleOut(items=[ScheduledJobOut(**j) for j in get_ops().security.schedule()])

    @router.post("/jobs/run")
    def jobs_run(body: JobRunIn, request: Request, _admin: Admin) -> Done:
        """`jobs run <kind>`: the periodic job is due now; the next tick of the server starts it.
        The backup asked for this way is the same reserved action as `POST /backup/run`: no
        door around the fresh session."""
        if body.kind in (BACKUP_KIND, VERIFY_KIND):
            _BACKUP_RUN(request)
        with refusals():
            get_ops().jobs_run_now(body.kind)
        return Done()

    @router.post("/update/check", response_model=UpdateCheckOut)
    async def update_check(_admin: Admin) -> UpdateCheckOut:
        with refusals():
            return UpdateCheckOut(**await get_ops().security.update_check())

    return router
