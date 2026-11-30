"""`import regroup`: the files imported one by one, before the folder understood series, become
series (EF-SRC-012, EF-BIB-025).

Before `import_layout`, every file of the import folder made a Work of its own, titled after its
file name. This reads them again, with the same eyes as a new drop: the path the file came in by
(`import_entry.rel_path`, which keeps it percent-encoded) and what the stored file says of itself
(its ComicInfo, its OPF). The Works that name one series (same key, authors not clearly different)
are gathered in **one Work, one Edition**: the Units move to it with their identifier (so a read
position, a favourite, a note, a file, still point at them), the emptied Works go into the survivor
like a merge does (`fold_work`: the readers' flags are the union), and the sources that made them
stay bound to the series (a file dropped again is still known by its hash).

Two steps, as every reserved action of the instance:

- `plan()` shows the series that would be made and the Works that would be gathered. It reads, it
  never writes;
- `apply()` does it. **One transaction per series**: a series is gathered whole or not at all, and
  an interrupted run leaves every series either done or untouched; running it again finishes the
  rest (the plan is made from what is there). A time budget cuts a long run at a series boundary
  and says how many are left.

Never touched: a Work that holds more than one Unit or Edition, one whose file has no remembered
path, one that is a book of its own (no number and no folder: the title alone never merges, as in
`ImportTargets`). A Unit whose place is already taken in the series (two files that both say
chapter 6) stays where it was and is reported. The files of the store are read, never changed.
"""

from __future__ import annotations

import os
import stat
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

import sqlalchemy as sa
import structlog
from sqlalchemy import Connection, Engine

from shelfhold.acquisition.application.import_target import (
    IMPORT_PLUGIN,
    SERIES_PREFIX,
    Candidate,
    ImportTargets,
    series_source_id,
)
from shelfhold.catalog.public import (
    PlaceTakenError,
    absorb_edition,
    fold_work,
    move_unit,
    retitle_work,
)
from shelfhold.infrastructure.clock import Clock
from shelfhold.infrastructure.schema import acquisition, catalog, storage
from shelfhold.library.public import (
    Embedded,
    Placement,
    authors_compatible,
    place_file,
    probe_file,
)

__all__ = ["ImportRegroup", "RegroupGroup", "RegroupPlan", "RegroupResult"]

log = structlog.get_logger(__name__)

DEFAULT_BUDGET_S = 20.0
_KINDS = {"images": "cbz", "text": "epub"}
_UNIT_KIND = {"cbz": "chapter", "epub": "book", "pdf": "book"}


@dataclass(frozen=True)
class _Flat:
    """A Work that one file made: one Edition, one Unit."""

    work_id: str
    edition_id: str
    unit_id: str
    digest: str
    media: str
    kind: str  # `cbz`, `epub`, `pdf`
    rel: str
    placement: Placement
    stored: Path | None  # where the file is, for the cover, when it is kept


@dataclass(frozen=True)
class RegroupGroup:
    """One series that would be made, or joined."""

    title: str
    key: str
    media: str
    authors: tuple[str, ...]
    members: tuple[_Flat, ...]
    joins: str | None  # the Work of the series that exists already

    def view(self) -> dict[str, object]:
        return {
            "title": self.title,
            "units": len(self.members),
            "numbers": [m.placement.raw_number or "" for m in self.members],
            "authors": list(self.authors),
            "joins_existing": self.joins is not None,
            "works": [m.work_id for m in self.members],
        }


@dataclass(frozen=True)
class RegroupPlan:
    groups: tuple[RegroupGroup, ...]
    alone: int  # Works left as they are: a book of its own, or nothing to read
    unreadable: int  # of those, Works with no path remembered

    def view(self) -> dict[str, object]:
        return {
            "groups": [g.view() for g in self.groups],
            "merged_works": sum(len(g.members) for g in self.groups),
            "alone": self.alone,
            "unreadable": self.unreadable,
        }


