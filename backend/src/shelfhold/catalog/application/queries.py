"""The one filter of what a reader may see (EF-USR-006, M3 L09): a condition of the query.

Every surface that shows a Work, an Edition, a series or a Unit to a person asks here, with the
reader's scope (`identity.domain.visibility.ViewerScope`, handed in by the caller: this context
never reads a profile). The scope becomes a condition of the SQL itself, so that a page, a count
or a set of identifiers is made of visible rows only: nothing is filtered after the fact, and no
pagination or total can carry a hidden row out.

For a child (a ceiling, 99 being X) a Work is visible when:
- an admin rated it as a whole (`rated_at`), with an age (a merge can leave an age without a
  rating: that Work is not rated, "classer = approuver");
- its age is at most the ceiling, it is not flagged adult, and none of its Editions carries an age
  above the ceiling (the effective age is the strictest of them);
and an Edition is visible when its Work is, it was rated (an Edition that arrived after the last
rating waits in "À classer"), its own age is not above, and no open suggested age is above.

D-P3 (ADR-0027, amended, M4 L39): a child also needs a shelf. A Work is visible to her only if at
least one Edition of it is filed on a shelf open to her (`shelf.allowed_profiles` empty, or naming
her), and an Edition only if its own shelf is. A Work or an Edition on no shelf is nobody's child
to see. This is the only place the rule lives; every surface asks here. An adult sees everything,
whatever a shelf allows; a scope that sees nothing, nothing.
Absent and hidden are the same answer: an identifier that is not visible is simply not returned.
"""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol

import sqlalchemy as sa
from shelfhold_sdk.age import is_family_ceiling

from shelfhold.catalog.domain.poor_title import is_poor_title
from shelfhold.catalog.domain.provenance import encode_value
from shelfhold.infrastructure.schema import catalog, export

__all__ = [
    "MAX_PAGE",
    "ReaderScope",
    "VisibleEdition",
    "VisibleWork",
    "age_visible_works_clause",
    "count_visible_works",
    "cover_ref_visible",
    "first_visible_covers",
    "list_visible_series",
    "list_visible_works",
    "referenced_cover_refs",
    "shelf_open_to",
    "visible_edition_ids",
    "visible_editions_clause",
    "visible_editions_of_work",
    "visible_series_ids",
    "visible_series_title",
    "visible_unit_ids",
    "visible_work_ids",
    "visible_work_title",
    "visible_works_clause",
]

MAX_PAGE = 200
_CHUNK = 500
_X = 99  # `max_age_rating` stores X as 99


COVER_FIELD: Final = "cover"  # the host's own field (`enrich.COVER_FIELD`)


class ReaderScope(Protocol):
    """What the filter needs of a scope; `identity.domain.visibility.ViewerScope` is one."""

    @property
    def kind(self) -> str: ...

    @property
    def ceiling(self) -> int | None: ...

    @property
    def unrestricted(self) -> bool: ...

    @property
    def profile_id(self) -> str | None: ...


@dataclass(frozen=True)
class VisibleWork:
    work_id: str
    title: str
    kind: str
    edition_id: str | None = None  # the first Edition she may see
    cover_ref: str | None = None  # the cover of that Edition, or of the next one that has one
    author: str | None = None  # the first of its contributors, as the metadata names them


def _age_within(
    age: sa.ColumnElement[int], x: sa.ColumnElement[bool], ceiling: int
) -> sa.ColumnElement[bool]:
    """`age`/`x` fit under `ceiling`; a NULL age does not fit (it was never given)."""
    if ceiling >= _X:
        return age.is_not(None)
    return sa.and_(age.is_not(None), x.is_(False), age <= ceiling)


def _above(
    age: sa.ColumnElement[int], x: sa.ColumnElement[bool], ceiling: int
) -> sa.ColumnElement[bool]:
    """An explicit age that is over `ceiling` (a NULL age says nothing)."""
    if ceiling >= _X:
        return sa.false()
    return sa.or_(x.is_(True), sa.and_(age.is_not(None), age > ceiling))


def _exceeds(
    value: sa.ColumnElement[int], x: sa.ColumnElement[bool],
    age: sa.ColumnElement[int], age_x: sa.ColumnElement[bool],
) -> sa.ColumnElement[bool]:  # fmt: skip
    """A suggested age that is stricter than the rating (EF-BIB-055: the same comparison as
    `age.admission`): X over anything that is not X, or a number over a lower number."""
    return sa.and_(
        age_x.is_(False),
        sa.or_(x.is_(True), sa.and_(age.is_not(None), value > age)),
    )


