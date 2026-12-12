"""L92 on the image under test: the shelves step, its one click, and the series it files.

A fresh installation whose Suwayomi library holds series, and no shelf at all (Kavita is connected,
the source is added: the two screens of the journey before the shelves). The series wait
(`series.awaiting_shelf`), the getting-started step « Étagères » stays open because something
waits, and the step's own route makes the adult shelf and binds it to the reader in one click — the
route of `shelfhold shelf create`, no second shelf. The next follow cycle files the series there,
the wait is over, and the step is done.

`shelfhold jobs run follow.cycle` only makes the scheduled job due: the server's next tick runs it,
a minute at most (`JobsOps.jobs_run_now`). Every wait below reads that tick, never the ask.

Same method as the other journeys: the commands the administrator types and the requests the
screens send; nothing leaves the network namespace (`Journey.egress()` is read at the end).
"""

from __future__ import annotations

import pytest
from journey import KAVITA_URL, SUWAYOMI_URL, Journey, wait_for
from test_m1a_journey import KAVITA_PATH_MAP

STEPS = "/api/v1/setup/steps"
STATE = "/api/v1/setup/state"
SHELF = "/api/v1/setup/shelf"
# the tick of the server starts the cycle a minute at most after the ask; two of them here
TICK_S = 300.0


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
    [(code, body)] = j.api(("GET", STEPS))
    assert code == 200, body
    return dict(body)  # type: ignore[arg-type]


def state_of(j: Journey) -> dict[str, object]:
    [(code, body)] = j.api(("GET", STATE))
    assert code == 200, body
    return dict(body)  # type: ignore[arg-type]


def awaiting_of(j: Journey) -> int:
    """The series a source holds that no shelf can take, as the screens' step counts them."""
    [(code, body)] = j.api(("GET", STEPS))
    if code != 200:
        raise RuntimeError(f"steps: {code} {body}")
    return int(str(dict(body).get("awaiting_shelf", 0)))  # type: ignore[arg-type]


def shelves_of(state: dict[str, object]) -> dict[str, dict[str, object]]:
    return {str(shelf["name"]): dict(shelf) for shelf in state["shelves"]}  # type: ignore[union-attr]


def step_of(steps: dict[str, object], step: str) -> dict[str, object]:
    return {str(s["id"]): dict(s) for s in steps["steps"]}[step]  # type: ignore[union-attr]


@pytest.mark.e2e_timeout(600)
@pytest.mark.req("EF-SRC-009", "EF-UX-001")
def test_l92_the_shelves_step_files_the_series_on_the_shelf_it_links(
    journey: Journey,
) -> None:
    j = journey
    install_without_shelf(j)
    j.create_admin()
    cycle = j.shelfhold("jobs", "run", "follow.cycle")
    assert cycle.code == 0, (cycle.out, cycle.err)

    # the series of the library wait: the tick's cycle wrote one row per series, and the step, which
    # holds no shelf yet, is open because of them
    assert wait_for(lambda: awaiting_of(j) > 0, TICK_S), (
        "le cycle de suivi n'a laissé aucune série en attente"
    )
    waiting = steps_of(j)
    assert int(str(waiting["awaiting_shelf"])) > 0, waiting
    assert step_of(waiting, "shelves")["state"] == "todo", step_of(waiting, "shelves")
    assert step_of(waiting, "shelves")["count"] == 0, step_of(
        waiting, "shelves"
    )  # none yet
    state = state_of(j)
    following = state["following"]
    assert following and following[0]["key"] == "suwayomi", following  # type: ignore[index]
    assert int(following[0]["series"]) > 0, following  # type: ignore[index]
    made_already = [one["name"] for one in shelves_of(state).values() if one["created"]]
    assert made_already == [], made_already  # the image makes no shelf: the route will

    # the one click of the step: the adult shelf, bound to the reader it names. `subpath` is left
    # out — the folder of a name is the server's to derive (« Bandes dessinées » is a name)
    [(code, made)] = j.api(
        ("POST", SHELF, {"name": "Manga", "max_age": "18+", "target": "kavita"})
    )
    assert code == 201, made
    assert dict(made)["created"] is True, made  # type: ignore[arg-type]
    after = shelves_of(state_of(j))
    assert after["Manga"]["created"] is True, after["Manga"]
    assert after["Manga"]["linked"] is True, after[
        "Manga"
    ]  # the reader reads it from now on
    # no ceiling below 18+: the series of a source may be filed on it (EF-EXP-050)
    assert after["Manga"]["adult"] is True, after["Manga"]
    folder = j.compose(
        "exec", "-T", "shelfhold", "test", "-d", "/library/Manga", check=False
    )
    assert folder.returncode == 0, folder.stderr  # the folder of the shelf is there
    # the click binds the shelf: the rows leave at the next cycle, never before
    assert awaiting_of(j) > 0

    # the next cycle files the waiting series on it, and the step is settled
    again = j.shelfhold("jobs", "run", "follow.cycle")
    assert again.code == 0, (again.out, again.err)
    assert wait_for(lambda: awaiting_of(j) == 0, TICK_S), (
        "des séries restent en attente d'une étagère"
    )
    settled = steps_of(j)
    assert int(str(settled["awaiting_shelf"])) == 0, settled
    assert step_of(settled, "shelves")["state"] == "done", step_of(settled, "shelves")
    assert j.egress() == []
