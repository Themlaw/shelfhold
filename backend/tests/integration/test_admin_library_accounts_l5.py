"""Lot 5, the routes behind « Bibliothèque et comptes »: a member's password reset, the API keys of
the instance, the shelf settings that end in a deletion or a link, the import folder and the list
of what waits for a name. The routes are the real ones of `create_app()`; the operating services
behind them are recorded, the identity service is the real one."""

import re
from collections.abc import Iterator
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from shelfhold.config import Settings
from shelfhold.identity.public import LocalAuth, Principal
from tests.auth_env import (
    ADMIN,
    CSRF_HEADER,
    PASSWORD,
    AuthEnv,
    auth_env,
    db_dump,
    db_rows,
    run_cli,
)

PROFILES = "/api/v1/profiles"
KEYS = "/api/v1/admin/keys"
NEW_PASSWORD = "another long passphrase 42"  # noqa: S105 (test fixture)
KEY = re.compile(r"shk_([0-9a-f]{8})_[A-Za-z0-9_-]{43}")


class _Library:
    def __init__(self, calls: list[tuple[Any, ...]]) -> None:
        self._calls = calls

    def shelf_purge_upstream(self, *, shelf: str, enabled: bool, principal: Principal) -> None:
        self._calls.append(("purge-upstream", shelf, enabled, principal.credential))

    def shelf_link_mode(self, *, shelf: str, link_mode: str, principal: Principal) -> None:
        self._calls.append(("link-mode", shelf, link_mode, principal.credential))


class _Import:
    def __init__(self, calls: list[tuple[Any, ...]], folder: str | None) -> None:
        self._calls = calls
        self.folder = folder

    def tree(self, path: str, *, dry_run: bool) -> dict[str, Any]:
        self._calls.append(("tree", path, dry_run))
        return {
            "dry_run": dry_run,
            "ready": ["a/b.cbz"],
            "waiting": [{"path": "c.cbz", "code": "import.not_configured"}],
            "refused": [{"path": "d.cbz", "code": None}],
            "outcomes": [{"path": "a/b.cbz", "state": "stored", "code": None, "kind": "x"}],
        }


class _Ops:
    def __init__(self, calls: list[tuple[Any, ...]], folder: str | None = "/in") -> None:
        self.library = _Library(calls)
        self.import_folder = _Import(calls, folder)
        self._calls = calls

    def jobs_run_now(self, kind: str) -> None:
        self._calls.append(("run-now", kind))


@pytest.fixture
def calls() -> list[tuple[Any, ...]]:
    return []


@pytest.fixture
def api(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, calls: list[tuple[Any, ...]]
) -> Iterator[AuthEnv]:
    with auth_env(monkeypatch, settings, ops_services=_Ops(calls)) as env:
        assert env.login(ADMIN).status_code == 200
        yield env


def _auth(env: AuthEnv) -> LocalAuth:
    return env.app.state.auth_gate.auth  # type: ignore[attr-defined,no-any-return]


def _as(env: AuthEnv, username: str) -> Any:
    env.client.cookies.clear()
    return env.login(username, PASSWORD)


def _id_of(env: AuthEnv, username: str) -> str:
    return str(db_rows(env.settings, 'SELECT id FROM "user" WHERE username = ?', username)[0][0])


def _bearer_key(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], env: AuthEnv):
    capsys.readouterr()
    assert run_cli(monkeypatch, env.settings, "admin", "keys", "create", "--name", "ci") == 0
    match = KEY.search(capsys.readouterr().out)
    assert match
    return {"Authorization": f"Bearer {match.group(0)}"}


# --- a member's password ----------------------------------------------------------------------