def _ceiling(scope: ReaderScope) -> int | None:
    if scope.kind == "ceiling" and isinstance(scope.ceiling, int):
        return scope.ceiling
    return None


def _shelf_open(scope: ReaderScope) -> sa.ColumnElement[bool]:
    """On `export.shelf`: the shelf is open to this reader's profile (no list, or she is on it). A
    scope with no profile opens only the shelves that name nobody."""
    allowed = export.shelf.c.allowed_profiles
    listed = sa.func.json_each(allowed).table_valued("value").alias("allowed_profile")
    named = (
        sa.select(sa.literal(1)).select_from(listed).where(listed.c.value == scope.profile_id)
        if scope.profile_id
        else sa.select(sa.literal(1)).where(sa.false())
    )
    return sa.or_(sa.func.json_array_length(allowed) == 0, named.exists())


def _filed_on_open_shelf(scope: ReaderScope, edition: Any) -> sa.ColumnElement[bool]:
    return (
        sa.select(sa.literal(1))
        .where(export.shelf.c.id == edition.c.shelf_id, _shelf_open(scope))
        .exists()
    )


def _carries(scope: ReaderScope, table: Any, ceiling: int) -> sa.ColumnElement[bool]:
    """On an Edition (`table`: `catalog.edition` or an alias of it): it is rated, fits under
    `ceiling`, does not wait in "À classer" and is filed on a shelf open to this reader. The one
    definition of an Edition that is hers, shared by `visible_editions_clause` and by the Works she
    is carried to (`visible_works_clause`): the two can never disagree."""
    edition, suggestion = table.c, catalog.age_suggestion.c
    parent = catalog.work.alias().c
    # what the Edition counts for, by the one definition of the shelves (`age.EditionAge.age`,
    # `rating._age`): its own age when an admin fixed one (an X counts as X), else its Work's
    own = sa.or_(edition.age_x.is_(True), edition.age_rating.is_not(None))
    eff_age = sa.case((own, edition.age_rating), else_=parent.age_rating)
    eff_x = sa.case((own, edition.age_x), else_=parent.age_x).is_(True)
    waiting = (
        sa.select(sa.literal(1))
        .where(
            parent.id == edition.work_id,
            suggestion.state == "open",
            sa.or_(
                sa.and_(suggestion.entity_type == "edition", suggestion.entity_id == edition.id),
                sa.and_(suggestion.entity_type == "work", suggestion.entity_id == edition.work_id),
            ),
            _exceeds(suggestion.value, suggestion.x, eff_age, eff_x),
        )
        .exists()
    )  # a suggested age over the rating: "À classer", out of every shelf, so out of sight
    return sa.and_(
        edition.rated_at.is_not(None),
        sa.not_(_above(edition.age_rating, edition.age_x, ceiling)),
        ~waiting,
        _filed_on_open_shelf(scope, table),
    )


def visible_works_clause(scope: ReaderScope) -> sa.ColumnElement[bool]:
    """The condition on `catalog.work` for this reader: her ceiling (`age_visible_works_clause`)
    and a shelf open to her that carries the Work (D-P3)."""
    if scope.unrestricted:
        return sa.true()
    ceiling = _ceiling(scope)
    if ceiling is None:
        return sa.false()
    edition = catalog.edition.alias("carrier")
    carried = (
        sa.select(sa.literal(1))
        .where(edition.c.work_id == catalog.work.c.id, _carries(scope, edition, ceiling))
        .exists()
    )  # an Edition that waits in "À classer", or is on no open shelf, carries nothing
    return sa.and_(age_visible_works_clause(scope), carried)


