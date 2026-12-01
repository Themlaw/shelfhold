"""EF-SRC-005, EF-SRC-031: the federated search asks the Suwayomi the admin connected from the
screen, with the credentials of that connection, through the real link and the simulated server."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from shelfhold.config import Settings
from shelfhold.ops.acquire import AcquireOps
from shelfhold.ops.errors import CodedRefusal
from shelfhold.plugin_host.registry import PluginRegistry
from tests.fakes.suwayomi.server import BASE_URL, PASSWORD, USER
from tests.l41_env import instance


def _ops(inst: Any) -> AcquireOps:
    registry = PluginRegistry(active_keys=[])
    inst.comp.plugins = lambda: registry  # the server is "running": no plugin is switched on
    return AcquireOps(inst.comp)


@pytest.mark.req("EF-SRC-005", "EF-SRC-031")
def test_federated_search_asks_the_connected_suwayomi_with_its_credentials(
    settings: Settings, tmp_path: Path
) -> None:
    with instance(settings, tmp_path) as inst:
        inst.admin.source_add_suwayomi(url=BASE_URL, secret=f"{USER}:{PASSWORD}")
        ops = _ops(inst)
        for _ in range(2):  # a second ask opens a link of its own: none was closed under it
            page = ops.federated_search("alpha", owner="u")
            assert [(s.source_key, s.status) for s in page.searched_in] == [("suwayomi", "ok")]
            assert page.state == "results"
            assert page.items and "alpha" in page.items[0].title.casefold()
        assert inst.suwayomi.requests_to("graphql")
        assert all(
            r.headers.get("authorization", "").startswith("Basic ")
            for r in inst.suwayomi.requests_to("graphql")
        )


@pytest.mark.req("EF-SRC-005", "EF-SRC-031")
def test_without_credentials_a_protected_suwayomi_is_reported_with_its_real_code(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with instance(settings, tmp_path) as inst:
        inst.admin.source_add_suwayomi(url=BASE_URL, secret=f"{USER}:{PASSWORD}")
        monkeypatch.setattr(inst.comp, "_suwayomi_secret", lambda _connection: None)
        page = _ops(inst).federated_search("alpha", owner="u")
        report = page.searched_in[0]
        assert (report.source_key, report.status) == ("suwayomi", "error")
        assert report.code == "source.auth_required"
        assert page.items == []


@pytest.mark.req("EF-SRC-005")
def test_an_open_suwayomi_needs_no_credentials(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with instance(settings, tmp_path) as inst:
        inst.admin.source_add_suwayomi(url=BASE_URL, secret=f"{USER}:{PASSWORD}")
        inst.suwayomi.auth_mode = "none"
        monkeypatch.setattr(inst.comp, "_suwayomi_secret", lambda _connection: None)
        page = _ops(inst).federated_search("alpha", owner="u")
        assert [(s.source_key, s.status) for s in page.searched_in] == [("suwayomi", "ok")]


@pytest.mark.req("EF-SRC-005", "EF-SRC-031")
def test_a_hit_of_the_federated_search_carries_the_key_the_estimate_needs(
    settings: Settings, tmp_path: Path
) -> None:
    with instance(settings, tmp_path) as inst:
        inst.admin.source_add_suwayomi(url=BASE_URL, secret=f"{USER}:{PASSWORD}")
        ops = _ops(inst)
        page = ops.federated_search("alpha", owner="u")
        edition = page.items[0].editions[0]
        assert edition.source_key.startswith("suwayomi:")  # the series' own key, not the service's
        figures = ops.series_estimate(edition.source_key, edition.remote_id, "all")
        assert figures["units"] > 0


@pytest.mark.req("EF-SRC-005")
def test_a_key_without_upstream_source_is_an_invalid_key_not_a_removed_series(
    settings: Settings, tmp_path: Path
) -> None:
    with instance(settings, tmp_path) as inst:
        inst.admin.source_add_suwayomi(url=BASE_URL, secret=f"{USER}:{PASSWORD}")
        ops = _ops(inst)
        edition = ops.federated_search("alpha", owner="u").items[0].editions[0]
        with pytest.raises(CodedRefusal) as refused:
            ops.series_estimate("suwayomi", edition.remote_id, "all")
        assert refused.value.code != "source.content_removed"
