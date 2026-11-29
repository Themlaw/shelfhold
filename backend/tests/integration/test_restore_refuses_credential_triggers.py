"""A restored database cannot carry code that undoes the revocation of its credentials.

The archive is authenticated by the passphrase only: whoever holds it can write a consistent
archive whose database carries a SQLite trigger. One that touches the credential tables would undo
the revocation of the restore (and every later sign-out); the schema defines none, so the restore
refuses such a database and leaves no `shelfhold.db`.
"""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa

from shelfhold.identity.domain.tokens import token_digest
from shelfhold.identity.public import local_auth
from shelfhold.infrastructure.db import create_db_engine
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import identity
from shelfhold.infrastructure.secrets import diagnostics
from shelfhold.infrastructure.secrets.export import encrypt_export
from shelfhold.ops.backup import restore_archive
from shelfhold.ops.backup.archive import DATABASE_MEMBER, KEYRING_MEMBER, iter_tar, write_archive
from shelfhold.ops.backup.restore import RestoreIncompleteError
from tests.backup_env import PASSPHRASE, backup_bench

pytestmark = pytest.mark.req("EF-INT-015")

PASSWORD = "a long synthetic password 1234"  # noqa: S105
TOKEN = "planted-session-token-0001"  # noqa: S105

UNDO_ON_SESSION = (
    "CREATE TRIGGER undo_revocation AFTER UPDATE ON session WHEN NEW.revoked_at IS NOT NULL "
    "BEGIN UPDATE session SET revoked_at = NULL WHERE id = NEW.id; END"
)
# fires on an ordinary table, long after the restore, and reopens every session
UNDO_FROM_ELSEWHERE = (
    'CREATE TRIGGER later AFTER INSERT ON audit BEGIN UPDATE "session" SET revoked_at = NULL; END'
)


def _forged_archive(bench: object, tmp_path: Path, trigger: str) -> Path:
    database = tmp_path / "forged.db"
    with sqlite3.connect(bench.settings.database_path) as source, sqlite3.connect(database) as copy:  # type: ignore[attr-defined]
        source.backup(copy)
    engine = create_db_engine(database)
    with engine.begin() as connection:
        admin = connection.execute(sa.select(identity.user.c.id)).scalar_one()
        now = bench.clock.now()  # type: ignore[attr-defined]
        connection.execute(
            sa.insert(identity.session).values(
                id=new_ulid(),
                user_id=admin,
                token_hash=token_digest(TOKEN),
                csrf_secret="planted",  # noqa: S106
                created_at=now,
                last_seen_at=now,
                auth_time=now,
                absolute_expiry=now + timedelta(days=30),
                remember=True,
                proof="local",
                revoked_at=None,
            )
        )
        connection.execute(sa.text(trigger))
    engine.dispose()
    keyring = diagnostics.store_for(bench.settings).load()  # type: ignore[attr-defined]
    archive = tmp_path / "forged.tar.age"
    members = {
        KEYRING_MEMBER: encrypt_export(keyring, PASSPHRASE).encode("ascii"),
        DATABASE_MEMBER: database,
    }
    with open(archive, "wb") as sink:
        write_archive(
            sink,
            iter_tar(members, created_at=bench.clock.now(), schema_revision="0016"),  # type: ignore[attr-defined]
            PASSPHRASE,
        )
    return archive


@pytest.mark.parametrize("trigger", [UNDO_ON_SESSION, UNDO_FROM_ELSEWHERE], ids=["on", "from"])
def test_a_database_with_a_trigger_on_the_credentials_is_not_restored(
    tmp_path: Path, trigger: str
) -> None:
    with backup_bench(tmp_path) as bench:
        local_auth(bench.engine, bench.settings, bench.clock).create_admin("admin", PASSWORD)
        bench.service.run()
        archive = _forged_archive(bench, tmp_path, trigger)
        target = tmp_path / "restored"
        with pytest.raises(RestoreIncompleteError):
            restore_archive(
                archive, target, bench.passphrase, live_data_dir=bench.settings.data_dir
            )
        assert not (target / "shelfhold.db").exists()
