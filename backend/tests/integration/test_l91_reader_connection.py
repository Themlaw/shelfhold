"""L91: the reader of the assistant, connected and tested before it is added.

Three doors of the screens "Réglages, Destinations, Ajouter un lecteur" and of the assistant:
the pasted Auth Key is used as it is (a key the admin made in Kavita is a valid key of that
account: nothing is created in its place), the exchange by account takes a name no earlier key
holds (a Kavita that answers 400 to a name taken is told clearly, not "is the account an
admin?"), and « Tester la connexion » looks at the server without storing anything. The last
part is the wizard's shelf: the folder its reader declares may not exist yet on a fresh
install — it is made when the mount above it is, and the refusal names the expected path
otherwise, never a 500.

The adapter is exercised against a fake Kavita over the guarded fetcher (nothing leaves the
test), the routes through the real application, the facade through the recorders of the
headless harness.
"""
# ruff: noqa: S106 (synthetic password)

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest
import sqlalchemy as sa

from shelfhold.config import Settings
from shelfhold.export.application.root_bootstrap import RootPolicy
from shelfhold.export.targets.kavita import load_admin_key
from shelfhold.headless.adapters import HttpKavitaKeyExchange, HttpKomgaProbe
from shelfhold.headless.admin import KEY_NAME
from shelfhold.headless.errors import TargetExchangeFailed
from shelfhold.headless.wiring import _ShelfLinker
from shelfhold.infrastructure.db import create_db_engine
from shelfhold.infrastructure.fetcher import IntegrationFetcher, LanTargets
from tests.auth_env import auth_env, db_dump, db_rows
from tests.fakes.komga import API_KEY as KOMGA_KEY
from tests.fakes.komga import BASE_URL as KOMGA_URL
from tests.fakes.komga import UNKNOWN_KEY as KOMGA_UNKNOWN
from tests.fakes.komga import FakeKomga
from tests.fakes.komga import build_fetcher as komga_fetcher
from tests.headless_env import KAVITA_KEY, KAVITA_PASSWORD, KAVITA_URL, headless
from tests.integration.test_auth_keys_reserved import _bearer, _create_key
from tests.visibility_env import add_profile

pytestmark = pytest.mark.req("EF-INT-024", "EF-UX-001")

PASTED = "pasted-auth-key-from-kavita-0038"
NOW = datetime(2026, 11, 5, 12, 0, tzinfo=UTC)
OWN_NAME = f"{KEY_NAME}-20261105-b26e"  # the name no earlier key holds
NAME_TAKEN = re.compile(rf"^{KEY_NAME}-\d{{8}}-[0-9a-f]{{4}}$")
ROUTE = "/api/v1/setup/shelf"


# -- a pasted key is the key of the reader, no other is created ------------------------------


