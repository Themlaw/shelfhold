#!/usr/bin/env python3
"""Prints how well the import folder understands the layouts (EF-SRC-012, EF-BIB-025).

Runs the corpus of `backend/tests/import_corpus.py` (Kavita, Komga, Suwayomi, Calibre, flat and
mixed folders, each easy, medium and hard) through a real instance, and prints the share of cases
that came out as their series, by layout and difficulty, then every case that did not and the known
limits of the cases that carry one. Not run by the suite: `python tools/import_bench.py`.

Exit code 0 when every easy and medium case is right, 1 otherwise.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import pytest

from shelfhold.config import load_settings
from tests.import_bench_env import run_case
from tests.import_corpus import Report, corpus
from tests.l50_env import seeded


def main() -> int:
    report = Report()
    wrong: list[str] = []
    limits: list[str] = []
    patch = pytest.MonkeyPatch()
    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        settings = load_settings(
            {
                "SHELFHOLD_DISK_PAUSE_PERCENT": "0",
                "SHELFHOLD_DISK_PAUSE_GIB": "0",
                "SHELFHOLD_DATA_DIR": str(root / "data"),
                "SHELFHOLD_STORE_DIR": str(root / "store"),
            }
        ).values
        with seeded(settings, root / "one") as one, seeded(settings, root / "two") as two:
            for number, case in enumerate(corpus()):
                env = two if case.layout == "mixed" else one
                problems = run_case(env, settings, case, root / f"in{number}", patch)
                report.add(case, not problems)
                label = f"{case.layout}/{case.difficulty}: {case.name}"
                wrong += [f"{label}: {p}" for p in problems]
                if case.limit:
                    limits.append(f"{label}: {case.limit}")
    print(report.text())
    if wrong:
        print("\nnot right:")
        print("\n".join(f"  {w}" for w in wrong))
    if limits:
        print("\nknown limits (the behaviour is safe: nothing lost, nothing crashes):")
        print("\n".join(f"  {m}" for m in limits))
    easy_or_medium = [w for w in wrong if "/hard:" not in w]
    return 1 if easy_or_medium else 0


if __name__ == "__main__":
    raise SystemExit(main())
