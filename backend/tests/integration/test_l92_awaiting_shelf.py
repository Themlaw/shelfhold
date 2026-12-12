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

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.config import Settings
from shelfhold.export.application.precreate import precreate_shelves
from shelfhold.export.application.shelves import ShelfService
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import acquisition, export, platform
from shelfhold.ops.getting_started import getting_started
from shelfhold.ops.wiring import open_ops
from shelfhold.runtime_jobs import follow_handler
from tests.fakes.suwayomi.server import BASE_URL as SUWAYOMI_URL
from tests.fakes.suwayomi.server import PASSWORD as SUWAYOMI_PASSWORD
from tests.fakes.suwayomi.server import USER as SUWAYOMI_USER
from tests.follow_env import Bench, follow_bench
from tests.headless_env import KAVITA_PASSWORD, KAVITA_URL
from tests.l41_env import context, instance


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


# -- what each source writes, and what a source that left leaves behind -------------------------


async def _no_sub_sources() -> list[Any]:
    return []


async def _not_listed(ref: Any) -> list[Any]:
    raise AssertionError(f"a series without a shelf is not listed ({ref.remote_id})")


def _discovery(engine: Any, clock: Any, plugin: str, told: list[Any]) -> Any:
    """A discovery of one source, as `follow.cycle` builds it: its key, its own emitter."""
    from shelfhold.acquisition.application.discovery import SeriesDiscovery
    from tests.null_tombstones import NONE_PURGED

    def emit(_connection: Any, event: str, payload: dict[str, object]) -> None:
        told.append((event, payload))

    return SeriesDiscovery(engine, clock, plugin, NONE_PURGED, emit)


def _refs(plugin: str, count: int) -> list[Any]:
    from shelfhold_sdk.refs import SeriesRef

    return [
        SeriesRef(source_key=f"{plugin}:7001", remote_id=f"/{plugin}-{i}", title=f"{plugin} {i}")
        for i in range(count)
    ]


@pytest.mark.req("EF-SRC-009", "EF-INT-023")
def test_two_sources_never_erase_each_others_waiting_series() -> None:
    """`follow.cycle` drives each source in turn: the rows of the one that is not running stay."""
    with follow_bench(seeded=False) as bench:
        told: dict[str, list[Any]] = {"suwayomi": [], "lncrawl": []}
        for _ in range(3):  # three passages, one after the other
            for plugin, count in (("suwayomi", 2), ("lncrawl", 3)):
                found = asyncio.run(
                    _discovery(bench.lib.engine, bench.clock, plugin, told[plugin]).run(
                        _refs(plugin, count), _not_listed, _no_sub_sources
                    )
                )
                assert found.created == 0 and found.awaiting_shelf == count
            assert waiting(bench) == 5  # 2 + 3, whatever the source running
        # the condition of each source is told once, not at every passage
        told_events = [event for events in told.values() for event, _ in events]
        assert told_events == ["series.awaiting_shelf", "series.awaiting_shelf"]
        assert [payload for events in told.values() for _, payload in events] == [
            {"count": 2},
            {"count": 3},
        ]


@pytest.mark.req("ENF-UX-001", "EF-SRC-009")
def test_a_source_switched_off_neither_counts_nor_holds_the_step() -> None:
    """The rows of a source that is off are kept but not counted: the step can be settled."""
    with follow_bench(seeded=False) as bench:
        precreate_shelves(bench.lib.engine)
        now = bench.clock.now()
        with write_transaction(bench.lib.engine) as connection:
            for plugin, count in (("suwayomi", 2), ("lncrawl", 3)):
                for index in range(count):
                    connection.execute(
                        sa.insert(acquisition.follow_notice).values(
                            kind="awaiting_shelf",
                            key_hash=f"{plugin}:{index:064x}",
                            subject="",
                            told_at=now,
                        )
                    )
        only_suwayomi = getting_started(
            bench.lib.engine, keyring_exported=True, active_sources={"suwayomi"}
        )
        assert only_suwayomi["awaiting_shelf"] == 2
        assert _steps(only_suwayomi)["shelves"]["state"] == "todo"
        both = getting_started(
            bench.lib.engine, keyring_exported=True, active_sources={"suwayomi", "lncrawl"}
        )
        assert both["awaiting_shelf"] == 5
        off = getting_started(bench.lib.engine, keyring_exported=True, active_sources=set())
        assert off["awaiting_shelf"] == 0
        assert _steps(off)["shelves"]["state"] == "done"


