"""A child sees the books of the import folder once they are rated for her (ADR-0027, D-P3).

The road of a household that reads in Shelfhold alone (no destination bound): the default shelves
are made, files are dropped in the import folder and scanned, the admin rates every Work, lowers the
shelves to her tier and makes a child with that ceiling. Every Work must then reach her: an Edition
on no shelf is carried by nothing, so the import must file what it takes in on the shelf the kind
of the Work proposes. And a Work rated above her ceiling, filed on the very same shelf, stays out of
every count and every page.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from shelfhold_sdk.age import AgeRating

from shelfhold.catalog.public import (
    RatingService,
    count_visible_works,
    list_visible_works,
    visible_work_ids,
)
from shelfhold.config import Settings
from shelfhold.export.application.precreate import precreate_shelves
from shelfhold.export.application.root_bootstrap import register_roots
from shelfhold.export.application.shelves import ShelfService
from shelfhold.export.domain.path_map import PathMode
from shelfhold.identity.public import scope_of
from shelfhold.infrastructure.clock import SystemClock
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import catalog, export, identity
from shelfhold.ops.profile_overview import profiles_overview
from tests.import_corpus import epub
from tests.integration.test_import_wiring import drop, folder_for
from tests.l41_env import Instance, instance
from tests.library_env import cbz_bytes

pytestmark = pytest.mark.req("EF-USR-006", "EF-USR-015", "EF-SRC-012", "EF-BIB-055")

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
ALL_AGES = 0  # "Tous publics"


@dataclass
class Household:
    inst: Instance
    admin_id: str
    work_ids: list[str]


@pytest.fixture
def household(settings: Settings, tmp_path: Path) -> Iterator[Household]:
    """An instance read in Shelfhold alone: the default shelves, no destination, three files
    scanned from the import folder (a comic and two books)."""
    from shelfhold.composition import Composition
    from shelfhold.ops.import_folder import ImportOps

    folder = folder_for(tmp_path)
    with instance(settings, tmp_path / "inst") as inst:
        precreate_shelves(inst.engine)
        # what the first start of an install registers when no destination names a folder
        register_roots(inst.engine, [(str(settings.store_dir), PathMode.RW)])
        admin_id = new_ulid()
        with write_transaction(inst.engine) as connection:
            connection.execute(
                sa.insert(identity.user).values(
                    id=admin_id, username="owner", role="admin", can_rate=True
                )
            )
            assert connection.execute(
                sa.select(sa.func.count()).select_from(export.shelf_destination)
            ).scalar_one() == 0  # fmt: skip
        comp = Composition(
            settings.model_copy(update={"import_dir": folder}),
            inst.engine, clock=SystemClock(), network=inst.network,
        )  # fmt: skip
        drop(folder, "Petit Chat.cbz", cbz_bytes())
        drop(folder, "Le Grand Voyage.epub", epub("Le Grand Voyage"))
        drop(folder, "La Riviere.epub", epub("La Riviere"))
        report = ImportOps(comp).scan()
        assert [o["state"] for o in report["outcomes"]] == ["stored"] * 3
        with inst.engine.connect() as connection:
            work_ids = list(connection.execute(sa.select(catalog.work.c.id)).scalars())
        assert len(work_ids) == 3
        yield Household(inst, admin_id, work_ids)


def _rate(home: Household, ages: dict[str, int]) -> None:
    """ "Classer tout en lot": one order, one rating per Work, by the road of the bulk order."""
    order = new_ulid()
    with write_transaction(home.inst.engine) as connection:
        for work_id, age in ages.items():
            RatingService().rate_ordered(
                connection, work_id, AgeRating(age), order_id=order, decided_by=home.admin_id,
                now=NOW,
            )  # fmt: skip


def _lower_shelves_and_add_child(home: Household, ceiling: int) -> str:
    """The three shelves of the kinds go down to the child's tier, then the child is made."""
    with home.inst.engine.connect() as connection:
        shelves = connection.execute(
            sa.select(export.shelf.c.id).where(
                export.shelf.c.name.in_(("Manga", "Comics et BD", "Livres"))
            )
        ).scalars().all()  # fmt: skip
    assert len(shelves) == 3
    service = ShelfService(home.inst.engine)
    for shelf_id in shelves:
        service.set_max_age(shelf_id, ceiling, actor=None)
    child_id = new_ulid()
    with write_transaction(home.inst.engine) as connection:
        connection.execute(
            sa.insert(identity.user).values(
                id=child_id, username="lou", role="child", max_age_rating=ceiling
            )
        )
    return child_id


