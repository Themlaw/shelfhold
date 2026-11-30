"""EF-SRC-005, EF-UX-011: a Suwayomi added from the screen is searched, with nothing to switch on.

The sources page said the connected service answered while the search said "no source is switched
on": the search read the list of the plugins that were switched on (`active_sources`), which the
connected service is not in. It is searched as soon as its address is set; a missing one is
searched by no one.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.ops.acquire import AcquireOps
from shelfhold.plugin_host.registry import PluginRegistry
from tests.federated_env import FakeSource, hit


class _Fetcher:
    closed = 0

    async def aclose(self) -> None:
        _Fetcher.closed += 1


def _ops(link: Any, registry: PluginRegistry) -> AcquireOps:
    comp = SimpleNamespace(
        plugins=lambda: registry,
        suwayomi=lambda: link,
        run=asyncio.run,
        clock=SimpleNamespace(now=lambda: datetime.now(UTC)),
        bus=None,
        engine=sa.create_engine("sqlite://"),
        settings=SimpleNamespace(data_dir=Path("/nonexistent"), received_cbz_max_bytes=1),
        source_fetchers=lambda: None,
    )
    return AcquireOps(comp)  # type: ignore[arg-type]


@pytest.mark.req("EF-SRC-005", "EF-UX-011")
def test_a_connected_suwayomi_is_searched_though_no_plugin_is_switched_on() -> None:
    service = FakeSource(
        "suwayomi", name="Suwayomi", kinds=("file",),
        pages=[[hit("a1", "Series Alpha")], [hit("a2", "Alpha Two")]],
    )  # fmt: skip
    link = SimpleNamespace(service=service, fetcher=_Fetcher(), guarded=_Fetcher(), url="x")
    ops = _ops(link, PluginRegistry(active_keys=[]))
    page = ops.federated_search("alpha", owner="u")
    assert page.state == "results"
    assert [r.source_key for r in page.searched_in] == ["suwayomi"]
    assert [g.title for g in page.items] == ["Series Alpha"] and page.next_cursor is not None
    assert service.calls == [("alpha", None)]
    # the next page is asked again: the link is opened anew, never one whose fetcher was closed
    again = ops.federated_search("alpha", owner="u", cursor=page.next_cursor)
    assert [g.title for g in again.items] == ["Alpha Two"]


@pytest.mark.req("EF-UX-011")
def test_without_a_connected_suwayomi_the_honest_empty_state_stays() -> None:
    page = _ops(None, PluginRegistry(active_keys=[])).federated_search("alpha", owner="u")
    assert page.state == "no_sources" and page.searched_in == []
