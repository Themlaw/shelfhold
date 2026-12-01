"""The getting-started checklist (admin lot 4): the state of each step is read from the instance,
the administrator alone reads and sets aside, and a set-aside is only a way of showing a step."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.config import Settings
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import acquisition, export, platform
from shelfhold.ops import getting_started as gs
from tests.auth_env import AuthEnv, auth_env
from tests.health_env import add_profile, engine_of

STEPS = "/api/v1/setup/steps"


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> Iterator[AuthEnv]:
    with auth_env(monkeypatch, settings) as env:
        assert env.login().status_code == 200
        yield env


def states(api: AuthEnv) -> dict[str, str]:
    answer = api.client.get(STEPS)
    assert answer.status_code == 200, answer.text
    return {s["id"]: s["state"] for s in answer.json()["steps"]}


def csrf(api: AuthEnv, client: Any = None) -> dict[str, str]:
    return {"X-CSRF-Token": api.csrf(client)}


@pytest.mark.req("EF-UX-001")
def test_a_new_instance_has_the_account_and_everything_else_to_do(api: AuthEnv) -> None:
    found = states(api)
    assert found["account"] == "done"
    assert {found[k] for k in found if k != "account"} == {"todo"}
    body = api.client.get(STEPS).json()
    assert body["remaining"] == len(body["steps"]) - 1


@pytest.mark.req("EF-UX-001")
def test_each_step_follows_what_the_instance_holds(api: AuthEnv) -> None:
    engine = engine_of(api.settings)
    try:
        with write_transaction(engine) as connection:
            connection.execute(acquisition.source_config.insert().values(plugin_id="gutenberg"))
            connection.execute(
                export.shelf.insert().values(id=new_ulid(), name="Livres", phrase="p")
            )
            connection.execute(
                platform.backup_run.insert().values(
                    id=new_ulid(), started_at=_now(), finished_at=_now(), state="ok"
                )
            )
    finally:
        engine.dispose()
    add_profile(api, "kid", "child", 8)
    found = states(api)
    assert (found["shelves"], found["backup"], found["profiles"]) == (
        "done", "done", "done",
    )  # fmt: skip
    # a row alone is no source at work: this one is switched off (the sources are tested in
    # test_r2_admin_states)
    assert found["sources"] == "todo"
    assert found["readers"] == "todo" and found["devices"] == "todo"


def _now() -> Any:
    from datetime import UTC, datetime

    return datetime(2026, 11, 12, tzinfo=UTC)


@pytest.mark.req("EF-UX-001")
def test_a_step_can_be_set_aside_and_brought_back(api: AuthEnv) -> None:
    headers = csrf(api)
    before = api.client.get(STEPS).json()["remaining"]
    assert (
        api.client.put(f"{STEPS}/devices", json={"choice": "later"}, headers=headers).status_code
        == 204
    )
    assert states(api)["devices"] == "later"
    assert api.client.get(STEPS).json()["remaining"] == before - 1
    assert api.client.delete(f"{STEPS}/devices", headers=headers).status_code == 204
    assert states(api)["devices"] == "todo"


@pytest.mark.req("EF-UX-001")
def test_only_the_readers_can_say_that_one_reads_in_shelfhold(api: AuthEnv) -> None:
    headers = csrf(api)
    assert (
        api.client.put(f"{STEPS}/readers", json={"choice": "chosen"}, headers=headers).status_code
        == 204
    )
    assert states(api)["readers"] == "chosen"
    refused = api.client.put(f"{STEPS}/backup", json={"choice": "chosen"}, headers=headers)
    assert refused.status_code >= 400 and states(api)["backup"] == "todo"


@pytest.mark.req("EF-UX-001")
def test_the_account_and_unknown_steps_cannot_be_set_aside(api: AuthEnv) -> None:
    headers = csrf(api)
    for step in ("account", "nonsense"):
        answer = api.client.put(f"{STEPS}/{step}", json={"choice": "later"}, headers=headers)
        assert answer.status_code >= 400, step
    assert states(api)["account"] == "done"


@pytest.mark.req("EF-UX-001")
def test_a_member_and_a_child_are_refused_and_nothing_is_changed(api: AuthEnv) -> None:
    add_profile(api, "member", "member")
    add_profile(api, "kid", "child", 8)
    for number, name in enumerate(("member", "kid")):
        other = api.other_client(f"10.9.0.{number + 1}")
        assert api.login(name, client=other).status_code == 200
        assert other.get(STEPS).status_code == 403
        put = other.put(f"{STEPS}/devices", json={"choice": "later"}, headers=csrf(api, other))
        assert put.status_code == 403
    assert states(api)["devices"] == "todo"
    assert api.client.get(STEPS).status_code == 200


@pytest.mark.req("EF-UX-001")
def test_the_set_aside_is_one_row_that_the_core_does_not_read(api: AuthEnv) -> None:
    headers = csrf(api)
    api.client.put(f"{STEPS}/shelves", json={"choice": "later"}, headers=headers)
    engine = engine_of(api.settings)
    try:
        with engine.connect() as connection:
            value = connection.execute(
                sa.select(platform.app_setting.c.value).where(
                    platform.app_setting.c.key == gs.CHOICES_KEY
                )
            ).scalar_one()
    finally:
        engine.dispose()
    assert value == '{"shelves": "later"}'