@dataclass
class RegroupResult:
    done: list[dict[str, object]] = field(default_factory=list)
    conflicts: list[dict[str, str]] = field(default_factory=list)
    remaining: int = 0

    def view(self) -> dict[str, object]:
        return {
            "series": len(self.done),
            "merged_works": sum(int(str(d["merged"])) for d in self.done),
            "done": self.done,
            "conflicts": self.conflicts,
            "remaining": self.remaining,
        }


def _natural(placement: Placement, rel: str) -> tuple[int, float, str]:
    number = placement.number
    return (0 if number is not None else 1, float(number) if number is not None else 0.0, rel)


class ImportRegroup:
    def __init__(
        self,
        engine: Engine,
        clock: Clock,
        *,
        store_dir: Path,
        received_path: Callable[[str, str], str],
        make_cover: Callable[[bytes], str | None] | None = None,
    ) -> None:
        self._engine = engine
        self._clock = clock
        self._store = store_dir
        self._received = received_path  # (variant id, extension) -> where a received file lies
        self._targets = ImportTargets(engine, clock, make_cover=make_cover)

    # -- the plan -----------------------------------------------------------------------------

    def plan(self) -> RegroupPlan:
        with self._engine.connect() as connection:
            return self._plan(connection)

    def _plan(self, connection: Connection) -> RegroupPlan:
        flats, alone, unreadable = self._flats(connection)
        by_key: dict[tuple[str, str], list[_Flat]] = {}
        for flat in flats:
            by_key.setdefault((flat.media, flat.placement.key or flat.placement.series), []).append(
                flat
            )
        groups: list[RegroupGroup] = []
        for (media, key), members in sorted(by_key.items()):
            clusters: list[tuple[set[str], list[_Flat]]] = []
            for flat in sorted(members, key=lambda f: _natural(f.placement, f.rel)):
                for names, cluster in clusters:  # two authors who clearly differ: two series
                    if authors_compatible(tuple(names), flat.placement.authors):
                        names.update(flat.placement.authors)
                        cluster.append(flat)
                        break
                else:
                    clusters.append((set(flat.placement.authors), [flat]))
            for names, cluster in clusters:
                authors = tuple(sorted(names))
                joined = self._existing(connection, media, cluster[0].placement, authors)
                if len(cluster) < 2 and joined is None:
                    alone += 1
                    continue
                title = cluster[0].placement.series
                groups.append(
                    RegroupGroup(
                        title,
                        key,
                        media,
                        authors,
                        tuple(cluster),
                        None if joined is None else joined.work_id,
                    )
                )
        return RegroupPlan(tuple(groups), alone, unreadable)

    def _existing(
        self, connection: Connection, media: str, placement: Placement, authors: tuple[str, ...]
    ) -> Candidate | None:
        base = series_source_id(media, placement.key or placement.series)
        found = [
            c for c in self._targets.candidates(connection, base)
            if authors_compatible(authors, c.authors)
        ]  # fmt: skip
        if not found:
            return None
        return (
            self._targets.of_language(found, self._targets.language_of(placement.language))
            or (found[0])
        )

    def _flats(self, connection: Connection) -> tuple[list[_Flat], int, int]:
        source, binding, edition = (
            acquisition.source_item,
            acquisition.source_binding,
            catalog.edition,
        )
        rows = connection.execute(
            sa.select(
                source.c.remote_id, binding.c.work_id, binding.c.edition_id, edition.c.media,
            )
            .select_from(
                binding.join(source, source.c.id == binding.c.source_item_id)
                .join(edition, edition.c.id == binding.c.edition_id)
            )
            .where(
                source.c.plugin_id == IMPORT_PLUGIN,
                sa.not_(source.c.remote_id.like(SERIES_PREFIX + "%")),
            )
            .order_by(binding.c.work_id)
        ).all()  # fmt: skip
        flats: list[_Flat] = []
        alone = unreadable = 0
        for row in rows:
            flat = self._flat(connection, row.remote_id, row.work_id, row.edition_id, row.media)
            if flat is None:
                alone += 1
                continue
            if isinstance(flat, int):
                alone += 1
                unreadable += flat
                continue
            if self._targets.standalone(flat.placement):
                alone += 1
                continue
            flats.append(flat)
        return flats, alone, unreadable

    def _flat(
        self, connection: Connection, digest: str, work_id: str, edition_id: str, media: str
    ) -> _Flat | int | None:
        """The Work as a series member, None when it is not one of one file, 1 when it holds a
        file whose path nobody remembers."""
        unit = catalog.unit
        units = (
            connection.execute(sa.select(unit.c.id).where(unit.c.edition_id == edition_id).limit(2))
            .scalars()
            .all()
        )
        editions = connection.execute(
            sa.select(sa.func.count())
            .select_from(catalog.edition)
            .where(catalog.edition.c.work_id == work_id)
        ).scalar_one()
        if len(units) != 1 or editions != 1:
            return None
        entry = storage.import_entry
        rel = connection.execute(
            sa.select(entry.c.rel_path)
            .where(entry.c.sha256 == f"sha256:{digest}")
            .order_by(sa.case((entry.c.state == "stored", 0), else_=1), entry.c.rel_path)
            .limit(1)
        ).scalar()
        if rel is None or "\x00" in rel:
            return 1
        held = connection.execute(
            sa.select(
                storage.content.c.path, storage.content.c.format, storage.content.c.variant_id
            )
            .where(storage.content.c.unit_id == units[0])
            .order_by(storage.content.c.id)
            .limit(1)
        ).first()
        kind = (
            held.format
            if held is not None and held.format in _UNIT_KIND
            else _KINDS.get(media, "cbz")
        )
        stored = None if held is None else self._locate(held.path, held.variant_id, kind)
        embedded = Embedded()
        if stored is not None:
            try:
                embedded = probe_file(stored, kind, with_cover=False).embedded
            except Exception:  # whatever a hostile file does, it is read on its path alone
                log.warning("import.regroup_unreadable", kind=kind)
        placement = place_file(unquote(rel), embedded, kind)
        return _Flat(work_id, edition_id, units[0], digest, media, kind, rel, placement, stored)

    def _locate(self, kept: str | None, variant_id: str | None, kind: str) -> Path | None:
        """The file of the Unit: the copy kept in the store, else the one received in the library;
        only a plain file, never a link."""
        candidates: list[Path] = []
        if kept and not kept.startswith("/") and ".." not in kept.split("/"):
            candidates.append(self._store / kept)
        if variant_id:
            candidates.append(Path(self._received(variant_id, f".{kind}")))
        for path in candidates:
            try:
                info = os.lstat(path)
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode):
                return path
        return None

    # -- the application ----------------------------------------------------------------------

    def apply(self, *, budget_s: float | None = DEFAULT_BUDGET_S) -> RegroupResult:
        deadline = None if budget_s is None else time.monotonic() + budget_s
        result = RegroupResult()
        plan = self.plan()
        for index, group in enumerate(plan.groups):
            if index and deadline is not None and time.monotonic() > deadline:
                result.remaining = len(plan.groups) - index
                break
            self._apply_group(group, result)
        return result

    def _apply_group(self, group: RegroupGroup, result: RegroupResult) -> None:
        now = self._clock.now()
        with self._engine.connect() as connection:
            connection.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
            with connection.begin():
                edition_id = self._gather(connection, group, result, now)
        if edition_id is not None:
            self._cover(group, edition_id, now)

    def _gather(
        self, connection: Connection, group: RegroupGroup, result: RegroupResult, now: datetime
    ) -> str | None:
        """Gather the members in one series; the Edition that holds them, None if nothing moved."""
        members = [m for m in group.members if self._alone(connection, m)]
        if not members:
            return None
        keep = self._survivor(connection, group, members[0])
        merged = 0
        placed: list[_Flat] = []
        for member in members:
            savepoint = connection.begin_nested()
            try:
                self._move(connection, keep, member, now)
            except PlaceTakenError:
                savepoint.rollback()  # another file holds that place: it stays as it is
                result.conflicts.append(
                    {
                        "series": group.title,
                        "work": member.work_id,
                        "number": (member.placement.raw_number or ""),
                    }
                )
                continue
            savepoint.commit()
            placed.append(member)
            merged += member.work_id != keep.work_id
        retitle_work(connection, keep.work_id, group.title)
        result.done.append(
            {"title": group.title, "units": len(placed), "merged": merged, "work": keep.work_id}
        )
        return keep.edition_id if placed else None

    def _alone(self, connection: Connection, member: _Flat) -> bool:
        """Still the Work of one file: a run that was cut, or another one, may have taken it."""
        unit = catalog.unit
        return (
            connection.execute(
                sa.select(unit.c.id).where(
                    unit.c.id == member.unit_id, unit.c.edition_id == member.edition_id
                )
            ).first()
            is not None
        )

    def _survivor(self, connection: Connection, group: RegroupGroup, seed: _Flat) -> Candidate:
        if group.joins is not None:
            existing = self._existing(connection, group.media, seed.placement, group.authors)
            if existing is not None:
                return existing
        binding = acquisition.source_binding
        item = acquisition.source_item
        row = connection.execute(
            sa.select(binding.c.id, item.c.id.label("item_id"))
            .select_from(binding.join(item, item.c.id == binding.c.source_item_id))
            .where(binding.c.edition_id == seed.edition_id, item.c.plugin_id == IMPORT_PLUGIN)
            .limit(1)
        ).one()
        base = series_source_id(group.media, seed.placement.key or seed.placement.series)
        source_id, number = base, 2
        while self._targets.source_exists(connection, source_id):
            source_id = f"{base}#{number}"
            number += 1
        connection.execute(
            sa.update(item).where(item.c.id == row.item_id).values(remote_id=source_id)
        )  # the Work of the seed is now the series; its file is still known by its hash
        return Candidate(source_id, row.id, seed.work_id, seed.edition_id, "", ())

    def _move(self, connection: Connection, keep: Candidate, member: _Flat, now: datetime) -> None:
        placement = member.placement
        move_unit(
            connection,
            member.unit_id,
            keep.edition_id,
            raw_number=placement.raw_number,
            source_order=self._next_order(connection, keep.edition_id, member),
            kind=(_UNIT_KIND[member.kind]),
            title=placement.title,
        )
        if member.work_id != keep.work_id:
            absorb_edition(
                connection,
                keep_edition_id=keep.edition_id,
                keep_work_id=keep.work_id,
                drop_edition_id=member.edition_id,
            )
            fold_work(connection, keep_id=keep.work_id, drop_id=member.work_id, now=now)
        self._targets.settle(connection, keep, placement, member.unit_id, now)

    @staticmethod
    def _next_order(connection: Connection, edition_id: str, member: _Flat) -> int:
        if member.placement.number is not None:
            return 0
        unit = catalog.unit
        last = connection.execute(
            sa.select(sa.func.max(unit.c.source_order)).where(
                unit.c.edition_id == edition_id,
                unit.c.track == "unnumbered",
                unit.c.id != member.unit_id,
            )
        ).scalar()
        return 0 if last is None else int(last) + 1

    def _cover(self, group: RegroupGroup, edition_id: str, now: datetime) -> None:
        """The cover of the series: the first page of its first Unit, when that file is kept."""
        with self._engine.connect() as connection:
            first = connection.execute(
                sa.select(catalog.unit.c.id)
                .where(catalog.unit.c.edition_id == edition_id)
                .order_by(
                    sa.case((catalog.unit.c.track == "main", 0), else_=1),
                    catalog.unit.c.number_sort,
                    catalog.unit.c.source_order,
                    catalog.unit.c.id,
                )
                .limit(1)
            ).scalar()
        leader = next((m for m in group.members if m.unit_id == first), None)
        if leader is None or leader.stored is None:
            return
        try:
            probe = probe_file(leader.stored, leader.kind)
        except Exception:  # a file that cannot be read again gives no cover
            return
        if probe.cover is not None:
            self._targets.set_cover(edition_id, probe.cover, now)