@pytest.mark.req("ENF-UX-001", "EF-SRC-009")
def test_the_row_of_the_shape_before_this_lot_is_not_counted_and_leaves() -> None:
    """An instance updated with one row for everything: it counts for none, and the first cycle
    of a source removes it with its own."""
    from shelfhold.acquisition.application.discovery import digest

    with follow_bench(seeded=False) as bench:
        with write_transaction(bench.lib.engine) as connection:
            connection.execute(
                sa.insert(acquisition.follow_notice).values(
                    kind="awaiting_shelf",
                    key_hash=digest("shelf"),
                    subject="",
                    told_at=bench.clock.now(),
                )
            )
        assert getting_started(bench.lib.engine, keyring_exported=True)["awaiting_shelf"] == 0
        bench.run()
        keys = [
            row["key_hash"]
            for row in bench.rows(
                "SELECT key_hash FROM follow_notice WHERE kind = 'awaiting_shelf'"
            )
        ]
        assert digest("shelf") not in keys
        assert len(keys) == 2  # the two series of the library, one row each


# -- the e2e's own path: the ask, the server's tick, and what the step reads afterwards -----------


class _Pools:
    """The job pools of the server, as the handler of a periodic job sees them."""

    slots = None

    def submit(self, kind: str, **_: object) -> None:
        return None


def waiting_rows(engine: Any) -> int:
    """How many series wait for a shelf, read from the database as the screens' step does."""
    with engine.connect() as connection:
        return int(
            connection.execute(
                sa.select(sa.func.count())
                .select_from(acquisition.follow_notice)
                .where(acquisition.follow_notice.c.kind == "awaiting_shelf")
            ).scalar_one()
        )


def schedule_follow_cycle(engine: Any) -> None:
    """The row the server's scheduler keeps for the cycle: `jobs run` only makes it due."""
    with engine.begin() as connection:
        connection.execute(
            sa.insert(platform.schedule).values(
                id=new_ulid(),
                job_kind="follow.cycle",
                scope_key="",
                cron="*/15 * * * *",
                jitter_s=0,
                enabled=True,
            )
        )


@pytest.mark.req("EF-SRC-009", "ENF-UX-001")
def test_the_wait_comes_from_the_cycle_the_scheduler_runs_not_from_the_ask(
    settings: Settings, tmp_path: Path
) -> None:
    """The e2e's path, step for step: a reader, a source, no shelf at all.

    `shelfhold jobs run follow.cycle` (what the journey types) only makes the periodic job due: the
    server's next tick runs it, a minute at most. Read at once the wait is empty; the cycle the
    tick runs writes one row per series of the library, and the step then says how many wait — the
    screens' route reads exactly this."""
    with instance(settings, tmp_path) as inst:
        inst.admin.target_add_kavita(
            name="kavita", url=KAVITA_URL, username="u", password=KAVITA_PASSWORD,
            accept_admin_risk=True,
            path_map=[{"local": str(inst.library), "remote": "/manga", "mode": "rw"}],
        )  # fmt: skip
        inst.admin.source_add_suwayomi(
            url=SUWAYOMI_URL, secret=f"{SUWAYOMI_USER}:{SUWAYOMI_PASSWORD}"
        )
        ops = open_ops(settings, engine=inst.engine, composition=inst.comp)
        schedule_follow_cycle(inst.engine)
        ops.jobs_run_now("follow.cycle")  # the ask, and nothing more
        assert waiting_rows(inst.engine) == 0  # the tick has not run: the ask writes no row
        follow_handler(inst.comp, _Pools())(context("follow.cycle"))  # type: ignore[arg-type]
        assert waiting_rows(inst.engine) == 2  # the two series of the library, held back
        answer = getting_started(inst.engine, keyring_exported=True, active_sources={"suwayomi"})
        assert answer["awaiting_shelf"] == 2  # what `/api/v1/setup/steps` answers
        assert _steps(answer)["shelves"]["state"] == "todo"  # no shelf exists, so no « Fait »