def age_visible_works_clause(scope: ReaderScope) -> sa.ColumnElement[bool]:
    """The age part of the filter alone (rating, ceiling, adult flag, suggestions). Not a surface:
    `changes.work_need` asks the lowest ceiling that shows a Work, which no shelf changes."""
    if scope.unrestricted:
        return sa.true()
    ceiling = _ceiling(scope)
    if ceiling is None:  # closed by default: a scope nobody defined sees nothing
        return sa.false()
    work, edition, suggestion = catalog.work.c, catalog.edition.c, catalog.age_suggestion.c
    open_work_suggestion = (
        sa.select(sa.literal(1))
        .where(
            suggestion.entity_type == "work",
            suggestion.entity_id == work.id,
            suggestion.state == "open",
            _exceeds(suggestion.value, suggestion.x, work.age_rating, work.age_x),
        )
        .exists()
    )  # the shelves block such a Work (`suggestion_above`): so does the filter
    above_edition = (
        sa.select(sa.literal(1))
        .where(edition.work_id == work.id, _above(edition.age_rating, edition.age_x, ceiling))
        .exists()
    )
    return sa.and_(
        work.rated_at.is_not(None),
        _age_within(work.age_rating, work.age_x, ceiling),
        work.is_adult.is_(False),
        ~above_edition,
        ~open_work_suggestion,
    )


def visible_editions_clause(scope: ReaderScope) -> sa.ColumnElement[bool]:
    """The condition on `catalog.edition` for this reader."""
    if scope.unrestricted:
        return sa.true()
    ceiling = _ceiling(scope)
    if ceiling is None:
        return sa.false()
    work = catalog.work.c
    of_visible_work = catalog.edition.c.work_id.in_(
        sa.select(work.id).where(visible_works_clause(scope))
    )
    return sa.and_(_carries(scope, catalog.edition, ceiling), of_visible_work)


def _chunks(ids: Iterable[str]) -> Iterable[list[str]]:
    unique = sorted({i for i in ids if isinstance(i, str)})
    for start in range(0, len(unique), _CHUNK):
        yield unique[start : start + _CHUNK]


def visible_work_ids(
    connection: sa.Connection, scope: ReaderScope, candidates: Iterable[str]
) -> set[str]:
    """The ones of `candidates` this reader may see (an unknown identifier is not among them)."""
    found: set[str] = set()
    where = visible_works_clause(scope)
    for chunk in _chunks(candidates):
        rows = connection.execute(
            sa.select(catalog.work.c.id).where(catalog.work.c.id.in_(chunk), where)
        )
        found.update(r[0] for r in rows)
    return found


def visible_edition_ids(
    connection: sa.Connection, scope: ReaderScope, candidates: Iterable[str]
) -> set[str]:
    found: set[str] = set()
    where = visible_editions_clause(scope)
    for chunk in _chunks(candidates):
        rows = connection.execute(
            sa.select(catalog.edition.c.id).where(catalog.edition.c.id.in_(chunk), where)
        )
        found.update(r[0] for r in rows)
    return found


# Literals, not bound parameters: the partial index `ix_metadata_field_edition_cover` is used only
# when the planner sees the very condition it was built with.
_COVER_FIELD_ROWS = (
    catalog.metadata_field.c.entity_type == sa.literal_column("'edition'"),
    catalog.metadata_field.c.field == sa.literal_column(f"'{COVER_FIELD}'"),
)


def cover_ref_visible(connection: sa.Connection, scope: ReaderScope, ref: str) -> bool:
    """Whether an Edition this reader may see has `ref` as its cover (the `cover` field). Absent,
    unreferenced and hidden are the same answer: False."""
    field, edition = catalog.metadata_field.c, catalog.edition.c
    return (
        connection.execute(
            sa.select(sa.literal(1))
            .select_from(
                catalog.metadata_field.join(catalog.edition, edition.id == field.entity_id)
            )
            .where(
                *_COVER_FIELD_ROWS,
                field.value == encode_value(ref),
                visible_editions_clause(scope),
            )
            .limit(1)
        ).first()
        is not None
    )


def referenced_cover_refs(connection: sa.Connection) -> set[str]:
    """Every cover reference an existing Edition points at: what a thumbnail may be made for and
    what the collection of orphans must keep. Not a visibility question (no reader here)."""
    field, edition = catalog.metadata_field.c, catalog.edition.c
    rows = connection.execute(
        sa.select(field.value)
        .select_from(catalog.metadata_field.join(catalog.edition, edition.id == field.entity_id))
        .where(*_COVER_FIELD_ROWS)
        .distinct()
    )
    found: set[str] = set()
    for (value,) in rows:
        try:
            decoded = json.loads(value)
        except ValueError:
            continue
        if isinstance(decoded, str):
            found.add(decoded)
    return found


