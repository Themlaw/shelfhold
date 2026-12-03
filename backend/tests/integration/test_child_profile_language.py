"""1.0.1: the interface language of a child profile is set by a parent (ENF-I18N-001, EF-USR-006).

A child keeps the choice of her theme but not of her language: her request naming a language is
refused (`tests/integration/test_child_surfaces.py`). An admin sets it from the profile management
(`PUT /api/v1/profiles/{id}/language`, a reserved action, audited), and the command line does the
same through the same service.
"""

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest

from shelfhold.config import Settings
from shelfhold.identity.public import LocalAuth, ProfileError
from tests.auth_env import ADMIN, CSRF_HEADER, PASSWORD, AuthEnv, auth_env, db_rows, run_cli

PROFILES = "/api/v1/profiles"
PREFERENCES = "/api/v1/me/preferences"

pytestmark = pytest.mark.req("ENF-I18N-001", "EF-USR-006")


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> Iterator[AuthEnv]:
    with auth_env(monkeypatch, settings) as env:
        assert env.login(ADMIN).status_code == 200
        yield env


def _auth(env: AuthEnv) -> LocalAuth:
    return env.app.state.auth_gate.auth  # type: ignore[attr-defined,no-any-return]


def _add(env: AuthEnv, username: str, role: str, **kwargs: Any) -> str:
    return _auth(env).profile_add(username, PASSWORD, role, **kwargs)


def _put(env: AuthEnv, profile_id: str, body: Any, client: Any = None) -> Any:
    client = client or env.client
    return client.put(
        f"{PROFILES}/{profile_id}/language", json=body, headers={CSRF_HEADER: env.csrf(client)}
    )


def _locale(env: AuthEnv, username: str) -> object:
    return db_rows(env.settings, 'SELECT locale FROM "user" WHERE username = ?', username)[0][0]


def _audit(env: AuthEnv) -> list[str]:
    rows = db_rows(
        env.settings,
        "SELECT target FROM audit WHERE action = 'profile.language_set' ORDER BY id",
    )
    return [str(r[0]) for r in rows]


def test_an_admin_sets_the_language_of_a_child_and_only_that(api: AuthEnv) -> None:
    kid = _add(api, "kid", "child", max_age_rating=8)
    before = {p["id"]: p for p in api.client.get(PROFILES).json()["items"]}[kid]
    assert before["language"] == "fr"
    answer = _put(api, kid, {"language": "en"})
    assert answer.status_code == 200, answer.text
    assert answer.json() == {"profile_id": kid, "language": "en"}
    after = {p["id"]: p for p in api.client.get(PROFILES).json()["items"]}[kid]
    assert after == {**before, "language": "en"}  # the ceiling, the rights: nothing else moved
    assert _locale(api, "kid") == "en" and _locale(api, ADMIN) == "fr"
    # the child's own screens now speak it
    kid_client = api.other_client("10.0.0.31")
    assert api.login("kid", client=kid_client).status_code == 200
    assert kid_client.get(PREFERENCES).json()["language"] == "en"


def test_the_change_is_audited_once_and_names_no_text(api: AuthEnv) -> None:
    kid = _add(api, "kid", "child", max_age_rating=8)
    assert _put(api, kid, {"language": "en"}).status_code == 200
    assert _put(api, kid, {"language": "en"}).status_code == 200  # unchanged: no second line
    assert _put(api, kid, {"language": "fr"}).status_code == 200
    assert _audit(api) == [f"{kid}|fr>en", f"{kid}|en>fr"]


def test_what_is_not_a_child_or_not_a_language_is_refused(api: AuthEnv) -> None:
    mum = _add(api, "mum", "member")
    kid = _add(api, "kid", "child", max_age_rating=8)
    adult = _put(api, mum, {"language": "en"})
    assert (adult.status_code, adult.json()["reason"]) == (422, "language_only_for_child")
    assert (
        _put(api, api.client.get("/api/v1/me").json()["id"], {"language": "en"}).status_code == 422
    )
    assert _put(api, "01HZZZZZZZZZZZZZZZZZZZZZZZ", {"language": "en"}).status_code == 404
    for body in ({"language": "de"}, {"language": None}, {}, {"language": "en", "x": 1}):
        assert _put(api, kid, body).status_code == 422, body
    assert _locale(api, "mum") == "fr" and _locale(api, "kid") == "fr"
    assert _audit(api) == []


def test_a_member_a_child_a_key_and_a_stale_session_cannot_do_it(api: AuthEnv) -> None:
    _add(api, "mum", "member")
    kid = _add(api, "kid", "child", max_age_rating=8)
    mum = api.other_client("10.0.0.32")
    assert api.login("mum", client=mum).status_code == 200
    assert _put(api, kid, {"language": "en"}, mum).status_code == 403
    mine = api.other_client("10.0.0.33")
    assert api.login("kid", client=mine).status_code == 200
    assert _put(api, kid, {"language": "en"}, mine).status_code == 403
    key = _auth(api).create_api_key(name="prog").value
    keyed = api.other_client("10.0.0.34")
    assert keyed.put(
        f"{PROFILES}/{kid}/language", json={"language": "en"},
        headers={"Authorization": f"Bearer {key}"},
    ).status_code == 403  # fmt: skip
    assert api.other_client("10.0.0.35").put(
        f"{PROFILES}/{kid}/language", json={"language": "en"}
    ).status_code in (401, 403)
    api.clock.advance(timedelta(hours=1))
    stale = _put(api, kid, {"language": "en"})
    assert (stale.status_code, stale.json()["code"]) == (401, "reauth_required")
    assert _locale(api, "kid") == "fr" and _audit(api) == []


def test_the_service_refuses_what_the_route_refuses(api: AuthEnv) -> None:
    mum = _add(api, "mum", "member")
    with pytest.raises(ProfileError) as adult:
        _auth(api).profile_set_language(mum, "en")
    assert adult.value.code == "language_only_for_child"
    kid = _add(api, "kid", "child", max_age_rating=8)
    with pytest.raises(ProfileError) as bad:
        _auth(api).profile_set_language(kid, "de")
    assert bad.value.code == "invalid_language"
    with pytest.raises(ProfileError) as unknown:
        _auth(api).profile_set_language("01HZZZZZZZZZZZZZZZZZZZZZZZ", "en")
    assert unknown.value.code == "not_found"


def test_the_command_line_sets_it_through_the_same_service(
    monkeypatch: pytest.MonkeyPatch, api: AuthEnv, capsys: pytest.CaptureFixture[str]
) -> None:
    _add(api, "kid", "child", max_age_rating=8)
    _add(api, "mum", "member")
    s = api.settings
    assert run_cli(monkeypatch, s, "profile", "set", "kid", "--language", "en") == 0
    assert _locale(api, "kid") == "en"
    assert run_cli(monkeypatch, s, "profile", "set", "mum", "--language", "en") == 1
    assert _locale(api, "mum") == "fr"
    # nothing is applied by halves: the language refused, the role stays
    assert (
        run_cli(monkeypatch, s, "profile", "set", "mum", "--role", "admin", "--language", "en") == 1
    )
    assert db_rows(s, 'SELECT role FROM "user" WHERE username = ?', "mum")[0][0] == "member"
    with pytest.raises(SystemExit):  # a language that does not ship
        run_cli(monkeypatch, s, "profile", "set", "kid", "--language", "de")
    assert len(_audit(api)) == 1
    capsys.readouterr()
