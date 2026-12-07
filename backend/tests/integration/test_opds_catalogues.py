"""Several OPDS catalogues (EF-SRC-006): each is a source of its own (`opds`, then `opds-<8 hex>`)
with a name, an address, an optional sign-in and a switch; the secret is never returned."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.plugin_host.native_sources import first_party_native_candidates
from shelfhold.plugin_host.public import first_party_candidates
from shelfhold.plugin_host.registry import PluginRegistry
from tests.integration.test_auth_keys_reserved import _bearer, _create_key
from tests.integration.test_l39_wizard import World, _call, _csrf, world  # noqa: F401
from tests.visibility_env import add_profile


@pytest.fixture
def registry(monkeypatch: pytest.MonkeyPatch) -> PluginRegistry:
    """The registry the server and the ops share, with the host's own sources loaded."""
    shared = PluginRegistry(active_keys=())
    shared.load_all([*first_party_native_candidates(), *first_party_candidates()])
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


def _switch(cworld: World, key: str, active: bool) -> Any:
    return cworld.api.client.put(
        f"/api/v1/sources/{key}/active",
        json={"active": active},
        headers=_csrf(cworld, cworld.api.client),
    )


def _audit(cworld: World) -> list[tuple[str, str | None]]:
    with cworld.inst.engine.connect() as connection:
        return [tuple(r) for r in connection.execute(sa.text("SELECT action, target FROM audit"))]


def _secrets(cworld: World, key: str) -> list[str]:
    with cworld.inst.engine.connect() as connection:
        return list(
            connection.execute(
                sa.text("SELECT field FROM source_secret WHERE plugin_id = :k"), {"k": key}
            ).scalars()
        )


