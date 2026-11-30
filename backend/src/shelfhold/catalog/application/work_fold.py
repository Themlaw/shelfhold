"""Gathering Works into one series without a merge plan (EF-BIB-025, EF-BIB-019).

A merge (`work_merge`) joins two Works whose Editions it then keeps side by side, and refuses two
Editions of one key. A series put together from files imported one by one is different: each file
made a Work, an Edition and a Unit of its own, and the series is those Units in **one** Edition of
**one** Work. Three steps, and nothing else:

- `retitle_work`: the name the series is called, in the search index as well;
- `move_unit`: a Unit goes to another Edition, to the place its number says (`PlaceTakenError`
  when that place is already filled: nothing is overwritten, nothing is moved). Its identifier is
  kept, so what points at it (a read position, a file, a coverage) still does;
- `fold_work`: the Work that has nothing left in it goes into the Work that keeps the series, the
  way a merge does it: the readers' flags are the union (a favourite stays one, the last read time
  is the latest), the credits, fields and suggested ages move, the lists, relations and requests
  follow, the age is the strictest of the two and the survivor counts as unrated as soon as one of
  the two was; the old identifier leads to the survivor. No journal is kept: there is nothing to
  separate again, the Works were one series all along.

The caller holds the write lock and the transaction.
"""

from datetime import datetime

import sqlalchemy as sa
from shelfhold_sdk.age import max_rating, to_columns
from sqlalchemy import Connection

from shelfhold.catalog.application.changes import record_work_removed
from shelfhold.catalog.application.merge import _carry_fields, _hanging
from shelfhold.catalog.application.search import index_work, remove_works
from shelfhold.catalog.application.work_merge import (
    _age,
    _editions_of,
    _move_entity_rows,
    _move_states,
    _row,
    _series_of,
    move_collection_items,
    move_work_relations,
)
from shelfhold.catalog.domain.identity import natural_sort_title
from shelfhold.catalog.domain.numbering import NumberError, parse_number
from shelfhold.catalog.domain.placement import place_of
from shelfhold.infrastructure.binding_priority import next_binding_priority
from shelfhold.infrastructure.event_sequence import invalidate_tokens
from shelfhold.infrastructure.schema import acquisition, catalog, identity

__all__ = ["PlaceTakenError", "absorb_edition", "fold_work", "move_unit", "retitle_work"]


class PlaceTakenError(Exception):
    """Another Unit already holds the place in the Edition the Unit was to go to."""


def retitle_work(connection: Connection, work_id: str, title: str) -> None:
    connection.execute(
        sa.update(catalog.work)
        .where(catalog.work.c.id == work_id)
        .values(title=title, sort_title=natural_sort_title(title))
    )
    index_work(connection, work_id)


def move_unit(
    connection: Connection, unit_id: str, edition_id: str, *, raw_number: str | None,
    source_order: int, kind: str, title: str,
) -> None:  # fmt: skip
    """The Unit goes to `edition_id`, at the place `raw_number` says (None: no number, the
    order it comes in)."""
    try:
        number = parse_number(raw_number, source_order=source_order)
    except NumberError:
        number = parse_number(None, source_order=source_order)
    place = place_of(number)
    unit = catalog.unit
    same = [unit.c.edition_id == edition_id, unit.c.id != unit_id, unit.c.track == place.track]
    if place.unnumbered:
        same.append(unit.c.source_order == place.source_order)
    else:
        same += [
            unit.c.number_segment == place.segment,
            unit.c.number_norm == place.number_norm,
            unit.c.part == place.part,
        ]
    if connection.execute(sa.select(unit.c.id).where(*same).limit(1)).first() is not None:
        raise PlaceTakenError(unit_id)
    connection.execute(
        sa.update(unit)
        .where(unit.c.id == unit_id)
        .values(
            edition_id=edition_id,
            volume_id=None,
            number_raw=number.raw,
            number_norm=place.number_norm,
            number_norm_by=number.normalized_by,
            number_sort=float(number.sort) if place.number_norm else None,
            number_segment=place.segment,
            number_segment_norm_by=number.normalized_by if place.segment else None,
            number_segment_ordinal=number.segment_ordinal,
            part=place.part,
            track=place.track,
            source_order=number.source_order,
            kind=kind,
            title=title,
        )
    )


