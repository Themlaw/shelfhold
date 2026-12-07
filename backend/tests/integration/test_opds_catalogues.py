"""Several OPDS catalogues (EF-SRC-006): each is a source of its own (`opds`, then `opds-<8 hex>`)
with a name, an address, an optional sign-in and a switch; the secret is never returned."""

from __future__ import annotations

import json
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.plugin_host.native_sources import first_party_native_candidates
from shelfhold.plugin_host.registry import PluginRegistry
from tests.integration.test_l39_wizard import World, _call, _csrf, world  # noqa: F401
from tests.visibility_env import add_profile


@pytest.fixture
def registry(monkeypatch: pytest.MonkeyPatch) -> PluginRegistry:
    """The registry the server and the ops share, with the host's own sources loaded."""
    shared = PluginRegistry(active_keys=())
    shared.load_all(first_party_native_candidates())
    monkeypatch.setattr("shelfhold.main.start_plugins", lambda *_a, **_k: (shared, []))
    return shared


@pytest.fixture
def cworld(registry: PluginRegistry, world: World) -> World:  # noqa: F811
    world.inst.comp.plugins = lambda: registry
    return world


CATALOGUES = "/api/v1/sources/opds/catalogues"
ONE = {"label": "Ma Calibre", "base_url": "https://calibre.example/opds", "auth": "none"}
TWO = {"label": "Komga", "base_url": "http://komga.example:25600/opds/v1.2", "auth": "basic",
       "username": "reader"}  # fmt: skip


def _post(cworld: World, body: dict[str, Any]) -> Any:
    return cworld.api.client.post(CATALOGUES, json=body, headers=_csrf(cworld, cworld.api.client))


def _list(cworld: World) -> list[dict[str, Any]]:
    answer = cworld.api.client.get(CATALOGUES)
    assert answer.status_code == 200, answer.text
    return answer.json()["items"]


def _row(cworld: World, key: str) -> Any:
    with cworld.inst.engine.connect() as connection:
        return connection.execute(
            sa.text("SELECT settings FROM source_config WHERE plugin_id = :k"), {"k": key}
        ).scalar()


@pytest.mark.req("EF-SRC-006", "EF-UX-001")
def test_the_list_is_empty_until_a_catalogue_is_added(cworld: World) -> None:
    assert _list(cworld) == []


