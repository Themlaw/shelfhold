"""`GET /api/v1/works/{id}` (EF-USR-015, ENF-SEC-010): the sheet of one Work, for any profile.

It is the list's own filter on one id: a Work above a child's ceiling answers exactly like an id
nobody has (same code, same body), a visible one answers 200 with what a reader needs, and nothing
of the administrator's (paths, sources, provenance) is in it.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.catalog.domain.provenance import encode_value
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.schema import catalog
from tests.integration.test_api1_works_read_fields import _credit
from tests.integration.test_l05a_content_route import World
from tests.integration.test_m5_l06_publication import unit_of
from tests.integration.test_m5_l14_continue_reading import world  # noqa: F401

pytestmark = pytest.mark.req("EF-USR-015", "ENF-SEC-010")

ABSENT = "01HZZZZZZZZZZZZZZZZZZZZZZZ"


def sheet(client: Any, work_id: str) -> Any:
    return client.get(f"/api/v1/works/{work_id}")


def test_a_child_gets_for_a_work_above_her_ceiling_the_answer_of_an_absent_id(
    world: World,  # noqa: F811
) -> None:
    hidden = sheet(world.kid, world.seed.works["above"])
    absent = sheet(world.kid, ABSENT)
    assert hidden.status_code == absent.status_code == 404

    def body(got: Any) -> dict[str, Any]:  # the request id is the one thing that is each its own
        return {k: v for k, v in got.json().items() if k != "request_id"}

    assert body(hidden) == body(absent)
    assert hidden.headers.get("cache-control") == absent.headers.get("cache-control")
    assert world.seed.title_of("above") not in hidden.text


def test_a_member_and_a_child_read_the_sheet_of_a_visible_work(world: World) -> None:  # noqa: F811
    seed = world.seed
    first = unit_of(world, world.open_item)
    _credit(world, "work", seed.works["ok"], ["Jules Verne"])
    for client in (world.admin, world.mum, world.kid):
        got = sheet(client, seed.works["ok"])
        assert got.status_code == 200, got.text
        body = got.json()
        assert body["work_id"] == seed.works["ok"]
        assert body["title"] == seed.title_of("ok")
        assert body["authors"] == ["Jules Verne"]
        assert body["edition_id"] == seed.editions["ok"]
        assert body["read_unit_id"] == first


def test_a_work_with_no_file_says_so_with_no_reading_id(world: World) -> None:  # noqa: F811
    got = sheet(world.admin, world.seed.works["above"])
    assert got.status_code == 200
    assert got.json()["read_unit_id"] is None


def test_the_summary_is_the_works_description(world: World) -> None:  # noqa: F811
    seed = world.seed
    with write_transaction(seed.engine) as connection:
        connection.execute(
            sa.update(catalog.work)
            .where(catalog.work.c.id == seed.works["ok"])
            .values(description="  A short orchard tale.  ")
        )
    assert sheet(world.kid, seed.works["ok"]).json()["summary"] == "A short orchard tale."


def test_with_no_description_of_its_own_the_summary_is_the_editions(world: World) -> None:  # noqa: F811
    seed = world.seed
    field = catalog.metadata_field
    common = {
        "entity_type": "edition", "entity_id": seed.editions["ok"], "field": "description",
        "provider": "manual", "provenance": "manual", "fetched_at": dt.datetime.now(dt.UTC),
    }  # fmt: skip
    with write_transaction(seed.engine) as connection:
        connection.execute(sa.insert(field).values(lang="de", value="not json", **common))
        connection.execute(sa.insert(field).values(lang="en", value=encode_value("  "), **common))
        tale = encode_value(" Un conte du verger. ")
        connection.execute(sa.insert(field).values(lang="fr", value=tale, **common))
    assert sheet(world.kid, seed.works["ok"]).json()["summary"] == "Un conte du verger."


def test_a_visitor_is_refused(world: World) -> None:  # noqa: F811
    anonymous = world.env.other_client("10.0.0.9")
    assert sheet(anonymous, world.seed.works["ok"]).status_code == 401


def test_nothing_reserved_to_the_administrator_is_in_the_answer(world: World) -> None:  # noqa: F811
    seed = world.seed
    unit_of(world, world.open_item)
    raw = sheet(world.kid, seed.works["ok"]).json()
    assert set(raw) == {
        "work_id", "title", "kind", "authors", "summary", "cover_hash", "edition_id",
        "read_unit_id",
    }  # fmt: skip
    text = json.dumps(raw).lower()
    for forbidden in ("path", "source", "binding", "provenance", "provider", "/"):
        assert forbidden not in text
