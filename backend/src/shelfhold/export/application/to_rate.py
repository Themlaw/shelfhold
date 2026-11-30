"""The Works that wait in "À classer" (EF-EXP-048, EF-BIB-055, EF-INT-023).

Two reasons put an unrated Work there, and each is a waiting state with `rate` as its exit:

- `follow_suspended`: it came with the adoption of a library the children can read; following is
  suspended for it alone, the rest of the shelf goes on (`shelf.follow_suspended`);
- `rating_pending`: a shelf below 18+ exists, or a child profile does, and an Edition of the Work
  nobody rated waits out of it (held until rated, withdrawn, or new since the last rating). A
  child sees only what an admin rated, whatever shelf it is on: with a child profile every
  unrated Edition waits, so the way to rate it is never hidden behind the existence of a shelf.

`status`, the batch of `rate` and the screen of L12 all read this one list.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, replace

import sqlalchemy as sa
from sqlalchemy import Connection

from shelfhold.catalog.public import EditionSuggestion, RatingService
from shelfhold.export.domain.bindings import family_clause
from shelfhold.infrastructure.follow_suspended import suspended_work_ids
from shelfhold.infrastructure.schema import catalog, export, identity

__all__ = [
    "FOLLOW_SUSPENDED",
    "RATING_PENDING",
    "SUGGESTION_ABOVE",
    "ToRate",
    "batch_token",
    "rateable",
    "to_rate",
]

FOLLOW_SUSPENDED = "follow_suspended"
RATING_PENDING = "rating_pending"
SUGGESTION_ABOVE = "suggestion_above"  # rated Work, an Edition a suggested age keeps out
_SUGGESTION_REASON = (
    "an Edition has a suggested age above its rating: rate that Edition to settle it"
)


@dataclass(frozen=True)
class ToRate:
    work_id: str
    title: str
    state: str  # FOLLOW_SUSPENDED | RATING_PENDING | SUGGESTION_ABOVE
    reason: str
    suggestions: tuple[EditionSuggestion, ...] = ()  # open ones above an Edition's age
    rated: bool = False  # the Work itself was rated (`work.rated_at`): only an Edition waits
    age: int | None = None  # the age in place, when it is rated (18 with `age_x` for X)
    age_x: bool = False


def to_rate(connection: Connection) -> list[ToRate]:
    """Every unrated Work that waits, in the order of its id; a suspended one is listed once,
    as `follow_suspended`."""
    work, edition, shelf = catalog.work, catalog.edition, export.shelf
    suspended = suspended_work_ids(connection)
    titles = (
        {
            r.id: (r.title, r.rated_at is not None)
            for r in connection.execute(sa.select(work.c.id, work.c.title, work.c.rated_at))
        }
        if suspended
        else {}
    )
    found = [
        ToRate(
            w, titles[w][0], FOLLOW_SUSPENDED,
            "adopted from a library children can read: following suspended until it is rated",
        )
        for w in sorted(suspended)
        if w in titles and not titles[w][1]
    ]  # fmt: skip
    family = (
        connection.execute(sa.select(shelf.c.id).where(family_clause(shelf.c.max_age_rating)))
        .scalars()
        .all()
    )
    has_child = (
        connection.execute(
            sa.select(identity.user.c.id).where(identity.user.c.role == "child").limit(1)
        ).first()
        is not None
    )
    if not family and not has_child:
        return found
    # with a child profile, an unrated Edition is hidden from her on any shelf: all of them wait
    on_shelf = (
        sa.true()
        if has_child
        else sa.or_(edition.c.shelf_id.is_(None), edition.c.shelf_id.in_(family))
    )
    on_family = set(connection.execute(sa.select(edition.c.id).where(on_shelf)).scalars())
    above: dict[str, list[EditionSuggestion]] = {}
    for suggestion in RatingService().open_suggestions(connection):
        if suggestion.edition_id in on_family:
            above.setdefault(suggestion.work_id, []).append(suggestion)
    rows = connection.execute(
        sa.select(work.c.id, work.c.title, work.c.rated_at, work.c.age_rating, work.c.age_x)
        .distinct()
        .select_from(work.join(edition, edition.c.work_id == work.c.id))
        .where(
            edition.c.rated_at.is_(None),
            on_shelf,
        )
        .order_by(work.c.id)
    )
    found += [
        ToRate(
            r.id, r.title, RATING_PENDING,
            "an Edition nobody rated waits out of the shelves below 18+",
            rated=r.rated_at is not None,
            age=None if r.age_rating is None else int(r.age_rating),
            age_x=bool(r.age_x),
        )
        for r in rows
        if r.id not in suspended
    ]  # fmt: skip
    listed = {i.work_id for i in found}
    found = [replace(i, suggestions=tuple(above.get(i.work_id, ()))) for i in found]
    if above.keys() - listed:  # rated Works whose Edition a higher suggestion keeps out
        titles_above = {
            r.id: r.title
            for r in connection.execute(
                sa.select(work.c.id, work.c.title).where(work.c.id.in_(above.keys() - listed))
            )
        }
        found += [
            ToRate(
                w,
                titles_above[w],
                SUGGESTION_ABOVE,
                _SUGGESTION_REASON,
                tuple(above[w]),
                rated=True,
            )
            for w in sorted(titles_above)
        ]
    return found


def rateable(items: Sequence[ToRate]) -> list[ToRate]:
    """What a batch rates: the Works nobody rated (`work.rated_at` empty), and only those.

    A Work that is already rated and waits only because an Edition arrived or a suggestion is above
    (`rating_pending` with `rated`, `suggestion_above`) is settled by `rate` of that Edition or of
    the Work alone: rating it again at the age of a batch could lower an administrator's decision
    and widen what a child sees (M4 L28, relecture adverse M1)."""
    return [i for i in items if i.state != SUGGESTION_ABOVE and not i.rated]


def batch_token(items: Sequence[ToRate], age: str) -> str:
    """What the admin types to rate them all: the count and a digest of which Works at which age,
    so a list that moved since it was read is not confirmed by an old token."""
    digest = hashlib.sha256("\n".join([age, *sorted(i.work_id for i in items)]).encode())
    return f"{len(items)}-{digest.hexdigest()[:8]}"
