"""L92: the shelves step of the journey, read from the instance (EF-UX-001, EF-SRC-009).

The step starts from the shelves the instance already holds — « Manga » made by a first
installation, a shelf of an adopted library — instead of proposing to make one more; it says what
each source brings (« Suwayomi suit 39 séries ») and what waits for a shelf. The one click links
the shelf that exists to the reader (`POST /api/v1/setup/shelf` with `max_age: keep`, the route of
`shelfhold shelf create`): no shelf is made a second time and the ceiling of the one that is there
is left alone.

Every route here is the administrator's, never a key (`GET /state` is `admin_risk.accept`, the
write is `shelf.max_age_rating`): the member, the child, an API key and a stale session are refused
before anything is read or written.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.config import Settings
from shelfhold.export.application.precreate import precreate_shelves
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.schema import acquisition, export
from shelfhold.ops.wiring import open_ops
from tests.auth_env import AuthEnv, auth_env
from tests.fakes.suwayomi.server import BASE_URL as SUWAYOMI_URL
from tests.fakes.suwayomi.server import PASSWORD as SUWAYOMI_PASSWORD
from tests.fakes.suwayomi.server import USER as SUWAYOMI_USER
from tests.headless_env import KAVITA_PASSWORD, KAVITA_URL
from tests.integration.test_auth_keys_reserved import _bearer, _create_key
from tests.l41_env import Instance, instance
from tests.visibility_env import add_profile

STATE = "/api/v1/setup/state"
STEPS = "/api/v1/setup/steps"
SHELF = "/api/v1/setup/shelf"
BODY = {"name": "Manga", "max_age": "keep", "subpath": "Manga"}
ROUTES = (("GET", STATE, None), ("POST", SHELF, BODY))


@dataclass
class World:
    inst: Instance
    api: AuthEnv

    # -- what the screens read ---------------------------------------------------------------
    def state(self) -> dict[str, Any]:
        answer = self.api.client.get(STATE)
        assert answer.status_code == 200, answer.text
        return dict(answer.json())

    def steps(self) -> dict[str, Any]:
        answer = self.api.client.get(STEPS)
        assert answer.status_code == 200, answer.text
        return dict(answer.json())

    def shelves(self) -> dict[str, dict[str, Any]]:
        """The shelves of the instance, by name: what exists, before the screen says anything."""
        with self.inst.engine.connect() as connection:
            return {
                str(row.name): {"id": str(row.id), "max_age_rating": row.max_age_rating}
                for row in connection.execute(
                    sa.select(export.shelf.c.id, export.shelf.c.name, export.shelf.c.max_age_rating)
                )
            }

    def destinations(self) -> list[dict[str, Any]]:
        with self.inst.engine.connect() as connection:
            return [
                {"shelf": row.shelf, "subpath": row.root_subpath}
                for row in connection.execute(
                    sa.select(
                        export.shelf.c.name.label("shelf"),
                        export.shelf_destination.c.root_subpath.label("root_subpath"),
                    )
                    .select_from(
                        export.shelf_destination.join(
                            export.shelf, export.shelf.c.id == export.shelf_destination.c.shelf_id
                        )
                    )
                    .order_by(export.shelf.c.name)
                )
            ]

    def shelf(self, **body: Any) -> Any:
        return self.api.post(SHELF, json={**BODY, **body})

    # -- what a source brings ----------------------------------------------------------------
    def seed_source(self, *, series: int, waiting: int) -> None:
        """Suwayomi with a library of `series` and `waiting` of its series held back, as the follow
        cycle leaves them: the size in the source's health, one row per waiting series, whose key
        names the source (`plugin:digest`, L92)."""
        now = self.inst.comp.clock.now()
        with write_transaction(self.inst.engine) as connection:
            connection.execute(
                sa.update(acquisition.source_config)
                .where(acquisition.source_config.c.plugin_id == "suwayomi")
                .values(health={"library": series})
            )
            for index in range(waiting):
                connection.execute(
                    sa.insert(acquisition.follow_notice).values(
                        kind="awaiting_shelf",
                        key_hash=f"suwayomi:{index:064x}",
                        subject="",
                        told_at=now,
                    )
                )


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path) -> Iterator[World]:
    with instance(settings, tmp_path) as inst:
        inst.admin.target_add_kavita(
            name="kavita", url=KAVITA_URL, username="u", password=KAVITA_PASSWORD,
            accept_admin_risk=True,
            path_map=[{"local": str(inst.library), "remote": "/manga", "mode": "rw"}],
        )  # fmt: skip
        inst.admin.source_add_suwayomi(
            url=SUWAYOMI_URL, secret=f"{SUWAYOMI_USER}:{SUWAYOMI_PASSWORD}"
        )
        precreate_shelves(inst.engine)  # « Manga » already exists, as the fiche says
        ops = open_ops(settings, engine=inst.engine, composition=inst.comp)
        with auth_env(monkeypatch, settings, headless_admin=inst.admin, ops_services=ops) as api:
            assert api.login().status_code == 200
            yield World(inst, api)


# -- the step starts from the shelves that exist -----------------------------------------------


@pytest.mark.req("EF-UX-001")
def test_the_step_shows_the_shelves_that_exist_with_their_ceiling_and_their_folder(
    world: World,
) -> None:
    """« Manga » exists: it is what the step shows, as it stands (no ceiling, linked to nothing)."""
    shelves = {shelf["name"]: shelf for shelf in world.state()["shelves"]}
    assert shelves["Manga"]["created"] is True
    assert shelves["Manga"]["adult"] is True  # no ceiling: it can take an adult series
    assert shelves["Manga"]["linked"] is False  # the reader does not read it yet
    assert "Manga" in shelves["Manga"]["phrase"]  # the sentence is the shelf's own
    assert shelves["Famille"]["adult"] is False  # 13+: a shelf of the household, not an adult one


@pytest.mark.req("EF-SRC-009", "EF-UX-001")
def test_the_step_says_what_each_source_brings_and_how_many_series_wait(world: World) -> None:
    world.seed_source(series=39, waiting=2)
    state = world.state()
    assert state["following"] == [{"key": "suwayomi", "series": 39}]
    assert state["awaiting_shelf"] == 2


# -- « Fait » only when nothing waits ------------------------------------------------------------


@pytest.mark.req("ENF-UX-001", "EF-SRC-009")
def test_the_step_is_not_done_while_a_series_waits(world: World) -> None:
    """The shelves exist (the account of the step is above zero) and yet the step is open."""
    world.seed_source(series=39, waiting=2)
    answer = world.steps()
    assert answer["awaiting_shelf"] == 2
    steps = {step["id"]: step for step in answer["steps"]}
    assert steps["shelves"]["count"] == 4  # the shelves are there
    assert steps["shelves"]["state"] == "todo"  # something still waits


# -- the one click: linking the shelf that exists ------------------------------------------------


@pytest.mark.req("EF-UX-001", "EF-SRC-009")
def test_linking_the_shelf_that_exists_binds_it_and_makes_no_second_one(world: World) -> None:
    before = world.shelves()
    answer = world.shelf()
    assert answer.status_code == 201, answer.text
    assert answer.json()["shelf_id"] == before["Manga"]["id"]  # the shelf that is there
    assert world.shelves() == before  # no shelf added, the ceiling left as it stands
    assert world.destinations() == [{"shelf": "Manga", "subpath": "Manga"}]
    shelves = {shelf["name"]: shelf for shelf in world.state()["shelves"]}
    assert shelves["Manga"]["linked"] is True  # the reader reads it from now on


@pytest.mark.req("ENF-UX-001")
def test_the_second_click_changes_nothing(world: World) -> None:
    first = world.shelf().json()
    again = world.shelf()
    assert again.status_code == 201
    assert again.json() == {**first, "created": False}
    assert world.destinations() == [{"shelf": "Manga", "subpath": "Manga"}]


# -- who may read it and who may link it ---------------------------------------------------------


def _call(client: Any, method: str, path: str, body: Any, headers: dict[str, str] | None = None):
    kwargs: dict[str, Any] = {"headers": headers or {}}
    if body is not None:
        kwargs["json"] = body
    return client.request(method, path, **kwargs)


def _csrf(world: World, client: Any) -> dict[str, str]:
    return {"X-CSRF-Token": world.api.csrf(client)}


@pytest.mark.req("EF-UX-001", "EF-USR-024")
@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
def test_refused_to_a_member_and_to_a_child(
    world: World, method: str, path: str, body: Any
) -> None:
    before = (world.shelves(), world.destinations())
    for role, ip in (("member", "10.0.0.5"), ("child", "10.0.0.6")):
        ceiling = {"max_age_rating": 10} if role == "child" else {}
        client = add_profile(world.api, role, role, ip, **ceiling)
        answer = _call(client, method, path, body, _csrf(world, client))
        assert answer.status_code == 403, (role, answer.text)
        assert answer.json()["code"] == "forbidden"
    assert (world.shelves(), world.destinations()) == before


@pytest.mark.req("EF-UX-001", "EF-USR-024")
@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
def test_refused_to_an_api_key_even_an_admin_one(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    method: str,
    path: str,
    body: Any,
) -> None:
    key = _create_key(monkeypatch, capsys, world.api.settings)
    answer = _call(world.api.other_client("10.0.0.9"), method, path, body, _bearer(key))
    assert answer.status_code in {401, 403}, answer.text
    assert answer.json()["code"] in {"credential_not_allowed", "forbidden"}
    assert world.destinations() == []


@pytest.mark.req("EF-UX-001", "EF-USR-024")
@pytest.mark.parametrize(("method", "path", "body"), ROUTES)
def test_needs_a_session_and_a_fresh_one(world: World, method: str, path: str, body: Any) -> None:
    anonymous = _call(world.api.other_client("10.0.0.8"), method, path, body)
    assert anonymous.status_code == 401
    add_profile(world.api, "child", "child", "10.0.0.6", max_age_rating=10)  # a child exists
    world.api.clock.advance(timedelta(minutes=20))  # the password was typed 20 minutes ago
    stale = _call(world.api.client, method, path, body, _csrf(world, world.api.client))
    assert stale.status_code == 401 and stale.json()["code"] == "reauth_required"
    assert world.destinations() == []


# -- every reader of the instance, not the first Kavita -------------------------------------------


def _suwayomi_read_once(world: World) -> None:
    """A source that ran one cycle: its own folder is known, so a folder reader may be added
    beside it (the root guard refuses a root it cannot tell apart from an unread one)."""
    downloads = world.inst.library.parent / "downloads"
    downloads.mkdir(parents=True, exist_ok=True)
    with write_transaction(world.inst.engine) as connection:
        connection.execute(
            sa.update(acquisition.source_config)
            .where(acquisition.source_config.c.plugin_id == "suwayomi")
            .values(health={"local_source": {"path": str(downloads)}})
        )


def _add_folder_reader(world: World) -> None:
    """A reader that is not a Kavita: a folder the household's reader mounts."""
    _suwayomi_read_once(world)
    folder = world.inst.library.parent / "dossier"
    folder.mkdir(parents=True, exist_ok=True)
    world.inst.admin.target_add_native_folder(
        name="dossier", path_map=[{"local": str(folder), "remote": "/dossier", "mode": "rw"}]
    )