def visible_unit_ids(
    connection: sa.Connection, scope: ReaderScope, candidates: Iterable[str]
) -> set[str]:
    """A Unit is visible when its Edition is."""
    found: set[str] = set()
    unit, edition = catalog.unit.c, catalog.edition.c
    where = visible_editions_clause(scope)
    for chunk in _chunks(candidates):
        rows = connection.execute(
            sa.select(unit.id)
            .select_from(catalog.unit.join(catalog.edition, edition.id == unit.edition_id))
            .where(unit.id.in_(chunk), where)
        )
        found.update(r[0] for r in rows)
    return found


def visible_series_ids(
    connection: sa.Connection, scope: ReaderScope, candidates: Iterable[str]
) -> set[str]:
    """A series is visible when it has members and every member Work is: a title that spoils a
    hidden member never shows."""
    found: set[str] = set()
    member, work = catalog.series_member.c, catalog.work.c
    hidden_member = (
        sa.select(sa.literal(1))
        .select_from(catalog.series_member.join(catalog.work, work.id == member.work_id))
        .where(member.series_id == catalog.series.c.id, ~visible_works_clause(scope))
        .exists()
    )
    has_member = sa.select(sa.literal(1)).where(member.series_id == catalog.series.c.id).exists()
    for chunk in _chunks(candidates):
        rows = connection.execute(
            sa.select(catalog.series.c.id).where(
                catalog.series.c.id.in_(chunk), has_member, ~hidden_member
            )
        )
        found.update(r[0] for r in rows)
    return found


def _filtered(
    scope: ReaderScope, *, shelf_id: str | None, series_id: str | None
) -> list[sa.ColumnElement[bool]]:
    """The conditions of a filter on the list: one more AND on the one filter, never a way round
    it. A shelf holds a Work when an Edition she may see is filed there; a series holds it when it
    is a member and the series itself shows (`visible_series_ids`: no hidden member)."""
    work, edition, member = catalog.work.c, catalog.edition.c, catalog.series_member.c
    found: list[sa.ColumnElement[bool]] = []
    if shelf_id is not None:
        found.append(
            sa.select(sa.literal(1))
            .where(
                edition.work_id == work.id, edition.shelf_id == shelf_id,
                visible_editions_clause(scope),
            )
            .exists()
        )  # fmt: skip
    if series_id is not None:
        found.append(
            sa.select(sa.literal(1))
            .where(member.work_id == work.id, member.series_id == series_id)
            .exists()
        )
    return found


def list_visible_series(connection: sa.Connection, scope: ReaderScope) -> list[tuple[str, str]]:
    """The series this reader may filter by: `(id, title)`, in title order. A series with a hidden
    member is not listed, nor is its title (`visible_series_ids`)."""
    series = catalog.series.c
    rows = connection.execute(
        sa.select(series.id, series.title).order_by(series.sort_title, series.id)
    ).all()
    shown = visible_series_ids(connection, scope, [str(r.id) for r in rows])
    return [(str(r.id), str(r.title)) for r in rows if str(r.id) in shown]


def count_visible_works(
    connection: sa.Connection,
    scope: ReaderScope,
    *,
    shelf_id: str | None = None,
    series_id: str | None = None,
    extra: Sequence[sa.ColumnElement[bool]] = (),
    cap: int | None = None,
    poor_titles: bool = False,
) -> int:
    """How many Works this reader may see: the same condition as the list, filters included, so a
    total cannot say more than the pages do. `poor_titles`: only the ones whose title says nothing.
    `extra`: more conditions, added to the one filter (a saved selection, M5 L21), never instead of
    it. `cap`: the count stops there (it never reads
    more than `cap` rows), for a caller that bounds its work."""
    if series_id is not None and not visible_series_ids(connection, scope, [series_id]):
        return 0
    conditions = [
        visible_works_clause(scope),
        *_filtered(scope, shelf_id=shelf_id, series_id=series_id),
        *extra,
    ]
    if poor_titles:
        return len(ranked_by_title(connection, scope, conditions, (catalog.work.c.id,), only=True))
    if cap is not None:
        capped = sa.select(sa.literal(1)).select_from(catalog.work).where(*conditions)
        return int(
            connection.execute(
                sa.select(sa.func.count()).select_from(capped.limit(max(cap, 0)).subquery())
            ).scalar_one()
        )
    return int(
        connection.execute(
            sa.select(sa.func.count()).select_from(catalog.work).where(*conditions)
        ).scalar_one()
    )


