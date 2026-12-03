"""L6: the security and advanced screens (backup, keyring status, plugin install and removal,
periodic jobs, update check) are the CLI's own operations behind admin routes.

The backup runs and verifies as a job under a reserved action; no passphrase, path or key ever
leaves in an answer; a member, a child and an API key are refused where the CLI would not take
them either.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from shelfhold.config import Settings
from shelfhold.identity.public import RESERVED_ACTIONS
from shelfhold.ops.backup.jobs import manual_flags, manual_key, verify_key, verify_name
from tests.auth_env import PASSWORD, AuthEnv, auth_env, db_rows, run_cli
from tests.backup_env import PASSPHRASE, write_passphrase
from tests.integration.test_l09a_plugin_lifecycle import (
    DIST,
    KEY,
    URL,
    _expires,
    _install_row,
    _state_version,
    _wheel,
)
from tests.plugin_index_env import FakeFetcher, make_key

pytestmark = pytest.mark.req("EF-INT-015", "EF-SRC-017")


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> Iterator[AuthEnv]:
    with auth_env(monkeypatch, settings) as env:
        auth = env.app.state.auth_gate.auth  # type: ignore[attr-defined]
        auth.profile_add("member", PASSWORD, "member")
        assert env.login().status_code == 200
        yield env


@pytest.fixture
def configured_api(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> Iterator[AuthEnv]:
    settings = settings.model_copy(
        update={
            "backup_dir": tmp_path / "backups",
            "backup_passphrase_file": write_passphrase(tmp_path / "secrets" / "pass"),
        }
    )
    with auth_env(monkeypatch, settings) as env:
        assert env.login().status_code == 200
        yield env


@pytest.fixture
def phrase_only_api(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> Iterator[AuthEnv]:
    """A passphrase is given and no folder: nothing may be chosen for the admin."""
    settings = settings.model_copy(
        update={"backup_passphrase_file": write_passphrase(tmp_path / "secrets" / "pass")}
    )
    with auth_env(monkeypatch, settings) as env:
        env.app.state.auth_gate.auth.profile_add(  # type: ignore[attr-defined]
            "kid", PASSWORD, "child", max_age_rating=8
        )
        assert env.login().status_code == 200
        yield env


def _wait_for_run(env: AuthEnv) -> dict[str, Any]:
    deadline = time.monotonic() + 60
    body: dict[str, Any] = {}
    while time.monotonic() < deadline:
        body = env.client.get("/api/v1/backup").json()
        if body["runs"] and body["runs"][0]["state"] != "running":
            break
        time.sleep(0.3)
    return body


def _member(api: AuthEnv) -> Any:
    client = api.other_client("10.0.0.21")
    assert api.login("member", client=client).status_code == 200
    return client


def _key_headers(api: AuthEnv) -> dict[str, str]:
    auth = api.app.state.auth_gate.auth  # type: ignore[attr-defined]
    return {"Authorization": f"Bearer {auth.create_api_key(name='prog').value}"}


# -- the keys of the jobs ----------------------------------------------------------------------


def test_a_manual_backup_key_carries_the_two_flags_and_nothing_else() -> None:
    plain = manual_key(accept_colocated=False, with_manifests=False)
    both = manual_key(accept_colocated=True, with_manifests=True)
    assert manual_flags(plain) == (False, False)
    assert manual_flags(both) == (True, True)
    assert manual_flags("backup.run") == (False, False)  # the scheduled run has neither
    assert plain != manual_key(accept_colocated=False, with_manifests=False)  # one job each


def test_a_verify_key_carries_the_archive_name() -> None:
    name = "shelfhold-backup-20261108T014000Z.tar.age"
    assert verify_name(verify_key(name)) == name
    assert verify_name(verify_key(None)) is None
    assert verify_name("backup.run") is None


# -- the state of the backup -------------------------------------------------------------------


def test_the_backup_state_of_a_fresh_instance_says_nothing_is_set(api: AuthEnv) -> None:
    body = api.client.get("/api/v1/backup").json()
    assert body["dir_set"] is False and body["passphrase_set"] is False
    assert body["folder"] == "not_set"
    assert body["archives"] == [] and body["runs"] == []
    assert body["last_ok_at"] is None and body["running"] is False
    assert "backup_not_configured" in body["warnings"]


def test_the_backup_state_names_no_path_and_no_passphrase(
    configured_api: AuthEnv, tmp_path: Path
) -> None:
    response = configured_api.client.get("/api/v1/backup")
    assert response.status_code == 200
    body = response.json()
    assert body["dir_set"] and body["passphrase_set"] and body["passphrase_readable"]
    text = response.text
    assert PASSPHRASE not in text and str(tmp_path) not in text
    assert body["retention"] == 14


def test_a_member_is_refused_the_states_an_admin_key_may_read(api: AuthEnv) -> None:
    """The states are read like the other admin surfaces: an admin's key reads them (codes, no
    path, no secret), a member does not; running or checking stays the session's (below)."""
    for path in ("/api/v1/backup", "/api/v1/secrets/status", "/api/v1/schedule"):
        assert _member(api).get(path).status_code == 403, path
        keyed = api.other_client("10.0.0.22").get(path, headers=_key_headers(api))
        assert keyed.status_code == 200, path
        assert str(api.settings.data_dir) not in keyed.text


