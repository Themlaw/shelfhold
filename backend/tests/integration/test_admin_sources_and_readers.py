"""Sources and readers added from the screen: a Kavita that takes no password (an Auth Key pasted
by the admin), the reasons of a refused exchange, the confirmation of the rights of a Suwayomi
account, and the list of the sources of the instance. Same facade as the CLI, same reserved
actions, nothing secret read back."""

import json
from pathlib import Path

import pytest
import sqlalchemy as sa

from shelfhold.config import Settings
from shelfhold.headless import wiring
from tests.auth_env import PASSWORD, auth_env, db_dump, db_rows, run_cli
from tests.headless_env import (
    KAVITA_KEY,
    KAVITA_URL,
    SUWAYOMI_PASSWORD,
    SUWAYOMI_URL,
    headless,
    write_secret,
)
from tests.health_env import add_profile

pytestmark = pytest.mark.req("EF-INT-024")

PASTED = "pasted-auth-key-from-kavita-0038"


def _by_key(**extra: object) -> dict[str, object]:
    return {"kind": "kavita", "name": "kavita", "url": KAVITA_URL, "api_key": PASTED,
            "accept_admin_risk": True, **extra}  # fmt: skip


def test_a_kavita_without_passwords_is_connected_by_a_pasted_key_that_is_never_kept(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        made = api.post("/api/v1/targets", json=_by_key())
        assert made.status_code == 201, made.text
        assert PASTED not in made.text
        [call] = env.kavita.calls
        assert call["api_key"] == PASTED and "password" not in call  # the key alone signed in
        assert db_rows(settings, "SELECT kind, name FROM export_target") == [("kavita", "kavita")]
        # the account is the one Kavita named; the pasted key is nowhere, Shelfhold's own is sealed
        [(config,)] = db_rows(settings, "SELECT config FROM export_target")
        assert "reader-admin" in str(config) and PASTED not in str(config)
        dump = db_dump(settings)
        assert PASTED not in dump and KAVITA_KEY not in dump
        risk = db_rows(
            settings, "SELECT target FROM audit WHERE action = 'target.admin_risk_accepted'"
        )
        assert risk == [("kavita",)]
        # without the confirmation of the risk, nothing leaves
        env.kavita.calls.clear()
        warned = api.post("/api/v1/targets", json=_by_key(name="k2", accept_admin_risk=False))
        assert warned.status_code == 409 and env.kavita.calls == []


def test_the_screen_is_told_why_the_exchange_failed(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        env.kavita.refuse_with = "password_disabled"
        body = {"kind": "kavita", "name": "kavita", "url": KAVITA_URL, "username": "u",
                "password": "p" * 12, "accept_admin_risk": True}  # fmt: skip
        refused = api.post("/api/v1/targets", json=body)
        problem = refused.json()
        assert refused.status_code == 502 and problem["code"] == "target.exchange_failed"
        assert problem["reason"] == "password_disabled" and "OIDC" in problem["cause"]
        assert "clé" in problem["action"] and "p" * 12 not in refused.text
        env.kavita.refuse_with = "not_admin"
        again = api.post("/api/v1/targets", json=_by_key()).json()
        assert again["reason"] == "not_admin" and PASTED not in str(again)
        assert db_rows(settings, "SELECT count(*) FROM export_target") == [(0,)]


@pytest.mark.parametrize(
    "extra",
    [
        {"api_key": None},
        {"username": "u", "password": "p" * 12},
        {"api_key": None, "username": "u"},
    ],
)
def test_an_account_and_its_password_or_a_key_but_not_neither_nor_both(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, extra: dict[str, object]
) -> None:
    body = {k: v for k, v in _by_key(**extra).items() if v is not None}
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        assert api.post("/api/v1/targets", json=body).status_code == 422
        assert env.kavita.calls == []


def test_a_member_and_a_session_that_is_not_fresh_cannot_add_a_reader(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    from datetime import timedelta

    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        add_profile(api, "alice", "member")
        add_profile(api, "kid", "child", 13)
        for name in ("alice", "kid"):
            other = api.other_client("10.1.2.3")
            assert api.login(name, PASSWORD, client=other).status_code == 200
            denied = api.post("/api/v1/targets", json=_by_key(), client=other)
            assert denied.status_code == 403, denied.text
        api.clock.advance(timedelta(minutes=20))  # the password was typed 20 minutes ago
        stale = api.post("/api/v1/targets", json=_by_key())
        assert stale.json()["code"] == "reauth_required"
        assert env.kavita.calls == []


def test_a_rotation_renews_a_key_of_shelfhold_and_never_deletes_the_pasted_one(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    """A pasted key opens the door of a rotation (a Kavita that takes no password has no other
    way to renew its key) and stays where the admin put it: it is not Shelfhold's to delete. The
    key of Shelfhold's own that the rotation creates is renewed, and the old one is revoked."""
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        target = api.post("/api/v1/targets", json=_by_key()).json()["id"]
        [stored] = db_rows(settings, "SELECT config FROM export_target")
        assert json.loads(stored[0])["key_source"] == "pasted"  # the row says where it comes from
        env.kavita.calls.clear()
        done = api.post(f"/api/v1/targets/{target}/rotate-key", json={"api_key": PASTED})
        assert done.status_code == 200, done.text
        assert env.kavita.calls[0]["api_key"] == PASTED
        assert env.kavita.revoked == []  # the admin's own key: no DELETE was sent for it
        [stored] = db_rows(settings, "SELECT config FROM export_target")
        row = json.loads(stored[0])
        assert row["key_source"] == "exchanged" and str(row["key_name"]).startswith("shelfhold-")
        assert PASTED not in db_dump(settings)
        both = api.post(f"/api/v1/targets/{target}/rotate-key",
                        json={"api_key": PASTED, "password": "p" * 12})  # fmt: skip
        neither = api.post(f"/api/v1/targets/{target}/rotate-key", json={})
        assert both.status_code == 422 and neither.status_code == 422
        # the account's password still does it where Kavita takes one
        api.post(f"/api/v1/targets/{target}/rotate-key", json={"password": "p" * 12})
        assert env.kavita.calls[-1]["password"] == "p" * 12
        assert [entry["key"] for entry in env.kavita.revoked] == [KAVITA_KEY]  # ours, not theirs


def test_rotating_by_password_needs_the_recorded_account(settings: Settings) -> None:
    from shelfhold.headless.errors import InvalidConfigValue

    with headless(settings) as env:
        added = env.admin.target_add_kavita(
            name="k", url=KAVITA_URL, accept_admin_risk=True, api_key=PASTED
        )
        with env.engine.begin() as connection:  # a key whose account Kavita did not name
            connection.execute(
                sa.text("UPDATE export_target SET config = json_set(config, '$.username', '')")
            )
        with pytest.raises(InvalidConfigValue):
            env.admin.target_rotate_key(target=added.id, password="p" * 12)
        with pytest.raises(InvalidConfigValue):
            env.admin.target_rotate_key(target=added.id)  # neither a password nor a key
        with pytest.raises(InvalidConfigValue):
            env.admin.target_add_kavita(name="k2", url=KAVITA_URL, accept_admin_risk=True)


def test_the_cli_takes_a_key_file_and_asks_for_the_account_with_a_password(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    settings: Settings,
    tmp_path: Path,
) -> None:
    with headless(settings) as env:
        monkeypatch.setattr(wiring, "open_headless", lambda _settings: env.admin)
        key = write_secret(tmp_path, "key", PASTED + "\n")
        base = ["target", "add", "kavita", "--url", KAVITA_URL, "--accept-admin-risk"]
        assert run_cli(monkeypatch, settings, *base, "--api-key-file", str(key)) == 0
        assert env.kavita.calls[0]["api_key"] == PASTED
        out = capsys.readouterr()
        assert PASTED not in out.out + out.err
        pw = write_secret(tmp_path, "pw", "p" * 12 + "\n")  # a password file without the account
        assert (
            run_cli(monkeypatch, settings, *base, "--name", "k2", "--password-file", str(pw)) != 0
        )
        assert "--user" in capsys.readouterr().err
        both = [*base, "--user", "u", "--password-file", str(pw), "--api-key-file", str(key)]
        with pytest.raises(SystemExit):  # one way in, not two
            run_cli(monkeypatch, settings, *both)


def test_the_rights_of_the_suwayomi_account_are_confirmed_from_the_screen(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        env.suwayomi.mode, env.suwayomi.roles_verified = "ui_login", False
        env.admin.source_add_suwayomi(url=SUWAYOMI_URL, secret=f"svc:{SUWAYOMI_PASSWORD}")
        assert api.login().status_code == 200
        add_profile(api, "alice", "member")
        other = api.other_client("10.1.2.3")
        assert api.login("alice", PASSWORD, client=other).status_code == 200
        assert api.post("/api/v1/sources/suwayomi/confirm-roles", client=other).status_code == 403
        done = api.post("/api/v1/sources/suwayomi/confirm-roles")
        assert done.status_code == 200 and done.json() == {"confirmed": True}
        assert api.post("/api/v1/sources/suwayomi/confirm-roles").json() == {"confirmed": False}
        [(actor,)] = db_rows(
            settings, "SELECT actor_id FROM audit WHERE action = 'source.roles_confirmed'"
        )
        assert actor and not str(actor).startswith("local_cli")  # the admin behind the session


def test_the_connection_to_suwayomi_is_tested_without_adding_or_writing_anything(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        env.suwayomi.mode = "none"
        seen = api.post("/api/v1/sources/suwayomi/test", json={"url": SUWAYOMI_URL})
        assert seen.status_code == 200, seen.text
        assert seen.json() == {
            "auth_mode": "none",
            "roles_unverified": False,
            "blocking_filters": [],
        }
        # the update filters that block are told, and never switched off by a test
        env.suwayomi.blocking_filters = ["excludeUnreadChapters"]
        blocked = api.post("/api/v1/sources/suwayomi/test", json={"url": SUWAYOMI_URL}).json()
        assert blocked["blocking_filters"] == ["excludeUnreadChapters"]
        assert not any(call.get("fix") for call in env.suwayomi.calls)
        # a service account whose rights cannot be read is told too
        env.suwayomi.mode, env.suwayomi.roles_verified, env.suwayomi.blocking_filters = (
            "ui_login",
            False,
            [],
        )
        account = {"url": SUWAYOMI_URL, "secret": f"svc:{SUWAYOMI_PASSWORD}"}
        assert (
            api.post("/api/v1/sources/suwayomi/test", json=account).json()["roles_unverified"]
            is True
        )
        # a refusal is the one of the real add, and the password is never echoed
        env.suwayomi.mode = "saml"
        refused = api.post("/api/v1/sources/suwayomi/test", json=account)
        assert refused.json()["code"] == "source.auth_mode_unsupported"
        assert SUWAYOMI_PASSWORD not in refused.text
        assert (
            api.post("/api/v1/sources/suwayomi/test", json={**account, "kind": "komga"}).status_code
            == 422
        )
        assert env.count("source_config") == 0  # nothing was added


def test_the_servers_of_the_readers_screen_say_where_they_are_and_when_the_key_ends(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with (
        headless(settings) as env,
        auth_env(monkeypatch, settings, headless_admin=env.admin) as api,
    ):
        assert api.login().status_code == 200
        api.post("/api/v1/targets", json=_by_key())
        items = {i["name"]: i for i in api.client.get("/api/v1/targets").json()["items"]}
        kavita = items["kavita"]
        assert kavita["url"] == KAVITA_URL and kavita["account"] == "reader-admin"
        # a pasted key has no expiry of Shelfhold's: Kavita's own `authkey-expires` fills it at
        # the next call, and the screen says nothing rather than a date it invented (L91)
        assert kavita["key_expires_at"] is None
        assert kavita["shelves"] == [] and PASTED not in str(kavita)
        # what the screen says when nothing leaves: how many books wait on the linked shelves
        assert kavita["shelf_books"] == {} and kavita["unshelved_books"] == 0
        add_profile(api, "alice", "member")
        other = api.other_client("10.1.2.3")
        assert api.login("alice", PASSWORD, client=other).status_code == 200
        assert other.get("/api/v1/targets").status_code == 403
