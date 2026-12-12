"""L93: l'enrichissement se lance de lui-même à la création d'une Édition (EF-BIB-013).

Un cycle qui crée des séries les rend à la file : un travail de fond, en classe basse, une fois par
Édition, borné par cycle. Les fournisseurs suivent le genre (aniList puis MangaUpdates pour un
manga, par titre). La fiche de la série offre le même geste que `shelfhold meta enrich`.
"""

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.config import Settings
from shelfhold.jobs.kinds import traits_of
from shelfhold.ops.meta import MAX_ENRICH_PER_CYCLE, EnrichQueue, enrich_providers
from tests.follow_env import follow_bench
from tests.l51_env import Live, live

ENRICH = "metadata.enrich"


class _Pools:
    """La file vue par l'enfilage : le travail déjà actif pour une clé de dédoublonnage."""

    def __init__(self) -> None:
        self.submitted: list[dict[str, Any]] = []

    def submit(
        self, kind: str, *, dedupe_key: str, priority_class: str = "new", **_rest: Any
    ) -> Any:
        if any(job["dedupe_key"] == dedupe_key for job in self.submitted):
            return type("Created", (), {"created": False, "job_id": "x"})()
        self.submitted.append({"kind": kind, "dedupe_key": dedupe_key, "priority": priority_class})
        return type("Created", (), {"created": True, "job_id": str(len(self.submitted))})()


def _jobs(api: Live, kind: str = ENRICH) -> list[dict[str, Any]]:
    with api.env.inst.engine.connect() as connection:
        rows = connection.execute(
            sa.text("SELECT kind, priority_class, dedupe_key FROM job_view WHERE kind = :k"),
            {"k": kind},
        ).mappings()
        return [dict(row) for row in rows]


@pytest.mark.req("EF-BIB-013")
def test_a_cycle_hands_its_new_editions_to_enrichment_once() -> None:
    """Le cycle dit quelles Éditions il vient de créer ; l'enfilage en fait un travail de fond par
    Édition, une fois, et un second passage n'en refait pas."""
    with follow_bench(seeded=False, adult_shelf=True) as bench:
        report = bench.run()
        assert report.created == 2
        assert len(report.new_editions) == 2 and len(set(report.new_editions)) == 2

        pools = _Pools()
        queue = EnrichQueue(pools)  # type: ignore[arg-type]
        assert queue.queue(report.new_editions) == 2
        assert {job["kind"] for job in pools.submitted} == {ENRICH}
        assert {job["priority"] for job in pools.submitted} == {"backfill"}
        assert {job["dedupe_key"] for job in pools.submitted} == {
            f"{ENRICH}:{edition}" for edition in report.new_editions
        }
        assert queue.queue(report.new_editions) == 0  # déjà en file : rien de plus


@pytest.mark.req("EF-BIB-013", "EF-INT-018")
def test_enrichment_is_declared_as_a_background_job() -> None:
    """Personne n'attend ce travail : il est déclaré en fond, donc en classe basse."""
    assert traits_of(ENRICH).background is True
    assert traits_of(ENRICH).security_repair is False


@pytest.mark.req("EF-BIB-013")
def test_the_enrichment_of_a_cycle_is_bounded() -> None:
    """Un cycle qui découvre une bibliothèque entière n'en lance pas des centaines d'un coup."""
    pools = _Pools()
    queue = EnrichQueue(pools)  # type: ignore[arg-type]
    extra = 8
    editions = [f"01EDITION{number:017d}" for number in range(MAX_ENRICH_PER_CYCLE + extra)]
    assert queue.queue(editions) == MAX_ENRICH_PER_CYCLE
    assert len(pools.submitted) == MAX_ENRICH_PER_CYCLE  # le surplus attend le cycle suivant
    assert queue.queue(editions) == extra  # le cycle suivant prend la suite
    assert len(pools.submitted) == MAX_ENRICH_PER_CYCLE + extra


@pytest.mark.req("EF-BIB-013")
def test_the_providers_follow_the_genre() -> None:
    """Un manga se demande par titre à AniList puis MangaUpdates ; le reste à OpenLibrary."""
    assert enrich_providers("manga") == ("anilist", "mangaupdates")
    assert enrich_providers("book") == ("openlibrary",)
    assert enrich_providers("comic") == ("openlibrary",)


@pytest.mark.req("EF-BIB-013", "EF-SRC-029")
def test_the_sheet_offers_the_enrich_button_only_to_the_admin(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """La fiche offre « Compléter les infos » ; la route demande une session, son jeton CSRF et
    l'administrateur, et elle met le travail en file."""
    with live(monkeypatch, settings, tmp_path, chapters=()) as api:
        edition = str(api.series.edition_id)
        sheet = api.client.get(f"/api/v1/editions/{edition}/sheet")
        assert sheet.status_code == 200, sheet.text
        assert sheet.json()["can"]["enrich"] is True

        url = f"/api/v1/editions/{edition}/enrich"
        assert api.client.post(url).status_code == 403  # une session sans jeton CSRF
        anonymous = api.api.other_client("203.0.113.10")
        assert anonymous.post(url).status_code in (401, 403)
        assert _jobs(api) == []  # rien n'a été mis en file

        missing = api.api.post("/api/v1/editions/01NOSUCHEDITION00000000000/enrich")
        assert missing.status_code == 404
        done = api.api.post(url)
        assert done.status_code == 200, done.text
        body = done.json()
        assert body["queued"] is True and body["message"].strip()
        assert [job["dedupe_key"] for job in _jobs(api)] == [f"{ENRICH}:{edition}"]
        assert _jobs(api)[0]["priority_class"] == "backfill"
        again = api.api.post(url)  # une seconde demande ne fait pas un second travail
        assert again.status_code == 200 and again.json()["queued"] is False
        assert len(_jobs(api)) == 1
