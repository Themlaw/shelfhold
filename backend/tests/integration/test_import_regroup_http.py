"""`POST /api/v1/imports/regroup` (EF-BIB-025): the reserved action, through the real application
with real sessions, CSRF and keys: an admin with a fresh session plans and applies; a member, a
child, a key, a stale session are refused, and nothing is read before the refusal."""

# ruff: noqa: F811  (the fixtures `api` and `world` are those of the child-surface suite)
from datetime import timedelta
from typing import Any

import pytest

from tests.auth_env import CSRF_HEADER
from tests.integration.test_child_surfaces import (  # noqa: F401  (fixtures)
    World,
    api,
    world,
)
from tests.integration.test_m4_l26_tachibk import _key_headers
from tests.visibility_env import add_profile

URL = "/api/v1/imports/regroup"


def _post(world: World, client: Any, body: dict[str, Any] | None = None) -> Any:
    return client.post(URL, json=body or {}, headers={CSRF_HEADER: world.env.csrf(client)})


@pytest.mark.req("EF-BIB-025")
def test_an_admin_plans_then_applies(world: World) -> None:
    planned = _post(world, world.env.client)
    assert planned.status_code == 200, planned.text
    body = planned.json()
    assert body["applied"] is False and body["groups"] == [] and body["merged_works"] == 0
    applied = _post(world, world.env.client, {"apply": True, "budget_s": 5})
    assert applied.status_code == 200, applied.text
    assert applied.json()["applied"] is True and applied.json()["remaining"] == 0


@pytest.mark.req("EF-BIB-025")
def test_the_budget_is_bounded(world: World) -> None:
    for budget in (0, -1, 121):
        answer = _post(world, world.env.client, {"apply": True, "budget_s": budget})
        assert answer.status_code == 422


@pytest.mark.req("EF-BIB-025")
def test_a_member_a_child_a_key_and_a_stale_session_are_refused(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    ann = add_profile(world.env, "ann", "member", "10.0.0.11")
    ran: list[bool] = []
    monkeypatch.setattr(
        "shelfhold.ops.import_folder.ImportOps.regroup", lambda *_a, **_k: ran.append(True)
    )
    for client in (ann, world.kid):
        for body in ({}, {"apply": True}):
            answer = _post(world, client, body)
            assert answer.status_code == 403
            assert answer.json()["code"] == "forbidden"
    other = world.env.other_client("10.0.0.9")
    for flags in ({"read_only": True}, {}):
        headers = _key_headers(world, "admin", **flags)
        answer = other.post(URL, json={"apply": True}, headers=headers)
        assert answer.status_code in {401, 403}
        assert answer.json()["code"] in {"credential_not_allowed", "forbidden"}
    world.env.clock.advance(timedelta(minutes=20))
    stale = _post(world, world.env.client, {"apply": True})
    assert stale.status_code == 401 and stale.json()["code"] == "reauth_required"
    assert ran == []
