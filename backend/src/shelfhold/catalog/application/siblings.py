"""The sibling groups a reader may be offered as one selection (EF-BIB-017, L93).

The titles are the Works this reader may see, read in title order and capped: a library of a
hundred thousand books is not scanned to propose a selection. The rule itself is in
`catalog.domain.siblings`; nothing here merges a Work, and nothing is written.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy import Connection

from shelfhold.catalog.application.queries import ReaderScope, visible_works_clause
from shelfhold.catalog.domain.selection_query import MAX_VALUES
from shelfhold.catalog.domain.siblings import MIN_GROUP, sibling_groups
from shelfhold.infrastructure.schema import catalog

__all__ = ["SIBLINGS_SCAN", "SiblingGroup", "SiblingMember", "work_sibling_groups"]

SIBLINGS_SCAN = 5000  # the titles one screen reads before proposing anything


@dataclass(frozen=True)
class SiblingMember:
    work_id: str
    title: str


@dataclass(frozen=True)
class SiblingGroup:
    label: str
    members: tuple[SiblingMember, ...]


def work_sibling_groups(
    connection: Connection,
    scope: ReaderScope,
    *,
    gathered: Sequence[frozenset[str]] = (),
) -> list[SiblingGroup]:
    """The groups of Works of this reader's library that share a long prefix.

    A group is offered once: `gathered` holds the Works the reader already gathered in one of her
    selections, and a group none of whose members would be new is not offered again. A group larger
    than a selection holds is not offered either — it is never truncated into a smaller one."""
    work = catalog.work
    rows = connection.execute(
        sa.select(work.c.id, work.c.title)
        .where(visible_works_clause(scope))
        .order_by(work.c.sort_title, work.c.id)
        .limit(SIBLINGS_SCAN)
    ).all()
    entries = [(str(row.id), str(row.title)) for row in rows]
    return [
        SiblingGroup(label, tuple(SiblingMember(work_id, title) for work_id, title in members))
        for label, members in sibling_groups(entries)
        if MIN_GROUP <= len(members) <= MAX_VALUES
        and not any({work_id for work_id, _title in members} <= already for already in gathered)
    ]
