"""End to end (EF-SRC-012, EF-BIB-025): files dropped in the import folder, scanned by the command,
come out as series on the API: `/api/v1/works` lists the series and not the files, and the sheet
of a series is the one of the Work that holds its chapters and its volumes."""

# ruff: noqa: F811  (the fixtures `api` and `settings` are overridden here)
import os
import time
from pathlib import Path

import pytest

from shelfhold.config import Settings
from tests.auth_env import run_cli
from tests.import_corpus import cbz, comicinfo, epub
from tests.integration.test_child_surfaces import api  # noqa: F401  (fixture)


@pytest.fixture
def settings(settings: Settings, tmp_path: Path) -> Settings:
    return settings.model_copy(update={"import_dir": tmp_path / "incoming"})


def _drop(folder: Path, rel: str, data: bytes) -> None:
    path = folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    old = time.time() - 3600
    os.utime(path, (old, old))


@pytest.mark.req("EF-SRC-012", "EF-BIB-025")
def test_dropped_files_come_out_as_series_on_the_api(
    api: object, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    folder = settings.import_dir
    assert folder is not None
    for n in (1, 2, 3):
        _drop(
            folder,
            f"Goodnight Punpun Api/Alpha_Chapter {n}.cbz",
            cbz(
                3000 + n,
                comicinfo(Series="Goodnight Punpun Api", Number=str(n), Writer="Inio A"),
            ),
        )
    for n in (1, 2):
        _drop(
            folder,
            f"Lord Api/Lord-Api-v{n}.epub",
            epub(
                f"Lord Api {n}",
                series="Lord Api",
                index=str(n),
                authors=("Cuttlefish",),
                seed=n,
            ),
        )
    monkeypatch.setenv("SHELFHOLD_IMPORT_DIR", str(folder))
    assert run_cli(monkeypatch, settings, "import", "scan") == 0
    client = api.client  # type: ignore[attr-defined]
    api.login()  # type: ignore[attr-defined]
    page = client.get("/api/v1/works?limit=200")
    assert page.status_code == 200, page.text
    mine = [w for w in page.json()["items"] if "Api" in w["title"]]
    assert sorted(w["title"] for w in mine) == ["Goodnight Punpun Api", "Lord Api"]
    for work in mine:
        sheet = client.get(f"/api/v1/works/{work['work_id']}")
        assert sheet.status_code == 200, sheet.text
        assert sheet.json()["read_unit_id"]  # a first Unit to open
    punpun = next(w for w in mine if w["title"].startswith("Goodnight"))
    assert client.get(f"/api/v1/works/{punpun['work_id']}").json()["authors"] == ["Inio A"]
