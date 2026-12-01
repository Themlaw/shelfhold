"""Requirements whose lot is not delivered yet: the test exists, red on purpose (xfail strict).

Each test states the smallest observable fact that the delivery of the lot makes true. As soon as
the lot lands the test passes, `strict` turns that into a failure and the marker must go, so the
gap cannot be forgotten nor silently closed. The requirements stay "covered outside the required
CI" in the traceability matrix until then (tools/traceability-exceptions.toml).

ENF-UX-001 was the first to land (the wizard makes the shelf linked to Kavita): its test stays here,
no longer marked, and checks that the timed journey goes through to the book.
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.req("ENF-UX-001")
def test_first_book_under_10_minutes() -> None:
    spec = ROOT / "e2e" / "tests" / "test_m3_journey.spec.ts"
    assert spec.is_file(), "the timed first-book journey does not exist"
    text = spec.read_text(encoding="utf-8")
    assert "test_first_book_under_10_minutes" in text
    assert "BUDGET_S = 600;" in text, "the 10 minute budget is not asserted"
    assert "BUDGET_ACTIONS = 6;" in text, "the budget of 6 actions is not asserted"
    # the journey goes through to the book in Kavita: no marker of a gap where it would stop, and
    # the shelf is made with the instance and linked by the wizard (its screen), not by a command
    # the administrator types
    assert "KNOWN_GAP" not in text, "the journey still stops at a known gap"
    assert "Lier cette étagère" in text, "the journey does not link a shelf to Kavita"
    assert "Étagère liée : ses livres seront envoyés vers ce lecteur." in text, (
        "the journey does not wait for the link to be made"
    )
    assert "shelf', 'create'" not in text, "the shelf is made by command, not by the screens"