@pytest.mark.req("EF-USR-006", "EF-SRC-012")
def test_an_imported_book_is_filed_on_the_shelf_of_its_kind(household: Household) -> None:
    """No destination: the import files each Edition on the shelf its kind proposes, never on
    none (an Edition on no shelf reaches no child)."""
    with household.inst.engine.connect() as connection:
        rows = connection.execute(
            sa.select(catalog.work.c.kind, export.shelf.c.name)
            .select_from(
                catalog.edition.join(catalog.work, catalog.work.c.id == catalog.edition.c.work_id)
                .outerjoin(export.shelf, export.shelf.c.id == catalog.edition.c.shelf_id)
            )
        ).all()  # fmt: skip
    assert sorted((r.kind, r.name) for r in rows) == [
        ("comic", "Comics et BD"), ("ebook", "Livres"), ("ebook", "Livres"),
    ]  # fmt: skip


@pytest.mark.req("EF-USR-006", "EF-USR-015", "EF-SRC-012")
def test_a_child_sees_every_imported_book_rated_for_all_ages(household: Household) -> None:
    """The road of the owner: import, rate all "Tous publics", shelves at "Tous publics", a child
    with that ceiling. She sees the three of them, and her profile says so."""
    _rate(household, dict.fromkeys(household.work_ids, ALL_AGES))
    child_id = _lower_shelves_and_add_child(household, ALL_AGES)
    scope = scope_of("child", ALL_AGES, child_id)
    with household.inst.engine.connect() as connection:
        assert count_visible_works(connection, scope) == 3
        page = list_visible_works(connection, scope, limit=50, offset=0)
        overview = profiles_overview(connection, viewer_id=household.admin_id)
        mine = profiles_overview(connection, viewer_id=household.admin_id, profile_id=child_id)
    assert sorted(w.work_id for w in page) == sorted(household.work_ids)
    assert dict(overview.steps)[ALL_AGES] == 3  # "Tous publics : 3", no longer 0
    assert dict(mine.steps)[ALL_AGES] == 3
    lou = next(p for p in overview.profiles if p.profile_id == child_id)
    assert lou.works == 3
    assert (overview.unrated_works, overview.unshelved_works) == (0, 0)


@pytest.mark.req("EF-USR-006", "EF-BIB-055", "ENF-SEC-010")
def test_a_book_rated_above_her_ceiling_stays_hidden_on_the_same_shelf(
    household: Household,
) -> None:
    """One book rated 12+ sits on the same shelf as the others (filed by the same import): the
    child at "Tous publics" never sees it, in a count, a page or by its identifier."""
    above, *fit = household.work_ids
    _rate(household, {above: 12, **dict.fromkeys(fit, ALL_AGES)})
    child_id = _lower_shelves_and_add_child(household, ALL_AGES)
    scope = scope_of("child", ALL_AGES, child_id)
    with household.inst.engine.connect() as connection:
        assert count_visible_works(connection, scope) == 2
        page = list_visible_works(connection, scope, limit=50, offset=0)
        assert visible_work_ids(connection, scope, [above]) == set()
        assert visible_work_ids(connection, scope_of("child", 12, child_id), [above]) == {above}
    assert above not in {w.work_id for w in page}
    assert sorted(w.work_id for w in page) == sorted(fit)


@pytest.mark.req("EF-USR-006", "EF-BIB-055")
def test_an_unrated_import_reaches_no_child(household: Household) -> None:
    """Filed on its shelf is not seen: until an admin rates it, a child sees nothing of it."""
    child_id = _lower_shelves_and_add_child(household, 16)
    with household.inst.engine.connect() as connection:
        assert count_visible_works(connection, scope_of("child", 16, child_id)) == 0


@pytest.mark.req("EF-USR-006", "EF-EXP-046")
def test_the_profiles_screen_counts_the_rated_books_on_no_shelf(household: Household) -> None:
    """An instance imported before the fix holds rated Editions on no shelf: the child does not
    see them, and the profiles screen counts them so that the admin is sent to "À ranger"."""
    _rate(household, dict.fromkeys(household.work_ids, ALL_AGES))
    child_id = _lower_shelves_and_add_child(household, ALL_AGES)
    lost = household.work_ids[0]
    with write_transaction(household.inst.engine) as connection:
        connection.execute(
            sa.update(catalog.edition)
            .where(catalog.edition.c.work_id == lost)
            .values(shelf_id=None)
        )
    with household.inst.engine.connect() as connection:
        assert count_visible_works(connection, scope_of("child", ALL_AGES, child_id)) == 2
        overview = profiles_overview(connection, viewer_id=household.admin_id)
    assert overview.unshelved_works == 1