def _first_covers(
    connection: sa.Connection, scope: ReaderScope, work_ids: list[str]
) -> dict[str, tuple[str, str | None]]:
    """For each Work of a page: the first Edition she may see and a cover among them (an Edition
    she may not see is neither shown nor lends its cover)."""
    edition, field = catalog.edition.c, catalog.metadata_field.c
    rows = connection.execute(
        sa.select(edition.work_id, edition.id, field.value)
        .select_from(
            catalog.edition.outerjoin(
                catalog.metadata_field,
                sa.and_(
                    field.entity_id == edition.id,
                    *_COVER_FIELD_ROWS,
                ),
            )
        )
        .where(edition.work_id.in_(work_ids), visible_editions_clause(scope))
        .order_by(edition.work_id, edition.id)
    ).all()
    found: dict[str, tuple[str, str | None]] = {}
    for row in rows:
        ref: str | None = None
        if row.value is not None:
            try:
                decoded = json.loads(row.value)
            except ValueError:
                decoded = None
            ref = decoded if isinstance(decoded, str) else None
        work_id = str(row.work_id)
        if work_id not in found:
            found[work_id] = (str(row.id), ref)
        elif found[work_id][1] is None and ref is not None:
            found[work_id] = (found[work_id][0], ref)
    return found


def first_visible_covers(
    connection: sa.Connection, scope: ReaderScope, work_ids: list[str]
) -> dict[str, tuple[str, str | None]]:
    """For each Work of `work_ids`: the first Edition this reader may see and a cover among them
    (a Work with none is not in the answer). The ids come in chunks, as everywhere here."""
    found: dict[str, tuple[str, str | None]] = {}
    for chunk in _chunks(work_ids):
        found.update(_first_covers(connection, scope, chunk))
    return found


def list_visible_works(
    connection: sa.Connection,
    scope: ReaderScope,
    *,
    limit: int,
    offset: int,
    recent: bool = False,
    shelf_id: str | None = None,
    series_id: str | None = None,
    extra: Sequence[sa.ColumnElement[bool]] = (),
    titles: str | None = None,
) -> list[VisibleWork]:
    """A page of the Works this reader may see, in title order, or newest first (`recent`: the
    order of creation; the same filter, so the pages of a child hold no hidden Work). A negative
    offset or limit is no page; a page is never longer than `MAX_PAGE`. A filter by shelf or by
    series, or an `extra` condition (a saved selection), only adds a condition to the one filter.
    `titles`: `last` puts the Works with a poor title or no author after the others, `only` keeps
    the ones with a poor title; nothing is hidden by either (see `ranked_by_title`)."""
    if limit <= 0 or offset < 0:
        return []
    if series_id is not None and not visible_series_ids(connection, scope, [series_id]):
        return []  # a series with a hidden member shows no member: it is as if it did not exist
    work = catalog.work.c
    order = (work.created_seq.desc(), work.id.desc()) if recent else (work.sort_title, work.id)
    conditions = [
        visible_works_clause(scope),
        *_filtered(scope, shelf_id=shelf_id, series_id=series_id),
        *extra,
    ]
    size = min(limit, MAX_PAGE)
    if titles is None:
        rows = connection.execute(
            sa.select(work.id, work.title, work.kind)
            .where(*conditions)
            .order_by(*order)
            .limit(size)
            .offset(offset)
        ).all()
    else:
        ranked = ranked_by_title(connection, scope, conditions, order, only=titles == "only")
        chosen = ranked[offset : offset + size]
        found_rows = {
            str(r.id): r
            for r in connection.execute(
                sa.select(work.id, work.title, work.kind).where(work.id.in_(chosen))
            ).all()
        }
        rows = [found_rows[i] for i in chosen if i in found_rows]
    covers = _first_covers(connection, scope, [str(r.id) for r in rows]) if rows else {}
    authors = _first_authors(connection, covers) if rows else {}
    found: list[VisibleWork] = []
    for r in rows:
        edition_id, cover_ref = covers.get(str(r.id), (None, None))
        found.append(
            VisibleWork(
                r.id, r.title, r.kind, edition_id=edition_id, cover_ref=cover_ref,
                author=authors.get(str(r.id)),
            )
        )  # fmt: skip
    return found


CONTRIBUTORS_FIELD: Final = "contributors"


