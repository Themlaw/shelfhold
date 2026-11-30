"""Runs a corpus of import folders through the real import and measures what came out
(EF-SRC-012, EF-BIB-025): the series, the places in them, the author, the cover.

The folder is dropped, `ImportOps.scan` takes it in over a real instance (database, stores, decode
worker), and the Works that exist are compared with what the case says must exist. A mismatch is
a sentence; a case is right when it has none.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa

from shelfhold.catalog.public import contributor_names
from shelfhold.composition import Composition
from shelfhold.config import Settings
from shelfhold.infrastructure.clock import SystemClock
from shelfhold.infrastructure.schema import catalog, storage
from shelfhold.library.adapters.import_scan import ImportFolder
from shelfhold.library.public import name_key, series_key
from shelfhold.ops.import_folder import ImportOps
from tests.import_corpus import HAS_COVER, Case, Drop, Want, colour
from tests.l50_env import Seeded

OLD = 3_600


@dataclass(frozen=True)
class Found:
    work_id: str
    title: str
    units: tuple[str, ...]
    author: str | None
    summary: bool
    cover: str | None  # the reference of the cover
    direction: str | None
    language: str | None
    editions: int


def write(folder: Path, drop: Drop, *, age: float = OLD) -> Path:
    path = folder / drop.rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(drop.data)
    stamp = time.time() - age
    os.utime(path, (stamp, stamp))
    return path


def composition(env: Seeded, settings: Settings, folder: Path) -> Composition:
    return Composition(
        settings.model_copy(update={"import_dir": folder}), env.inst.engine,
        clock=SystemClock(), network=env.inst.network,
    )  # fmt: skip


def scan(comp: Composition, monkeypatch: pytest.MonkeyPatch | None = None) -> dict[str, Any]:
    """One scan of the folder, without the two seconds of the second look."""
    if monkeypatch is not None:
        monkeypatch.setattr(
            "shelfhold.ops.import_folder.ImportFolder",
            partial(ImportFolder, sleep=lambda _s: None),
        )
    return ImportOps(comp).scan()


def snapshot(env: Seeded) -> list[Found]:
    """Every Work of the instance, as a person reads it."""
    work, edition, unit, field = catalog.work, catalog.edition, catalog.unit, catalog.metadata_field
    found: list[Found] = []
    with env.inst.engine.connect() as connection:
        for w in connection.execute(sa.select(work).order_by(work.c.id)).all():
            editions = connection.execute(
                sa.select(edition.c.id, edition.c.lang).where(edition.c.work_id == w.id)
                .order_by(edition.c.id)
            ).all()  # fmt: skip
            labels: list[str] = []
            cover: str | None = None
            author: str | None = None
            for e in editions:
                rows = connection.execute(
                    sa.select(unit.c.track, unit.c.number_norm, unit.c.title)
                    .where(unit.c.edition_id == e.id)
                    .order_by(
                        sa.case((unit.c.track == "main", 0), else_=1),
                        unit.c.number_sort,
                        unit.c.source_order,
                        unit.c.id,
                    )
                ).all()
                labels += [r.number_norm if r.track == "main" else f"~{r.title}" for r in rows]
                stored = connection.execute(
                    sa.select(field.c.value).where(
                        field.c.entity_type == "edition",
                        field.c.entity_id == e.id,
                        field.c.field == "cover",
                    )
                ).scalar()
                cover = cover or (json.loads(stored) if stored else None)
                names = contributor_names(connection, w.id, e.id)
                author = author or (names[0] if names else None)
            found.append(
                Found(
                    w.id,
                    w.title,
                    tuple(labels),
                    author,
                    bool((w.description or "").strip()),
                    cover,
                    w.reading_direction,
                    editions[0].lang if editions else None,
                    len(editions),
                )
            )
    return found


def _cover_matches(data_dir: Path, ref: str, seed: int) -> bool:
    from PIL import Image

    with Image.open(data_dir / ref) as picture:
        pixel = picture.convert("RGB").getpixel((0, 0))
    assert isinstance(pixel, tuple)
    return all(abs(a - b) <= 24 for a, b in zip(pixel, colour(seed), strict=True))


def compare(wants: tuple[Want, ...], found: list[Found], data_dir: Path) -> list[str]:
    out: list[str] = []
    taken: set[str] = set()
    for want in wants:
        same = [f for f in found if series_key(f.title) == series_key(want.title)]
        if want.author:
            by_author = [
                f for f in same if f.author and name_key(f.author) == name_key(want.author)
            ]
            same = by_author or same
        same = [f for f in same if f.work_id not in taken]
        if not same:
            out.append(f"{want.title}: no such series")
            continue
        got = same[0]
        taken.add(got.work_id)
        if got.units != want.units:
            out.append(f"{want.title}: units {got.units} instead of {want.units}")
        if want.author is not None and (
            got.author is None or name_key(got.author) != name_key(want.author)
        ):
            out.append(f"{want.title}: author {got.author!r} instead of {want.author!r}")
        if want.summary and not got.summary:
            out.append(f"{want.title}: no summary")
        if want.direction and got.direction != want.direction:
            out.append(f"{want.title}: direction {got.direction!r}")
        if want.language and got.language != want.language:
            out.append(f"{want.title}: language {got.language!r}")
        if want.cover is not None:
            if got.cover is None:
                out.append(f"{want.title}: no cover")
            elif want.cover != HAS_COVER and not _cover_matches(data_dir, got.cover, want.cover):
                out.append(f"{want.title}: the cover is not the first page of the first unit")
    return out


def run_case(
    env: Seeded,
    settings: Settings,
    case: Case,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch | None = None,
) -> list[str]:
    """Drop the case, take it in, and say what is wrong (nothing: the case is right)."""
    folder.mkdir(parents=True, exist_ok=True)
    before = stored_files(env)
    for drop in case.drops:
        write(folder, drop)
    comp = composition(env, settings, folder)
    report = scan(comp, monkeypatch)
    out = compare(case.want, snapshot(env), env.inst.settings.data_dir)
    for rel in case.kept:
        if not (folder / rel).exists():
            out.append(f"{rel}: a refused file was removed from the folder")
    left = sorted(
        str(p.relative_to(folder)) for p in folder.rglob("*")
        if p.is_file() and not p.name.startswith(".")
    )  # fmt: skip
    expected_left = sorted(case.kept)
    if left != expected_left:
        out.append(f"left in the folder: {left} instead of {expected_left}")
    refused = {o["path"] for o in report["outcomes"] if o["state"] == "refused"}
    for rel in case.kept:
        if rel.endswith((".cbz", ".epub")) and not any(rel == p for p in refused):
            out.append(f"{rel}: not refused with a code")
    stored = stored_files(env) - before
    wanted = sum(
        1
        for d in case.drops
        if d.rel not in case.kept and d.rel.lower().endswith((".cbz", ".epub", ".pdf"))
    )
    if stored < wanted - _same_bytes(case):
        out.append(f"{stored} files stored for {wanted} dropped: something was lost")
    return out


def stored_files(env: Seeded) -> int:
    with env.inst.engine.connect() as connection:
        return connection.execute(
            sa.select(sa.func.count(sa.distinct(storage.content.c.original_sha256)))
        ).scalar_one()


def _same_bytes(case: Case) -> int:
    """Files of the case that are the very bytes of another one: stored once."""
    data = [
        d.data
        for d in case.drops
        if d.rel not in case.kept and d.rel.lower().endswith((".cbz", ".epub", ".pdf"))
    ]
    return len(data) - len(set(data))