# -- run and verify: a job, a reserved action --------------------------------------------------


def test_run_and_verify_are_reserved_actions() -> None:
    assert "backup.run" in RESERVED_ACTIONS and "backup.verify" in RESERVED_ACTIONS
    assert "plugin.install" in RESERVED_ACTIONS and "plugin.remove" in RESERVED_ACTIONS


def test_a_backup_run_is_queued_and_ends_in_a_verified_archive(configured_api: AuthEnv) -> None:
    queued = configured_api.post("/api/v1/backup/run", json={})
    assert queued.status_code == 202, queued.text
    job_id = queued.json()["job_id"]
    assert queued.headers["Location"].endswith(job_id)
    deadline = time.monotonic() + 60
    body: dict[str, Any] = {}
    while time.monotonic() < deadline:
        body = configured_api.client.get("/api/v1/backup").json()
        if body["runs"] and body["runs"][0]["state"] != "running":
            break
        time.sleep(0.5)
    assert body["runs"][0]["state"] == "ok", body
    assert body["last_ok_at"] is not None and len(body["archives"]) == 1
    assert body["runs"][0]["file_name"] == body["archives"][0]
    assert PASSPHRASE not in str(body)


def test_the_result_of_a_backup_now_names_the_archive_its_size_and_its_date(
    configured_api: AuthEnv, tmp_path: Path
) -> None:
    """What the screen shows once the run is over: the name of the archive (never its path), its
    size and when it ended, the very ones the folder holds; no secret anywhere, in the answer or
    in the audit line of the act."""
    assert configured_api.post("/api/v1/backup/run", json={}).status_code == 202
    body = _wait_for_run(configured_api)
    run = body["runs"][0]
    assert run["state"] == "ok", body
    archive = tmp_path / "backups" / run["file_name"]
    assert run["size"] == archive.stat().st_size > 0
    assert run["finished_at"] and body["last_ok_at"] == run["finished_at"]
    assert "/" not in run["file_name"] and str(tmp_path) not in str(body)
    lines = db_rows(configured_api.settings, "SELECT action, target FROM audit")
    asked = [line for line in lines if line[0] == "backup.run"]
    assert len(asked) == 1  # the act is audited, once
    assert PASSPHRASE not in str(lines) and str(tmp_path) not in str(lines)


