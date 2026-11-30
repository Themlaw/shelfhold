"""`backup.run`: the daily backup (EF-INT-015), outside the maintenance window.

A backup touches `/data` and the backup directory, never `/store` or a library root (a scheduled
run leaves the provenance mirrors out, see `BackupService.run`), so no disk is woken and the job
is not a window job. It runs at 01:40, before the window opens (03:00 by default), and holds the
maintenance gate for the copy, so that a `VACUUM` already running makes it wait and one that
comes later is refused. A run that fails is a failed job under the code `backup.failed`; the
event and its cause were published by the service.

An admin's run from the screen is the same job under a key of the form `manual:<id>[:colocated]
[:manifests]` (`manual_key`): the two flags are the CLI's `--accept-colocated-passphrase` and
`--with-manifests`, read back from the key, so that no argument travels but the key. `backup.verify`
is the check of one archive, asked for by name from the screen; its outcome is kept by the service.
"""

from __future__ import annotations

from typing import Final

from shelfhold.infrastructure.ids import new_ulid
from shelfhold.jobs.errors import JobFailedError
from shelfhold.jobs.public import JobContext, JobPools
from shelfhold.ops.backup.archive import BackupArchiveError
from shelfhold.ops.backup.run import BackupError, BackupService

__all__ = [
    "BACKUP_CRON",
    "BACKUP_KIND",
    "VERIFY_KIND",
    "manual_flags",
    "manual_key",
    "register_backup_job",
    "verify_key",
    "verify_name",
]

BACKUP_KIND: Final = "backup.run"
VERIFY_KIND: Final = "backup.verify"
BACKUP_CRON: Final = "40 1 * * *"
_MANUAL: Final = "manual:"
_VERIFY: Final = "verify:"
_COLOCATED: Final = "colocated"
_MANIFESTS: Final = "manifests"


def manual_key(*, accept_colocated: bool, with_manifests: bool) -> str:
    flags = [f for f, on in ((_COLOCATED, accept_colocated), (_MANIFESTS, with_manifests)) if on]
    return ":".join([_MANUAL + new_ulid(), *flags])


def manual_flags(dedupe_key: str) -> tuple[bool, bool]:
    """`(accept_colocated, with_manifests)` of a job key: a scheduled run has neither."""
    if not dedupe_key.startswith(_MANUAL):
        return False, False
    flags = dedupe_key.split(":")[2:]
    return _COLOCATED in flags, _MANIFESTS in flags


def verify_key(name: str | None) -> str:
    return f"{_VERIFY}{new_ulid()}:{name or ''}"


def verify_name(dedupe_key: str) -> str | None:
    parts = dedupe_key.split(":", 2)
    return parts[2] or None if len(parts) == 3 and parts[0] + ":" == _VERIFY else None


def register_backup_job(pools: JobPools, service: BackupService) -> None:
    def run(context: JobContext) -> None:
        colocated, manifests = manual_flags(context.dedupe_key)
        manual = context.dedupe_key.startswith(_MANUAL)
        if not manual and not service.configured():  # a fresh install: nothing asked for
            context.record(skipped="not_configured")
            return
        try:
            report = service.run(accept_colocated=colocated, manifests=manifests)
        except BackupError as error:
            context.record(cause=error.reason)
            raise JobFailedError("backup.failed") from None
        context.record(result="ok", size=report.size, members=report.members,
                       pruned=len(report.pruned))  # fmt: skip

    def verify(context: JobContext) -> None:
        try:
            checked = service.verify(verify_name(context.dedupe_key))
        except BackupError as error:
            context.record(cause=error.reason)
            raise JobFailedError("job.failed") from None
        except BackupArchiveError:  # a cost too high is one too: the service kept the cause
            context.record(cause="damaged")
            raise JobFailedError("job.failed") from None
        context.record(result="ok", members=checked.member_count)

    pools.register(BACKUP_KIND, pool="maint", handler=run, writes=False)
    pools.register(VERIFY_KIND, pool="maint", handler=verify, writes=False)
    pools.scheduler.add(BACKUP_KIND, BACKUP_CRON, jitter_s=300)
