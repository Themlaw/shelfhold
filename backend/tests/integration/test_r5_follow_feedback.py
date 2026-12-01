"""Round 5 (EF-SRC-029, EF-UX-006): following a series wakes the follow cycle at once, and the
federated search says which of its results a follow request already holds."""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.acquisition.application.federated_search import FederatedEdition, FederatedGroup
from shelfhold.config import Settings
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import acquisition, platform
from shelfhold.ops import acquire as ops_acquire
from shelfhold.ops import follows as ops_follows
from tests.request_env import rig


@pytest.mark.req("EF-SRC-029")
def test_following_wakes_the_follow_cycle_at_once(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with rig(settings) as r:
        later = r.clock.now() + timedelta(minutes=14)
        with r.engine.begin() as connection:
            connection.execute(
                sa.insert(platform.schedule),
                [
                    {"id": new_ulid(), "job_kind": kind, "cron": "*/15 * * * *",
                     "next_due_at": later}
                    for kind in ("follow.cycle", "export.run")
                ],
            )  # fmt: skip
        comp = SimpleNamespace(engine=r.engine, clock=r.clock, settings=settings)
        ops = ops_follows.FollowOps(comp)  # type: ignore[arg-type]
        monkeypatch.setattr(ops_follows, "require_space", lambda *_a, **_k: None)

        monkeypatch.setattr(
            ops_follows.FollowOps, "_run", lambda self, work: SimpleNamespace(
                state="followed", sent=True
            ),
        )  # fmt: skip
        answer = ops.follow("suwayomi:1", "/alpha", requester_user_id=None)
        assert answer["state"] == "followed"
        with r.engine.connect() as connection:
            due = dict(
                connection.execute(
                    sa.select(platform.schedule.c.job_kind, platform.schedule.c.next_due_at)
                ).all()
            )
        assert due["follow.cycle"] == r.clock.now()  # asked for now, not in a quarter of an hour
        assert due["export.run"] == later  # nothing else is moved


@pytest.mark.req("EF-SRC-029", "EF-UX-006")
def test_the_search_knows_the_series_a_follow_request_holds(settings: Settings) -> None:
    with rig(settings) as r:
        with r.engine.begin() as connection:
            connection.execute(
                sa.insert(acquisition.follow_request).values(
                    id=new_ulid(), source_key="suwayomi:1", remote_id="/alpha", state="followed"
                )
            )
            connection.execute(
                sa.insert(acquisition.follow_request).values(
                    id=new_ulid(), source_key="suwayomi:1", remote_id="/gone", state="unfollowed"
                )
            )  # a series that was followed and left: it can be followed again
        held = FederatedEdition("suwayomi:1", "/alpha", "Alpha", "images")
        free = FederatedEdition("suwayomi:1", "/beta", "Beta", "images")
        gone = FederatedEdition("suwayomi:1", "/gone", "Gone", "images")
        page = SimpleNamespace(
            items=[
                FederatedGroup(
                    group_id="g1", title="Alpha", editions=(held, free, gone), external_ids=(),
                )
            ]
        )  # fmt: skip
        comp = SimpleNamespace(engine=r.engine, clock=r.clock)
        found = ops_acquire.AcquireOps(comp).followed_keys(page)  # type: ignore[arg-type]
        assert found == {("suwayomi:1", "/alpha")}
        empty = SimpleNamespace(items=[])
        assert ops_acquire.AcquireOps(comp).followed_keys(empty) == frozenset()  # type: ignore[arg-type]


@pytest.mark.req("EF-SRC-031")
def test_a_resolver_that_never_answers_ends_the_test_within_the_one_deadline(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The test of a Suwayomi address on a name that does not resolve: the name is looked up by the
    check of the address and by the opening of the fetcher, both of which wait for the resolver.
    The whole test is under one deadline and says nothing answered (never a 502 after twenty
    seconds); the look that outlives it writes nothing into the shared probe."""
    import threading
    import time

    from shelfhold.headless import admin as admin_module
    from shelfhold.headless.errors import SourceTimeout
    from tests.headless_env import FakeSuwayomiProbe, headless

    release = threading.Event()

    class SlowProbe(FakeSuwayomiProbe):
        def auth_mode(self, *, url: str, username: str | None, password: str | None) -> str:
            release.wait(30)  # the resolver of the fetcher, which nobody can interrupt
            self.roles_verified = False  # a late write: it must not reach the shared probe
            self.blocking_filters = ["late"]
            return "none"

    monkeypatch.setattr(admin_module, "SUWAYOMI_TEST_DEADLINE_S", 0.4)
    try:
        shared = SlowProbe()
        with headless(settings, suwayomi=shared) as env:
            started = time.monotonic()
            with pytest.raises(SourceTimeout):
                env.admin.source_test_suwayomi(url="http://suwayomi.lan:4567", secret=None)
            assert time.monotonic() - started < 5
            release.set()
            time.sleep(0.3)  # the abandoned look ends now, on its own copy
            assert shared.roles_verified is True and shared.blocking_filters == []
    finally:
        release.set()


@pytest.mark.req("EF-SRC-031")
def test_a_slow_resolver_of_the_address_check_is_under_the_same_deadline(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    import threading
    import time

    from shelfhold.headless import admin as admin_module
    from shelfhold.headless import urls
    from shelfhold.headless.errors import SourceTimeout
    from tests.headless_env import headless

    release = threading.Event()
    monkeypatch.setattr(urls, "_resolver", lambda: lambda _name: release.wait(30) and [])
    monkeypatch.setattr(admin_module, "SUWAYOMI_TEST_DEADLINE_S", 0.4)
    try:
        with headless(settings) as env:
            started = time.monotonic()
            with pytest.raises(SourceTimeout):
                env.admin.source_test_suwayomi(url="http://suwayomi.lan:4567", secret=None)
            assert time.monotonic() - started < 5
    finally:
        release.set()


@pytest.mark.req("EF-SRC-031")
def test_a_name_that_does_not_resolve_is_an_address_not_found() -> None:
    from shelfhold.infrastructure.fetcher.errors import DnsResolutionError
    from shelfhold.plugin_host.adapters.meta.suwayomi.probe import HttpSuwayomiProbe

    def refuse(_url: str) -> Any:
        raise DnsResolutionError("cannot resolve 'nowhere'")

    probe = HttpSuwayomiProbe(refuse)
    with pytest.raises(DnsResolutionError):
        probe.auth_mode(url="http://nowhere:4567", username=None, password=None)


@pytest.mark.req("EF-SRC-031")
def test_a_name_that_does_not_resolve_says_the_address_was_not_found(
    settings: Settings,
) -> None:
    from shelfhold.headless.errors import SourceAddressNotFound
    from shelfhold.infrastructure.fetcher import DnsResolutionError
    from tests.headless_env import FakeSuwayomiProbe, headless

    class NoSuchName(FakeSuwayomiProbe):
        def auth_mode(self, *, url: str, username: str | None, password: str | None) -> str:
            raise DnsResolutionError("cannot resolve")

    with headless(settings, suwayomi=NoSuchName()) as env, pytest.raises(SourceAddressNotFound):
        env.admin.source_test_suwayomi(url="http://suwayomi.lan:4567", secret=None)
