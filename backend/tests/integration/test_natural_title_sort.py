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


def _library(settings: Settings, titles: list[str], named: set[str]) -> object:
    migrate(settings)
    engine = create_db_engine(settings.database_path)
    with engine.begin() as connection:
        store = SqlWorkStore(connection)
        connection.exec_driver_sql(
            "INSERT OR IGNORE INTO work_kind (key, label_fr) VALUES ('manga', 'Manga')"
        )
        for title in titles:
            work_id = store.insert_work("manga", title, None, "")
            if title in named:
                connection.exec_driver_sql(
                    "INSERT INTO metadata_field (entity_type, entity_id, field, lang, value,"
                    " provider, provenance, locked, fetched_at) VALUES ('work', ?, 'contributors',"
                    " 'und', '[\"Ana\"]', 'test', 'manual', 0, '2026-01-01T00:00:00+00:00')",
                    (work_id,),
                )
    return engine


@pytest.mark.req("EF-BIB-020")
def test_poor_titles_and_unnamed_authors_come_last_and_none_is_hidden(settings: Settings) -> None:
    titles = ["12", "Archipel", "IMG", "Bleu Nuit", "Sans auteur"]
    engine = _library(settings, titles, named={"12", "Archipel", "IMG", "Bleu Nuit"})  # type: ignore[arg-type]
    try:
        with engine.connect() as connection:  # type: ignore[attr-defined]
            scope = scope_of("member", None)
            plain = [w.title for w in list_visible_works(connection, scope, limit=50, offset=0)]
            last = [
                w.title
                for w in list_visible_works(connection, scope, limit=50, offset=0, titles="last")
            ]
            only = [
                w.title
                for w in list_visible_works(connection, scope, limit=50, offset=0, titles="only")
            ]
            second = list_visible_works(connection, scope, limit=2, offset=2, titles="last")
        assert plain[0] == "12"  # title order alone leaves the file numbers in front
        assert last == ["Archipel", "Bleu Nuit", "12", "IMG", "Sans auteur"]
        assert sorted(last) == sorted(titles)  # nothing is hidden
        assert only == ["12", "IMG"]
        assert [w.title for w in second] == ["12", "IMG"]
    finally:
        engine.dispose()  # type: ignore[attr-defined]
