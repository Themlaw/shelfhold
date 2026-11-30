"""EF-BIB-022: the title order compares numbers as numbers, across the pages of the library.

The order is the database's (`ORDER BY work.sort_title, work.id` with LIMIT/OFFSET), so the key
stored with the Work carries it; the migration rewrites the keys already stored.
"""

import sqlite3
from contextlib import closing

import pytest
from alembic import command

from shelfhold.catalog.adapters.repo import SqlWorkStore
from shelfhold.catalog.public import list_visible_works
from shelfhold.config import Settings
from shelfhold.identity.public import scope_of
from shelfhold.infrastructure.db import create_db_engine
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.migrate import migrate
from tests.integration.test_schema_migration_0002 import alembic_config

pytestmark = pytest.mark.req("EF-BIB-022")

TITLES = [
    "Contes, tome 10",
    "Contes, tome 2",
    "Contes, tome 1",
    "Contes, tome 11",
    "Contes, tome 3",
]
EXPECTED = [f"Contes, tome {n}" for n in (1, 2, 3, 10, 11)]


def test_tome_2_comes_before_tome_10_across_two_pages(settings: Settings) -> None:
    migrate(settings)
    engine = create_db_engine(settings.database_path)
    try:
        with engine.begin() as connection:
            store = SqlWorkStore(connection)
            connection.exec_driver_sql(
                "INSERT OR IGNORE INTO work_kind (key, label_fr) VALUES ('manga', 'Manga')"
            )
            for title in TITLES:
                store.insert_work("manga", title, None, "")
        with engine.connect() as connection:
            scope = scope_of("member", None)
            first = list_visible_works(connection, scope, limit=3, offset=0)
            second = list_visible_works(connection, scope, limit=3, offset=3)
        assert [w.title for w in first + second] == EXPECTED
        assert len(first) == 3
    finally:
        engine.dispose()


def _keys(database: object) -> dict[str, str]:
    with closing(sqlite3.connect(str(database))) as conn:
        return dict(conn.execute("SELECT title, sort_title FROM work").fetchall())


def test_the_migration_rewrites_an_existing_library_and_goes_back(settings: Settings) -> None:
    database = settings.database_path
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    command.upgrade(alembic_config(database), "0118")
    with closing(sqlite3.connect(str(database))) as conn:
        conn.execute("INSERT OR IGNORE INTO work_kind (key, label_fr) VALUES ('manga', 'Manga')")
        for title in TITLES:
            conn.execute(
                "INSERT INTO work (id, kind, title, sort_title) VALUES (?, 'manga', ?, ?)",
                (new_ulid(), title, title.casefold()),
            )
        conn.commit()
    assert "0119" in migrate(settings).applied
    keys = _keys(database)
    assert sorted(keys, key=keys.__getitem__) == EXPECTED
    assert keys["Contes, tome 2"] == "contes, tome 0000000002"
    command.upgrade(alembic_config(database), "head")  # a second pass changes nothing
    assert _keys(database) == keys
    command.downgrade(alembic_config(database), "0118")
    assert _keys(database) == {title: title.casefold() for title in TITLES}
    migrate(settings)
    assert _keys(database) == keys
