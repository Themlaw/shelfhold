"""The security and advanced screens read and drive what the CLI does from the host (L6).

`backup run|verify` as a job and the state of the backup folder, `secrets status`, `update check`
and the periodic jobs `jobs run` can start at once. Every method calls the services the CLI calls
(`BackupService`, `diagnostics.collect_warnings`, `check_for_update`, `OpsServices.jobs_run_now`):
nothing here decides a rule of its own. A secret is never an output: the passphrase is read by
the job from the file the environment names, and a path or a key never leaves in an answer.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa

from shelfhold import __version__
from shelfhold.infrastructure.schema import platform
from shelfhold.infrastructure.secrets import diagnostics
from shelfhold.infrastructure.secrets.errors import KeyringError
from shelfhold.ops.backup import (
    BACKUP_KIND,
    VERIFY_KIND,
    backup_warnings,
)
from shelfhold.ops.backup.jobs import manual_key, verify_key
from shelfhold.ops.backup.run import COLOCATED_KEY, VERIFIED_KEY, archive_names
from shelfhold.ops.errors import ExitUnavailableError
from shelfhold.platform.update_check import check_for_update, update_check_enabled, update_fetcher

if TYPE_CHECKING:
    from shelfhold.composition import Composition

__all__ = ["SecurityOps"]

RUNS_SHOWN = 8
_run = platform.backup_run
_setting = platform.app_setting


def _utc(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


class SecurityOps:
    def __init__(self, composition: Composition) -> None:
        self._comp = composition

    # -- backup ----------------------------------------------------------------------------

    def backup_state(self) -> dict[str, Any]:
        """Where the backup stands: what is set, the runs, the archives and what to look at.

        `dir_set` and `passphrase_set` say whether the two environment settings are given;
        `passphrase_readable` whether the file named can be opened (never its content, its
        path or its name). The archives are the names of the folder, read without a key."""
        comp = self._comp
        settings = comp.settings
        now = comp.clock.now()
        with comp.engine.connect() as connection:
            runs = connection.execute(
                sa.select(_run)
                .order_by(_run.c.started_at.desc(), _run.c.id.desc())
                .limit(RUNS_SHOWN)
            ).all()
            last_ok = connection.execute(
                sa.select(sa.func.max(_run.c.finished_at)).where(_run.c.state == "ok")
            ).scalar()
            due = connection.execute(
                sa.select(platform.schedule.c.next_due_at).where(
                    platform.schedule.c.job_kind == BACKUP_KIND, platform.schedule.c.enabled
                )
            ).scalar()
            verified = connection.execute(
                sa.select(_setting.c.value).where(_setting.c.key == VERIFIED_KEY)
            ).scalar()
            colocated = connection.execute(
                sa.select(_setting.c.value).where(_setting.c.key == COLOCATED_KEY)
            ).scalar()
        archives, folder = archive_names(settings)
        passphrase = settings.backup_passphrase_file
        warnings = [w["code"] for w in backup_warnings(comp.engine, settings, now)]
        return {
            "dir_set": settings.backup_dir is not None,
            "passphrase_set": passphrase is not None,
            "passphrase_readable": passphrase is not None and _readable(passphrase),
            "folder": folder,
            "retention": settings.backup_retention,
            "stale_hours": settings.backup_stale_hours,
            "last_ok_at": _utc(last_ok),
            "next_due_at": _utc(due),
            "running": any(r.state == "running" for r in runs),
            "colocated_accepted": colocated is not None,
            "warnings": warnings,
            "last_verified": json.loads(verified) if verified else None,
            "archives": archives,
            "runs": [
                {
                    "id": r.id, "state": r.state, "cause": r.cause, "file_name": r.file_name,
                    "size": r.size, "started_at": _utc(r.started_at),
                    "finished_at": _utc(r.finished_at),
                }
                for r in runs
            ],
        }  # fmt: skip

    def backup_run(self, *, accept_colocated: bool, with_manifests: bool) -> str:
        """Queue one backup now, as the CLI would run it: the id of the job."""
        key = manual_key(accept_colocated=accept_colocated, with_manifests=with_manifests)
        return self._submit(BACKUP_KIND, key)

    def backup_verify(self, name: str | None) -> str:
        """Queue the check of one archive (the newest when `name` is None): the id of the job.
        The name is checked against the folder's own list when the job runs."""
        return self._submit(VERIFY_KIND, verify_key(name))

    def _submit(self, kind: str, dedupe_key: str) -> str:
        pools = self._comp.pools()
        if pools is None:
            raise ExitUnavailableError("the job queue is not running")
        return str(pools.submit(kind, dedupe_key=dedupe_key, priority_class="request").job_id)

    # -- the keyring -----------------------------------------------------------------------

    def secrets_status(self) -> dict[str, Any]:
        """`secrets status`: the warnings of the keyring, as codes. A path never leaves; the
        detail is kept only where it is a count or an identifier of a key (never material)."""
        try:
            found = diagnostics.collect_warnings(self._comp.settings)
        except KeyringError:
            return {"warnings": [{"code": "keyring_unreadable", "detail": ""}]}
        counted = {"rows_on_retired_key", "key_compromised", "tombstone_kids_lost",
                   "tombstone_kid_missing"}  # fmt: skip
        return {
            "warnings": [
                {"code": w.code, "detail": w.detail if w.code in counted else ""} for w in found
            ]
        }

    # -- the periodic jobs -------------------------------------------------------------------

    def schedule(self) -> list[dict[str, Any]]:
        """The periodic jobs `jobs run` can start now."""
        table = platform.schedule
        with self._comp.engine.connect() as connection:
            rows = connection.execute(
                sa.select(table.c.job_kind, table.c.cron, table.c.enabled,
                          table.c.last_run_at, table.c.next_due_at)
                .order_by(table.c.job_kind, table.c.scope_key)
            ).all()  # fmt: skip
        merged: dict[str, dict[str, Any]] = {}
        for row in rows:
            entry = merged.setdefault(
                row.job_kind,
                {"kind": row.job_kind, "cron": row.cron, "enabled": False,
                 "last_run_at": None, "next_due_at": None},
            )  # fmt: skip
            entry["enabled"] = entry["enabled"] or bool(row.enabled)
            last = _utc(row.last_run_at)
            if last is not None and (entry["last_run_at"] is None or last > entry["last_run_at"]):
                entry["last_run_at"] = last
            due = _utc(row.next_due_at)
            if (
                row.enabled
                and due is not None
                and (entry["next_due_at"] is None or due < entry["next_due_at"])
            ):
                entry["next_due_at"] = due
        return list(merged.values())

    # -- the update ----------------------------------------------------------------------------

    async def update_check(self) -> dict[str, Any]:
        """`update check`: off (no address configured: no connection at all), the newest version
        and whether it is newer, or a failure. One guarded request, and only when asked."""
        settings = self._comp.settings
        if not update_check_enabled(settings):
            return {"state": "off", "current": __version__, "latest": None, "newer": False}
        fetcher = update_fetcher(self._comp.network)
        try:
            status = await check_for_update(fetcher, settings.update_check_url, current=__version__)
        finally:
            await fetcher.aclose()
        return {
            "state": status.state,
            "current": __version__,
            "latest": status.latest,
            "newer": status.newer,
        }


def _readable(path: Path) -> bool:
    return os.access(path, os.R_OK) and path.is_file()
