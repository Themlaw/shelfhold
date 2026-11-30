"""The Editions that wait for a human word about their name (EF-EXP-032, ENF-I18N-005).

Two waiting states leave by a short answer typed by the admin, and a library that was adopted or
filled in bulk can hold hundreds of each:

- `language_unknown`: the Edition is filed as `x-unknown` until `edition set-lang` gives a tag;
- `series_name_collision`: the exported series would bear a name another series already has, and
  waits for `edition set-series-name`.

This reads both with the title of their Work, so that a screen can offer them in one list and the
answers go to the same methods as the commands.
"""

from __future__ import annotations

import ast
import re
from typing import Any, Final

import sqlalchemy as sa
from sqlalchemy import Engine

from shelfhold.export.application import waiting_marks
from shelfhold.infrastructure.schema import catalog
from shelfhold.ops.status import UNKNOWN_LANGUAGE

__all__ = ["read_naming_waits"]

LIMIT: Final = 1000  # a screen of a thousand lines is already a batch; the count says the rest
_TAKEN = re.compile(r"called (.+) in this library$")


def _taken_name(reason: str) -> str | None:
    """The name the library already holds, from the reason the pipeline wrote down."""
    found = _TAKEN.search(reason)
    if found is None:
        return None
    try:
        name = ast.literal_eval(found.group(1))
    except (ValueError, SyntaxError):
        return None
    return name if isinstance(name, str) else None


def read_naming_waits(engine: Engine, *, limit: int = LIMIT) -> dict[str, Any]:
    edition, work = catalog.edition, catalog.work
    with engine.connect() as connection:
        languages = [
            {
                "edition_id": row.id,
                "work_id": row.work_id,
                "title": row.title,
                "lang_raw": row.lang_raw,
            }
            for row in connection.execute(
                sa.select(edition.c.id, edition.c.work_id, work.c.title, edition.c.lang_raw)
                .select_from(edition.join(work, work.c.id == edition.c.work_id))
                .where(edition.c.lang == UNKNOWN_LANGUAGE)
                .order_by(work.c.sort_title, edition.c.id)
                .limit(limit)
            )
        ]
        language_count = int(
            connection.execute(
                sa.select(sa.func.count())
                .select_from(edition)
                .where(edition.c.lang == UNKNOWN_LANGUAGE)
            ).scalar_one()
        )
        marks = {
            m.subject: m.reason
            for m in waiting_marks.read_all(connection)
            if m.state == "series_name_collision"
        }
        names = []
        if marks:
            wanted = list(marks)[:limit]
            for row in connection.execute(
                sa.select(edition.c.id, edition.c.work_id, work.c.title)
                .select_from(edition.join(work, work.c.id == edition.c.work_id))
                .where(edition.c.id.in_(wanted))
                .order_by(work.c.sort_title, edition.c.id)
            ):
                names.append(
                    {
                        "edition_id": row.id, "work_id": row.work_id, "title": row.title,
                        "taken_name": _taken_name(marks[row.id]),
                    }
                )  # fmt: skip
    return {
        "languages": languages, "language_count": language_count,
        "names": names, "name_count": len(marks),
    }  # fmt: skip