def absorb_edition(
    connection: Connection, *, keep_edition_id: str, keep_work_id: str, drop_edition_id: str
) -> None:
    """The Edition `drop_edition_id`, emptied of its Units and Volumes, goes into the Edition
    `keep_edition_id` of the Work that keeps the series: its bindings (so that the files it was
    made of are still known by their hash), its fields and its suggested ages follow; what else
    pointed at it (a place on a shelf) goes with it. The Work of the Edition that goes is left
    without an Edition, for `fold_work`."""
    units = catalog.unit
    if (
        connection.execute(
            sa.select(units.c.id).where(units.c.edition_id == drop_edition_id).limit(1)
        ).first()
        is not None
    ):
        raise ValueError("the Edition still has a Unit")
    connection.exec_driver_sql("PRAGMA defer_foreign_keys = ON")
    binding = acquisition.source_binding
    for bound in (
        connection.execute(sa.select(binding.c.id).where(binding.c.edition_id == drop_edition_id))
        .scalars()
        .all()
    ):
        connection.execute(
            sa.update(binding)
            .where(binding.c.id == bound)
            .values(
                edition_id=keep_edition_id,
                work_id=keep_work_id,
                priority=next_binding_priority(connection, keep_edition_id),
            )
        )
    suggestions = catalog.age_suggestion
    connection.execute(
        sa.update(suggestions)
        .where(suggestions.c.entity_type == "edition", suggestions.c.entity_id == drop_edition_id)
        .values(entity_id=keep_edition_id)
    )
    _carry_fields(connection, keep_edition_id, drop_edition_id)
    connection.execute(
        sa.delete(catalog.volume).where(catalog.volume.c.edition_id == drop_edition_id)
    )
    for table, column in _hanging():
        connection.execute(sa.delete(table).where(column == drop_edition_id))
    connection.execute(sa.delete(catalog.edition).where(catalog.edition.c.id == drop_edition_id))


def fold_work(connection: Connection, *, keep_id: str, drop_id: str, now: datetime) -> None:
    """`drop_id`, emptied of its Editions, goes into `keep_id`."""
    if keep_id == drop_id:
        raise ValueError("a Work is not folded into itself")
    if _editions_of(connection, drop_id):
        raise ValueError("the Work still has an Edition")
    keep, drop = _row(connection, keep_id), _row(connection, drop_id)
    merged = max_rating(
        a for a in (_age(keep.age_rating, keep.age_x), _age(drop.age_rating, drop.age_x)) if a
    )
    _move_entity_rows(connection, drop_id, keep_id)
    _move_states(connection, drop_id, keep_id)
    connection.execute(
        sa.update(identity.request)
        .where(identity.request.c.work_id == drop_id)
        .values(work_id=keep_id)
    )
    move_collection_items(connection, drop_id=drop_id, keep_id=keep_id)
    move_work_relations(connection, drop_id=drop_id, keep_id=keep_id)
    have = {r.series_id for r in _series_of(connection, keep_id)}
    members = catalog.series_member
    for member in _series_of(connection, drop_id):
        this = [members.c.work_id == drop_id, members.c.series_id == member.series_id]
        if member.series_id in have:  # already there: only this membership goes
            connection.execute(sa.delete(members).where(*this))
        else:
            connection.execute(sa.update(members).where(*this).values(work_id=keep_id))
    values: dict[str, object] = {"is_adult": bool(keep.is_adult or drop.is_adult)}
    if merged is not None:
        values["age_rating"], values["age_x"] = to_columns(merged)
    if keep.rated_at is None or drop.rated_at is None:
        values["rated_at"] = None
    connection.execute(sa.update(catalog.work).where(catalog.work.c.id == keep_id).values(**values))
    connection.execute(
        sa.update(catalog.work_redirect)
        .where(catalog.work_redirect.c.to_work_id == drop_id)
        .values(to_work_id=keep_id)
    )
    connection.execute(
        sa.insert(catalog.work_redirect).values(
            from_work_id=drop_id, to_work_id=keep_id, created_at=now
        )
    )
    record_work_removed(connection, drop_id, now=now)
    connection.execute(sa.delete(catalog.work).where(catalog.work.c.id == drop_id))
    remove_works(connection, [drop_id])
    index_work(connection, keep_id)
    invalidate_tokens(connection)  # a Work was deleted: no token issued before answers (L11)
