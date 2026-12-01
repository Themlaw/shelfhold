"""A source that is switched off is neither well nor down, and a checklist step is done only for
a fact that is real: a row left by marking a library "family" is no source at work."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
import sqlalchemy as sa
from shelfhold_sdk.models import API_VERSION
from shelfhold_sdk.testing.fakes import FakeRangedConnectedService

from shelfhold.config import Settings
from shelfhold.infrastructure.db import create_db_engine
from shelfhold.plugin_host.registry import PluginCandidate, PluginOrigin, PluginRegistry
from tests.auth_env import auth_env
from tests.health_env import HEALTH_PATH, seed_units


def _start_with(active: list[str]) -> Any:
    raw = FakeRangedConnectedService().manifest.model_dump(mode="json")
    raw = {**raw, "api": API_VERSION}

    def start(*_a: object, **_k: object) -> tuple[PluginRegistry, list[Any]]:
        registry = PluginRegistry(active_keys=active)
        records = registry.load_all(
            [
                PluginCandidate(
                    k,
                    PluginOrigin.FIRST_PARTY,
                    lambda k=k: SimpleNamespace(manifest={**raw, "key": k}),
                )
                for k in ("gutenberg", "wikisource")
            ]
        )
        return registry, records

    return start


def _rows(settings: Settings, keys: list[str]) -> None:
    engine = create_db_engine(settings.database_path)
    try:
        with engine.begin() as connection:
            for key in keys:
                connection.execute(
                    sa.text(
                        "INSERT INTO source_config (plugin_id, health, settings, family_safe, "
                        "updated_at) VALUES (:p, :h, '{}', 1, '2026-11-01T00:00:00+00:00')"
                    ),
                    {"p": key, "h": json.dumps({})},
                )
    finally:
        engine.dispose()


@pytest.mark.req("EF-SRC-014")
def test_health_says_off_for_a_switched_off_source_and_the_step_stays_to_do(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    monkeypatch.setattr("shelfhold.main.start_plugins", _start_with([]))
    with auth_env(monkeypatch, settings) as api:
        assert api.login().status_code == 200
        _rows(settings, ["gutenberg", "wikisource"])
        page = api.client.get(HEALTH_PATH).json()
        assert {s["plugin_id"]: (s["state"], s["code"]) for s in page["sources"]} == {
            "gutenberg": ("off", None),
            "wikisource": ("off", None),
        }
        steps = {s["id"]: s for s in api.client.get("/api/v1/setup/steps").json()["steps"]}
        assert steps["sources"]["state"] == "todo"


@pytest.mark.req("EF-SRC-014")
def test_a_switched_on_source_is_well_and_makes_the_step_done(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    monkeypatch.setattr("shelfhold.main.start_plugins", _start_with(["gutenberg"]))
    with auth_env(monkeypatch, settings) as api:
        assert api.login().status_code == 200
        _rows(settings, ["gutenberg", "wikisource"])
        page = api.client.get(HEALTH_PATH).json()
        assert {s["plugin_id"]: s["state"] for s in page["sources"]} == {
            "gutenberg": "ok",
            "wikisource": "off",
        }
        steps = {s["id"]: s for s in api.client.get("/api/v1/setup/steps").json()["steps"]}
        assert steps["sources"]["state"] == "done"
        assert steps["sources"]["count"] == 1


@pytest.mark.req("EF-BIB-031")
def test_the_health_page_counts_what_the_library_holds(
    monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    with auth_env(monkeypatch, settings) as api:
        assert api.login().status_code == 200
        assert api.client.get(HEALTH_PATH).json()["irreplaceable"]["held_units"] == 0
        seed_units(settings)
        assert api.client.get(HEALTH_PATH).json()["irreplaceable"]["held_units"] == 4
