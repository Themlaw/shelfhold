"""`import regroup` (EF-SRC-012, EF-BIB-025): the files imported one by one, before the folder
understood series, become series, without losing what a reader did.

The production case is rebuilt: a Suwayomi tree of 147 chapters, imported when every file made a
Work of its own (`read_meta=False` is that road). The plan shows and changes nothing; the
application gathers each series in one transaction, keeps the identifiers of the Units (a reading
position, a favourite follow them), and an interrupted run is finished by the next one.
"""

from collections.abc import Iterator
from functools import partial
from pathlib import Path

import pytest
import sqlalchemy as sa

from shelfhold.catalog.public import fold_work
from shelfhold.config import Settings, load_settings
from shelfhold.infrastructure.clock import SystemClock
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import catalog, identity, reading, storage
from shelfhold.library.adapters.import_scan import ImportFolder
from shelfhold.ops.import_folder import ImportOps
from tests.auth_env import run_cli
from tests.carry_env import ARGON
from tests.import_bench_env import composition, snapshot, write
from tests.import_corpus import Drop, cbz, comicinfo
from tests.l50_env import Seeded, seeded


def _settings(root: Path) -> Settings:
    return load_settings(
        {
            "SHELFHOLD_DISK_PAUSE_PERCENT": "0",
            "SHELFHOLD_DISK_PAUSE_GIB": "0",
            "SHELFHOLD_DATA_DIR": str(root / "data"),
            "SHELFHOLD_STORE_DIR": str(root / "store"),
        }
    ).values


@pytest.fixture
def flat(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[Seeded, Settings, Path]]:
    """An instance in which every file made a Work of its own (the road before the series)."""
    settings = _settings(tmp_path)
    monkeypatch.setattr(
        "shelfhold.ops.import_folder.ImportFolder",
        partial(ImportFolder, sleep=lambda _s: None, read_meta=False),
    )
    with seeded(settings, tmp_path / "inst") as env:
        yield env, settings, tmp_path / "incoming"


def _drop_all(env: Seeded, settings: Settings, folder: Path, drops: list[Drop]) -> ImportOps:
    folder.mkdir(parents=True, exist_ok=True)
    for drop in drops:
        write(folder, drop)
    ops = ImportOps(composition(env, settings, folder))
    ops.scan()
    return ops


def _punpun(count: int) -> list[Drop]:
    return [
        Drop(
            f"Goodnight Punpun/Alpha_Chapter {n}.cbz",
            cbz(2000 + n, comicinfo(
                Series="Goodnight Punpun", Number=str(n), Writer="Inio A", Summary="A boy."
            )),
        )
        for n in range(1, count + 1)
    ]  # fmt: skip


def _count(env: Seeded, table: sa.Table) -> int:
    with env.inst.engine.connect() as connection:
        return connection.execute(sa.select(sa.func.count()).select_from(table)).scalar_one()


@pytest.mark.req("EF-SRC-012", "EF-BIB-025")
def test_147_chapters_imported_flat_become_one_series(
    flat: tuple[Seeded, Settings, Path],
) -> None:
    env, settings, folder = flat
    ops = _drop_all(env, settings, folder, _punpun(147))
    assert _count(env, catalog.work) == 147  # the production state
    units_before = {u for (u,) in _rows(env, sa.select(catalog.unit.c.id))}
    user_id = new_ulid()
    unit_id = sorted(units_before)[5]
    with write_transaction(env.inst.engine) as connection:
        connection.execute(
            sa.insert(identity.user).values(
                id=user_id, username="reader", password_hash=ARGON, role="admin", can_rate=True
            )
        )
        work_of = connection.execute(
            sa.select(catalog.edition.c.work_id)
            .select_from(catalog.unit.join(catalog.edition))
            .where(catalog.unit.c.id == unit_id)
        ).scalar_one()
        connection.execute(
            sa.insert(identity.user_state).values(user_id=user_id, work_id=work_of, favorite=True)
        )
        connection.execute(
            sa.insert(reading.reading_position).values(
                id=new_ulid(), user_id=user_id, carrier_type="export_item",
                carrier_id=new_ulid(), content_hash="sha256:" + "0" * 64, locator={"page": 3},
                percent=0.5, client_ts=SystemClock().now(),
            )
        )  # fmt: skip
    before = snapshot(env)

    plan = ops.regroup()  # the plan changes nothing
    assert plan["applied"] is False
    assert [g["title"] for g in plan["groups"]] == ["Goodnight Punpun"]
    assert plan["groups"][0]["units"] == 147 and plan["merged_works"] == 147
    assert snapshot(env) == before

    done = ops.regroup(apply=True)
    assert done["series"] == 1 and done["remaining"] == 0 and done["conflicts"] == []
    (series,) = snapshot(env)
    assert series.title == "Goodnight Punpun"
    assert series.units == tuple(str(n) for n in range(1, 148))
    assert series.author == "Inio A" and series.summary
    assert {u for (u,) in _rows(env, sa.select(catalog.unit.c.id))} == units_before
    with env.inst.engine.connect() as connection:
        flag = connection.execute(
            sa.select(identity.user_state.c.work_id, identity.user_state.c.favorite)
        ).one()
        assert flag.work_id == series.work_id and flag.favorite  # the favourite followed
        assert (
            connection.execute(
                sa.select(sa.func.count()).select_from(reading.reading_position)
            ).scalar_one()
            == 1
        )  # the position still points at the same Unit
        digests = connection.execute(sa.select(storage.content.c.original_sha256).distinct()).all()
    assert len(digests) == 147  # no file was touched
    again = ops.regroup(apply=True)
    assert again["series"] == 0 and again["done"] == []  # nothing left to gather


