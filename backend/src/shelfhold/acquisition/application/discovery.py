"""Discovering the series of the Suwayomi library (EF-SRC-009, EF-BIB-053 (2), EF-SRC-036).

The library of the service decides which series are followed. A series of it that has no binding
yet (a fresh installation, a series added in Suwayomi since) gets, in **one** transaction, its
Work, its Edition (the language of its sub-source, filed on the adult shelf), its `source_item`,
its binding and its follow, whose watermark is the highest chapter visible: the first cycle asks
for what is new, never for the archive (EF-EXP-053).

Three series are left alone: one under a `series_binding` tombstone (never created), one that an
adopted, still unpaired series would be paired with (the pairing binds it to the Edition that
exists), and one that has nowhere to go (no adult shelf: `series.awaiting_shelf`, told once; its
catalog entry carries the command that leaves the wait: `shelf create`).
"""

import hashlib
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

import sqlalchemy as sa
import structlog
from shelfhold_sdk.age import AgeRating
from shelfhold_sdk.metadata import FieldProposal, Provenance
from shelfhold_sdk.refs import SeriesRef, UnitInfo
from shelfhold_sdk.source import SubSource
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from shelfhold.acquisition.application.series_cover import CoverFetch
from shelfhold.acquisition.application.sub_sources import upsert_sub_sources
from shelfhold.acquisition.domain.failures import Disposition, classify, disposition_of
from shelfhold.acquisition.domain.follow_intent import FollowIntent
from shelfhold.acquisition.domain.watermark import Watermark
from shelfhold.catalog.public import (
    COVER_FIELD,
    Catalog,
    EditionSpec,
    LanguageError,
    content_warning_age,
    edition_key_lang,
    numbered_mark,
    propose_fields,
    track_shelf_changes,
    track_work_changes,
    translation_type_for,
)
from shelfhold.export.public import (
    adult_clause,
    family_clause,
    forget_coverage_unknown,
    pending_pairing,
)
from shelfhold.infrastructure.binding_priority import next_binding_priority
from shelfhold.infrastructure.clock import Clock
from shelfhold.infrastructure.content_trust import Destination, sanitize_upstream_text
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import acquisition, catalog, export
from shelfhold.library.public import SeriesBindingRef, TombstoneGate

__all__ = ["LEGACY_SHELF_KEY", "Discovery", "Notices", "SeriesDiscovery", "decline_pairing"]

log = structlog.get_logger(__name__)

WORK_KIND = "manga"
UNKNOWN_LANGUAGE = "x-unknown"  # `edition set-lang` leaves it (language_unknown)
TITLE_MAX = 200

Emit = Callable[[sa.Connection, str, dict[str, object]], None]
ListUnits = Callable[[SeriesRef], Awaitable[list[UnitInfo]]]
SubSources = Callable[[], Awaitable[list[SubSource]]]
# erases a cover the worker wrote for a series that another cycle created instead
Discard = Callable[[str], None]


BOUND_PREFIX = "b:"  # keys of the `tombstoned` notices of series that already have a binding


def digest(*parts: str) -> str:
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


# The one `awaiting_shelf` row of the shape before L92 (a single row for every source): never
# counted, and removed by the first cycle that writes the rows of a source.
LEGACY_SHELF_KEY = digest("shelf")


class Notices:
    """What the cycle has told and what waits, kept in `follow_notice`: a new process (the job
    builds a `FollowCycle` each time) never tells twice, and a condition that ceases leaves."""

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    @staticmethod
    def _held(connection: sa.Connection, kind: str, own: Callable[[str], bool]) -> set[str]:
        table = acquisition.follow_notice
        return {
            key
            for key in connection.execute(
                sa.select(table.c.key_hash).where(table.c.kind == kind)
            ).scalars()
            if own(key)
        }

    def differs(
        self,
        connection: sa.Connection,
        kind: str,
        current: Mapping[str, str],
        *,
        own: Callable[[str], bool] = lambda _key: True,
    ) -> bool:
        """`sync` would write: a row of `kind` is gone, or a key is new."""
        return self._held(connection, kind, own) != set(current)

    def sync(
        self,
        connection: sa.Connection,
        kind: str,
        current: Mapping[str, str],
        *,
        own: Callable[[str], bool] = lambda _key: True,
    ) -> list[str]:
        """Make the rows of `kind` equal `current` (`key_hash -> subject`); the keys new now.
        Only the rows whose key satisfies `own` are looked at: two producers may share a kind."""
        table = acquisition.follow_notice
        held = self._held(connection, kind, own)
        gone = held - current.keys()
        if gone:
            connection.execute(
                sa.delete(table).where(table.c.kind == kind, table.c.key_hash.in_(gone))
            )
        fresh = [key for key in current if key not in held]
        for key in fresh:
            connection.execute(
                sa.insert(table).values(
                    kind=kind, key_hash=key, subject=current[key], told_at=self._clock.now()
                )
            )
        return fresh

    @staticmethod
    def declined(connection: sa.Connection) -> set[str]:
        table = acquisition.follow_notice
        return set(
            connection.execute(
                sa.select(table.c.subject).where(table.c.kind == "pairing_declined")
            ).scalars()
        )


