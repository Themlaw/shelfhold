"""What a file says of itself, read without trusting it (EF-SRC-012): ComicInfo, OPF, PDF, and
every way for them to be absent, broken, hostile or in an odd encoding. Nothing here may raise."""

import zipfile
from pathlib import Path

import pytest

from shelfhold.library.adapters.import_meta import probe_file
from tests.import_corpus import BOMB, cbz, comicinfo, epub, opf, png


def _write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


@pytest.mark.req("EF-BIB-025")
def test_a_comicinfo_is_read_field_by_field(tmp_path: Path) -> None:
    info = comicinfo(
        Series="Goodnight Punpun",
        Number="103",
        Volume="11",
        Writer="Inio A; B C",
        Summary="A boy.",
        LanguageISO="en",
        Manga="YesAndRightToLeft",
        AgeRating="Teen",
    )
    probe = probe_file(_write(tmp_path / "a.cbz", cbz(5, info)), "cbz")
    said = probe.embedded
    assert (said.series, said.number, said.volume) == ("Goodnight Punpun", "103", "11")
    assert said.authors == ("Inio A", "B C") and said.direction == "rtl" and said.language == "en"
    assert probe.cover is not None  # the first page, to be decoded by the worker


@pytest.mark.req("EF-BIB-025")
@pytest.mark.parametrize(
    "data",
    [b"", b"\x00\x01", b"<ComicInfo>", b"<ComicInfo><Series></Series></ComicInfo>", BOMB,
     b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
     b"<ComicInfo><Series>&e;</Series></ComicInfo>",
     b"\xef\xbb\xbf<ComicInfo><Series>With BOM</Series></ComicInfo>",
     '<?xml version="1.0" encoding="utf-16"?><ComicInfo><Series>x</Series></ComicInfo>'.encode(
         "utf-16"),
     '<?xml version="1.0" encoding="latin-1"?><ComicInfo><Series>Caf\xe9</Series></ComicInfo>'
     .encode("latin-1"),
     b"<ComicInfo>" + b"<a>" * 5000 + b"</ComicInfo>"],
)  # fmt: skip
def test_a_bad_comicinfo_never_raises_and_never_leaks(tmp_path: Path, data: bytes) -> None:
    probe = probe_file(_write(tmp_path / "a.cbz", cbz(5, data)), "cbz")
    assert "root:" not in probe.embedded.series and "lol" not in probe.embedded.series
    assert probe.cover is not None  # the cover does not depend on the XML


@pytest.mark.req("EF-BIB-025")
def test_the_first_page_is_the_first_in_natural_order(tmp_path: Path) -> None:
    pages = tuple((f"p{n}.png", png(n)) for n in (10, 9, 2, 1))
    import io

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in pages:
            archive.writestr(name, data)
    probe = probe_file(_write(tmp_path / "n.cbz", buffer.getvalue()), "cbz")
    assert probe.cover == png(1)


@pytest.mark.req("EF-BIB-025")
@pytest.mark.parametrize("data", [b"", b"PK\x03\x04 broken", b"not a zip at all"])
def test_a_broken_archive_says_nothing(tmp_path: Path, data: bytes) -> None:
    for kind in ("cbz", "epub", "pdf", "txt"):
        probe = probe_file(_write(tmp_path / f"x.{kind}", data), kind)
        assert probe.embedded.series == "" and probe.cover is None


@pytest.mark.req("EF-BIB-025")
def test_an_opf_gives_series_authors_summary_and_the_declared_cover(tmp_path: Path) -> None:
    calibre = probe_file(
        _write(
            tmp_path / "a.epub",
            epub(
                "Vol One",
                authors=("A B",),
                series="The Saga",
                index="2.0",
                summary="About.",
                rtl=True,
            ),
        ),
        "epub",
    )
    said = calibre.embedded
    assert (said.series, said.number, said.authors) == ("The Saga", "2.0", ("A B",))
    assert said.summary == "About." and said.direction == "rtl" and calibre.cover == png(1)
    three = probe_file(
        _write(
            tmp_path / "b.epub",
            epub(
                "Book",
                collection=("Collected", "3"),
                lang="fr",
            ),
        ),
        "epub",
    )
    assert (three.embedded.series, three.embedded.number, three.embedded.language) == (
        "Collected",
        "3",
        "fr",
    )
    assert probe_file(_write(tmp_path / "c.epub", epub("Bare")), "epub").embedded.series == ""


@pytest.mark.req("EF-BIB-025")
def test_a_hostile_opf_is_read_as_nothing(tmp_path: Path) -> None:
    hostile = opf("x").replace(b"<package", BOMB.split(b"<ComicInfo>")[0] + b"<package", 1)
    probe = probe_file(_write(tmp_path / "h.epub", epub("x", opf_bytes=hostile)), "epub")
    assert (probe.embedded.series == "" and probe.cover is None) or probe.embedded.title == ""


@pytest.mark.req("EF-BIB-025")
def test_a_pdf_information_dictionary_is_searched_never_parsed(tmp_path: Path) -> None:
    body = b"%PDF-1.4\n1 0 obj<</Title(My \\(Book\\)) /Author<FEFF004100200042>>>endobj\n%%EOF"
    said = probe_file(_write(tmp_path / "a.pdf", body), "pdf").embedded
    assert said.title == "My (Book)" and said.authors == ("A B",)
    assert probe_file(_write(tmp_path / "b.pdf", b"%PDF-1.4\n%%EOF"), "pdf").embedded.title == ""
