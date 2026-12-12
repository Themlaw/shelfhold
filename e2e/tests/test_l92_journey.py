"""L92 on the image under test: the shelves step, its one click, and the series it files.

A fresh installation whose Suwayomi library holds series, with no shelf bound to the reader yet
(Kavita is connected, the source is added: the two screens of the journey before the shelves). The
series wait (`series.awaiting_shelf`), the getting-started step « Étagères » stays open although
the image already made its shelves, and the step's own route binds the shelf that exists
(« Manga ») to Kavita in one click — no second shelf. The next follow cycle files the series
there, and the step is done.

Same method as the other journeys: the commands the administrator types and the requests the
screens send; nothing leaves the network namespace (`Journey.egress()` is read at the end).
"""

from __future__ import annotations

import pytest
from journey import KAVITA_URL, SUWAYOMI_URL, Journey
from test_m1a_journey import KAVITA_PATH_MAP


def install_without_shelf(j: Journey) -> None:
    """The two first screens of the journey: the reader (Kavita) and the source, and no shelf."""
    j.secrets()
    target = j.shelfhold(
        "target", "add", "kavita", "--url", KAVITA_URL, "--user", "shelfhold",
        "--password-file", "/tmp/kavita.pw", "--accept-admin-risk", "--path-map", KAVITA_PATH_MAP,
    )  # fmt: skip
    assert target.code == 0, target.err
    source = j.shelfhold(
        "source", "add", "suwayomi", "--url", SUWAYOMI_URL, "--secret-file", "/tmp/suwayomi.secret"
    )  # fmt: skip
    assert source.code == 0, source.err


def steps_of(j: Journey) -> dict[str, object]:
    [(code, body)] = j.api(("GET", "/api/v1/setup/steps"))
    assert code == 200, body
    return dict(body)  # type: ignore[arg-type]


def state_of(j: Journey) -> dict[str, object]:
    [(code, body)] = j.api(("GET", "/api/v1/setup/state"))
    assert code == 200, body
    return dict(body)  # type: ignore[arg-type]


def shelves_of(state: dict[str, object]) -> dict[str, dict[str, object]]:
    return {str(shelf["name"]): dict(shelf) for shelf in state["shelves"]}  # type: ignore[union-attr]


def step_of(steps: dict[str, object], step: str) -> dict[str, object]:
    return {str(s["id"]): dict(s) for s in steps["steps"]}[step]  # type: ignore[union-attr]


@pytest.mark.e2e_timeout(600)
@pytest.mark.req("EF-SRC-009", "EF-UX-001")
def test_l92_the_shelves_step_files_the_series_on_the_shelf_it_links(journey: Journey) -> None:
    j = journey
    install_without_shelf(j)
    j.create_admin()
    cycle = j.shelfhold("jobs", "run", "follow.cycle")
    assert cycle.code == 0, (cycle.out, cycle.err)

    # the series of the library wait: the step has shelves to show and is still open
    waiting = steps_of(j)
    assert int(str(waiting["awaiting_shelf"])) > 0, waiting
    assert step_of(waiting, "shelves")["state"] == "todo", step_of(waiting, "shelves")
    state = state_of(j)
    manga = shelves_of(state)["Manga"]
    assert manga["created"] is True and manga["linked"] is False, manga
    assert manga["adult"] is True, manga  # no ceiling: it can take the series of the source
    following = state["following"]
    assert following and following[0]["key"] == "suwayomi", following  # type: ignore[index]
    assert int(following[0]["series"]) > 0, following  # type: ignore[index]

    # the one click of the step: the shelf that is there, as it stands, bound to the reader
    [(code, made)] = j.api(
        (
            "POST",
            "/api/v1/setup/shelf",
            {"name": "Manga", "max_age": "keep", "target": "kavita", "subpath": "Manga"},
        )
    )
    assert code == 201, made
    after = shelves_of(state_of(j))
    names = [str(shelf["name"]) for shelf in state_of(j)["shelves"]]  # type: ignore[union-attr]
    assert names.count("Manga") == 1, names  # no second « Manga » was made
    assert after["Manga"]["linked"] is True, after["Manga"]

    # the next cycle files the waiting series on it, and the step is settled
    again = j.shelfhold("jobs", "run", "follow.cycle")
    assert again.code == 0, (again.out, again.err)
    settled = steps_of(j)
    assert int(str(settled["awaiting_shelf"])) == 0, settled
    assert step_of(settled, "shelves")["state"] == "done", step_of(settled, "shelves")
    assert j.egress() == []