@pytest.mark.req("EF-SRC-012", "EF-BIB-025")
def test_a_later_chapter_joins_the_series_the_regroup_made(
    flat: tuple[Seeded, Settings, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env, settings, folder = flat
    ops = _drop_all(env, settings, folder, _punpun(3))
    ops.regroup(apply=True)
    monkeypatch.setattr(
        "shelfhold.ops.import_folder.ImportFolder",
        partial(ImportFolder, sleep=lambda _s: None),  # the road that reads series
    )
    for drop in _punpun(4)[3:]:
        write(folder, drop)
    ImportOps(composition(env, settings, folder)).scan()
    (series,) = snapshot(env)
    assert series.units == ("1", "2", "3", "4")


@pytest.mark.req("EF-SRC-012", "EF-BIB-025")
def test_an_interrupted_regroup_is_finished_by_the_next_run(
    flat: tuple[Seeded, Settings, Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    env, settings, folder = flat
    drops = [
        *_punpun(3),
        *(Drop(f"Blue Test/Alpha_Chapter {n}.cbz", cbz(2100 + n)) for n in (1, 2)),
    ]
    ops = _drop_all(env, settings, folder, drops)
    assert _count(env, catalog.work) == 5
    first = ops.regroup(apply=True, budget_s=0.0)  # the budget is spent after the first series
    assert first["series"] == 1 and first["remaining"] == 1
    assert _count(env, catalog.work) in (3, 4)  # one series is whole, the other untouched
    second = ops.regroup(apply=True)
    assert second["series"] == 1 and second["remaining"] == 0
    assert sorted(f.title for f in snapshot(env)) == ["Blue Test", "Goodnight Punpun"]

    # the same, with a crash in the middle of a series: nothing of it is left half done
    ops2 = _drop_all(env, settings, folder, [
        *(Drop(f"Red Test/Alpha_Chapter {n}.cbz", cbz(2200 + n)) for n in (1, 2, 3)),
    ])  # fmt: skip
    calls = {"n": 0}
    from shelfhold.acquisition.application import import_regroup as module

    real = fold_work

    def crash(*args: object, **kwargs: object) -> None:
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("interrupted")
        real(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(module, "fold_work", crash)
    with pytest.raises(RuntimeError):
        ops2.regroup(apply=True)
    assert _count(env, catalog.work) == 2 + 3  # Blue, Punpun, and the three Red ones untouched
    monkeypatch.setattr(module, "fold_work", real)
    assert ops2.regroup(apply=True)["series"] == 1
    assert _count(env, catalog.work) == 3


@pytest.mark.req("EF-SRC-012", "EF-BIB-025")
def test_two_authors_of_one_title_and_books_of_their_own_are_not_gathered(
    flat: tuple[Seeded, Settings, Path],
) -> None:
    env, settings, folder = flat
    drops = [
        Drop("Twin/a1.cbz", cbz(2300, comicinfo(Series="Twin", Number="1", Writer="Aya N"))),
        Drop("Twin/a2.cbz", cbz(2310, comicinfo(Series="Twin", Number="2", Writer="Aya N"))),
        Drop("Twin/r1.cbz", cbz(2320, comicinfo(Series="Twin", Number="1", Writer="Ren K"))),
        Drop("Lonely Book.cbz", cbz(2330)),
        Drop("Other Lonely Book.cbz", cbz(2340)),
    ]
    ops = _drop_all(env, settings, folder, drops)
    plan = ops.regroup()
    assert plan["alone"] >= 3  # the two books and the author's single volume
    ops.regroup(apply=True)
    found = sorted((f.title, f.units) for f in snapshot(env))
    assert ("Twin", ("1", "2")) in found
    assert len(found) == 4  # Twin(Aya), Twin(Ren) and the two books


@pytest.mark.req("EF-SRC-012", "EF-BIB-025")
def test_a_place_already_taken_stays_where_it_was(
    flat: tuple[Seeded, Settings, Path],
) -> None:
    env, settings, folder = flat
    drops = [
        Drop("Dup Test/Alpha_Chapter 6.cbz", cbz(2400)),
        Drop("Dup Test/Beta_Chapter 6.cbz", cbz(2410)),
        Drop("Dup Test/Alpha_Chapter 7.cbz", cbz(2420)),
    ]
    ops = _drop_all(env, settings, folder, drops)
    done = ops.regroup(apply=True)
    assert len(done["conflicts"]) == 1 and done["conflicts"][0]["number"] == "6"
    assert sorted(f.units for f in snapshot(env)) == [("6", "7"), ("~Beta_Chapter 6",)]


def _rows(env: Seeded, query: sa.Select[tuple[str]]) -> list[tuple[str]]:
    with env.inst.engine.connect() as connection:
        return [tuple(r) for r in connection.execute(query).all()]  # type: ignore[misc]


@pytest.mark.req("EF-SRC-012", "EF-BIB-025")
def test_the_command_shows_the_plan_then_applies_it(
    flat: tuple[Seeded, Settings, Path],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env, settings, folder = flat
    _drop_all(env, settings, folder, _punpun(3))
    before = snapshot(env)
    assert run_cli(monkeypatch, settings, "import", "regroup") == 0
    shown = capsys.readouterr().out
    assert "Goodnight Punpun" in shown and "--apply" in shown
    assert snapshot(env) == before  # nothing was changed
    assert run_cli(monkeypatch, settings, "import", "regroup", "--apply") == 0
    assert "Goodnight Punpun" in capsys.readouterr().out
    assert [f.units for f in snapshot(env)] == [("1", "2", "3")]