def _set_secret(cworld: World, key: str, name: str = "password") -> None:
    done = cworld.api.client.put(
        f"/api/v1/sources/{key}/secrets/{name}",
        json={"value": "un-mot-de-passe-long"},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert done.status_code == 200, done.text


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
    # added switched OFF: it is switched on once its secret is set (a fresh session, like a switch)
    assert first.json()["key"] == "opds" and first.json()["active"] is False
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
    assert edited.json()["label"] == "Renommée" and edited.json()["active"] is False
    on = _switch(cworld, key, True)
    assert on.status_code == 200 and on.json()["active"] is True
    again = cworld.api.client.patch(
        f"{CATALOGUES}/{key}",
        json={**ONE, "label": "Encore"},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert again.json()["active"] is True  # editing does not move the switch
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
def test_deleting_a_catalogue_takes_its_secret_with_it(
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


# -- the review of the PR: the same admission as the switch, and nothing that follows by itself ----

WRITES = (
    ("POST", CATALOGUES, ONE),
    ("PATCH", f"{CATALOGUES}/opds", {**ONE, "label": "Autre"}),
    ("DELETE", f"{CATALOGUES}/opds", None),
    ("PUT", "/api/v1/sources/opds/active", {"active": True}),
)


@pytest.mark.req("EF-SRC-006", "EF-USR-024")
@pytest.mark.parametrize(("method", "path", "body"), WRITES)
def test_an_admin_api_key_changes_no_catalogue_and_no_switch(
    cworld: World,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    method: str,
    path: str,
    body: Any,
) -> None:
    assert _post(cworld, {**ONE, "label": "Avant"}).status_code == 201
    key = _create_key(monkeypatch, capsys, cworld.api.settings)
    before = (_list(cworld), _audit(cworld))
    answer = _call(cworld.api.other_client("10.0.0.9"), method, path, body, _bearer(key))
    assert answer.status_code == 403 and answer.json()["code"] == "credential_not_allowed"
    assert (_list(cworld), _audit(cworld)) == before


@pytest.mark.req("EF-SRC-006", "EF-USR-024")
@pytest.mark.parametrize(("method", "path", "body"), WRITES)
def test_a_session_three_hours_old_changes_no_catalogue_and_no_switch(
    cworld: World, method: str, path: str, body: Any
) -> None:
    assert _post(cworld, {**ONE, "label": "Avant"}).status_code == 201
    before = (_list(cworld), _audit(cworld))
    cworld.api.clock.advance(timedelta(hours=3))
    stale = _call(cworld.api.client, method, path, body, _csrf(cworld, cworld.api.client))
    assert stale.status_code == 401 and stale.json()["code"] == "reauth_required"
    assert (_list(cworld), _audit(cworld)) == before


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_a_secret_does_not_follow_the_address_to_another_host(cworld: World) -> None:
    key = _post(cworld, TWO).json()["key"]
    _set_secret(cworld, key)
    assert _secrets(cworld, key) == ["password"]
    same_host = cworld.api.client.patch(
        f"{CATALOGUES}/{key}",
        json={**TWO, "base_url": "http://komga.example:25600/autre"},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert same_host.json()["secret_set"] is True  # another path on the same origin: kept
    moved = cworld.api.client.patch(
        f"{CATALOGUES}/{key}",
        json={**TWO, "base_url": "https://other-host.example/opds"},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert moved.status_code == 200 and moved.json()["secret_set"] is False
    assert _secrets(cworld, key) == []
    assert ("source.secret_cleared", f"{key}:password") in _audit(cworld)


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_a_secret_of_a_way_of_signing_in_that_is_left_is_dropped(cworld: World) -> None:
    key = _post(cworld, TWO).json()["key"]
    _set_secret(cworld, key)
    left = cworld.api.client.patch(
        f"{CATALOGUES}/{key}",
        json={**TWO, "auth": "none", "username": None},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert left.json()["secret_set"] is False and _secrets(cworld, key) == []
    back = cworld.api.client.patch(
        f"{CATALOGUES}/{key}", json=TWO, headers=_csrf(cworld, cworld.api.client)
    )
    assert back.json()["secret_set"] is False  # nothing comes back by itself


@pytest.mark.req("EF-SRC-006")
def test_a_key_that_served_is_never_given_to_another_catalogue(cworld: World) -> None:
    assert _post(cworld, ONE).json()["key"] == "opds"
    gone = cworld.api.client.delete(f"{CATALOGUES}/opds", headers=_csrf(cworld, cworld.api.client))
    assert gone.status_code == 204
    nxt = _post(cworld, TWO).json()["key"]
    assert nxt != "opds" and nxt.startswith("opds-")
    assert [c["key"] for c in _list(cworld)] == [nxt]
    # and the retired record is off and holds no address, whatever `active_sources` says
    assert _switch(cworld, "opds", True).status_code == 404


@pytest.mark.req("EF-SRC-006")
def test_a_key_with_something_fetched_under_it_is_not_given_either(cworld: World) -> None:
    with cworld.inst.engine.begin() as connection:  # a catalogue of a past install, row gone
        connection.execute(
            sa.text(
                "INSERT INTO source_item (id, plugin_id, source_key, remote_id) "
                "VALUES ('01JZZZZZZZZZZZZZZZZZZZZZZZ', 'opds', 'opds', '/opds/series/1')"
            )
        )
    assert _post(cworld, ONE).json()["key"] != "opds"


@pytest.mark.req("EF-SRC-006", "ENF-OBS-003")
def test_the_audit_names_the_source_the_choice_and_the_catalogue(cworld: World) -> None:
    key = _post(cworld, TWO).json()["key"]
    _set_secret(cworld, key)
    assert _switch(cworld, key, True).status_code == 200
    assert _switch(cworld, key, False).status_code == 200
    cworld.api.client.delete(f"{CATALOGUES}/{key}", headers=_csrf(cworld, cworld.api.client))
    audit = _audit(cworld)
    assert ("source.catalogue_added", key) in audit
    assert ("source.switched", f"{key}:on") in audit and ("source.switched", f"{key}:off") in audit
    assert ("source.secret_cleared", f"{key}:password") in audit
    assert ("source.catalogue_removed", key) in audit
    assert "source.mark_family" not in {a for a, _t in audit}  # the bare guard line is gone


@pytest.mark.req("EF-SRC-006", "ENF-OBS-003")
def test_a_refusal_leaves_no_line_in_the_audit(cworld: World) -> None:
    before = _audit(cworld)
    assert _switch(cworld, "opds", True).status_code == 404  # no catalogue yet
    assert _switch(cworld, "nope", True).status_code in {404, 422}
    gone = cworld.api.client.delete(
        f"{CATALOGUES}/opds-0a1b2c3d", headers=_csrf(cworld, cworld.api.client)
    )
    assert gone.status_code == 404
    assert _audit(cworld) == before


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_a_key_pasted_in_the_address_is_refused_whatever_the_way(cworld: World) -> None:
    pasted = "https://kavita.example/api/opds/0123456789abcdef0123"
    for auth in ("api_key_path", "none", "api_key_header"):
        answer = _post(cworld, {"base_url": pasted, "auth": auth})
        assert answer.status_code == 422, (auth, answer.text)
    assert _list(cworld) == []
    with cworld.inst.engine.connect() as connection:
        assert "0123456789abcdef0123" not in "".join(
            map(str, connection.execute(sa.text("SELECT settings FROM source_config")).scalars())
        )
    # a path way needs the place of the key; the key itself is a secret
    assert (
        _post(
            cworld, {"base_url": "https://kavita.example/api/opds", "auth": "api_key_path"}
        ).status_code
        == 422
    )
    ok = _post(
        cworld, {"base_url": "https://kavita.example/api/opds/{apiKey}", "auth": "api_key_path"}
    )
    assert ok.status_code == 201, ok.text


@pytest.mark.req("EF-SRC-006")
def test_two_catalogues_do_not_share_a_key_nor_an_address() -> None:
    from shelfhold.plugin_host.native_sources import opds_source

    one = opds_source("opds-0a1b2c3d", "Komga").configured(
        {"base_url": "https://komga.example/opds", "auth": "none"}
    )
    other = opds_source("opds-1a2b3c4d").configured(
        {"base_url": "https://calibre.example/opds", "auth": "none"}
    )
    assert one._key == "opds-0a1b2c3d" and other._key == "opds-1a2b3c4d"
    assert one._base == "https://komga.example/opds"
    assert other._base == "https://calibre.example/opds"


@pytest.mark.req("EF-SRC-006", "EF-SRC-024")
def test_a_switched_off_suwayomi_is_not_asked_and_reconfiguring_it_keeps_it_off(
    cworld: World,
) -> None:
    from shelfhold.headless import records

    settings = json.dumps({"base_url": "http://suwayomi:4567", "auth_mode": "none"})
    with cworld.inst.engine.begin() as connection:
        connection.execute(
            sa.text("INSERT INTO source_config (plugin_id, settings) VALUES ('suwayomi', :s)"),
            {"s": settings},
        )
    assert _switch(cworld, "suwayomi", False).status_code == 200
    assert cworld.inst.comp.suwayomi() is None  # nothing is asked of it any more
    with cworld.inst.engine.begin() as connection:  # the admin corrects its address
        records.update_source(
            connection,
            {"base_url": "http://suwayomi:4568", "auth_mode": "none"},
            cworld.inst.comp.clock.now(),
        )
    assert cworld.inst.comp.suwayomi() is None
    assert _switch(cworld, "suwayomi", True).status_code == 200
    assert json.loads(_row(cworld, "suwayomi"))["enabled"] is True


@pytest.mark.req("EF-SRC-006", "EF-SRC-024")
def test_a_free_library_without_its_settings_is_not_switched_on_nor_shown_answering(
    cworld: World,
) -> None:
    before = _audit(cworld)
    refused = _switch(cworld, "gutenberg", True)
    assert refused.status_code == 409 and refused.json()["code"] == "source.not_configured"
    assert _audit(cworld) == before and _row(cworld, "gutenberg") is None

    def gutenberg() -> dict[str, Any]:
        items = cworld.api.client.get("/api/v1/sources").json()["items"]
        return next(s for s in items if s["key"] == "gutenberg")

    assert gutenberg()["configured"] is False and gutenberg()["has_settings"] is True
    # its mirror is given on its settings page, then it may be switched on and shows its state
    saved = cworld.api.client.patch(
        "/api/v1/sources/gutenberg/settings",
        json={
            "values": {
                "catalog_url": "https://www.gutenberg.org/cache/epub/feeds/pg_catalog.csv",
                "mirror_url": "https://aleph.gutenberg.org/",
            }
        },
        headers=_csrf(cworld, cworld.api.client),
    )
    assert saved.status_code == 200, saved.text
    assert gutenberg()["configured"] is True
    assert _switch(cworld, "gutenberg", True).status_code == 200


@pytest.mark.req("EF-SRC-006", "EF-SRC-024")
def test_a_library_switched_on_before_its_settings_exist_is_shown_to_set_up(
    cworld: World, registry: PluginRegistry
) -> None:
    registry.set_active("gutenberg", True)
    with cworld.inst.engine.begin() as connection:
        connection.execute(
            sa.text("INSERT INTO source_config (plugin_id, settings) VALUES ('gutenberg', :s)"),
            {"s": json.dumps({"enabled": True})},
        )
    items = cworld.api.client.get("/api/v1/sources").json()["items"]
    row = next(s for s in items if s["key"] == "gutenberg")
    assert row["configured"] is False
    assert (row["state"], row["code"]) == ("degraded", "source.not_configured")


# -- the generic settings route is no way round the catalogue routes ------------------------------

GENERIC = "/api/v1/sources/{key}/settings"


def _secret_set(cworld: World, key: str) -> bool:
    return bool(_secrets(cworld, key))


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008", "EF-USR-024")
def test_an_admin_api_key_cannot_repoint_a_catalogue_by_the_generic_settings_route(
    cworld: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    key = _post(cworld, TWO).json()["key"]
    _set_secret(cworld, key)
    assert _switch(cworld, key, True).status_code == 200
    token = _create_key(monkeypatch, capsys, cworld.api.settings)
    before = (_list(cworld), _secrets(cworld, key))
    for values in (
        {"base_url": "https://evil.example/opds"},
        {"auth": "none"},
        {"username": "autre"},
    ):
        refused = _call(
            cworld.api.other_client("10.0.0.9"),
            "PATCH",
            GENERIC.format(key=key),
            {"values": values},
            _bearer(token),
        )
        assert refused.status_code == 422, (values, refused.text)
    assert (_list(cworld), _secrets(cworld, key)) == before  # same host, same secret, still on
    assert _list(cworld)[0]["base_url"] == "http://komga.example:25600/opds/v1.2"


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_the_secret_leaves_with_the_address_whatever_the_route(cworld: World) -> None:
    """The domain layer, not the route: the settings store drops the sealed secrets when the
    address moves to another origin, and says so only for the secrets that existed."""
    from shelfhold.ops.opds_catalogues import _schema
    from shelfhold.plugin_host.settings import SourceSettings

    key = _post(cworld, TWO).json()["key"]
    _set_secret(cworld, key)
    comp = cworld.inst.comp
    store = SourceSettings(comp.engine, comp.vault, now=comp.clock.now)
    store.set_values(key, _schema(), {"base_url": "http://komga.example:25600/autre"}, actor=None)  # type: ignore[arg-type]
    assert _secrets(cworld, key) == ["password"]  # same origin: kept
    store.set_values(key, _schema(), {"base_url": "https://evil.example/opds"}, actor=None)  # type: ignore[arg-type]
    assert _secrets(cworld, key) == []
    assert _audit(cworld).count(("source.secret_cleared", f"{key}:password")) == 1


@pytest.mark.req("EF-SRC-006")
def test_a_retired_key_is_never_written_again_by_any_route(
    cworld: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _post(cworld, ONE).json()["key"] == "opds"
    assert (
        cworld.api.client.delete(
            f"{CATALOGUES}/opds", headers=_csrf(cworld, cworld.api.client)
        ).status_code
        == 204
    )
    token = _create_key(monkeypatch, capsys, cworld.api.settings)
    for values in ({"base_url": "https://evil.example/opds"}, {"label": "Revenue"}):
        for client, headers in (
            (cworld.api.other_client("10.0.0.9"), _bearer(token)),
            (cworld.api.client, _csrf(cworld, cworld.api.client)),
        ):
            answer = _call(client, "PATCH", GENERIC.format(key="opds"), {"values": values}, headers)
            assert answer.status_code == 422, (values, answer.text)
    assert _list(cworld) == []  # the key did not come back, with the history of the old one
    assert json.loads(_row(cworld, "opds")).get("retired") is True


@pytest.mark.req("EF-SRC-006", "ENF-OBS-003")
def test_a_plain_edit_writes_no_line_for_a_secret_that_was_never_set(cworld: World) -> None:
    key = _post(cworld, ONE).json()["key"]
    edited = cworld.api.client.patch(
        f"{CATALOGUES}/{key}",
        json={**ONE, "label": "Renommée"},
        headers=_csrf(cworld, cworld.api.client),
    )
    assert edited.status_code == 200
    assert not [a for a in _audit(cworld) if a[0] == "source.secret_cleared"]


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_a_path_that_climbs_or_repeats_the_key_is_refused(cworld: World) -> None:
    base = "https://kavita.example/api/opds"
    for path in ("{apiKey}/../x", "{apiKey}/%2e%2e/x", "{apiKey}/a%2Fb", "{apiKey}/{apiKey}"):
        answer = _post(cworld, {"base_url": f"{base}/{path}", "auth": "api_key_path"})
        assert answer.status_code == 422, (path, answer.text)
    assert _list(cworld) == []


@pytest.mark.req("EF-SRC-006", "ENF-SEC-008")
def test_a_key_written_in_clear_by_an_older_install_is_hidden_and_asked_again(
    cworld: World,
) -> None:
    """An install whose address held the key: the key is never shown, the catalogue is said not to
    be set up (the search refuses it), and editing it asks for the key again."""
    clear = "https://kavita.example/api/opds/0123456789abcdef0123"
    with cworld.inst.engine.begin() as connection:
        connection.execute(
            sa.text("INSERT INTO source_config (plugin_id, settings) VALUES ('opds', :s)"),
            {"s": json.dumps({"base_url": clear, "auth": "api_key_path", "enabled": True})},
        )
    cworld.inst.comp.plugins().set_active("opds", True)
    held = _list(cworld)[0]
    assert "0123456789abcdef0123" not in json.dumps(held)
    assert held["base_url"] == "https://kavita.example/api/opds/{apiKey}"
    assert (held["state"], held["code"]) == ("degraded", "source.not_configured")
    # the generic settings sheet shows it hidden too
    sheet = cworld.api.client.get("/api/v1/sources/opds/settings")
    assert sheet.status_code == 200 and "0123456789abcdef0123" not in sheet.text
    assert sheet.json()["values"]["base_url"] == "https://kavita.example/api/opds/{apiKey}"