@pytest.mark.req("EF-UX-001", "EF-EXP-002")
def test_the_step_offers_every_reader_not_only_a_kavita(world: World) -> None:
    """#530 adds Komga, Kobo and a folder to the journey: the shelves step must see them too."""
    _add_folder_reader(world)
    targets = world.state()["targets"]
    assert [target["name"] for target in targets] == ["dossier", "kavita"]
    assert [target["kind"] for target in targets] == ["native_folder", "kavita"]
    assert all(target["key_expires_at"] is None for target in targets if target["kind"] != "kavita")


@pytest.mark.req("EF-UX-001", "EF-EXP-002")
def test_a_shelf_is_linked_to_the_reader_the_screen_names(world: World) -> None:
    """The screen sends the reader it shows: the folder, here, not the Kavita of the instance."""
    _add_folder_reader(world)
    answer = world.shelf(target="dossier", subpath="Manga")
    assert answer.status_code == 201, answer.text
    with world.inst.engine.connect() as connection:
        bound = (
            connection.execute(
                sa.select(export.export_target.c.name).select_from(
                    export.shelf_destination.join(
                        export.export_target,
                        export.export_target.c.id == export.shelf_destination.c.target_id,
                    )
                )
            )
            .scalars()
            .all()
        )
    assert list(bound) == ["dossier"]