@pytest.mark.req("EF-USR-022", "EF-USR-006")
def test_admin_resets_a_members_password_and_closes_their_sessions(api: AuthEnv) -> None:
    _auth(api).profile_add("alice", PASSWORD, "member")
    alice = api.other_client("10.0.0.7")
    assert api.login("alice", PASSWORD, client=alice).status_code == 200
    target = _id_of(api, "alice")
    done = api.post(f"{PROFILES}/{target}/password", json={"password": NEW_PASSWORD})
    assert done.status_code == 200
    assert done.json() == {"sessions_closed": 1}
    assert done.headers["cache-control"] == "no-store"
    assert NEW_PASSWORD not in done.text
    assert alice.get("/api/v1/auth/session").status_code == 401  # her session ended at once
    assert api.login("alice", PASSWORD, client=api.other_client("10.0.0.8")).status_code == 401
    assert api.login("alice", NEW_PASSWORD, client=api.other_client("10.0.0.9")).status_code == 200
    assert NEW_PASSWORD not in db_dump(api.settings)  # only its hash is kept
    actions = [a for (a,) in db_rows(api.settings, "SELECT action FROM audit")]
    assert "user.password_reset" in actions
    audited = " ".join(str(r) for r in db_rows(api.settings, "SELECT * FROM audit"))
    assert NEW_PASSWORD not in audited


@pytest.mark.req("EF-USR-022")
def test_password_reset_refuses_oneself_an_unknown_profile_and_a_weak_password(
    api: AuthEnv,
) -> None:
    _auth(api).profile_add("alice", PASSWORD, "member")
    me = _id_of(api, ADMIN)
    own = api.post(f"{PROFILES}/{me}/password", json={"password": NEW_PASSWORD})
    assert own.status_code == 409
    assert own.json()["reason"] == "cannot_reset_self"
    unknown = api.post(f"{PROFILES}/01JNOSUCHPROFILE00000000000/password", json={"password": "x"})
    assert unknown.status_code in (404, 422)
    weak = api.post(f"{PROFILES}/{_id_of(api, 'alice')}/password", json={"password": "short"})
    assert weak.status_code in (400, 422)
    assert api.login("alice", PASSWORD, client=api.other_client("10.0.0.7")).status_code == 200


@pytest.mark.req("EF-USR-022", "EF-USR-024")
def test_password_reset_is_for_a_fresh_admin_session_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], api: AuthEnv
) -> None:
    _auth(api).profile_add("alice", PASSWORD, "member")
    _auth(api).profile_add("kid", PASSWORD, "child", max_age_rating=10)
    target = _id_of(api, "alice")
    path = f"{PROFILES}/{target}/password"
    body = {"password": NEW_PASSWORD}
    key = _bearer_key(monkeypatch, capsys, api)
    refused = api.client.post(path, json=body, headers=key)
    assert refused.status_code == 403
    assert refused.json()["type"] == "/api/v1/problems/credential-not-allowed"
    for name in ("alice", "kid"):  # a member and a child are not the admin
        other = api.other_client("10.0.0.20")
        assert api.login(name, PASSWORD, client=other).status_code == 200
        assert api.post(path, json=body, client=other).status_code == 403
    api.clock.advance(timedelta(minutes=20))
    stale = api.post(path, json=body)
    assert stale.status_code == 401
    assert stale.json()["type"] == "/api/v1/problems/reauth-required"
    assert api.login("alice", PASSWORD, client=api.other_client("10.0.0.30")).status_code == 200


# --- API keys -----------------------------------------------------------------------------------


