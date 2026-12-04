"""The simulated Kavita signs in by Auth Key and lists its users, as Kavita does (EF-UX-001).

Shelfhold's connection by key posts `{"username": "", "password": "", "apiKey": ...}` to
`/api/Account/login`, then asks the administrator's `GET /api/Users` with the token it got. A
fake that cannot do either made every screen test of that way in fail on a refusal that was the
fake's own.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tests.fakes.kavita import API_KEY, BASE_URL, FakeKavita

pytestmark = pytest.mark.req("EF-UX-001")

SERVE = Path(__file__).resolve().parents[3] / "e2e" / "fakes" / "kavita" / "serve.py"


def _call(fake: FakeKavita, method: str, path: str, **kwargs: Any) -> httpx2.Response:
    return fake.handle(httpx2.Request(method, f"{BASE_URL}{path}", **kwargs))


def _key(key: str) -> dict[str, str]:
    return {"username": "", "password": "", "apiKey": key}


def test_both_fakes_answer_400_to_a_key_alone_as_kavita_does() -> None:
    """Kavita's login DTO requires `username` and `password`: the key alone is a validation
    error (400) before the key is read. A fake that took it hid a refusal of every real key."""
    assert (
        _call(FakeKavita(), "POST", "/api/Account/login", json={"apiKey": API_KEY}).status_code
        == 400
    )
    spec = importlib.util.spec_from_file_location("kavita_serve_400", SERVE)
    assert spec is not None and spec.loader is not None
    served = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(served)
    alone = served.handle(
        "POST", "/api/Account/login", {}, json.dumps({"apiKey": API_KEY}).encode()
    )
    assert alone[0] == 400


def test_in_process_fake_signs_in_by_key_and_lists_users_for_an_admin_key() -> None:
    fake = FakeKavita()
    login = _call(fake, "POST", "/api/Account/login", json=_key(API_KEY))
    assert login.status_code == 200 and login.json()["username"] == "admin"
    token = login.json()["token"]
    users = _call(fake, "GET", "/api/Users", headers={"Authorization": f"Bearer {token}"})
    assert users.status_code == 200 and isinstance(users.json(), list)


def test_in_process_fake_refuses_an_unknown_key_and_a_members_key_is_no_admin() -> None:
    fake = FakeKavita()
    assert _call(fake, "POST", "/api/Account/login", json=_key("nope")).status_code == 401
    member = fake.add_member_key("lou")
    token = _call(fake, "POST", "/api/Account/login", json=_key(member)).json()["token"]
    users = _call(fake, "GET", "/api/Users", headers={"Authorization": f"Bearer {token}"})
    assert users.status_code == 403


def test_http_fake_of_the_end_to_end_run_does_the_same() -> None:
    spec = importlib.util.spec_from_file_location("kavita_serve_under_test", SERVE)
    assert spec is not None and spec.loader is not None
    served = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(served)
    bad = served.handle("POST", "/api/Account/login", {}, json.dumps(_key("nope")).encode())
    assert bad[0] == 401
    ok = served.handle("POST", "/api/Account/login", {}, json.dumps(_key(API_KEY)).encode())
    assert ok[0] == 200
    token = json.loads(ok[2])["token"]
    assert served.handle("GET", "/api/Users", {}, b"")[0] == 401
    users = served.handle("GET", "/api/Users", {"authorization": f"Bearer {token}"}, b"")
    assert users[0] == 200 and isinstance(json.loads(users[2]), list)