# -- a name of the administrator's own words, a folder that is a path -----------------------------


@pytest.mark.req("EF-UX-001", "ENF-SEC-004")
def test_a_shelf_whose_name_has_an_accent_still_finds_its_folder(world: World) -> None:
    """« Bandes dessinées » is a name, not a path: the server derives the folder from it."""
    from shelfhold.export.application.shelves import ShelfService

    ShelfService(world.inst.engine).create_shelf(
        name="Bandes dessinées", phrase="Les BD", max_age_rating=None
    )
    answer = world.api.post(SHELF, json={"name": "Bandes dessinées", "max_age": "keep"})
    assert answer.status_code == 201, answer.text
    assert world.destinations() == [{"shelf": "Bandes dessinées", "subpath": "Bandes dessinees"}]


# -- what a source that is switched off brings ----------------------------------------------------


@pytest.mark.req("EF-SRC-009")
def test_a_source_switched_off_brings_nothing_in_the_step(world: World) -> None:
    world.seed_source(series=39, waiting=0)
    assert world.state()["following"] == [{"key": "suwayomi", "series": 39}]
    off = _call(
        world.api.client, "PUT", "/api/v1/sources/suwayomi/active", {"active": False},
        _csrf(world, world.api.client),
    )  # fmt: skip
    assert off.status_code == 200, off.text
    assert world.state()["following"] == []