def decline_pairing(engine: sa.Engine, clock: Clock, export_series_id: str) -> None:
    """The admin says an adopted series has no twin in the library: what looks like one is
    discovered as a series of its own from the next cycle on."""
    table = acquisition.follow_notice
    with write_transaction(engine) as connection:
        connection.execute(
            sqlite_insert(table)
            .values(
                kind="pairing_declined",
                key_hash=digest(export_series_id),
                subject=export_series_id,
                told_at=clock.now(),
            )
            .on_conflict_do_nothing()
        )
        forget_coverage_unknown(connection, export_series_id)


@dataclass
class Discovery:
    created: int = 0
    tombstoned: int = 0
    awaiting_shelf: int = 0
    skipped_pending_pairing: int = 0
    created_unknown_language: int = 0  # filed, `language_unknown` until `edition set-lang`
    editions: list[str] = field(default_factory=list)  # the Editions made now, the enrichment's
    units: dict[str, list[UnitInfo]] = field(default_factory=dict)  # binding -> its listing


class SeriesDiscovery:
    def __init__(
        self,
        engine: sa.Engine,
        clock: Clock,
        plugin_id: str,
        tombstones: TombstoneGate,
        emit: Emit,
        translation_nature: str = "unknown",
        covers: CoverFetch | None = None,
        discard: Discard | None = None,
    ) -> None:
        self._engine = engine
        self._nature = translation_nature
        self._clock = clock
        self._plugin_id = plugin_id
        self._tombstones = tombstones
        self._emit = emit
        self._covers = covers  # EF-BIB-020: the thumbnail of a series, kept as its cover
        self._discard = discard  # the cover of a series another cycle created first
        self._notices = Notices(clock)

    async def run(
        self, library: Sequence[SeriesRef], list_units: ListUnits, sub_sources: SubSources
    ) -> Discovery:
        found = Discovery()
        subs = await sub_sources()
        # kept every cycle, whatever is left to create
        with write_transaction(self._engine) as connection:
            upsert_sub_sources(connection, self._plugin_id, subs)
        with self._engine.connect() as connection:
            known = self._known(connection)
            fresh = [r for r in library if self._key(r) not in known]
            declined = Notices.declined(connection)
            twins = pending_pairing(connection, fresh, declined=declined) if fresh else {}
            shelf_id = self._adult_shelf(connection)
            hold = self._family_hold(connection)
            intents = self._intents(connection)
        held_sources = {s.source_key for s in subs if hold and s.content_warning == "safe"}
        todo: list[SeriesRef] = []
        buried: dict[str, str] = {}
        for ref in fresh:
            if self._tombstoned(ref):
                log.debug("discovery.series_tombstoned", remote_id=ref.remote_id)
                found.tombstoned += 1
                buried[self._digest(ref)] = ref.title
            elif self._key(ref) in twins:
                log.debug("discovery.pairing_pending", remote_id=ref.remote_id)
                found.skipped_pending_pairing += 1
            else:
                todo.append(ref)
        waiting = {
            self._digest(ref): twins[self._key(ref)] for ref in fresh if self._key(ref) in twins
        }
        # without an adult shelf only a held Work can be created: it waits unshelved, in "À classer"
        # (a shelf the admin chose on the add sheet is a place)
        unplaced = [
            r
            for r in todo
            if shelf_id is None
            and r.source_key not in held_sources
            and not (intents.get(self._key(r)) and intents[self._key(r)].shelf_id)
        ]
        todo = [r for r in todo if r not in unplaced]
        # one row per series held back: the screens say how many wait, and the row leaves with the
        # series as soon as a shelf can take it. The key carries the source: `follow.cycle` drives
        # the sources one after the other, and a source only ever writes and removes its own rows.
        self._sync(buried, waiting, awaiting={self._waiting_key(ref): "" for ref in unplaced})
        log.debug(
            "discovery.listed",
            library=len(library),
            new=len(fresh),
            to_create=len(todo),
            known=len(known),
            has_shelf=shelf_id is not None,
        )
        found.awaiting_shelf = len(unplaced)
        if not todo:
            return found
        langs = {s.source_key: s.lang for s in subs}
        warned = {s.source_key: content_warning_age(s.content_warning) for s in subs}
        unknown_age = content_warning_age(None)
        if self._nature == "unknown":  # the kind then decides the discriminant (EF-BIB-049)
            log.info("discovery.translation_nature_unknown", plugin_id=self._plugin_id)
        for ref in todo:
            lang = self._language(langs.get(ref.source_key))
            try:
                units = await list_units(ref)
            except Exception as error:
                failure_class = classify(error)
                if disposition_of(failure_class) is Disposition.PAUSE:
                    raise  # the service cannot be driven: the whole cycle pauses
                log.warning("follow.discovery_skipped", failure_class=failure_class)
                continue  # that series' problem: found again at the next cycle
            held = ref.source_key in held_sources
            chosen = intents.get(self._key(ref))
            placed = chosen.shelf_id if chosen and chosen.shelf_id else (None if held else shelf_id)
            # the network is spent before the transaction opens, never inside it
            cover = await self._cover(ref)
            made = self._create(
                ref, lang, placed, chosen.watermark() if chosen else _watermark(units),
                # a series whose sub-source was not listed is not known to be safe either
                suggested=warned.get(ref.source_key, unknown_age), cover=cover,
            )  # fmt: skip
            log.debug(
                "discovery.series_created",
                binding_id=None if made is None else made[0],
                remote_id=ref.remote_id,
                units=len(units),
                language=lang,
            )
            if made is not None:
                binding_id, edition_id = made
                found.created += 1
                found.created_unknown_language += int(lang is None)
                found.editions.append(edition_id)
                found.units[binding_id] = units
            elif cover is not None and self._discard is not None:
                # another cycle created the series: the image fetched for nothing leaves `/data`
                if not self._cover_held(cover):
                    self._discard(cover)
        return found

    def _cover_held(self, cover: str) -> bool:
        """Whether an Edition already carries this cover: the store is content-addressed, so two
        series with the same picture share one file, and erasing it would blank the other one."""
        t = catalog.metadata_field.c
        with self._engine.connect() as connection:
            return bool(
                connection.execute(
                    sa.select(sa.func.count())
                    .select_from(catalog.metadata_field)
                    .where(t.field == COVER_FIELD, t.value.contains(f'"{cover}"'))
                ).scalar_one()
            )

    async def _cover(self, ref: SeriesRef) -> str | None:
        """The reference of the cover the worker made from the service's thumbnail, or None: a
        series that gives none, a service that does not answer, an image the worker refuses."""
        if self._covers is None or ref.cover is None:
            return None
        return await self._covers(ref.cover)

    # -- what is told, what waits -------------------------------------------------------------
    def _sync(
        self, buried: dict[str, str], waiting: dict[str, str], *, awaiting: Mapping[str, str]
    ) -> None:
        """Persist the conditions (so no process tells them twice) and announce the new ones.
        `awaiting`: one entry per series the library holds that has no shelf to be filed on."""
        with write_transaction(self._engine) as connection:
            for _ in self._notices.sync(
                connection, "tombstoned", buried, own=lambda key: not key.startswith(BOUND_PREFIX)
            ):
                self._emit(connection, "series.tombstoned_upstream", {"count": 1})
            fresh = self._notices.sync(
                connection, "awaiting_shelf", awaiting, own=self._own_waiting
            )
            if fresh:  # one row per series, one notice: the count says how many wait (L92)
                self._emit(connection, "series.awaiting_shelf", {"count": len(fresh)})
            self._notices.sync(connection, "pending_pairing", waiting)

    # -- what exists ------------------------------------------------------------------------
    @staticmethod
    def _intents(connection: sa.Connection) -> dict[tuple[str, str], FollowIntent]:
        """What the add sheet chose for the series that were followed from it (M3 L42)."""
        request = acquisition.follow_request
        rows = connection.execute(
            sa.select(
                request.c.source_key, request.c.remote_id, request.c.mode,
                request.c.from_number, request.c.shelf_id,
            ).where(request.c.mode.is_not(None))
        )  # fmt: skip
        return {
            (row.source_key, row.remote_id): FollowIntent(
                mode=row.mode, from_number=row.from_number, shelf_id=row.shelf_id
            )
            for row in rows
        }

    def _key(self, ref: SeriesRef) -> tuple[str, str]:
        return (ref.source_key, ref.remote_id)

    def _digest(self, ref: SeriesRef) -> str:
        return digest(self._plugin_id, ref.source_key, ref.remote_id)

    def _waiting_key(self, ref: SeriesRef) -> str:
        """The key of this series' wait for a shelf: the source is part of it, so that the rows of
        the sources that are not running are left alone."""
        return f"{self._plugin_id}:{self._digest(ref)}"

    def _own_waiting(self, key: str) -> bool:
        """The rows of this source, and the one row of the shape before L92 (`digest("shelf")`),
        which the first cycle of a source removes with its own."""
        return key.startswith(f"{self._plugin_id}:") or key == LEGACY_SHELF_KEY

    def _known(self, connection: sa.Connection) -> set[tuple[str, str]]:
        """Series that have a binding, whatever its state: a removed one is reactivated, never
        created a second time."""
        item, binding = acquisition.source_item, acquisition.source_binding
        rows = connection.execute(
            sa.select(item.c.source_key, item.c.remote_id)
            .select_from(binding.join(item, item.c.id == binding.c.source_item_id))
            .where(item.c.plugin_id == self._plugin_id)
        )
        return {(r.source_key, r.remote_id) for r in rows}

    @staticmethod
    def _family_hold(connection: sa.Connection) -> bool:
        """ "Retenir tant que non classé" (EF-EXP-050): some shelf below 18+ asks it. A Work from a
        sub-source that flags nothing is then filed nowhere until an admin rates it, so that it is
        not shelved with the adults and moved afterwards (the reading position would be lost)."""
        shelf, destination = export.shelf, export.shelf_destination
        return bool(
            connection.execute(
                sa.select(sa.func.count())
                .select_from(shelf.join(destination, destination.c.shelf_id == shelf.c.id))
                .where(
                    destination.c.enabled,
                    shelf.c.hold_until_rated,
                    family_clause(shelf.c.max_age_rating),
                )
            ).scalar_one()
        )

    @staticmethod
    def _adult_shelf(connection: sa.Connection) -> str | None:
        """The adult shelf that has an enabled destination: the first one created."""
        shelf, destination = export.shelf, export.shelf_destination
        return connection.execute(
            sa.select(shelf.c.id)
            .join(destination, destination.c.shelf_id == shelf.c.id)
            .where(
                destination.c.enabled,
                adult_clause(shelf.c.max_age_rating),
            )
            .order_by(shelf.c.id)
            .limit(1)
        ).scalar()

    def _tombstoned(self, ref: SeriesRef) -> bool:
        candidate = SeriesBindingRef(self._plugin_id, ref.source_key, ref.remote_id)
        return bool(self._tombstones.check(candidate, root_id=None).blocked)

    @staticmethod
    def _language(lang: str | None) -> str | None:
        """The language of the sub-source as an Edition key allows it; `None` for `mul`, for a
        sub-source the service did not list and for a tag without a script: the Edition is then
        filed as `x-unknown` and waits for `edition set-lang` (`language_unknown`)."""
        if lang is None or lang == "mul":
            return None
        try:
            return str(edition_key_lang(lang))
        except LanguageError:
            return None

    @staticmethod
    def _title(ref: SeriesRef) -> str:
        """An upstream title is untrusted text: cleaned, bounded, and the remote identifier when
        nothing is left of it."""
        for text in (ref.title, ref.remote_id):
            clean = sanitize_upstream_text(
                text, destination=Destination.PLAIN, max_length=TITLE_MAX
            )
            if clean.strip():
                return clean.strip()
        return "?"

    # -- the five rows, in one transaction ------------------------------------------------------
    def _create(
        self, ref: SeriesRef, lang: str | None, shelf_id: str | None, mark: Watermark | None,
        *, suggested: AgeRating | None = None, cover: str | None = None,
    ) -> tuple[str, str] | None:  # fmt: skip
        """Work, Edition, `source_item`, binding and follow, all or none. Read again under the
        write lock: two cycles racing leave one of each. `(binding, edition)`; `None`: another
        cycle got there first. `cover` is a reference the worker made before this transaction."""
        now = self._clock.now()
        translation_type = translation_type_for(self._nature)
        with self._engine.connect() as connection:
            connection.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
            with connection.begin():
                if self._key(ref) in self._known(connection):
                    return None
                books = Catalog(connection)
                work_id = books.create_work(WORK_KIND, self._title(ref))
                if lang is None:  # no key can carry it: the shape adoption uses, set-lang leaves it
                    edition_id = new_ulid()
                    connection.execute(
                        sa.insert(catalog.edition).values(
                            id=edition_id, work_id=work_id, lang=UNKNOWN_LANGUAGE,
                            translation_type=translation_type, media="images",
                        )
                    )  # fmt: skip
                else:
                    edition_id = books.ensure_edition(
                        EditionSpec(
                            work_id, lang, translation_type=translation_type, media="images"
                        )
                    ).id
                with track_shelf_changes(connection, edition_ids=[edition_id]):
                    connection.execute(
                        sa.update(catalog.edition)
                        .where(catalog.edition.c.id == edition_id)
                        .values(shelf_id=shelf_id)
                    )
                if cover is not None:  # the thumbnail the service gave (EF-BIB-020)
                    propose_fields(
                        connection, {"edition": edition_id},
                        [FieldProposal(
                            entity_type="edition", field=COVER_FIELD, value=cover,
                            confidence=0.5,
                            provenance=Provenance(provider=self._plugin_id, fetched_at=now),
                        )],
                        now=now, origin="source",
                    )  # fmt: skip
                if suggested is not None:  # the sub-source says X (`isNsfw`): never a rating
                    with track_work_changes(connection, [work_id], now=now):
                        connection.execute(
                            sa.insert(catalog.age_suggestion).values(
                                id=new_ulid(), entity_type="edition", entity_id=edition_id,
                                value=suggested.min_age, x=suggested.x,
                                provenance="sub_source", seen_at=now,
                            )
                        )  # fmt: skip
                item_id = self._source_item(connection, ref, now)
                binding_id = new_ulid()
                connection.execute(
                    sa.insert(acquisition.source_binding).values(
                        id=binding_id, work_id=work_id, edition_id=edition_id,
                        source_item_id=item_id, active=True,
                        priority=next_binding_priority(connection, edition_id),
                    )
                )  # fmt: skip
                follow = acquisition.series_follow
                # No numbered chapter yet: the watermark stays null, the first numbered look sets it
                values = (
                    {}
                    if mark is None
                    else {
                        "follow_from_segment": mark.segment,
                        "follow_from_number": format(mark.number, "f"),
                        "follow_from_norm_by": "number@1",
                        "updated_at": now,
                    }
                )
                connection.execute(
                    sqlite_insert(follow)
                    .values(edition_id=edition_id, work_id=work_id, **values)
                    .on_conflict_do_nothing(index_elements=["edition_id"])
                )
                return binding_id, edition_id

    def _source_item(self, connection: sa.Connection, ref: SeriesRef, now: object) -> str:
        item = acquisition.source_item
        found = connection.execute(
            sa.select(item.c.id).where(
                item.c.plugin_id == self._plugin_id,
                item.c.source_key == ref.source_key,
                item.c.remote_id == ref.remote_id,
            )
        ).scalar()
        if found:
            return str(found)
        item_id = new_ulid()
        connection.execute(
            sa.insert(item).values(
                id=item_id, plugin_id=self._plugin_id, source_key=ref.source_key,
                remote_id=ref.remote_id, memo=ref.memo, memo_version=ref.memo_version,
                last_seen=now,
            )
        )  # fmt: skip
        return item_id


def _watermark(units: Sequence[UnitInfo]) -> Watermark | None:
    """The highest numbered chapter visible, `(segment, number)`: a more recent segment is beyond
    whatever its number (I34). `None` while nothing is numbered: the first numbered look then
    takes the watermark (the archive that shows up late is not asked for)."""
    marks = [m for u in units if (m := numbered_mark(u.number, u.source_order)) is not None]
    if not marks:
        return None
    return max(
        (Watermark.of(segment, Decimal(number)) for segment, number in marks),
        key=lambda w: (w.ordinal, w.number),
    )
