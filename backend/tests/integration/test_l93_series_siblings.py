"""L93: des séries sœurs proposées en une sélection, jamais fusionnées (EF-BIB-017, EF-BIB-004).

Cinq « Rascal Does Not Dream of … » sont un groupe au long préfixe commun : l'écran des sélections
propose « Regrouper ces 5 séries », qui crée une sélection nommée sur ces cinq Œuvres. Rien n'est
automatique, et deux titres courts qui partagent un mot ne font pas un groupe.
"""

from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.catalog.domain.selection_query import QueryRefusedError, parse_query
from shelfhold.config import Settings
from shelfhold.infrastructure.schema import catalog
from tests.l51_env import Live, live

SIBLINGS = (
    "Rascal Does Not Dream of Bunny Girl Senpai",
    "Rascal Does Not Dream of a Dreaming Girl",
    "Rascal Does Not Dream of a Sister Home Alone",
    "Rascal Does Not Dream of a Knapsack Kid",
    "Rascal Does Not Dream of Santa Claus",
)
SHORT = ("One Piece", "One Punch Man")


def _seed(env: Any, series: Any) -> None:
    for title in (*SIBLINGS, *SHORT):
        env.new_series(title=title)


def _groups(api: Live) -> list[dict[str, Any]]:
    answer = api.client.get("/api/v1/selections/suggestions")
    assert answer.status_code == 200, answer.text
    return answer.json()["groups"]


def _works(api: Live, **query: Any) -> dict[str, Any]:
    answer = api.client.get("/api/v1/works", params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


@pytest.mark.req("EF-BIB-017")
def test_five_siblings_are_proposed_as_one_group(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """Le groupe des cinq, son préfixe lisible, et aucune proposition pour deux titres courts."""
    with live(monkeypatch, settings, tmp_path, chapters=(), seed=_seed) as api:
        groups = _groups(api)
        assert len(groups) == 1
        group = groups[0]
        assert group["label"] == "Rascal Does Not Dream of"
        assert sorted(member["title"] for member in group["series"]) == sorted(SIBLINGS)
        assert len({member["work_id"] for member in group["series"]}) == 5


@pytest.mark.req("EF-BIB-017", "EF-BIB-004")
def test_two_short_titles_are_not_a_group(monkeypatch: pytest.MonkeyPatch) -> None:
    """Deux titres courts qui partagent un mot ne sont pas des séries sœurs, et trois titres qui ne
    partagent qu'un mot non plus : jamais de faux positif, jamais de fusion."""
    from shelfhold.catalog.domain.siblings import sibling_groups

    assert sibling_groups([(i, t) for i, t in enumerate(SHORT)]) == []
    short_prefix = [("1", "Berserk"), ("2", "Berserk Max"), ("3", "Berserk Deluxe")]
    assert sibling_groups(short_prefix) == []
    # un préfixe long sur deux titres seulement ne suffit pas non plus
    assert sibling_groups([(str(i), t) for i, t in enumerate(SIBLINGS[:2])]) == []
    assert len(sibling_groups([(str(i), t) for i, t in enumerate(SIBLINGS)])[0][1]) == 5


@pytest.mark.req("EF-BIB-017")
def test_grouping_creates_a_selection_and_merges_nothing(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """« Regrouper ces 5 séries » écrit une sélection ; les cinq Œuvres restent cinq Œuvres."""
    with live(monkeypatch, settings, tmp_path, chapters=(), seed=_seed) as api:
        group = _groups(api)[0]
        ids = [member["work_id"] for member in group["series"]]
        before = _works(api, limit=200)["total"]

        made = api.api.post(
            "/api/v1/selections",
            json={"name": "Rascal Does Not Dream of", "query": {"work": ids}},
        )
        assert made.status_code == 201, made.text
        selection_id = made.json()["id"]

        read = api.client.get(f"/api/v1/selections/{selection_id}")
        assert read.status_code == 200, read.text
        body = read.json()
        assert body["total"] == 5
        assert {item["work_id"] for item in body["items"]} == set(ids)
        assert _works(api, limit=200)["total"] == before  # aucune fusion
        with api.env.inst.engine.connect() as connection:
            works = connection.execute(
                sa.select(sa.func.count()).select_from(catalog.work)
            ).scalar_one()
        assert works == before


@pytest.mark.req("EF-BIB-017")
def test_a_group_that_became_a_selection_is_no_longer_proposed(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """« Regrouper ces 5 séries » une fois : la proposition disparaît, et un second clic ne fait pas
    une seconde sélection du même groupe."""
    with live(monkeypatch, settings, tmp_path, chapters=(), seed=_seed) as api:
        group = _groups(api)[0]
        ids = [member["work_id"] for member in group["series"]]
        made = api.api.post(
            "/api/v1/selections", json={"name": group["label"], "query": {"work": ids}}
        )
        assert made.status_code == 201, made.text
        assert _groups(api) == []  # déjà réuni : plus de proposition


@pytest.mark.req("EF-BIB-017")
def test_a_group_larger_than_a_selection_is_not_proposed(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """Une sélection tient vingt Œuvres : un groupe plus large n'est pas proposé tronqué."""
    many = tuple(f"Rascal Does Not Dream of Volume {number:02d}" for number in range(25))

    def seed_many(env: Any, series: Any) -> None:
        for title in many:
            env.new_series(title=title)

    with live(monkeypatch, settings, tmp_path, chapters=(), seed=seed_many) as api:
        assert _groups(api) == []


@pytest.mark.req("EF-BIB-017")
def test_a_selection_of_works_is_a_closed_list() -> None:
    """Le critère est une liste de ULID d'Œuvres : rien d'autre n'est accepté, et pas plus de
    vingt."""
    from shelfhold.catalog.domain.selection_query import MAX_VALUES, dump_query

    one = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
    parsed = parse_query({"work": [one]})
    assert parsed.work == (one,)
    assert parse_query(dump_query(parsed)) == parsed
    with pytest.raises(QueryRefusedError):
        parse_query({"work": ["not-a-ulid"]})
    too_many = [f"01ARZ3NDEKTSV4RRFFQ69G5{number:03d}" for number in range(MAX_VALUES + 1)]
    with pytest.raises(QueryRefusedError):
        parse_query({"work": too_many})


@pytest.mark.req("EF-BIB-017", "ENF-SEC-010")
def test_the_suggestions_need_a_session(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """Les propositions et la sélection sont celles d'un lecteur : sans session, rien."""
    with live(monkeypatch, settings, tmp_path, chapters=(), seed=_seed) as api:
        stranger = api.api.other_client("203.0.113.11")
        assert stranger.get("/api/v1/selections/suggestions").status_code in (401, 403)
        created = stranger.post("/api/v1/selections", json={"name": "x", "query": {"work": []}})
        assert created.status_code in (401, 403)