@pytest.mark.req("EF-SRC-006", "EF-UX-001")
def test_the_first_catalogue_keeps_the_key_opds_and_the_next_ones_get_their_own(
    cworld: World,
) -> None:
    first = _post(cworld, ONE)
    assert first.status_code == 201, first.text
    assert first.json()["key"] == "opds" and first.json()["active"] is True
    second = _post(cworld, TWO)
    assert second.status_code == 201, second.text
    key = second.json()["key"]
    assert key.startswith("opds-") and len(key) == 13
    assert [c["key"] for c in _list(cworld)] == ["opds", key]
    assert [c["label"] for c in _list(cworld)] == ["Ma Calibre", "Komga"]
    # each one is a source of the list, with its own kind and its own settings
    sources = {s["key"]: s for s in cworld.api.client.get("/api/v1/sources").json()["items"]}
    assert sources[key]["kind"] == "catalog"
    settings = cworld.api.client.get(f"/api/v1/sources/{key}/settings")
    assert settings.status_code == 200
    assert settings.json()["values"]["base_url"] == "http://komga.example:25600/opds/v1.2"


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_a_secret_is_set_on_its_own_and_never_returned(cworld: World) -> None:
    key = _post(cworld, TWO).json()["key"]
    assert _list(cworld)[0]["secret_set"] is False
    put = cworld.api.client.put(
        f"/api/v1/sources/{key}/secrets/password",
        json={"value": "un-mot-de-passe-long"},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert put.status_code == 200, put.text
    listed = cworld.api.client.get(CATALOGUES)
    assert _list(cworld)[0]["secret_set"] is True
    assert "un-mot-de-passe-long" not in listed.text
    assert (
        "un-mot-de-passe-long" not in cworld.api.client.get(f"/api/v1/sources/{key}/settings").text
    )


@pytest.mark.req("EF-SRC-006")
def test_a_catalogue_is_edited_and_switched_and_the_choice_is_kept(cworld: World) -> None:
    key = _post(cworld, ONE).json()["key"]
    edited = cworld.api.client.patch(
        f"{CATALOGUES}/{key}",
        json={**ONE, "label": "Renommée", "base_url": "https://autre.example/opds"},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["label"] == "Renommée" and edited.json()["active"] is True
    off = cworld.api.client.put(
        f"/api/v1/sources/{key}/active",
        json={"active": False},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert off.status_code == 200 and off.json()["active"] is False
    assert _list(cworld)[0]["active"] is False and _list(cworld)[0]["state"] == "off"
    stored = _row(cworld, key)
    assert (json.loads(stored) if isinstance(stored, str) else stored)["enabled"] is False


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_a_wrong_address_or_sign_in_is_refused_and_nothing_is_written(cworld: World) -> None:
    for body in (
        {**ONE, "base_url": "calibre.example"},
        {**ONE, "base_url": "ftp://calibre.example"},
        {**ONE, "base_url": "https://user:pass@calibre.example/opds"},
        {**ONE, "auth": "basic"},  # no account
        {**ONE, "auth": "magic"},
    ):
        assert _post(cworld, body).status_code in {400, 422}, body
    assert _list(cworld) == []


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_deleting_a_catalogue_takes_its_secret_with_it_and_asks_a_fresh_session(
    cworld: World,
) -> None:
    _post(cworld, ONE)
    key = _post(cworld, TWO).json()["key"]
    cworld.api.client.put(
        f"/api/v1/sources/{key}/secrets/password",
        json={"value": "un-mot-de-passe-long"},
        headers=_csrf(cworld, cworld.api.client),
    )
    gone = cworld.api.client.delete(f"{CATALOGUES}/{key}", headers=_csrf(cworld, cworld.api.client))
    assert gone.status_code == 204, gone.text
    assert [c["key"] for c in _list(cworld)] == ["opds"]
    with cworld.inst.engine.connect() as connection:
        left = connection.execute(
            sa.text("SELECT count(*) FROM source_secret WHERE plugin_id = :k"), {"k": key}
        ).scalar()
    assert left == 0
    assert (
        cworld.api.client.delete(
            f"{CATALOGUES}/{key}", headers=_csrf(cworld, cworld.api.client)
        ).status_code
        == 404
    )


@pytest.mark.req("EF-SRC-006", "EF-USR-024")
def test_a_member_and_a_child_cannot_list_add_edit_or_delete(cworld: World) -> None:
    key = _post(cworld, ONE).json()["key"]
    for role, ip in (("member", "10.0.0.5"), ("child", "10.0.0.6")):
        client = add_profile(
            cworld.api, role, role, ip, **({"max_age_rating": 10} if role == "child" else {})
        )
        csrf = _csrf(cworld, client)
        assert _call(client, "GET", CATALOGUES, None).status_code in {401, 403}
        assert _call(client, "POST", CATALOGUES, TWO, csrf).status_code == 403
        assert _call(client, "PATCH", f"{CATALOGUES}/{key}", TWO, csrf).status_code == 403
        assert _call(client, "DELETE", f"{CATALOGUES}/{key}", None, csrf).status_code == 403
    assert len(_list(cworld)) == 1


@pytest.mark.req("EF-SRC-006")
def test_the_catalogues_come_back_after_a_restart_with_their_switch(cworld: World) -> None:
    from shelfhold.ops.opds_catalogues import load_saved_catalogues
    from shelfhold.ops.source_list import apply_saved_switches

    _post(cworld, ONE)
    key = _post(cworld, TWO).json()["key"]
    cworld.api.client.put(
        f"/api/v1/sources/{key}/active",
        json={"active": False},
        headers=_csrf(cworld, cworld.api.client),
    )
    fresh = PluginRegistry(active_keys=())
    load_saved_catalogues(cworld.inst.engine, fresh)
    apply_saved_switches(cworld.inst.engine, fresh)
    record = fresh.get(key)
    assert record is not None and record.manifest is not None and record.manifest.key == key
    assert record.manifest.name == "Komga"
    assert not fresh.is_active(key)


@pytest.mark.req("EF-SRC-006", "EF-SRC-024")
def test_suwayomi_is_switched_off_and_on_once_it_is_connected(cworld: World) -> None:
    def put(active: bool) -> Any:
        return cworld.api.client.put(
            "/api/v1/sources/suwayomi/active",
            json={"active": active},
            headers=_csrf(cworld, cworld.api.client),
        )

    def suwayomi() -> dict[str, Any]:
        items = cworld.api.client.get("/api/v1/sources").json()["items"]
        return next(s for s in items if s["key"] == "suwayomi")

    assert put(False).status_code == 404  # nothing connected: nothing to switch
    with cworld.inst.engine.begin() as connection:
        connection.execute(
            sa.text("INSERT INTO source_config (plugin_id, settings) VALUES ('suwayomi', :s)"),
            {"s": json.dumps({"base_url": "http://suwayomi:4567", "auth_mode": "none"})},
        )
    assert suwayomi()["active"] is True
    assert put(False).json() == {"key": "suwayomi", "active": False}
    assert suwayomi()["active"] is False and suwayomi()["state"] == "off"
    assert put(True).json()["active"] is True
    assert suwayomi()["active"] is True