@pytest.mark.req("EF-USR-003", "EF-USR-024")
def test_api_key_screen_routes_create_list_rotate_revoke(api: AuthEnv) -> None:
    made = api.post(KEYS, json={"name": "backup", "scope": "read"})
    assert made.status_code == 201
    assert made.headers["cache-control"] == "no-store"
    value = made.json()["value"]
    prefix = made.json()["prefix"]
    assert KEY.fullmatch(value)
    assert value not in db_dump(api.settings)
    listed = api.client.get(KEYS)
    assert listed.status_code == 200
    assert value not in listed.text  # never the secret, nor what verifies it
    [row] = [k for k in listed.json()["items"] if k["prefix"] == prefix]
    assert row["name"] == "backup" and row["scopes"] == ["read"] and row["read_only"] is True
    assert (
        api.client.get("/api/v1/about", headers={"Authorization": f"Bearer {value}"}).status_code
        == 200
    )
    rotated = api.post(f"{KEYS}/{prefix}/rotate", json={})
    assert rotated.status_code == 200 and rotated.headers["cache-control"] == "no-store"
    assert rotated.json()["value"] != value
    old = api.client.get("/api/v1/about", headers={"Authorization": f"Bearer {value}"})
    assert old.status_code == 401
    new_prefix = rotated.json()["prefix"]
    revoke = api.client.delete(f"{KEYS}/{new_prefix}", headers={CSRF_HEADER: api.csrf()})
    assert revoke.status_code == 204
    gone = api.client.delete(f"{KEYS}/{new_prefix}", headers={CSRF_HEADER: api.csrf()})
    assert gone.status_code == 404 and gone.json()["code"] == "api_key_not_found"
    actions = [a for (a,) in db_rows(api.settings, "SELECT action FROM audit")]
    assert {"api_key.created", "api_key.rotated", "api_key.revoked"} <= set(actions)
    audited = " ".join(str(r) for r in db_rows(api.settings, "SELECT * FROM audit"))
    assert value not in audited and rotated.json()["value"] not in audited


@pytest.mark.req("EF-USR-024")
def test_api_key_routes_refuse_bad_input_and_unknown_keys(api: AuthEnv) -> None:
    assert api.post(f"{KEYS}/zzzzzzzz/rotate", json={}).status_code == 422  # not a prefix
    assert api.post(f"{KEYS}/00000000/rotate", json={}).status_code == 404
    no_subject = api.post(KEYS, json={"scope": "request"})
    assert no_subject.status_code == 422 and no_subject.json()["reason"] == "subject_required"
    unknown = api.post(KEYS, json={"scope": "request", "subject": "nobody"})
    assert unknown.status_code == 404
    assert api.post(KEYS, json={"scope": "root"}).status_code == 422
    assert api.post(KEYS, json={"expires_days": 0}).status_code == 422
    _auth(api).profile_add("alice", PASSWORD, "member")
    for_alice = api.post(KEYS, json={"scope": "request", "subject": "alice", "name": "n"})
    assert for_alice.status_code == 201
    [row] = [k for k in api.client.get(KEYS).json()["items"] if k["subject"] == "alice"]
    assert row["owner"] == ADMIN
    assert api.post(KEYS, json={"scope": "admin", "subject": "alice"}).status_code == 422


@pytest.mark.req("EF-USR-003", "EF-USR-024")
def test_api_key_routes_are_the_admins_own_session(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], api: AuthEnv
) -> None:
    _auth(api).profile_add("alice", PASSWORD, "member")
    _auth(api).profile_add("kid", PASSWORD, "child", max_age_rating=10)
    key = _bearer_key(monkeypatch, capsys, api)
    assert api.client.post(KEYS, json={}, headers=key).status_code == 403
    assert api.client.post(f"{KEYS}/00000000/rotate", json={}, headers=key).status_code == 403
    assert api.client.delete(f"{KEYS}/00000000", headers=key).status_code == 403
    assert api.client.get(KEYS, headers=key).status_code == 403  # a key reads no list of keys
    for name in ("alice", "kid"):
        other = api.other_client("10.0.0.21")
        assert api.login(name, PASSWORD, client=other).status_code == 200
        assert other.get(KEYS).status_code == 403
        assert api.post(KEYS, json={}, client=other).status_code == 403
    anonymous = api.other_client("10.0.0.22")
    assert anonymous.get(KEYS).status_code == 401
    # no freshness: `keys.*` is MANAGES_CREDENTIALS, fresh only in the hardened profile
    api.clock.advance(timedelta(minutes=20))
    assert api.post(KEYS, json={"name": "late"}).status_code == 201


