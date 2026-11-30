"""A signed-in adult changes their own password (EF-USR-021, ENF-SEC-008)."""

import sqlite3
from datetime import timedelta

import pytest

from shelfhold.config import Settings
from shelfhold.identity.application.service import LocalAuth
from tests.auth_env import (
    ADMIN,
    PASSWORD,
    SESSION_COOKIE,
    WRONG,
    AuthEnv,
    auth_env,
    db_dump,
    db_rows,
)

URL = "/api/v1/me/password"
NEW = "a-brand-new-passphrase"


def _body(current: str = PASSWORD, new: str = NEW) -> dict[str, str]:
    return {"current_password": current, "new_password": new}


def _auth(env: AuthEnv) -> LocalAuth:
    return env.app.state.auth_gate.auth  # type: ignore[attr-defined,no-any-return]


def _sql(env: AuthEnv, statement: str, *params: object) -> None:
    connection = sqlite3.connect(env.settings.database_path)
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(statement, params)
        connection.commit()
    finally:
        connection.close()


def _login(env: AuthEnv, ip: str, password: str = PASSWORD, username: str = ADMIN):  # type: ignore[no-untyped-def]
    client = env.other_client(ip)
    assert env.login(username, password, client=client).status_code == 200
    return client


@pytest.mark.req("EF-USR-021", "ENF-SEC-008")
def test_change_closes_every_password_session_and_gives_this_browser_a_new_one(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with auth_env(monkeypatch, settings) as env:
        assert env.login().status_code == 200
        other = _login(env, "198.51.100.5")
        before = env.client.cookies.get(SESSION_COOKIE)
        assert env.client.get("/api/v1/me").json()["can_change_password"] is True
        done = env.post(URL, json=_body())
        assert done.status_code == 204
        assert NEW not in done.text
        after = env.client.cookies.get(SESSION_COOKIE)
        assert after and after != before
        assert env.client.get("/api/v1/me").status_code == 200  # the new session works
        assert other.get("/api/v1/me").status_code == 401  # the other browser is signed out
        # the new password signs in, the old one no longer does
        assert env.login(password=NEW, client=env.other_client("198.51.100.6")).status_code == 200
        assert (
            env.login(password=PASSWORD, client=env.other_client("198.51.100.7")).status_code == 401
        )
        assert NEW not in db_dump(env.settings)
        actions = [a for (a,) in db_rows(env.settings, "SELECT action FROM audit")]
        assert "user.password_changed" in actions


@pytest.mark.req("EF-USR-021")
def test_change_keeps_passkeys_api_keys_and_their_sessions(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with auth_env(monkeypatch, settings) as env:
        key = _auth(env).create_api_key(name="script")
        assert env.login().status_code == 200
        _sql(
            env,
            "INSERT INTO webauthn_credential (id, user_id, credential_id, public_key, name, "
            "created_at) SELECT '01M8NZJGGC5QPHDTJAM80DE7BF', id, x'01', x'02', 'laptop', "
            "'2026-01-01 00:00:00' FROM user",
        )
        assert env.post(URL, json=_body()).status_code == 204
        assert _auth(env).authenticate_api_key(key.value) is not None
        assert db_rows(
            env.settings, "SELECT count(*) FROM webauthn_credential WHERE revoked_at IS NULL"
        ) == [(1,)]


@pytest.mark.req("ENF-SEC-008")
def test_wrong_current_password_is_refused_and_counted_like_a_login(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with auth_env(monkeypatch, settings) as env:
        assert env.login().status_code == 200
        refused = env.post(URL, json=_body(current=WRONG))
        assert refused.status_code == 400
        assert refused.json()["code"] == "wrong_password"
        assert env.client.get("/api/v1/me").status_code == 200  # nothing closed
        for _ in range(9):
            assert env.post(URL, json=_body(current=WRONG)).status_code == 400
        limited = env.post(URL, json=_body(current=WRONG))
        assert limited.status_code == 429
        assert env.post(URL, json=_body()).status_code == 429  # the right one gets no oracle
        env.clock.advance(timedelta(seconds=61))
        assert env.post(URL, json=_body()).status_code == 204


@pytest.mark.req("EF-USR-021")
def test_new_password_too_short_too_long_or_identical(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with auth_env(monkeypatch, settings) as env:
        assert env.login().status_code == 200
        short = env.post(URL, json=_body(new="short"))
        assert (short.status_code, short.json()["reason"]) == (422, "password_too_short")
        long = env.post(URL, json=_body(new="x" * 1025))
        assert long.status_code == 422  # bounded by the body
        same = env.post(URL, json=_body(new=PASSWORD))
        assert (same.status_code, same.json()["reason"]) == (422, "same_password")
        extra = env.post(URL, json={**_body(), "username": "x"})
        assert extra.status_code == 422
        assert env.login(client=env.other_client("198.51.100.8")).status_code == 200  # unchanged


@pytest.mark.req("EF-USR-021")
def test_a_child_profile_cannot_change_a_password(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with auth_env(monkeypatch, settings) as env:
        _auth(env).profile_add("kid", PASSWORD, "child", max_age_rating=10)
        kid = _login(env, "198.51.100.9", username="kid")
        assert kid.get("/api/v1/me").json()["can_change_password"] is False
        refused = env.post(URL, client=kid, json=_body())
        assert (refused.status_code, refused.json()["code"]) == (403, "password_change_child")


@pytest.mark.req("EF-USR-021")
def test_an_account_without_a_local_password_is_told_so(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with auth_env(monkeypatch, settings) as env:
        assert env.login().status_code == 200
        _sql(env, "UPDATE user SET password_hash = NULL")
        me = env.client.get("/api/v1/me")
        assert me.json()["can_change_password"] is False
        refused = env.post(URL, json=_body())
        assert (refused.status_code, refused.json()["code"]) == (409, "no_local_password")


@pytest.mark.req("EF-USR-021", "EF-USR-022")
def test_an_api_key_cannot_change_a_password(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with auth_env(monkeypatch, settings) as env:
        key = _auth(env).create_api_key(name="script")
        fresh = env.other_client("198.51.100.10")
        refused = fresh.post(URL, json=_body(), headers={"Authorization": f"Bearer {key.value}"})
        assert (refused.status_code, refused.json()["code"]) == (403, "credential_not_allowed")
        assert env.login(client=env.other_client("198.51.100.11")).status_code == 200
