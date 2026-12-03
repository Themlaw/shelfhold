"""`GET /api/v1/works` and `GET /api/v1/shelves`, with `?since=` removals (M3 L11, EF-INT-001).

The list of Works is the reader's own view (`reader_scope`, the one filter): a child, by session or
by key, is shown what her ceiling lets through and nothing else. `?since=` brings back what left
that view since the token (see `catalog.application.changes`): never a Work she did not see when
the token was issued, never a title (only ids). A token is opaque and signed (`lists.py`); a forged
one is `invalid_cursor`, one older than the event retention (or newer than the head) is
`resync_required`, and so are more removals than one answer carries.

The list of shelves is the admin's (a child, a member, a key of theirs: 403, before the token is
read): shelves are household settings (their ceiling, who may read them, the switches), and what
they hold is never an age.

The answer carries `since`, the token to send next time, read in the same transaction as the page.
"""

from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import Connection, Engine

from shelfhold.catalog.public import (
    ADMIN_SCOPE,
    TooManyRemovalsError,
    count_visible_works,
    history_marker,
    list_visible_series,
    list_visible_works,
    matching_clause,
    removed_edition_ids,
    removed_ids,
    restore_epoch,
    scope_code,
    visible_work_sheet,
    window,
)
from shelfhold.events.since_key import SinceKey
from shelfhold.export.application.shelves import list_shelf_settings
from shelfhold.identity.public import Principal, reader_scope
from shelfhold.interfaces.http_api.auth import holds_admin_power, require_principal
from shelfhold.interfaces.http_api.lists import (
    decode_since,
    encode_since,
    since_param,
)
from shelfhold.interfaces.http_api.problems import ProblemError
from shelfhold.interfaces.http_api.stats import require_admin
from shelfhold.library.public import cover_hash
from shelfhold.reading.public import reading_units

__all__ = ["build_catalog_lists_router"]

WORKS_KIND = "works"
SHELVES_KIND = "shelves"


class WorkItemOut(BaseModel):
    work_id: str
    title: str
    kind: str
    edition_id: str | None = None  # the first Edition she may see
    cover_hash: str | None = None  # the address of its thumbnail (`/thumbnails/{hash}/{size}`)
    author: str | None = None  # the first of its contributors, when the metadata names one
    # the Unit a reader opens (`/api/reader/unit/{id}/publication`): the one she has under way,
    # else the first with a file, in an Edition she may see; None when no file can be opened
    read_unit_id: str | None = None


class WorkSheetOut(BaseModel):
    """What any reader's sheet of a Work shows. Nothing of the admin's: no path, no source."""

    work_id: str
    title: str
    kind: str
    authors: list[str]  # the contributors the metadata names, in order; empty when nobody said
    summary: str | None
    cover_hash: str | None
    edition_id: str | None  # the first Edition she may see: its Units are `/editions/{id}/units`
    read_unit_id: str | None  # the Unit "Lire" opens (as in the list); None: nothing to read yet


class SeriesChoiceOut(BaseModel):
    id: str
    title: str


class WorksPageOut(BaseModel):
    items: list[WorkItemOut]
    total: int
    series: list[SeriesChoiceOut] | None = None  # only with `facets`: series she may filter by
    since: str  # the token to send next time
    removed: list[str]  # Work ids that left this reader's view since the token (empty without one)
    # Edition ids she may no longer see since the token, though their Work may stay visible
    # through another Edition: a kept copy of one of them goes
    removed_editions: list[str]


class ShelfItemOut(BaseModel):
    id: str
    name: str
    max_age_rating: int | None
    allowed_profiles: list[str]  # profile ids; empty: every profile within the ceiling
    skip_read_upgrades: bool
    purge_upstream: bool  # the erasure of the download after a verified export (reserved)
    link_mode: Literal["copy", "hardlink"]
    hold_until_rated: bool


class ShelvesPageOut(BaseModel):
    items: list[ShelfItemOut]
    since: str
    removed: list[str]


def _removals(
    connection: Connection,
    raw: str | None,
    key: SinceKey,
    kind: str,
    scope: int,
    read: Callable[[int], list[str]],
) -> tuple[str, list[str]]:
    """The next token and the removals after `raw`, both read at the head of one snapshot.

    A token that is not of this reader's scope, of this restore epoch and of this history cannot
    be answered from the events of a Work: the client reloads the list."""
    seen = window(connection)
    epoch = restore_epoch(connection)
    next_token = encode_since(
        seen.head, key=key.value(), kind=kind, epoch=epoch,
        marker=history_marker(connection, seen.head), scope=scope,
    )  # fmt: skip
    if raw is None:
        return next_token, []
    since = decode_since(raw, key=key.value(), kind=kind)
    since.require_not_older_than(seen.floor)  # the events after the token were purged
    if (
        since.seq > seen.head  # not issued yet: a restored backup
        or since.epoch != epoch  # a restore since
        or since.scope != scope  # her ceiling or her role changed since
        or since.marker != history_marker(connection, since.seq)  # another history, same positions
    ):
        raise ProblemError("resync_required")
    try:
        return next_token, read(since.seq)
    except TooManyRemovalsError:
        raise ProblemError("resync_required") from None


