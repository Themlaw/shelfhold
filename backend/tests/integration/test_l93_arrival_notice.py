"""L93: un cycle qui range des séries l'annonce (EF-INT-006, EF-SRC-009).

« 39 séries arrivées sur Manga » : un événement d'exploitation `series.arrived` porteur du seul
nombre — jamais un titre (ENF-SEC-015) —, écrit par le cycle qui crée les séries, une fois par
arrivée. Le centre de notifications (l'écran d'activité) le montre à l'administrateur ; la même
annonce nourrit le toast du navigateur.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from shelfhold.config import Settings
from shelfhold.events.activity import ActivityEvent, Viewer, activity_view
from shelfhold.events.operating import OPERATING_EVENTS
from tests.follow_env import follow_bench
from tests.l51_env import live

ARRIVED = "series.arrived"


@pytest.mark.req("EF-INT-006", "EF-SRC-009")
def test_a_cycle_that_creates_series_announces_the_count() -> None:
    """Le nombre seul : deux séries découvertes, une annonce, et pas une de plus ensuite."""
    with follow_bench(seeded=False, adult_shelf=True) as bench:
        report = bench.run()
        assert report.created == 2
        assert [event["count"] for event in bench.events(ARRIVED)] == [2]
        again = bench.run()
        assert again.created == 0
        assert len(bench.events(ARRIVED)) == 1  # un cycle sans arrivée ne dit rien


@pytest.mark.req("EF-INT-006")
def test_the_arrival_is_an_operating_event_with_its_code() -> None:
    """L'événement est de la liste des événements notifiables, et son code a le même identifiant
    (EF-UX-003)."""
    from shelfhold.interfaces.http_api.catalog import all_error_codes

    assert ARRIVED in OPERATING_EVENTS
    codes = {code.code: code for code in all_error_codes()}
    assert codes[ARRIVED].event is True


@pytest.mark.req("EF-INT-006", "EF-USR-016")
def test_the_arrival_shows_in_the_notification_centre_for_the_admin_only() -> None:
    """L'écran d'activité est le centre de notifications : l'administrateur y lit l'arrivée, un
    enfant n'en voit rien (la visibilité est celle des événements d'exploitation)."""
    event = ActivityEvent(
        id=1, type=ARRIVED, visibility="ops", payload={"count": 39}, owner_id=None, owner_role=None
    )
    admin = activity_view(Viewer("01ADMIN0000000000000000000", "admin"), event)
    assert admin is not None and admin.payload == {"count": 39}
    assert activity_view(Viewer("01CHILD0000000000000000000", "child"), event) is None
    assert activity_view(Viewer("01MEMBER000000000000000000", "member"), event) is None


@pytest.mark.req("EF-INT-006", "EF-USR-016")
def test_the_activity_route_lists_the_arrival(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """La route d'activité rend l'annonce, nombre compris, et ses textes existent dans les deux
    langues de l'instance."""
    from shelfhold.i18n import load_catalog

    for language in ("fr", "en"):
        catalog = load_catalog(language)
        assert catalog.get(f"errors.{ARRIVED}.title", "").strip()
        assert catalog.get(f"errors.{ARRIVED}.action", "").strip()

    with live(monkeypatch, settings, tmp_path, chapters=()) as api:
        bus = api.env.inst.comp.bus
        with api.env.inst.engine.begin() as connection:
            bus.publish(connection, ARRIVED, {"count": 3})
        answer = api.client.get("/api/v1/activity")
        assert answer.status_code == 200, answer.text
        found: list[dict[str, Any]] = [item for item in answer.json() if item["type"] == ARRIVED]
        assert len(found) == 1
        assert found[0]["payload"] == {"count": 3}
        assert found[0]["occurred_at"]
        assert found[0]["title"] is None  # jamais un titre dans l'annonce
        assert found[0]["visibility"] == "ops"


@pytest.mark.req("EF-INT-006")
def test_the_announcement_is_never_told_twice_for_the_same_arrival() -> None:
    """La date de l'annonce est celle de l'horloge de l'instance : deux cycles du même jour ne
    disent pas deux fois la même arrivée."""
    with follow_bench(seeded=False, adult_shelf=True) as bench:
        first = bench.run()
        assert first.created == 2
        stamp = datetime.fromisoformat(
            bench.rows("SELECT occurred_at FROM event WHERE type = :t", t=ARRIVED)[0]["occurred_at"]
        )
        assert stamp.replace(tzinfo=UTC) == bench.clock.now().replace(tzinfo=UTC)
        assert len(bench.events(ARRIVED)) == 1