@pytest.mark.req("EF-INT-015", "ENF-SEC-010")
def test_a_child_is_refused_the_backup_and_it_leaves_no_trace(
    phrase_only_api: AuthEnv, tmp_path: Path
) -> None:
    kid = phrase_only_api.other_client("10.0.0.41")
    assert phrase_only_api.login("kid", client=kid).status_code == 200
    headers = {"X-CSRF-Token": kid.cookies.get("shelfhold_csrf") or "x"}
    for path in ("/api/v1/backup/run", "/api/v1/backup/verify"):
        assert kid.post(path, json={}, headers=headers).status_code == 403, path
    assert kid.get("/api/v1/backup").status_code == 403
    assert phrase_only_api.client.get("/api/v1/backup").json()["runs"] == []
    assert not [r for r in db_rows(phrase_only_api.settings, "SELECT action FROM audit")
                if r[0] == "backup.run"]  # fmt: skip


@pytest.mark.req("EF-INT-015")
def test_without_a_folder_the_run_says_which_setting_is_missing_and_picks_none(
    phrase_only_api: AuthEnv, tmp_path: Path
) -> None:
    state = phrase_only_api.client.get("/api/v1/backup").json()
    assert (state["dir_set"], state["passphrase_set"], state["folder"]) == (False, True, "not_set")
    # a passphrase and no folder is a half setting, whatever the environment: never "nothing set"
    assert "backup_incomplete" in state["warnings"]
    assert "backup_not_configured" not in state["warnings"]
    assert phrase_only_api.post("/api/v1/backup/run", json={}).status_code == 202
    run = _wait_for_run(phrase_only_api)["runs"][0]
    assert (run["state"], run["cause"], run["file_name"]) == ("failed", "destination_missing", None)
    # no folder was made or chosen anywhere: the data folder and the temp folder hold no archive
    assert not list(tmp_path.rglob("shelfhold-backup-*"))
    assert not list(phrase_only_api.settings.data_dir.rglob("shelfhold-backup-*"))


def test_a_backup_verify_keeps_its_outcome_for_the_screen(configured_api: AuthEnv) -> None:
    assert configured_api.post("/api/v1/backup/run", json={}).status_code == 202
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        state = configured_api.client.get("/api/v1/backup").json()
        if state["archives"]:
            break
        time.sleep(0.5)
    name = state["archives"][0]
    assert configured_api.post("/api/v1/backup/verify", json={"name": name}).status_code == 202
    deadline = time.monotonic() + 60
    verified = None
    while time.monotonic() < deadline and verified is None:
        verified = configured_api.client.get("/api/v1/backup").json()["last_verified"]
        time.sleep(0.5)
    assert verified is not None and verified["ok"] is True and verified["name"] == name
    assert verified["members"] and PASSPHRASE not in str(verified)


def test_a_run_with_nothing_configured_fails_with_its_cause(api: AuthEnv) -> None:
    assert api.post("/api/v1/backup/run", json={}).status_code == 202
    deadline = time.monotonic() + 30
    body: dict[str, Any] = {}
    while time.monotonic() < deadline:
        body = api.client.get("/api/v1/backup").json()
        if body["runs"] and body["runs"][0]["state"] != "running":
            break
        time.sleep(0.3)
    assert body["runs"][0]["state"] == "failed"
    assert body["runs"][0]["cause"] == "passphrase_missing"


def test_run_and_verify_refuse_a_member_a_key_and_a_stale_session(api: AuthEnv) -> None:
    other = api.other_client("10.0.0.23")
    keyed = api.other_client("10.0.0.24")
    for path in ("/api/v1/backup/run", "/api/v1/backup/verify"):
        member = _member(api)
        member_headers = {"X-CSRF-Token": member.cookies.get("shelfhold_csrf") or "x"}
        assert member.post(path, json={}, headers=member_headers).status_code == 403, path
        assert keyed.post(path, json={}, headers=_key_headers(api)).status_code == 403, path
        assert other.post(path, json={}).status_code in (401, 403), path
    # a stale session is asked to prove itself again
    api.clock.advance(timedelta(hours=1))
    assert api.post("/api/v1/backup/run", json={}).status_code == 401


def test_verify_takes_only_the_name_of_an_archive(configured_api: AuthEnv) -> None:
    for name in ("../../etc/passwd", "shelfhold-backup-x.tar.age", "a" * 200):
        assert configured_api.post("/api/v1/backup/verify", json={"name": name}).status_code == 422
    assert configured_api.post("/api/v1/backup/run", json={"path": "elsewhere"}).status_code == 422


