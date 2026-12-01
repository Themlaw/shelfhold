"""The Work, Edition, Unit and Variant of a file dropped in the import folder (EF-SRC-012,
EF-BIB-025).

The same road as a file a source hands over (`NativeAcquirer._record_request`): a binding to a
source item of the native `import_folder` source, the Edition filed through `file_new_edition`
(the one door, so a shelf below 18+ never takes it unrated, EF-BIB-055), the Unit and Variant by
`Catalog.ingest`.

**One series, one Work.** The files of one series are not one Work each: what the path and the file
say of themselves (`library/domain/import_layout.py`) names the series, and every file of that
series becomes a Unit (a chapter, a volume) of one Edition of one Work. The source item of the
series is `series:<media>:<key>`, the key being the series title folded (case, accents, spaces and
punctuation do not count: `one piece` and `One Piece` are one). A file that arrives later, in any
order, from any drop, finds the series by that key and joins it. Two series of one title whose
authors clearly differ are two Works (`#2`...); a second language of one series is a second Edition
of the same Work (`~lang`). Nothing says they are one and nothing says they differ: they join.

The Variant is keyed by the file's own hash (`remote_unit_id`), so the same bytes dropped twice find
the same Variant, and a Unit already holding the number of another file is reported by the usual
numbering conflict, never overwritten. A file whose series could not be read is a series of one:
what the name says.

What a file says that the series did not yet have is added and never replaces what is there: the
authors, the summary, the reading direction, the other names the series was found under (the
folder's, when the file's own series differs), the cover (the first page of the first chapter or
volume, replaced only by an earlier one and never over a cover typed by hand). An age a file
declares is a suggestion and never a rating; a file that joins a rated series and does not declare
at least its age holds the Edition back (EF-BIB-055, J-PAR-2) until an admin rates it again.

The source item of a file made before this road (`remote_id` = the file's hash, one Work per file)
is still found by that hash, so a replay after a crash never makes a second one: `import regroup`
is what turns those into series.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import sqlalchemy as sa
from shelfhold_sdk.age import AgeRating, from_comicinfo
from shelfhold_sdk.metadata import FieldProposal, Provenance
from sqlalchemy import Connection, Engine

from shelfhold.acquisition.application.acquire import UNKNOWN_LANGUAGE, _shelf
from shelfhold.catalog.public import (
    LANG_NORMALIZER_ID,
    BindingRef,
    Catalog,
    IncomingUnit,
    LanguageError,
    RatingService,
    content_warning_age,
    contributor_names,
    edition_key_lang,
    file_new_edition,
    propose_fields,
    suggest_age,
)
from shelfhold.infrastructure.binding_priority import next_binding_priority
from shelfhold.infrastructure.clock import Clock
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.schema import acquisition, catalog
from shelfhold.library.public import ImportItem, Placement, authors_compatible

__all__ = ["IMPORT_PLUGIN", "PROVIDER", "Candidate", "ImportTargets", "series_source_id"]

IMPORT_PLUGIN = "import_folder"
PROVIDER = "import_folder"  # who said the fields this road writes (`metadata_field.provider`)
SERIES_PREFIX = "series:"
# what the file is -> (kind of Work, media of the Edition, kind of Unit)
_SHAPES = {
    "cbz": ("comic", "images", "chapter"),
    "epub": ("ebook", "text", "book"),
    "pdf": ("ebook", "text", "book"),
}
_COVER = "cover"
MAX_DESCRIPTION = 4000


def series_source_id(media: str, key: str) -> str:
    """The `remote_id` of the source item that stands for a series of this media and key."""
    return f"{SERIES_PREFIX}{media}:{key}"


def _key_of(placement: Placement) -> str:
    """The key of a series: its folded title, or, for a title that has no letter nor digit, a hash
    of it (a series is never lost for being written in symbols)."""
    if placement.key:
        return placement.key
    return "x" + hashlib.sha256(placement.series.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class _Series:
    work_id: str
    edition_id: str
    binding_id: str
    created: bool  # the Work was made by this file
    joined: bool  # an existing series took the file


@dataclass(frozen=True)
class Candidate:
    remote_id: str
    binding_id: str
    work_id: str
    edition_id: str
    lang: str
    authors: tuple[str, ...]


class ImportTargets:
    def __init__(
        self,
        engine: Engine,
        clock: Clock,
        *,
        shelf_id: str | None = None,
        make_cover: Callable[[bytes], str | None] | None = None,
    ) -> None:
        self._engine = engine
        self._clock = clock
        self._shelf = shelf_id
        self._make_cover = make_cover  # the bytes of a page -> the reference of a cover, or None

    def __call__(self, item: ImportItem) -> tuple[str, str]:
        work_kind, media, unit_kind = _SHAPES[item.kind]
        now = self._clock.now()
        placement = item.placement
        if item.kind == "cbz" and placement is not None and placement.is_manga:
            work_kind = "manga"  # the file (or its folder) says so: not a western comic
        wants_cover = False
        with self._engine.connect() as connection:
            connection.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
            with connection.begin():
                series = self._series(connection, item, placement, work_kind, media, now)
                number = None if placement is None else placement.raw_number
                result = Catalog(connection).ingest(
                    IncomingUnit(
                        binding=BindingRef(series.binding_id, series.edition_id),
                        remote_unit_id=item.sha256.removeprefix("sha256:"), raw_number=number,
                        seen_at=now, title=item.title if placement is None else placement.title,
                        kind=unit_kind,
                        source_order=(
                            self._next_order(connection, series.edition_id)
                            if number is None and placement is not None else 0
                        ),
                    )
                )  # fmt: skip
                if placement is not None:
                    self._place(connection, series, placement, result.unit_id, now)
                    wants_cover = item.cover is not None and self.is_first(
                        connection, series.edition_id, result.unit_id
                    )
        if wants_cover and item.cover is not None and self._make_cover is not None:
            self.set_cover(series.edition_id, item.cover, now)
        return result.unit_id, result.variant_id

    # -- the series ---------------------------------------------------------------------------

    def _series(
        self, connection: Connection, item: ImportItem, placement: Placement | None,
        work_kind: str, media: str, now: datetime,
    ) -> _Series:  # fmt: skip
        digest = item.sha256.removeprefix("sha256:")
        old = self._by_remote_id(connection, digest)
        if old is not None:  # made before the series road, or by a replay of this very file
            return _Series(old.work_id, old.edition_id, old.binding_id, False, False)
        if placement is None or self.standalone(placement):
            title = item.title if placement is None else placement.series
            language = "" if placement is None else self.language_of(placement.language)
            return self._create(
                connection, digest, work_kind, media, title, language, item.trust, now
            )
        base = series_source_id(media, _key_of(placement))
        language = self.language_of(placement.language)
        candidates = [
            c for c in self.candidates(connection, base)
            if authors_compatible(placement.authors, c.authors)
        ]  # fmt: skip
        if candidates:
            chosen = self.of_language(candidates, language)
            if chosen is not None:
                return _Series(chosen.work_id, chosen.edition_id, chosen.binding_id, False, True)
            first = candidates[0]  # the series has no Edition of that language: another one
            return self._new_edition(connection, first, base, media, language, item.trust, now)
        taken = {c.remote_id for c in self.candidates(connection, base)}
        source = base
        number = 2
        while source in taken or self.source_exists(connection, source):
            source = f"{base}#{number}"
            number += 1
        return self._create(
            connection, source, work_kind, media, placement.series, language, item.trust, now
        )

    @staticmethod
    def standalone(placement: Placement) -> bool:
        """A file with no number whose only claim to a series is its own name: one book, never
        grouped with another of the same title (EF-BIB-004: the title alone never merges; two
        copies of it are only suggested to the admin). A folder or the file's own series word is
        a claim; so is a number."""
        return placement.number is None and placement.origins.get("series") in ("name", "title")

    @staticmethod
    def language_of(raw: str) -> str:
        """The language an Edition key takes (`en`, `fr`, `ja`), or `` when the file says none or
        says one the normalizer refuses."""
        if not raw.strip():
            return ""
        try:
            return str(edition_key_lang(raw.strip()))
        except LanguageError:
            return ""

    @staticmethod
    def of_language(candidates: list[Candidate], language: str) -> Candidate | None:
        """The Edition a file of this language joins: the series' own when the file says none, or
        when that Edition's language is not known; else the one of its language."""
        if not language:
            return candidates[0]
        for c in candidates:
            if c.lang == language:
                return c
        for c in candidates:
            if c.lang == UNKNOWN_LANGUAGE:
                return c
        return None

    @staticmethod
    def _by_remote_id(connection: Connection, remote_id: str) -> Candidate | None:
        source, binding = acquisition.source_item, acquisition.source_binding
        row = connection.execute(
            sa.select(binding.c.id, binding.c.work_id, binding.c.edition_id)
            .select_from(binding.join(source, source.c.id == binding.c.source_item_id))
            .where(source.c.plugin_id == IMPORT_PLUGIN, source.c.remote_id == remote_id)
        ).first()
        if row is None:
            return None
        return Candidate(remote_id, row.id, row.work_id, row.edition_id, "", ())

    @staticmethod
    def source_exists(connection: Connection, remote_id: str) -> bool:
        source = acquisition.source_item
        return (
            connection.execute(
                sa.select(source.c.id).where(
                    source.c.plugin_id == IMPORT_PLUGIN, source.c.remote_id == remote_id
                )
            ).first()
            is not None
        )

    @staticmethod
    def candidates(connection: Connection, base: str) -> list[Candidate]:
        """The series already filed under this key: every spelling of `base` (`#n` a homonym by
        another author, `~lang` the same series in another language), oldest first."""
        source, binding, edition = (
            acquisition.source_item, acquisition.source_binding, catalog.edition
        )  # fmt: skip
        rows = connection.execute(
            sa.select(
                source.c.remote_id, binding.c.id, binding.c.work_id, binding.c.edition_id,
                edition.c.lang,
            )
            .select_from(
                binding.join(source, source.c.id == binding.c.source_item_id)
                .join(edition, edition.c.id == binding.c.edition_id)
            )
            .where(source.c.plugin_id == IMPORT_PLUGIN, source.c.remote_id.like(base + "%"))
            .order_by(binding.c.work_id, binding.c.id)
        ).all()  # fmt: skip
        found: list[Candidate] = []
        for row in rows:
            if row.remote_id != base and not row.remote_id.startswith((base + "#", base + "~")):
                continue  # another key that only starts like this one
            names = tuple(contributor_names(connection, row.work_id, row.edition_id))
            found.append(
                Candidate(row.remote_id, row.id, row.work_id, row.edition_id, row.lang, names)
            )
        return found

    def _create(
        self, connection: Connection, source_id: str, work_kind: str, media: str, title: str,
        language: str, trust: str, now: datetime,
    ) -> _Series:  # fmt: skip
        work_id = Catalog(connection).create_work(work_kind, title)
        edition_id = self._edition(connection, work_id, media, language)
        binding_id = self._bind(connection, source_id, work_id, edition_id, trust, now)
        return _Series(work_id, edition_id, binding_id, True, False)

    def _new_edition(
        self, connection: Connection, like: Candidate, base: str, media: str, language: str,
        trust: str, now: datetime,
    ) -> _Series:  # fmt: skip
        edition_id = self._edition(connection, like.work_id, media, language)
        binding_id = self._bind(
            connection, f"{like.remote_id.split('~')[0]}~{language}", like.work_id, edition_id,
            trust, now,
        )  # fmt: skip
        return _Series(like.work_id, edition_id, binding_id, False, True)

    def _edition(self, connection: Connection, work_id: str, media: str, language: str) -> str:
        edition_id = new_ulid()
        values: dict[str, object] = {"lang": UNKNOWN_LANGUAGE}
        if language:
            values = {"lang": language, "lang_raw": language, "lang_norm_by": LANG_NORMALIZER_ID}
        connection.execute(
            sa.insert(catalog.edition).values(
                id=edition_id, work_id=work_id, translation_type="official", media=media, **values
            )
        )
        kind = connection.execute(
            sa.select(catalog.work.c.kind).where(catalog.work.c.id == work_id)
        ).scalar_one()  # the shelf the kind proposes, when no destination takes it
        file_new_edition(connection, edition_id, self._shelf or _shelf(connection, kind))
        return edition_id

    @staticmethod
    def _bind(
        connection: Connection, source_id: str, work_id: str, edition_id: str, trust: str,
        now: datetime,
    ) -> str:  # fmt: skip
        item_id, binding_id = new_ulid(), new_ulid()
        connection.execute(
            sa.insert(acquisition.source_item).values(
                id=item_id, plugin_id=IMPORT_PLUGIN, source_key=IMPORT_PLUGIN,
                remote_id=source_id, last_seen=now,
            )
        )  # fmt: skip
        connection.execute(
            sa.insert(acquisition.source_binding).values(
                id=binding_id, work_id=work_id, edition_id=edition_id, source_item_id=item_id,
                priority=next_binding_priority(connection, edition_id), active=True,
                content_trust=trust,
            )
        )  # fmt: skip
        return binding_id

    # -- what the file adds -------------------------------------------------------------------

    @staticmethod
    def _next_order(connection: Connection, edition_id: str) -> int:
        unit = catalog.unit
        last = connection.execute(
            sa.select(sa.func.max(unit.c.source_order)).where(
                unit.c.edition_id == edition_id, unit.c.track == "unnumbered"
            )
        ).scalar()
        return 0 if last is None else int(last) + 1

    def _place(
        self, connection: Connection, series: _Series, placement: Placement, unit_id: str,
        now: datetime,
    ) -> None:  # fmt: skip
        self._volume(connection, series.edition_id, unit_id, placement.volume)
        self._describe(connection, series, placement, now)
        self._age(connection, series, placement, now)

    @staticmethod
    def _volume(connection: Connection, edition_id: str, unit_id: str, number: str | None) -> None:
        """The volume a Unit belongs to, made if the Edition has none of that number yet."""
        if number is None:
            return
        volume, unit = catalog.volume, catalog.unit
        found = connection.execute(
            sa.select(volume.c.id).where(
                volume.c.edition_id == edition_id, volume.c.number == number
            )
        ).scalar()
        if found is None:
            found = new_ulid()
            connection.execute(
                sa.insert(volume).values(
                    id=found, edition_id=edition_id, number=number, number_sort=float(number)
                )
            )
        connection.execute(
            sa.update(unit)
            .where(unit.c.id == unit_id, unit.c.volume_id.is_(None))
            .values(volume_id=found)
        )

    @staticmethod
    def _describe(
        connection: Connection, series: _Series, placement: Placement, now: datetime
    ) -> None:
        """Fill what the series does not have yet; never replace what is there."""
        work, field = catalog.work, catalog.metadata_field
        row = connection.execute(
            sa.select(work.c.description, work.c.reading_direction).where(
                work.c.id == series.work_id
            )
        ).one()
        values: dict[str, object] = {}
        summary = placement.summary.strip()
        if summary and not (row.description or "").strip():
            values["description"] = summary[:MAX_DESCRIPTION]
        if placement.direction in ("rtl", "ltr") and row.reading_direction is None:
            values["reading_direction"] = placement.direction
        if values:
            connection.execute(sa.update(work).where(work.c.id == series.work_id).values(**values))
        if placement.authors:
            named = connection.execute(
                sa.select(field.c.entity_id).where(
                    field.c.entity_type == "work",
                    field.c.entity_id == series.work_id,
                    field.c.field == "contributors",
                )
            ).first()
            if named is None:
                provenance = Provenance(provider=PROVIDER, fetched_at=now)
                propose_fields(
                    connection, {"work": series.work_id},
                    [FieldProposal(
                        entity_type="work", field="contributors",
                        value=list(placement.authors), confidence=0.6, provenance=provenance,
                    )],
                    now=now, origin="embedded",
                )  # fmt: skip
                Catalog(connection).credit_work(series.work_id, "aut", list(placement.authors))
        titles = catalog.work_title
        for alias in placement.aliases:
            has = connection.execute(
                sa.select(titles.c.id).where(
                    titles.c.work_id == series.work_id,
                    titles.c.title == alias,
                    titles.c.lang == "und",
                    titles.c.kind == "alt",
                )
            ).first()
            if has is None:
                connection.execute(
                    sa.insert(titles).values(
                        work_id=series.work_id, title=alias, lang="und", kind="alt"
                    )
                )

    @staticmethod
    def _age(connection: Connection, series: _Series, placement: Placement, now: datetime) -> None:
        """What a file declares is a suggestion, never a rating. A file that joins a series an
        admin rated, and does not declare an age at least as high, was seen by nobody: the
        Edition is held back (18+ suggested) until it is rated again (J-PAR-2)."""
        declared: AgeRating | None = from_comicinfo(placement.age) if placement.age else None
        if declared is not None:
            suggest_age(
                connection, "edition", series.edition_id, declared, provenance="comicinfo", now=now
            )
        if not series.joined:
            return
        rated = RatingService().effective_age_of(connection, series.work_id)
        if rated is None or (declared is not None and not declared < rated):
            return
        unknown = content_warning_age(None)  # not known to be safe: 18+
        if unknown is not None:
            suggest_age(connection, "edition", series.edition_id, unknown, provenance="import",
                        now=now)  # fmt: skip

    def settle(
        self,
        connection: Connection,
        series: Candidate,
        placement: Placement,
        unit_id: str,
        now: datetime,
    ) -> None:
        """What a file adds to the series it now belongs to (the road of a later regroup)."""
        self._place(
            connection, _Series(series.work_id, series.edition_id, series.binding_id, False, True),
            placement, unit_id, now,
        )  # fmt: skip

    # -- the cover ----------------------------------------------------------------------------

    @staticmethod
    def is_first(connection: Connection, edition_id: str, unit_id: str) -> bool:
        """Is this the first Unit of the Edition (the main track, the lowest number, else the
        order they came in)? Its first page is the cover of the series."""
        unit = catalog.unit
        first = connection.execute(
            sa.select(unit.c.id)
            .where(unit.c.edition_id == edition_id)
            .order_by(
                sa.case((unit.c.track == "main", 0), else_=1),
                unit.c.number_sort,
                unit.c.source_order,
                unit.c.id,
            )
            .limit(1)
        ).scalar()
        return first == unit_id

    def set_cover(self, edition_id: str, data: bytes, now: datetime) -> None:
        """The cover, through the decode worker, written only over nothing or over an earlier cover
        of ours: never over one typed by hand, locked, or given by a provider."""
        assert self._make_cover is not None  # noqa: S101 - checked by the caller
        ref = None
        with contextlib.suppress(Exception):  # a page the worker refuses is no cover, not a failure
            ref = self._make_cover(data)
        if ref is None:
            return
        field = catalog.metadata_field
        with write_transaction(self._engine) as connection:
            stored = connection.execute(
                sa.select(field.c.provider, field.c.locked, field.c.value).where(
                    field.c.entity_type == "edition",
                    field.c.entity_id == edition_id,
                    field.c.field == _COVER,
                )
            ).first()
            if stored is not None and (stored.locked or stored.provider != PROVIDER):
                return
            if stored is not None and json.loads(stored.value) == ref:
                return
            propose_fields(
                connection, {"edition": edition_id},
                [FieldProposal(
                    entity_type="edition", field=_COVER, value=ref, confidence=0.5,
                    provenance=Provenance(provider=PROVIDER, fetched_at=now),
                )],
                now=now, origin="import",
            )  # fmt: skip
