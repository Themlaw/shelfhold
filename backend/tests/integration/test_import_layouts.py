"""The import folder understands what it is given (EF-SRC-012, EF-BIB-025): the same files, laid
out the way Kavita, Komga, Suwayomi or Calibre lay them out, or thrown flat in the root, with all,
some or none of what the files say of themselves, come out as the same series.

One real instance per module (database, stores, decode worker); every case has series of its own,
so the cases do not touch each other. The corpus is built on the fly (`tests/import_corpus.py`) and
measured by `tests/import_bench_env.py`; `tools/import_bench.py` prints the same measure as a table.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from shelfhold.config import Settings, load_settings
from tests.import_bench_env import run_case
from tests.import_corpus import Case, corpus
from tests.l50_env import Seeded, seeded

CASES = corpus()


def _settings(root: Path) -> Settings:
    return load_settings(
        {
            "SHELFHOLD_DISK_PAUSE_PERCENT": "0",
            "SHELFHOLD_DISK_PAUSE_GIB": "0",
            "SHELFHOLD_DATA_DIR": str(root / "data"),
            "SHELFHOLD_STORE_DIR": str(root / "store"),
        }
    ).values


@pytest.fixture(scope="module")
def shared(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Seeded, Settings]]:
    root = tmp_path_factory.mktemp("layouts")
    settings = _settings(root)
    with seeded(settings, root / "inst") as env:
        yield env, settings


@pytest.fixture(scope="module")
def together(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Seeded, Settings]]:
    """The mixed folders are the other cases dropped again, so they get an instance of their own."""
    root = tmp_path_factory.mktemp("mixed")
    settings = _settings(root)
    with seeded(settings, root / "inst") as env:
        yield env, settings


@pytest.mark.req("EF-SRC-012", "EF-BIB-025")
@pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c.layout}-{c.difficulty}")
def test_a_layout_comes_out_as_its_series(
    case: Case,
    request: pytest.FixtureRequest,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    env, settings = request.getfixturevalue("together" if case.layout == "mixed" else "shared")
    wrong = run_case(env, settings, case, tmp_path / "incoming", monkeypatch)
    assert wrong == [], f"{case.layout}/{case.difficulty} ({case.name})"