# -- the keyring -------------------------------------------------------------------------------


def test_secrets_status_gives_codes_never_a_path(api: AuthEnv, settings: Settings) -> None:
    response = api.client.get("/api/v1/secrets/status")
    assert response.status_code == 200
    codes = {w["code"] for w in response.json()["warnings"]}
    assert "key_in_data" in codes and "never_exported" in codes
    assert str(settings.data_dir) not in response.text


# -- the periodic jobs -------------------------------------------------------------------------


def test_the_schedule_lists_the_periodic_jobs_and_run_makes_one_due(api: AuthEnv) -> None:
    items = api.client.get("/api/v1/schedule").json()["items"]
    kinds = {j["kind"] for j in items}
    assert "backup.run" in kinds
    assert api.post("/api/v1/jobs/run", json={"kind": "backup.run"}).status_code == 200
    due = {j["kind"]: j["next_due_at"] for j in api.client.get("/api/v1/schedule").json()["items"]}
    assert due["backup.run"] is not None
    refused = api.post("/api/v1/jobs/run", json={"kind": "no.such.kind"})
    assert refused.status_code in (404, 409, 422), refused.text
    assert api.post("/api/v1/jobs/run", json={}).status_code == 422


def test_run_a_job_is_the_admins_alone(api: AuthEnv) -> None:
    member = _member(api)
    headers = {"X-CSRF-Token": member.cookies.get("shelfhold_csrf") or "x"}
    assert (
        member.post("/api/v1/jobs/run", json={"kind": "backup.run"}, headers=headers).status_code
        == 403
    )


def test_run_the_backup_job_is_the_same_reserved_action_as_backup_run(api: AuthEnv) -> None:
    """No door around the fresh session: making the backup due through `jobs run` asks for it
    like `POST /backup/run`, while another periodic job does not."""
    kinds = [j["kind"] for j in api.client.get("/api/v1/schedule").json()["items"]]
    other = next(k for k in kinds if not k.startswith("backup."))
    api.clock.advance(timedelta(hours=1))
    stale = api.post("/api/v1/jobs/run", json={"kind": "backup.run"})
    assert stale.status_code == 401
    assert stale.json()["type"] == "/api/v1/problems/reauth-required"
    assert api.post("/api/v1/jobs/run", json={"kind": other}).status_code == 200


# -- the update --------------------------------------------------------------------------------


def test_update_check_makes_no_connection_without_an_address(api: AuthEnv) -> None:
    body = api.post("/api/v1/update/check").json()
    assert body["state"] == "off" and body["latest"] is None and body["newer"] is False
    assert body["current"]