def _unnamed(connection: sa.Connection, scope: ReaderScope, work_ids: Sequence[str]) -> set[str]:
    """The ones of `work_ids` with no contributor named, on the Work or on an Edition this reader
    may see (an Edition hidden from her lends nothing)."""
    field, edition = catalog.metadata_field.c, catalog.edition.c
    named: set[str] = set()
    for chunk in _chunks(work_ids):
        for row in connection.execute(
            sa.select(field.entity_id, field.value).where(
                field.field == CONTRIBUTORS_FIELD,
                field.entity_type == "work",
                field.entity_id.in_(chunk),
            )
        ):
            if names_in(row.value):
                named.add(str(row.entity_id))
        for row in connection.execute(
            sa.select(edition.work_id, field.value)
            .select_from(
                catalog.edition.join(catalog.metadata_field, field.entity_id == edition.id)
            )
            .where(
                field.field == CONTRIBUTORS_FIELD,
                field.entity_type == "edition",
                edition.work_id.in_(chunk),
                visible_editions_clause(scope),
            )
        ):
            if names_in(row.value):
                named.add(str(row.work_id))
    return set(work_ids) - named


def ranked_by_title(
    connection: sa.Connection,
    scope: ReaderScope,
    conditions: Sequence[sa.ColumnElement[bool]],
    order: Sequence[sa.ColumnElement[Any]],
    *,
    only: bool,
) -> list[str]:
    """The ids of the Works under `conditions`, in `order`, with the ones whose title says nothing
    (`is_poor_title`) or who have no author after the others; with `only`, just the poor titles.
    A library is read in one pass of its ids and titles: nothing is hidden, only moved."""
    work = catalog.work.c
    rows = connection.execute(
        sa.select(work.id, work.title).where(*conditions).order_by(*order)
    ).all()
    poor = {str(r.id) for r in rows if is_poor_title(r.title)}
    if only:
        return [str(r.id) for r in rows if str(r.id) in poor]
    unnamed = _unnamed(connection, scope, [str(r.id) for r in rows])
    last = poor | unnamed
    ids = [str(r.id) for r in rows]
    return [i for i in ids if i not in last] + [i for i in ids if i in last]


def _first_name(raw: str) -> str | None:
    """The first name of a `contributors` value: a list of names, or of `{"name": ...}`."""
    try:
        decoded = json.loads(raw)
    except ValueError:
        return None
    first = decoded[0] if isinstance(decoded, list) and decoded else decoded
    if isinstance(first, dict):
        first = first.get("name")
    return (first.strip() or None) if isinstance(first, str) else None


def names_in(raw: str) -> list[str]:
    """Every name of a `contributors` value (names, or `{"name": ...}`), none empty."""
    try:
        decoded = json.loads(raw)
    except ValueError:
        return []
    found: list[str] = []
    for entry in decoded if isinstance(decoded, list) else [decoded]:
        name = entry.get("name") if isinstance(entry, dict) else entry
        if isinstance(name, str) and name.strip():
            found.append(name.strip())
    return found


def contributor_names(connection: sa.Connection, work_id: str, edition_id: str) -> list[str]:
    """The contributors named on the Work, else on the Edition, in the order they were given; none
    when nobody said. Unscoped: the caller has already decided that this reader may see both."""
    field = catalog.metadata_field.c
    rows = connection.execute(
        sa.select(field.entity_type, field.value)
        .where(
            field.field == CONTRIBUTORS_FIELD,
            sa.or_(
                sa.and_(field.entity_type == "work", field.entity_id == work_id),
                sa.and_(field.entity_type == "edition", field.entity_id == edition_id),
            ),
        )
        .order_by(field.entity_type.desc(), field.lang)  # `work` before `edition`
    ).all()
    for kind in ("work", "edition"):
        for row in rows:
            if row.entity_type == kind and (names := names_in(row.value)):
                return names
    return []


def _first_authors(
    connection: sa.Connection, covers: dict[str, tuple[str, str | None]]
) -> dict[str, str]:
    """For each Work of a page: the first contributor named on the Work, else on the Edition
    she may see (`covers` holds it: an Edition she may not see lends nothing)."""
    field = catalog.metadata_field.c
    owners = {work_id: (work_id, edition_id) for work_id, (edition_id, _) in covers.items()}
    ids = [i for pair in owners.values() for i in pair]
    rows = connection.execute(
        sa.select(field.entity_type, field.entity_id, field.value)
        .where(
            field.field == CONTRIBUTORS_FIELD,
            field.entity_type.in_(("work", "edition")),
            field.entity_id.in_(ids),
        )
        .order_by(field.entity_type, field.entity_id, field.lang)
    ).all()
    names: dict[tuple[str, str], str] = {}
    for row in rows:
        name = _first_name(row.value)
        if name is not None:
            names.setdefault((str(row.entity_type), str(row.entity_id)), name)
    found: dict[str, str] = {}
    for work_id, (_, edition_id) in owners.items():
        name = names.get(("work", work_id)) or names.get(("edition", edition_id))
        if name is not None:
            found[work_id] = name
    return found


