"""L93: l'enrichissement se lance de lui-même à la création d'une Édition (EF-BIB-013).

Un cycle qui crée des séries les rend toutes à la file : un travail de fond, en classe basse, une
fois par Édition — la classe basse et les seaux des fournisseurs bornent le débit, pas un plafond
par cycle qui perdrait le reste. Les fournisseurs suivent le genre : la bande dessinée asiatique
(manga, manhwa, manhua, webtoon) se demande par titre à AniList puis MangaUpdates. La fiche de la
série offre le même geste que `shelfhold meta enrich`.
"""

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.config import Settings
from shelfhold.jobs.kinds import traits_of
from shelfhold.ops.meta import EnrichQueue, enrich_providers
from tests.follow_env import follow_bench
from tests.l51_env import Live, live
from tests.visibility_env import add_profile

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


class _SilentPools:
    """Une file qui ne dit rien de ce qu'elle fait (les bancs du projet répondent None)."""

    def __init__(self) -> None:
        self.kinds: list[str] = []

    def submit(self, kind: str, **_rest: Any) -> None:
        self.kinds.append(kind)


def _jobs(api: Live, kind: str = ENRICH) -> list[dict[str, Any]]:
    with api.env.inst.engine.connect() as connection:
        rows = connection.execute(
            sa.text(
                "SELECT id, kind, priority_class, dedupe_key, status FROM job_view WHERE kind = :k"
            ),
            {"k": kind},
        ).mappings()
        return [dict(row) for row in rows]


def _library(size: int) -> list[dict[str, Any]]:
    """Une bibliothèque de `size` séries à découvrir, sans chapitre."""
    return [
        {
            "id": 700 + number,
            "sourceId": "7001",
            "url": f"/series-{number:03d}",
            "title": f"Series {number:03d}",
            "inLibrary": True,
            "chapters": [],
        }
        for number in range(size)
    ]


@pytest.mark.req("EF-BIB-013")
def test_a_cycle_hands_every_new_edition_to_enrichment_once() -> None:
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


@pytest.mark.req("EF-BIB-013")
def test_a_cycle_that_creates_a_whole_library_enriches_every_series() -> None:
    """39 séries arrivées d'un coup : 39 travaux, et le cycle suivant n'en perd aucune."""
    with follow_bench(seeded=False, adult_shelf=True) as bench:
        bench.server.state["mangas"] = _library(39)
        report = bench.run()
        assert report.created == 39
        assert len(report.new_editions) == 39 and len(set(report.new_editions)) == 39

        pools = _Pools()
        assert EnrichQueue(pools).queue(report.new_editions) == 39
        assert len(pools.submitted) == 39  # aucun plafond par cycle ne perd le reste

        empty = bench.run()  # un cycle qui ne crée rien n'ajoute rien
        assert empty.created == 0 and empty.new_editions == []
        assert EnrichQueue(pools).queue(empty.new_editions) == 0
        assert len(pools.submitted) == 39


@pytest.mark.req("EF-BIB-013", "EF-INT-018")
def test_enrichment_is_declared_as_a_background_job() -> None:
    """Personne n'attend ce travail : il est déclaré en fond, donc en classe basse."""
    assert traits_of(ENRICH).background is True
    assert traits_of(ENRICH).security_repair is False


@pytest.mark.req("EF-BIB-013")
def test_a_queue_that_says_nothing_is_not_an_error() -> None:
    """Les bancs du projet répondent None à `submit` : le cycle ne s'arrête pas pour autant."""
    silent = _SilentPools()
    handed = EnrichQueue(silent).queue(["01EDITION0000000000000000", "01EDITION0000000000000001"])
    assert silent.kinds == [ENRICH, ENRICH]
    assert handed == 2  # une file muette : ses travaux sont quand même partis


@pytest.mark.req("EF-BIB-013")
def test_the_providers_follow_the_genre() -> None:
    """La bande dessinée asiatique se demande par titre à AniList puis MangaUpdates ; le reste à
    OpenLibrary, seul fournisseur qui répond par identifiant."""
    for kind in ("manga", "manhwa", "manhua", "webtoon"):
        assert enrich_providers(kind) == ("anilist", "mangaupdates"), kind
    for kind in ("book", "comic", "novel", "light_novel"):
        assert enrich_providers(kind) == ("openlibrary",), kind


@pytest.mark.req("EF-BIB-013")
def test_the_job_enriches_a_new_edition_by_its_title(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """Le gestionnaire du travail lit l'Édition de sa clé de dédoublonnage et interroge les
    fournisseurs de son genre ; le travail finit, hors ligne, sur un fournisseur qui ne répond pas
    — jamais sur une exception."""
    with live(monkeypatch, settings, tmp_path, chapters=()) as api:
        edition = str(api.series.edition_id)
        answer = api.api.post(f"/api/v1/editions/{edition}/enrich")
        assert answer.status_code == 200, answer.text
        assert answer.json()["queued"] is True
        jobs = _jobs(api)
        assert [job["dedupe_key"] for job in jobs] == [f"{ENRICH}:{edition}"]
        assert jobs[0]["priority_class"] == "backfill"  # en fond : personne ne l'attend
        # la file de l'instance le prend : hors ligne, un fournisseur qui ne répond pas n'échoue pas
        done = api.wait_job(str(jobs[0]["id"]))
        assert done["status"] == "succeeded", done
        assert done["error_code"] is None


@pytest.mark.req("EF-BIB-013", "EF-SRC-029")
def test_the_sheet_offers_the_enrich_button_only_to_the_admin(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """La route demande une session, son jeton CSRF et l'administrateur, et elle met le travail en
    file ; un membre et un enfant sont refusés."""
    with live(monkeypatch, settings, tmp_path, chapters=()) as api:
        edition = str(api.series.edition_id)
        url = f"/api/v1/editions/{edition}/enrich"
        assert api.client.post(url).status_code == 403  # une session sans jeton CSRF
        anonymous = api.api.other_client("203.0.113.10")
        assert anonymous.post(url).status_code in (401, 403)
        for name, role in (("membre", "member"), ("enfant", "child")):
            extra = {"max_age_rating": 10} if role == "child" else {}
            reader = add_profile(api.api, name, role, f"203.0.113.{20 + len(name)}", **extra)
            refused = reader.post(url, headers={"X-CSRF-Token": api.api.csrf(reader)})
            assert refused.status_code == 403, (name, refused.text)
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
