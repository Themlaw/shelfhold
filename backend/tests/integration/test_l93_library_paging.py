"""L93: la grille de la bibliothèque se charge sans rangée tronquée (EF-BIB-020).

La grille a neuf colonnes : la paginer par 24 laissait une demi-rangée puis une page suivante. Ce
que le serveur doit garantir pour cela est la stabilité des pages : une limite, un décalage, le
même ordre et un total constant, si bien qu'un client qui demande des rangées entières (« Afficher
plus ») n'obtient ni trou ni doublon.
"""

from pathlib import Path
from typing import Any

import pytest

from shelfhold.config import Settings
from tests.l51_env import Live, live

PAGED = 30


def _seed(env: Any, series: Any) -> None:
    for number in range(PAGED):
        env.new_series(title=f"Volume {number:02d}")


def _works(api: Live, **query: Any) -> dict[str, Any]:
    answer = api.client.get("/api/v1/works", params=query)
    assert answer.status_code == 200, answer.text
    return answer.json()


@pytest.mark.req("EF-BIB-020")
def test_two_pages_never_overlap_and_never_skip_a_work(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    with live(monkeypatch, settings, tmp_path, chapters=(), seed=_seed) as api:
        first = _works(api, limit=4, offset=0)
        second = _works(api, limit=4, offset=4)
        third = _works(api, limit=4, offset=8)
        total = first["total"]
        assert total == PAGED + 1  # les trente volumes et la série du banc
        pages = [first, second, third]
        assert {page["total"] for page in pages} == {total}
        seen = [work["work_id"] for page in pages for work in page["items"]]
        assert len(seen) == len(set(seen)) == 12


@pytest.mark.req("EF-BIB-020")
def test_a_page_of_whole_rows_is_what_the_grid_asks(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """Trois rangées de neuf colonnes : le serveur en rend exactement vingt-sept."""
    with live(monkeypatch, settings, tmp_path, chapters=(), seed=_seed) as api:
        rows = _works(api, limit=27, offset=0)
        assert len(rows["items"]) == 27
        rest = _works(api, limit=27, offset=27)
        assert len(rest["items"]) == rows["total"] - 27
        assert not {item["work_id"] for item in rows["items"]} & {
            item["work_id"] for item in rest["items"]
        }


@pytest.mark.req("EF-BIB-020")
def test_showing_more_reloads_the_same_prefix_in_the_same_order(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """« Afficher plus » ne fait pas une page de plus : la grille garde le même début, dans
    le même ordre, et le nombre demandé est toujours un multiple des colonnes."""
    with live(monkeypatch, settings, tmp_path, chapters=(), seed=_seed) as api:
        one = _works(api, limit=9, offset=0)
        twice = _works(api, limit=18, offset=0)
        assert [item["work_id"] for item in twice["items"][:9]] == [
            item["work_id"] for item in one["items"]
        ]
        assert len(twice["items"]) == 18  # deux rangées entières, pas une demi


@pytest.mark.req("EF-BIB-020")
def test_a_page_is_bounded(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, tmp_path: Path
) -> None:
    """Une limite hors bornes est refusée : la grille ne peut pas demander la bibliothèque d'un
    coup."""
    with live(monkeypatch, settings, tmp_path, chapters=(), seed=_seed) as api:
        assert api.client.get("/api/v1/works", params={"limit": 0}).status_code == 422
        assert api.client.get("/api/v1/works", params={"limit": 201}).status_code == 422
        assert api.client.get("/api/v1/works", params={"offset": -1}).status_code == 422
        wide = api.client.get("/api/v1/works", params={"limit": 200, "offset": 0})
        assert wide.status_code == 200