@dataclass(frozen=True)
class VisibleEdition:
    edition_id: str
    lang: str
    cover_ref: str | None


def visible_work_title(connection: sa.Connection, scope: ReaderScope, work_id: str) -> str | None:
    """The title of a Work this reader may see; hidden and absent are the same answer: None."""
    return connection.execute(
        sa.select(catalog.work.c.title).where(
            catalog.work.c.id == work_id, visible_works_clause(scope)
        )
    ).scalar()


def visible_series_title(
    connection: sa.Connection, scope: ReaderScope, series_id: str
) -> str | None:
    """The title of a series this reader may open (`visible_series_ids`), else None."""
    if not visible_series_ids(connection, scope, [series_id]):
        return None
    return connection.execute(
        sa.select(catalog.series.c.title).where(catalog.series.c.id == series_id)
    ).scalar()


def visible_editions_of_work(
    connection: sa.Connection, scope: ReaderScope, work_id: str
) -> list[VisibleEdition]:
    """The Editions of a Work this reader may see, with their language and cover. A Work she may
    not see has none (an Edition is visible only through a visible Work), so an absent and a
    hidden Work give the same empty list."""
    edition, field = catalog.edition.c, catalog.metadata_field.c
    rows = connection.execute(
        sa.select(edition.id, edition.lang, field.value)
        .select_from(
            catalog.edition.outerjoin(
                catalog.metadata_field,
                sa.and_(field.entity_id == edition.id, *_COVER_FIELD_ROWS),
            )
        )
        .where(edition.work_id == work_id, visible_editions_clause(scope))
        .order_by(edition.lang, edition.id)
    ).all()
    found: list[VisibleEdition] = []
    for row in rows:
        ref: str | None = None
        if row.value is not None:
            try:
                decoded = json.loads(row.value)
            except ValueError:
                decoded = None
            ref = decoded if isinstance(decoded, str) else None
        found.append(VisibleEdition(str(row.id), str(row.lang), ref))
    return found


def visible_work_sheet(
    connection: sa.Connection, scope: ReaderScope, work_id: str
) -> tuple[VisibleWork, list[str], str | None] | None:
    """What a reader's sheet of one Work says: the Work as the list shows it (`list_visible_works`,
    the one filter, so a Work hidden from this reader and an absent one are the same None), its
    contributors and its summary (the Work's, else a described field of its Edition). Unscoped past
    the filter: the Edition read is the one the filter gave."""
    found = list_visible_works(
        connection, scope, limit=1, offset=0, extra=[catalog.work.c.id == work_id]
    )
    if not found:
        return None
    work = found[0]
    if work.edition_id is None:
        return work, [], None
    authors = contributor_names(connection, work.work_id, work.edition_id)
    described = connection.execute(
        sa.select(catalog.work.c.description).where(catalog.work.c.id == work.work_id)
    ).scalar()
    summary = (described or "").strip() or None
    if summary is None:
        field = catalog.metadata_field.c
        for value in connection.execute(
            sa.select(field.value)
            .where(
                field.entity_type == "edition", field.entity_id == work.edition_id,
                field.field == "description",
            )
            .order_by(field.lang)
        ).scalars():  # fmt: skip
            try:
                decoded = json.loads(value)
            except ValueError:
                continue
            if isinstance(decoded, str) and decoded.strip():
                summary = decoded.strip()
                break
    return work, authors, summary


def shelf_open_to(scope: ReaderScope, shelf_max_age: int | None) -> bool:
    """Whether a shelf may be named to this reader (the name of a shelf is household data): an
    unrestricted reader sees every shelf; a reader with a ceiling only the shelves that declare an
    audience below the adult tiers. What a shelf holds is filtered Work by Work, never here."""
    if scope.unrestricted:
        return True
    return is_family_ceiling(shelf_max_age)
