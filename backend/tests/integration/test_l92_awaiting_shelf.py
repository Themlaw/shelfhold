"""L92: the series a source brings that no shelf can take, and what the screens read of them.

A fresh installation whose Suwayomi library holds series, with no adult shelf to file them on:
each series waits (`series.awaiting_shelf`), one row per series so that the number of them can be
read, and the getting-started step « Étagères » stays open as long as one waits. The size of the
library is kept with the source's health, so that the wizard says what a source brings
(« Suwayomi suit 2 séries ») without asking the service.

The last test is the whole point of the lot: binding a shelf that already exists (the one click of
the step, at the service the route calls) files the waiting series at the next cycle.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.export.application.precreate import precreate_shelves
from shelfhold.export.application.shelves import ShelfService
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import export
from shelfhold.ops.getting_started import getting_started
from tests.follow_env import Bench, follow_bench


def _steps(answer: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(step["id"]): step for step in answer["steps"]}  # type: ignore[union-attr]


def waiting(bench: Bench) -> int:
    """How many series wait for a shelf: one row per series in `follow_notice`."""
    return int(
        bench.rows("SELECT count(*) AS n FROM follow_notice WHERE kind = 'awaiting_shelf'")[0]["n"]
    )


def library_size(bench: Bench) -> int | None:
    """The size of the library the source follows, as its health keeps it."""
    raw = bench.rows("SELECT health FROM source_config WHERE plugin_id = 'suwayomi'")[0]["health"]
    health = json.loads(raw) if isinstance(raw, str) else (raw or {})
    value = health.get("library")
    return None if value is None else int(value)


def link_shelf(bench: Bench, name: str) -> str:
    """What the step does in one click, at the service the route calls: the shelf that exists takes
    a folder on the reader (`shelfhold shelf create --max-age keep`), its ceiling untouched."""
    with bench.lib.engine.connect() as connection:
        shelf_id = str(
            connection.execute(
                sa.select(export.shelf.c.id).where(export.shelf.c.name == name)
            ).scalar_one()
        )
    target_id = new_ulid()
    with write_transaction(bench.lib.engine) as connection:
        connection.execute(
            sa.insert(export.export_target).values(
                id=target_id, kind="kavita", name="Kavita", path_map=[]
            )
        )
    ShelfService(bench.lib.engine).bind_destination(
        shelf_id=shelf_id, target_id=target_id, transport="tree", plugin_egress="foyer",
        root_subpath=name,
    )  # fmt: skip
    return shelf_id


@pytest.mark.req("EF-SRC-009", "EF-INT-023")
def test_each_series_waiting_for_a_shelf_is_one_row_of_the_wait() -> None:
    """No adult shelf: nothing is created, and the wait says how many series are held back."""
    with follow_bench(seeded=False) as bench:
        report = bench.run()
        assert report.created == 0 and report.awaiting_shelf == 2
        assert waiting(bench) == 2
        bench.run()  # a new process: the rows are the same, nothing is added
        bench.run()
        assert waiting(bench) == 2


@pytest.mark.req("EF-SRC-009")
def test_the_size_of_the_library_is_kept_with_the_source() -> None:
    """What a source brings is kept with its health: the wizard reads it without a call."""
    with follow_bench(seeded=False) as bench:
        bench.run()
        assert library_size(bench) == 2


@pytest.mark.req("ENF-UX-001", "EF-SRC-009")
def test_the_shelves_step_stays_open_while_a_series_waits_for_a_shelf() -> None:
    """A shelf that exists is not enough: while a series waits, the step is not done."""
    with follow_bench(seeded=False) as bench:
        bench.run()
        precreate_shelves(bench.lib.engine)  # « Manga » exists, as on a first installation
        answer = getting_started(bench.lib.engine, keyring_exported=True)
        assert answer["awaiting_shelf"] == 2
        assert _steps(answer)["shelves"]["count"] == 4  # the shelves are there
        assert _steps(answer)["shelves"]["state"] == "todo"  # and something still waits


@pytest.mark.req("ENF-UX-001", "EF-SRC-009")
def test_linking_the_shelf_that_exists_files_the_series_at_the_next_cycle() -> None:
    with follow_bench(seeded=False) as bench:
        bench.run()
        precreate_shelves(bench.lib.engine)
        shelf_id = link_shelf(bench, "Manga")
        assert bench.run().created == 2  # the next cycle files them on the shelf just bound
        assert waiting(bench) == 0  # the wait is over: its rows leave with it
        answer = getting_started(bench.lib.engine, keyring_exported=True)
        assert answer["awaiting_shelf"] == 0
        assert _steps(answer)["shelves"]["state"] == "done"
        filed = bench.rows(
            "SELECT DISTINCT e.shelf_id AS shelf FROM source_binding b "
            "JOIN edition e ON e.id = b.edition_id WHERE b.active = 1"
        )
        assert [row["shelf"] for row in filed] == [shelf_id]  # on « Manga », not on another one