def build_catalog_lists_router(get_engine: Callable[[], Engine], key: SinceKey) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["catalog"])

    @router.get("/works", response_model=WorksPageOut)
    def list_works(
        principal: Annotated[Principal, Depends(require_principal)],
        raw: Annotated[str | None, Depends(since_param)],
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
        sort: Annotated[Literal["title", "recent"], Query()] = "title",
        shelf_id: Annotated[str | None, Query(min_length=26, max_length=26)] = None,
        series_id: Annotated[str | None, Query(min_length=26, max_length=26)] = None,
        facets: Annotated[bool, Query()] = False,
        q: Annotated[str | None, Query(max_length=200)] = None,
        check: Annotated[Literal["titles"] | None, Query()] = None,
    ) -> WorksPageOut:
        if check is not None and not holds_admin_power(principal):
            raise ProblemError("forbidden")  # titles to check: the administrator's to correct
        with get_engine().connect() as connection:
            scope = reader_scope(connection, principal.user_id)
            titles = "only" if check else None
            if titles is None and scope.kind == "ceiling" and sort == "title":
                titles = "last"  # a child meets the books that have a name first
            editions: list[str] = []

            def read(seq: int) -> list[str]:
                editions.extend(removed_edition_ids(connection, scope, seq))
                return removed_ids(connection, scope, seq)

            token, removed = _removals(connection, raw, key, WORKS_KIND, scope_code(scope), read)
            matching = matching_clause(connection, q, scope)
            page = list_visible_works(
                connection, scope, limit=limit, offset=offset, recent=sort == "recent",
                shelf_id=shelf_id, series_id=series_id, extra=matching,
                titles=titles,
            )  # fmt: skip
            total = count_visible_works(
                connection,
                scope,
                shelf_id=shelf_id,
                series_id=series_id,
                extra=matching,
                poor_titles=check is not None,
            )
            units = reading_units(connection, principal.user_id, [w.work_id for w in page])
            series = (
                [SeriesChoiceOut(id=i, title=n) for i, n in list_visible_series(connection, scope)]
                if facets else None
            )  # fmt: skip
        return WorksPageOut(
            items=[
                WorkItemOut(
                    work_id=w.work_id, title=w.title, kind=w.kind, edition_id=w.edition_id,
                    cover_hash=cover_hash(w.cover_ref) if w.cover_ref else None,
                    author=w.author, read_unit_id=units.get(w.work_id),
                )
                for w in page
            ],
            total=total, series=series, since=token, removed=removed, removed_editions=editions,
        )  # fmt: skip

    @router.get(
        "/works/{work_id}",
        response_model=WorkSheetOut,
        operation_id="work_sheet",
        responses={404: {"description": "not-found"}},
    )
    def work_sheet(
        work_id: str, principal: Annotated[Principal, Depends(require_principal)]
    ) -> WorkSheetOut:
        with get_engine().connect() as connection:
            scope = reader_scope(connection, principal.user_id)
            found = visible_work_sheet(connection, scope, work_id)
            if found is None:  # hidden and absent answer alike
                raise ProblemError("not_found", headers={"Cache-Control": "no-store"})
            work, authors, summary = found
            units = reading_units(connection, principal.user_id, [work.work_id])
        return WorkSheetOut(
            work_id=work.work_id, title=work.title, kind=work.kind, authors=authors,
            summary=summary, cover_hash=cover_hash(work.cover_ref) if work.cover_ref else None,
            edition_id=work.edition_id, read_unit_id=units.get(work.work_id),
        )  # fmt: skip

    @router.get("/shelves", response_model=ShelvesPageOut)
    def shelves(
        _admin: Annotated[Principal, Depends(require_admin)],
        raw: Annotated[str | None, Depends(since_param)],
    ) -> ShelvesPageOut:
        with get_engine().connect() as connection:
            token, removed = _removals(
                connection, raw, key, SHELVES_KIND, ADMIN_SCOPE,
                lambda seq: removed_ids(connection, None, seq, kind="shelf"),
            )  # fmt: skip
            found = list_shelf_settings(connection)
        return ShelvesPageOut(
            items=[
                ShelfItemOut(
                    id=s.id, name=s.name, max_age_rating=s.max_age_rating,
                    allowed_profiles=list(s.allowed_profiles),
                    skip_read_upgrades=s.skip_read_upgrades, purge_upstream=s.purge_upstream,
                    link_mode=s.link_mode,  # type: ignore[arg-type]
                    hold_until_rated=s.hold_until_rated,
                )
                for s in found
            ],
            since=token, removed=removed,
        )  # fmt: skip

    return router