def test_update_check_reads_the_address_when_one_is_given(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    from shelfhold.platform.update_check import UpdateStatus

    calls: list[str | None] = []

    async def fake(_fetcher: Any, url: str | None, *, current: str) -> UpdateStatus:
        calls.append(url)
        return UpdateStatus("ok", latest="99.0.0", newer=True)

    monkeypatch.setattr("shelfhold.ops.security.check_for_update", fake)
    settings = settings.model_copy(update={"update_check_url": "https://forge.example.org/v.json"})
    with auth_env(monkeypatch, settings) as env:
        assert env.login().status_code == 200
        body = env.post("/api/v1/update/check").json()
        member_refused = env.other_client("10.0.0.25")
    assert calls == ["https://forge.example.org/v.json"]
    assert body["state"] == "ok" and body["latest"] == "99.0.0" and body["newer"] is True
    assert member_refused.post("/api/v1/update/check").status_code in (401, 403)


# -- install and remove a plugin from a pinned signed index ------------------------------------


@pytest.fixture
def indexed(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> Iterator[tuple[AuthEnv, FakeFetcher]]:
    from tests.integration.test_l09a_plugin_lifecycle import _served

    signer = make_key()
    fetcher = FakeFetcher()
    wheel = _wheel(tmp_path, "1.0.0")
    _served(fetcher, signer, version=1, wheel=wheel, plugin_version="1.0.0")
    monkeypatch.setattr("shelfhold.main.index_fetcher", lambda _network: fetcher)
    with auth_env(monkeypatch, settings) as env:
        assert run_cli(monkeypatch, settings, "plugin", "index", "add", URL, "--pubkey",
                       signer.public_b64) == 0  # fmt: skip
        assert env.login().status_code == 200
        yield env, fetcher


def test_install_from_a_pinned_index_then_remove(indexed: tuple[AuthEnv, FakeFetcher]) -> None:
    api, _fetcher = indexed
    done = api.post("/api/v1/plugins/install", json={"index_url": URL, "key": KEY})
    assert done.status_code == 201, done.text
    body = done.json()
    assert body["plugin"]["name"] == DIST and body["plugin"]["status"] == "disabled"
    assert _state_version(api.settings) == "1.0.0"
    assert _install_row(api.settings)[0] == "1.0.0"
    audit = db_rows(api.settings, "SELECT action FROM audit WHERE action = 'plugin.install'")
    assert len(audit) == 1  # one line for the act (the gate writes none: the route does)
    removed = api.client.request(
        "DELETE", f"/api/v1/plugins/{DIST}", headers={"X-CSRF-Token": api.csrf()}
    )
    assert removed.status_code == 200, removed.text
    assert removed.json()["removed"] == DIST
    assert _state_version(api.settings) is None
    assert (
        len(db_rows(api.settings, "SELECT action FROM audit WHERE action = 'plugin.remove'")) == 1
    )


def test_install_refuses_an_index_that_was_never_pinned(
    indexed: tuple[AuthEnv, FakeFetcher],
) -> None:
    api, _fetcher = indexed
    refused = api.post(
        "/api/v1/plugins/install",
        json={"index_url": "https://other.example.org/i.json", "key": KEY},
    )
    assert refused.status_code == 404
    rows = db_rows(api.settings, "SELECT target FROM audit WHERE action = 'plugin.install_refused'")
    assert rows == [(f"{KEY}:not_found",)]
    assert _state_version(api.settings) is None


def test_install_refuses_a_key_the_index_does_not_list(
    indexed: tuple[AuthEnv, FakeFetcher],
) -> None:
    api, _fetcher = indexed
    refused = api.post("/api/v1/plugins/install", json={"index_url": URL, "key": "nothing-here"})
    assert refused.status_code == 422
    assert refused.json()["code"] == "plugin.install_refused"
    assert _state_version(api.settings) is None


def test_install_and_remove_refuse_a_member_a_key_and_unknown_plugins(
    indexed: tuple[AuthEnv, FakeFetcher],
) -> None:
    api, _fetcher = indexed
    keyed = api.other_client("10.0.0.26")
    body = {"index_url": URL, "key": KEY}
    assert (
        keyed.post("/api/v1/plugins/install", json=body, headers=_key_headers(api)).status_code
        == 403
    )
    assert _state_version(api.settings) is None
    gone = api.client.request(
        "DELETE", "/api/v1/plugins/never-installed", headers={"X-CSRF-Token": api.csrf()}
    )
    assert gone.status_code == 404
    assert api.post("/api/v1/plugins/install", json={"index_url": URL}).status_code == 422
    assert _expires()  # (the helper is shared with the lifecycle tests)


def test_install_and_remove_ask_a_stale_session_to_prove_itself(
    indexed: tuple[AuthEnv, FakeFetcher],
) -> None:
    api, _fetcher = indexed
    api.clock.advance(timedelta(hours=1))
    stale = api.post("/api/v1/plugins/install", json={"index_url": URL, "key": KEY})
    assert stale.status_code == 401
    assert _state_version(api.settings) is None  # nothing was placed on the disk
    gone = api.client.request(
        "DELETE", f"/api/v1/plugins/{DIST}", headers={"X-CSRF-Token": api.csrf()}
    )
    assert gone.status_code == 401