@pytest.mark.req("ENF-SEC-013", "EF-INT-024")
def test_a_pasted_key_is_connected_as_it_is_nothing_is_created_in_its_place(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    """The admin pasted a key of Kavita: it signs in once, Shelfhold checks what it opens and
    seals that very key on the reader. No key of Shelfhold's own is created (`create-auth-key`
    is the way of the account and its password), and the pasted key is never in the clear."""
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        made = api.post(
            "/api/v1/targets",
            json={"kind": "kavita", "name": "kavita", "url": KAVITA_URL, "api_key": PASTED,
                  "accept_admin_risk": True},
        )  # fmt: skip
        assert made.status_code == 201, made.text
        [call] = env.kavita.calls  # the look of a test, not the exchange of an add
        assert call["api_key"] == PASTED and call.get("check") is True
        assert "password" not in call and "key_name" not in call
        added = made.json()
        with env.engine.connect() as connection:
            sealed = load_admin_key(env.vault, connection, added["id"]).reveal()
        assert sealed == PASTED  # the pasted key is the key of the reader
        [(config,)] = db_rows(settings, "SELECT config FROM export_target")
        stored = json.loads(config)
        assert stored["username"] == "reader-admin"  # the account Kavita named
        assert "key_name" not in stored  # its own name in Kavita is not ours to know
        assert "key_expires_at" not in stored  # Kavita says it later (authkey-expires)
        dump = db_dump(settings)
        assert PASTED not in dump and KAVITA_KEY not in dump
        risk = db_rows(
            settings, "SELECT target FROM audit WHERE action = 'target.admin_risk_accepted'"
        )
        assert risk == [("kavita",)]


# -- the exchange by password takes a name no earlier key holds --------------------------------


@pytest.mark.req("EF-INT-024")
def test_the_exchange_by_password_takes_a_name_no_earlier_key_holds(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    """A Kavita that already holds a key of Shelfhold (a previous run, a name the admin took)
    answers 400 to the same name: the exchange takes one no earlier key holds, and two runs of
    the same day never share one."""
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        body = {"kind": "kavita", "url": KAVITA_URL, "username": "u", "password": KAVITA_PASSWORD,
                "accept_admin_risk": True}  # fmt: skip
        first = api.post("/api/v1/targets", json={**body, "name": "k1"})
        again = api.post("/api/v1/targets", json={**body, "name": "k2"})
        assert first.status_code == 201 and again.status_code == 201
        names = [str(call["key_name"]) for call in env.kavita.calls]
        assert all(NAME_TAKEN.fullmatch(name) for name in names), names
        assert names[0] != names[1]  # the short random tail: never the same twice
        [(config,)] = db_rows(settings, "SELECT config FROM export_target WHERE name = 'k1'")
        assert json.loads(config)["key_name"] == names[0]  # the row names what was created


class _Resolver:
    async def resolve(self, host: str, port: int) -> list[str]:
        return ["192.168.1.20"]


def _exchange(taken: set[str]) -> HttpKavitaKeyExchange:
    """The exchange against a fake Kavita that answers 400 when the name asked is taken; `all`
    in `taken` is every name."""

    def handle(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/api/Account/login":
            return httpx2.Response(200, json={"token": "jwt-0038"})
        if request.url.path == "/api/Account/create-auth-key":
            if "all" in taken or json.loads(request.content)["name"].lower() in taken:
                return httpx2.Response(400, json={"title": "Name is already in use"})
            return httpx2.Response(
                200, json={"id": 8, "key": KAVITA_KEY, "expiresAtUtc": "2027-02-03T12:00:00Z"}
            )
        return httpx2.Response(200, json={"kavitaVersion": "0.9.1.4"})

    lan = asyncio.run(LanTargets.declare(["kavita.internal:5000"], _Resolver()))
    fetcher = IntegrationFetcher(
        _Resolver(), lan_targets=lan, transport=httpx2.MockTransport(handle)
    )
    return HttpKavitaKeyExchange(lambda _u: fetcher, clock=lambda: NOW)


@pytest.mark.req("EF-INT-024")
def test_the_exchange_succeeds_where_a_key_of_the_same_name_already_exists() -> None:
    """The name « shelfhold » is taken (Kavita says so with 400): with a name of its own the
    exchange goes through — the assistant no longer fails on « is the account an admin? »."""
    exchange = _exchange({"shelfhold"})
    got = exchange.exchange(
        url="http://kavita.internal:5000", username="u", password="pw-0038",
        key_name=OWN_NAME, expires_days=90,
    )  # fmt: skip
    assert got.value == KAVITA_KEY and got.version == "0.9.1.4"


@pytest.mark.req("EF-INT-024")
def test_a_kavita_that_refuses_the_name_says_so_and_never_blames_the_account() -> None:
    """Whatever name is asked is refused: the refusal is told for what it is (a name taken),
    never as a doubt on the account, and never the password."""
    exchange = _exchange({"all"})
    with pytest.raises(TargetExchangeFailed) as failed:
        exchange.exchange(
            url="http://kavita.internal:5000", username="u", password="pw-0038",
            key_name=OWN_NAME, expires_days=90,
        )  # fmt: skip
    assert failed.value.reason == "key_name_taken"
    assert OWN_NAME in str(failed.value)  # the admin can go and revoke it
    assert "pw-0038" not in str(failed.value)


# -- « Tester la connexion » : the look without the add ---------------------------------------


@dataclass
class World:
    api: Any
    env: Any

    def post(self, path: str, body: dict[str, Any]) -> Any:
        return self.api.post(path, json=body)


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> Iterator[World]:
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        yield World(api, env)


def _kavita_test(**extra: object) -> dict[str, object]:
    return {"url": KAVITA_URL, **extra}


@pytest.mark.req("EF-INT-024", "ENF-SEC-013")
def test_the_connection_to_kavita_is_tested_with_the_pasted_key_and_nothing_is_stored(
    world: World, settings: Settings
) -> None:
    """One look: the address, the key, the version — the account it opens — and the screen is
    told. No key is created, no row written, no secret kept."""
    seen = world.post("/api/v1/targets/kavita/test", _kavita_test(api_key=PASTED))
    assert seen.status_code == 200, seen.text
    assert seen.json() == {"version": "0.9.1.4", "account": "reader-admin"}
    [call] = world.env.kavita.calls
    assert call["api_key"] == PASTED and "password" not in call
    assert db_rows(settings, "SELECT count(*) FROM export_target") == [(0,)]
    assert PASTED not in db_dump(settings)  # shown to Kavita once, never stored


@pytest.mark.req("EF-INT-024")
def test_the_connection_to_kavita_is_tested_with_the_account_and_its_password(
    world: World, settings: Settings
) -> None:
    """The other way of the form: the account and its password, without a key."""
    seen = world.post(
        "/api/v1/targets/kavita/test", _kavita_test(username="u", password=KAVITA_PASSWORD)
    )
    assert seen.status_code == 200, seen.text
    assert seen.json() == {"version": "0.9.1.4", "account": "u"}
    [call] = world.env.kavita.calls
    assert call["username"] == "u" and "api_key" not in call
    assert KAVITA_PASSWORD not in seen.text


@pytest.mark.req("EF-INT-024")
def test_the_connection_to_kavita_needs_one_way_in_neither_nor_both(world: World) -> None:
    account = {"username": "u", "password": KAVITA_PASSWORD}
    for body in (
        {"url": KAVITA_URL},  # neither
        {"url": KAVITA_URL, "username": "u"},  # an account without its password
        {"url": KAVITA_URL, **account, "api_key": PASTED},  # both ways at once
    ):
        assert world.post("/api/v1/targets/kavita/test", body).status_code == 422
    assert world.env.kavita.calls == []


@pytest.mark.req("EF-INT-024")
def test_the_connection_to_kavita_is_refused_for_a_reason_the_screen_can_say(
    world: World, settings: Settings
) -> None:
    """A wrong key, an unreachable address, an account that is not an administrator: the closed
    reasons of the exchange, told the same way (nothing stored, the key never echoed)."""
    for reason in ("key_refused", "unreachable", "not_admin"):
        world.env.kavita.refuse_with = reason
        refused = world.post("/api/v1/targets/kavita/test", _kavita_test(api_key=PASTED))
        assert refused.status_code == 502, (reason, refused.text)
        problem = refused.json()
        assert problem["code"] == "target.exchange_failed" and problem["reason"] == reason
        assert PASTED not in refused.text
        assert db_rows(settings, "SELECT count(*) FROM export_target") == [(0,)]


@pytest.mark.req("EF-USR-024", "ENF-SEC-010")
def test_the_connection_to_kavita_is_refused_to_a_member_a_child_and_a_key(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The key the admin is about to give is a secret of the house: the test of the connection
    is guarded like the connection itself."""
    body = _kavita_test(api_key=PASTED)
    for role, ip in (("member", "10.0.0.5"), ("child", "10.0.0.6")):
        client = add_profile(
            world.api, role, role, ip, **({"max_age_rating": 10} if role == "child" else {})
        )
        refused = client.post(
            "/api/v1/targets/kavita/test", json=body,
            headers={"X-CSRF-Token": world.api.csrf(client)},
        )  # fmt: skip
        assert refused.status_code == 403, (role, refused.text)
    key = _create_key(monkeypatch, capsys, world.api.settings)
    by_key = world.api.other_client("10.0.0.9").post(
        "/api/v1/targets/kavita/test", json=body, headers=_bearer(key)
    )
    assert by_key.status_code == 403
    assert world.env.kavita.calls == []


@pytest.mark.req("EF-EXP-020")
def test_the_connection_to_komga_is_tested_once_and_nothing_is_stored(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    """Komga the same way: the key is shown once (`/actuator/info`, an administrator's route),
    the version is told, and nothing is written."""
    fake = FakeKomga(keys={KOMGA_KEY: True})
    probe = HttpKomgaProbe(lambda _url: komga_fetcher(fake))
    with (
        headless(settings, komga=probe) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        seen = api.post("/api/v1/targets/komga/test", json={"url": KOMGA_URL, "api_key": KOMGA_KEY})
        assert seen.status_code == 200, seen.text
        assert seen.json() == {"version": fake.version, "account": None}
        assert [r.path for r in fake.requests] == ["/actuator/info"]
        assert db_rows(settings, "SELECT count(*) FROM export_target") == [(0,)]
        assert KOMGA_KEY not in db_dump(settings)

        refused = api.post(
            "/api/v1/targets/komga/test", json={"url": KOMGA_URL, "api_key": KOMGA_UNKNOWN}
        )
        assert refused.status_code == 502 and refused.json()["code"] == "target.exchange_failed"
        assert KOMGA_UNKNOWN not in refused.text


# -- a rotation leaves the admin's own key alone (L91) --------------------------------------


@pytest.mark.req("EF-INT-024", "ENF-SEC-013")
def test_a_rotation_leaves_the_key_the_admin_pasted_alone(settings: Settings) -> None:
    """A reader whose key is the one the admin made in Kavita: renewing it creates a key of
    Shelfhold's own and seals it, and never deletes the admin's key — nor, by a name it deduced,
    a « shelfhold » key of another installation."""
    with headless(settings) as env:
        added = env.admin.target_add_kavita(
            name="kavita", url=KAVITA_URL, accept_admin_risk=True, api_key=PASTED
        )
        [(config,)] = db_rows(settings, "SELECT config FROM export_target")
        assert json.loads(config)["key_source"] == "pasted"  # the row says where the key is from
        env.kavita.calls.clear()
        env.admin.target_rotate_key(target=added.id, api_key=PASTED)
        assert env.kavita.revoked == []  # the key the admin made is theirs: it is never deleted
        assert str(env.kavita.calls[-1]["key_name"])  # a key of Shelfhold's own, under its own name
        [(config,)] = db_rows(settings, "SELECT config FROM export_target")
        row = json.loads(config)
        assert row["key_source"] == "exchanged" and row["key_name"]


@pytest.mark.req("EF-EXP-020")
def test_the_look_at_komga_says_which_of_the_three_refusals_it_is() -> None:
    """A key Komga does not know, a key that is not an administrator's, an address out of reach:
    the closed reasons of the exchange, so that the screen can say what to do (L91)."""
    for keys, key, reason in (
        ({}, KOMGA_UNKNOWN, "key_refused"),
        ({KOMGA_KEY: False}, KOMGA_KEY, "not_admin"),
    ):
        probe = HttpKomgaProbe(lambda _url, server=keys: komga_fetcher(FakeKomga(keys=server)))
        with pytest.raises(TargetExchangeFailed) as failed:
            probe.probe(url=KOMGA_URL, api_key=key)
        assert failed.value.reason == reason
    asleep = FakeKomga(keys={KOMGA_KEY: True})
    asleep.asleep = True
    with pytest.raises(TargetExchangeFailed) as unreachable:
        HttpKomgaProbe(lambda _url: komga_fetcher(asleep)).probe(url=KOMGA_URL, api_key=KOMGA_KEY)
    assert unreachable.value.reason == "unreachable"


# -- the wizard's shelf on a folder that does not exist yet -----------------------------------


def _linker(settings: Settings, engine: Any) -> _ShelfLinker:
    class Unlinked(_ShelfLinker):
        """The folders are made for real; the library of the recorder is not one to link."""

        def link(self, target_id: str, destination_id: str, *, library_name: str) -> str:
            return "1"

    return Unlinked(settings, engine)


@dataclass
class ShelfWorld:
    api: Any
    env: Any
    library: Path
    root: Path

    def make(self) -> Any:
        return self.api.post(
            ROUTE,
            json={"name": "Livres", "target": "kavita", "max_age": "18+", "subpath": "livres"},
        )

    def count(self, table: str) -> int:
        with self.env.engine.connect() as connection:
            return int(
                connection.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()  # noqa: S608
            )


def _shelf_world(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    tmp_path: Path,
    *,
    mounted: bool,
    declared_root: bool = False,
) -> Iterator[ShelfWorld]:
    """A reader whose map declares a folder the disk does not have: `mounted` says whether the
    library volume above it is there, and `declared_root` that the map declares the library
    folder itself, the one the volume carries (`/library` with no volume)."""
    library = tmp_path / "library"
    if mounted:
        library.mkdir()
    root = library if declared_root else library / "manga"
    engine = create_db_engine(settings.database_path)
    try:
        # the reader is added once the application runs: the keyring of the test is then the one
        # of the instance, as on a real install (`boot_check` refuses to generate a second one)
        with (
            headless(
                settings,
                linker=_linker(settings, engine),
                roots=RootPolicy(library, settings.data_dir, settings.store_dir),
            ) as env,
            auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
        ):
            env.admin.target_add_kavita(
                name="kavita", url=KAVITA_URL, username="u", password=KAVITA_PASSWORD,
                accept_admin_risk=True,
                path_map=[{"local": str(root), "remote": "/manga", "mode": "rw"}],
            )  # fmt: skip
            assert api.login().status_code == 200
            yield ShelfWorld(api, env, library, root)
    finally:
        engine.dispose()


@pytest.fixture
def mounted(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> Iterator[ShelfWorld]:
    yield from _shelf_world(monkeypatch, settings, tmp_path, mounted=True)


@pytest.fixture
def bare(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> Iterator[ShelfWorld]:
    yield from _shelf_world(monkeypatch, settings, tmp_path, mounted=False)


@pytest.fixture
def unmounted(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> Iterator[ShelfWorld]:
    yield from _shelf_world(monkeypatch, settings, tmp_path, mounted=False, declared_root=True)


@pytest.mark.req("EF-UX-001", "EF-EXP-059")
def test_the_wizard_makes_the_shelf_when_the_folder_of_the_reader_does_not_exist_yet(
    mounted: ShelfWorld,
) -> None:
    """The Kavita of a fresh install declares a folder the disk does not have: the wizard makes
    the shelf anyway — the folder is created under the mounted library, registered and stamped
    like every root, and the shelf's own folder is made under it."""
    answer = mounted.make()
    assert answer.status_code == 201, answer.text
    assert answer.json()["created"] is True
    assert (mounted.root / "livres").is_dir()  # the shelf's folder, before the first export
    with mounted.env.engine.connect() as connection:
        roots = connection.execute(sa.text("SELECT path_entry FROM physical_root")).scalars().all()
    assert str(mounted.root) in roots  # a root like any other, sentinel and row
    assert mounted.count("shelf") == 1 and mounted.count("shelf_destination") == 1


@pytest.mark.req("EF-UX-001", "EF-EXP-059")
def test_the_library_folder_itself_is_never_made_on_the_disk_of_the_container(
    unmounted: ShelfWorld,
) -> None:
    """The map declares the library folder itself and no volume was mounted there: it is not made
    (the `mkdir` would land on the container's own disk, and the admin would never see the volume
    was forgotten). The refusal names it, like the one of a folder above a missing mount."""
    answer = unmounted.make()
    assert answer.status_code == 422, answer.text  # never a 500
    problem = answer.json()
    assert problem["code"] == "target.root_missing"
    assert str(unmounted.root) in problem["detail"]
    assert not unmounted.library.exists()  # nothing was written on the container
    assert unmounted.count("shelf") == 0 and unmounted.count("shelf_destination") == 0


@pytest.mark.req("EF-UX-001", "EF-EXP-059")
def test_the_wizard_names_the_folder_it_expects_when_nothing_is_mounted_above(
    bare: ShelfWorld,
) -> None:
    """No library volume at all: the folder is not created above a missing mount (the admin
    would never see the volume had been forgotten). The refusal is a 4xx that names the folder
    the machine is waiting for — never a 500 — and nothing is written."""
    answer = bare.make()
    assert answer.status_code == 422, answer.text  # never a 500
    problem = answer.json()
    assert problem["code"] == "target.root_missing"
    assert str(bare.root) in problem["detail"]  # the expected path, said readably
    assert str(bare.root / "livres") in problem["detail"]
    assert not bare.root.exists() and not bare.library.exists()
    assert bare.count("shelf") == 0 and bare.count("shelf_destination") == 0