# --- shelves ------------------------------------------------------------------------------------


@pytest.mark.req("EF-SRC-009", "EF-EXP-015")
def test_shelf_purge_upstream_is_reserved_and_link_mode_is_the_admins(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    api: AuthEnv,
    calls: list[tuple[Any, ...]],
) -> None:
    _auth(api).profile_add("alice", PASSWORD, "member")
    purge, link = "/api/v1/shelves/s1/purge-upstream", "/api/v1/shelves/s1/link-mode"
    assert api.post(purge, json={"enabled": True}).json() == {"enabled": True}
    assert api.post(link, json={"link_mode": "hardlink"}).json() == {"link_mode": "hardlink"}
    assert api.post(link, json={"link_mode": "symlink"}).status_code == 422
    assert calls == [
        ("purge-upstream", "s1", True, "session"),
        ("link-mode", "s1", "hardlink", "session"),
    ]
    key = _bearer_key(monkeypatch, capsys, api)
    refused = api.client.post(purge, json={"enabled": True}, headers=key)
    assert refused.status_code == 403
    other = api.other_client("10.0.0.23")
    assert api.login("alice", PASSWORD, client=other).status_code == 200
    assert api.post(purge, json={"enabled": False}, client=other).status_code == 403
    assert api.post(link, json={"link_mode": "copy"}, client=other).status_code == 403
    assert len(calls) == 2  # nothing reached the service
    api.clock.advance(timedelta(minutes=20))
    stale = api.post(purge, json={"enabled": True})
    assert stale.status_code == 401
    assert stale.json()["type"] == "/api/v1/problems/reauth-required"
    assert api.post(link, json={"link_mode": "copy"}).status_code == 200  # not a deletion


@pytest.mark.req("EF-BIB-005")
def test_shelf_list_carries_the_settings_the_screen_changes(api: AuthEnv) -> None:
    made = api.post(
        "/api/v1/shelves", json={"name": "Lectures", "phrase": "Lectures", "max_age_rating": 13}
    )
    assert made.status_code in (200, 201)
    listed = api.client.get("/api/v1/shelves").json()
    [row] = [s for s in listed["items"] if s["name"] == "Lectures"]
    assert row["allowed_profiles"] == [] and row["skip_read_upgrades"] is True
    assert row["purge_upstream"] is False and row["link_mode"] == "copy"
    assert row["hold_until_rated"] is True  # on below 18+ (EF-EXP-050)


# --- import folder ------------------------------------------------------------------------------


def _seen(env: AuthEnv, path: str, state: str, reason: str | None = None) -> None:
    import sqlite3

    connection = sqlite3.connect(env.settings.database_path)
    try:
        connection.execute(
            "INSERT INTO import_entry (rel_path, size, mtime, state, reason, first_seen_at,"
            " decided_at) VALUES (?, 10, '2026-11-05 09:00:00', ?, ?, '2026-11-05 09:00:00',"
            " '2026-11-05 09:01:00')",
            (path, state, reason),
        )
        connection.commit()
    finally:
        connection.close()


@pytest.mark.req("EF-SRC-012")
def test_import_folder_lists_entries_with_a_readable_reason_and_scans_now(
    api: AuthEnv, calls: list[tuple[Any, ...]]
) -> None:
    _seen(api, "A%20book.cbz", "refused", "import.not_configured")
    _seen(api, "ok.cbz", "stored")
    _seen(api, "Petit%20trait\\xe9.epub", "removed")  # an accent, stored as its escape
    _seen(api, "\\suwayomi-tree\\x/y", "stored")  # another namespace: left out
    got = api.client.get("/api/v1/imports/folder", headers={"Accept-Language": "fr"})
    assert got.status_code == 200
    body = got.json()
    assert body["configured"] is True and body["truncated"] is False
    assert body["counts"] == {"refused": 1, "seen": 0, "stored": 1, "removed": 1}
    assert body["folder"]  # the screen says where the folder is
    assert "Petit traité.epub" in [e["path"] for e in body["entries"]]  # the name as written
    first = body["entries"][0]
    assert first["path"] == "A book.cbz" and first["state"] == "refused"
    assert first["reason"] == "import.not_configured" and first["message"]
    scan = api.post("/api/v1/imports/scan")
    assert scan.status_code == 202 and scan.json() == {"queued": True}
    assert calls == [("run-now", "import.scan")]


