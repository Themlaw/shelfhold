"""Lot 5: the Editions that wait for a human word about their language or their series name,
read with the title of their Work for the batch screen (EF-EXP-032, ENF-I18N-005)."""

import pytest

from shelfhold.export.application import waiting_marks
from shelfhold.infrastructure.db import write_transaction
from shelfhold.ops.naming_waits import read_naming_waits
from tests.export_env import export_env


@pytest.mark.req("EF-EXP-032")
def test_naming_waits_list_unknown_languages_and_name_collisions_with_their_titles() -> None:
    with export_env() as env:
        assert read_naming_waits(env.engine) == {
            "languages": [], "language_count": 0, "names": [], "name_count": 0,
        }  # fmt: skip
        unknown = env.new_series("Alpha", lang="x-unknown")
        clash = env.new_series("Beta")
        env.new_series("Gamma")  # a known language, no collision: not waiting
        with write_transaction(env.engine) as connection:
            waiting_marks.put(
                connection, "series_name_collision", clash.edition_id,
                "the series would be called 'Beta (2)' in this library",
            )  # fmt: skip
        got = read_naming_waits(env.engine)
        assert [x["title"] for x in got["languages"]] == ["Alpha"]
        assert got["languages"][0]["edition_id"] == unknown.edition_id
        assert got["language_count"] == 1
        assert [(x["title"], x["taken_name"]) for x in got["names"]] == [("Beta", "Beta (2)")]
        assert got["name_count"] == 1
        assert len(read_naming_waits(env.engine, limit=0)["languages"]) == 0  # the count remains
        assert read_naming_waits(env.engine, limit=0)["language_count"] == 1


@pytest.mark.req("EF-EXP-032")
def test_a_reason_without_a_readable_name_gives_no_taken_name() -> None:
    with export_env() as env:
        clash = env.new_series("Delta")
        with write_transaction(env.engine) as connection:
            waiting_marks.put(
                connection,
                "series_name_collision",
                clash.edition_id,
                "called Delta in this library",
            )
        assert read_naming_waits(env.engine)["names"][0]["taken_name"] is None
