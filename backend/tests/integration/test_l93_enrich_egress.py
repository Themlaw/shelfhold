"""L93: the metadata providers, asked only when an administrator switched them on (EF-BIB-013,
ENF-SEC-003, ENF-LEG-005).

The enrichment of a new Edition runs by itself, in the background, with nobody watching: it must
not be the thing that opens the house to the internet. A fresh instance has no provider switched
on, so discovering a whole library asks nobody; an operator who wants the background enrichment
names the providers in `SHELFHOLD_METADATA_PROVIDERS`, and those, in the order of the genre, are
the only ones asked.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from shelfhold.config import Settings
from shelfhold.infrastructure.db import write_transaction
from shelfhold.ops import meta as meta_ops
from shelfhold.ops.meta import MetaOps
from tests.integration.test_schema_catalog import add_edition, add_work
from tests.l41_env import instance


def _edition(engine: Any) -> str:
    """One Edition of a manga, the genre the background enrichment asks AniList and MangaUpdates."""
    with write_transaction(engine) as connection:
        return add_edition(connection, add_work(connection))


def _record_asks(monkeypatch: pytest.MonkeyPatch, asked: list[str]) -> None:
    """`MetaOps._enrich` is the one place that opens a provider over the network (through
    `provider_fetcher.open_provider`): recording it is recording what leaves the house."""

    async def recording(
        self: MetaOps, service: Any, edition_id: str, key: str, title: str | None
    ) -> Any:
        asked.append(key)
        return SimpleNamespace(outcome="nothing")

    monkeypatch.setattr(meta_ops.MetaOps, "_enrich", recording)


@pytest.mark.req("EF-BIB-013", "ENF-SEC-003")
def test_a_new_instance_has_no_provider_switched_on() -> None:
    """By default nothing goes out: the list is empty, and nothing fills it by itself."""
    assert Settings.model_fields["metadata_providers"].default == ()
    assert Settings().metadata_providers == ()
    assert Settings(metadata_providers="anilist, mangaupdates").metadata_providers == (
        "anilist",
        "mangaupdates",
    )  # a comma-separated variable, as the other lists of the instance


@pytest.mark.req("EF-BIB-013", "ENF-SEC-003")
def test_a_new_instance_asks_no_provider(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """A fresh instance that discovers a series asks no provider: the enrichment job ends without
    a client ever being opened."""
    asked: list[str] = []
    _record_asks(monkeypatch, asked)
    with instance(settings, tmp_path) as inst:
        report = MetaOps(inst.comp).auto_enrich(_edition(inst.engine))
        assert report == {"outcome": "nothing", "provider": None, "tried": 0}
        assert asked == []


@pytest.mark.req("EF-BIB-013", "ENF-SEC-003")
def test_the_providers_the_administrator_switched_on_are_asked(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """What the administrator switched on is asked, in the order of the genre, and nothing else."""
    asked: list[str] = []
    _record_asks(monkeypatch, asked)
    switched = settings.model_copy(update={"metadata_providers": ("mangaupdates", "openlibrary")})
    with instance(switched, tmp_path) as inst:
        report = MetaOps(inst.comp).auto_enrich(_edition(inst.engine))
        assert report == {"outcome": "nothing", "provider": None, "tried": 1}
        assert asked == ["mangaupdates"]  # OpenLibrary is no provider of a manga


@pytest.mark.req("EF-BIB-013")
def test_a_name_that_is_not_a_provider_is_never_asked(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """An unknown name in the setting does not become a provider: the genre decides, then the
    administrator, never the other way round."""
    asked: list[str] = []
    _record_asks(monkeypatch, asked)
    switched = settings.model_copy(update={"metadata_providers": ("ani-list",)})
    with instance(switched, tmp_path) as inst:
        report = MetaOps(inst.comp).auto_enrich(_edition(inst.engine))
        assert report == {"outcome": "nothing", "provider": None, "tried": 0}
        assert asked == []