@pytest.mark.req("EF-SRC-012")
def test_import_scan_and_listing_say_when_no_folder_is_set(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    calls: list[tuple[Any, ...]] = []
    with auth_env(monkeypatch, settings, ops_services=_Ops(calls, folder=None)) as env:
        assert env.login(ADMIN).status_code == 200
        gone = env.client.get("/api/v1/imports/folder").json()
        assert gone["configured"] is False and gone["folder"] is None
        refused = env.post("/api/v1/imports/scan")
        assert refused.status_code >= 400 and refused.json()["code"] == "import.not_configured"
        assert calls == []


@pytest.mark.req("EF-SRC-012", "EF-USR-022")
def test_import_tree_is_reserved_and_dry_by_default(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    api: AuthEnv,
    calls: list[tuple[Any, ...]],
) -> None:
    _auth(api).profile_add("alice", PASSWORD, "member")
    done = api.post("/api/v1/imports/tree", json={"path": "/data/tree"})
    assert done.status_code == 200 and done.json()["dry_run"] is True
    assert done.json()["ready"] == ["a/b.cbz"]
    assert done.json()["waiting"][0]["code"] == "import.not_configured"
    assert (
        api.post("/api/v1/imports/tree", json={"path": "/t", "dry_run": False}).status_code == 200
    )
    assert calls == [("tree", "/data/tree", True), ("tree", "/t", False)]
    key = _bearer_key(monkeypatch, capsys, api)
    assert (
        api.client.post("/api/v1/imports/tree", json={"path": "/t"}, headers=key).status_code == 403
    )
    other = api.other_client("10.0.0.24")
    assert api.login("alice", PASSWORD, client=other).status_code == 200
    assert api.post("/api/v1/imports/tree", json={"path": "/t"}, client=other).status_code == 403
    assert other.get("/api/v1/imports/folder").status_code == 403
    assert api.post("/api/v1/imports/tree", json={"path": ""}).status_code == 422
    api.clock.advance(timedelta(minutes=20))
    assert api.post("/api/v1/imports/tree", json={"path": "/t"}).status_code == 401
    assert len(calls) == 2


# --- what waits for a name ----------------------------------------------------------------------


@pytest.mark.req("EF-EXP-032")
def test_to_name_route_is_the_admins_and_empty_on_a_new_library(api: AuthEnv) -> None:
    got = api.client.get("/api/v1/to-name")
    assert got.status_code == 200
    assert got.json() == {"languages": [], "language_count": 0, "names": [], "name_count": 0}
    _auth(api).profile_add("alice", PASSWORD, "member")
    other = api.other_client("10.0.0.25")
    assert api.login("alice", PASSWORD, client=other).status_code == 200
    assert other.get("/api/v1/to-name").status_code == 403
    assert api.other_client("10.0.0.26").get("/api/v1/to-name").status_code == 401


@pytest.mark.req("EF-SRC-012")
def test_scan_job_kind_is_the_one_of_the_scheduled_import() -> None:
    from shelfhold.import_jobs import IMPORT_KIND
    from shelfhold.ops.import_entries import SCAN_JOB_KIND

    assert SCAN_JOB_KIND == IMPORT_KIND
    assert SimpleNamespace(kind=SCAN_JOB_KIND).kind == "import.scan"
