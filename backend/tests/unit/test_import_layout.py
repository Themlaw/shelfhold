"""What a path and what a file say of where it belongs (EF-SRC-012, EF-BIB-025): the pure rules of
`import_layout`, name by name."""

import pytest

from shelfhold.library.domain.import_layout import (
    Embedded,
    authors_compatible,
    canonical_number,
    name_key,
    place_file,
    series_key,
    split_names,
)


@pytest.mark.req("EF-BIB-025")
@pytest.mark.parametrize(
    ("raw", "expected"),
    [("012", "12"), ("10.50", "10.5"), ("1,5", "1.5"), ("0", "0"), ("Extra", None), ("1a", None),
     ("-3", None), ("1e5", None), ("١٢", None), ("1234567", None), ("", None)],
)  # fmt: skip
def test_a_number_is_a_plain_decimal_or_nothing(raw: str, expected: str | None) -> None:
    assert canonical_number(raw) == expected


@pytest.mark.req("EF-BIB-025")
def test_two_spellings_of_a_series_share_a_key() -> None:
    assert series_key("one piece") == series_key("One  Piece") == series_key("ONE-PIECE")
    assert series_key("Café") == series_key("Café")
    assert series_key("進撃の巨人") != series_key("")
    assert name_key("Asano Inio") == name_key("inio ASANO")


@pytest.mark.req("EF-BIB-025")
def test_authors_differ_only_when_both_name_someone() -> None:
    assert authors_compatible((), ("A B",))
    assert authors_compatible(("A B",), ("b a",))
    assert not authors_compatible(("A B",), ("C D",))
    assert split_names("A B; C D & E F, A B") == ("A B", "C D", "E F")


@pytest.mark.req("EF-BIB-025")
@pytest.mark.parametrize(
    ("rel", "series", "number", "volume"),
    [
        ("Goodnight Punpun/Alpha_Chapter 103.cbz", "Goodnight Punpun", "103", None),
        ("S/[Team] Ch. 12.cbz", "S", "12", None),
        ("S/Team_Chapter 12.5 (Digital).cbz", "S", "12.5", None),
        ("S/c012.cbz", "S", "12", None),
        ("S/#12.cbz", "S", "12", None),
        ("S/Vol.2.cbz", "S", "2", "2"),
        ("S/v02.cbz", "S", "2", "2"),
        ("S/T2.cbz", "S", "2", "2"),
        ("S/Tome 02.cbz", "S", "2", "2"),
        ("S/Volume 2/c003.cbz", "S", "3", "2"),
        ("S/Vol. 1/S v01 c001.cbz", "S", "1", "1"),
        ("S/Vol 02/x.cbz", "S", "2", "2"),
        ("Source/S/Chapter 5.cbz", "S", "5", None),
        ("Downloads/S/Chapter 5.cbz", "S", "5", None),
        ("One Piece 001.cbz", "One Piece", "1", None),
        ("Vol 3 - One Piece.cbz", "One Piece", "3", "3"),
        ("a/b/c/d/e/f/S/ch 9.cbz", "S", "9", None),
        ("S/進撃 12.cbz", "S", "12", None),
        ("achats/S/Chapter 5.cbz", "S", "5", None),
    ],
)  # fmt: skip
def test_the_name_and_the_folders_give_the_place(
    rel: str, series: str, number: str, volume: str | None
) -> None:
    placed = place_file(rel)
    assert (placed.series, placed.number, placed.volume) == (series, number, volume)


@pytest.mark.req("EF-BIB-025")
def test_a_range_a_special_and_an_odd_number_are_kept_not_guessed() -> None:
    ranged = place_file("S/[Team X] Ch. 3-4.cbz")
    assert ranged.number == "3"
    special = place_file("S/Specials/Extra.cbz")
    assert special.number is None and special.track_word == ""
    odd = place_file("S/odd.cbz", Embedded(series="S", number="1a", title="Odd one"))
    assert odd.number is None and "1a" in odd.title


@pytest.mark.req("EF-BIB-025")
def test_the_file_wins_over_the_folder_and_the_folder_is_kept_as_a_name() -> None:
    placed = place_file(
        "Punpun/Alpha_Chapter 3.cbz",
        Embedded(origin="comicinfo", series="Goodnight Punpun", number="103", authors=("Inio A",)),
    )
    assert placed.series == "Goodnight Punpun" and placed.number == "103"
    assert placed.aliases == ("Punpun",) and placed.authors == ("Inio A",)
    assert placed.origins["series"] == "embedded"


@pytest.mark.req("EF-BIB-025")
def test_a_book_is_called_by_its_title_and_a_volume_of_the_opf_is_a_place() -> None:
    placed = place_file(
        "Lord of Mysteries/Lord-of-Mysteries-v1.epub",
        Embedded(origin="opf", series="Lord of Mysteries", number="1", title="Lord of Mysteries 1"),
        "epub",
    )
    assert placed.series == "Lord of Mysteries" and placed.number == "1"
    loose = place_file("Dune.epub", Embedded(origin="opf", title="Dune"), "epub")
    assert loose.series == "Dune" and loose.number is None


@pytest.mark.req("EF-BIB-025")
@pytest.mark.parametrize(
    "rel", ["", "/", "a.cbz", "////x.cbz", "☃/\U0001f600.cbz", "x/" * 40 + "y.cbz", ".cbz"]
)
def test_no_path_makes_the_placement_fail(rel: str) -> None:
    placed = place_file(rel, Embedded(series="x" * 500, summary="s", number="9" * 40))
    assert placed.series and len(placed.series) <= 200


@pytest.mark.req("EF-BIB-025")
def test_a_four_digit_volume_is_a_year_not_a_tome() -> None:
    assert place_file("S/x.cbz", Embedded(series="S", volume="2019", number="4")).volume is None


@pytest.mark.req("EF-BIB-025")
@pytest.mark.parametrize(
    "folder", ["NOUVEAU DOSSIER", "Nouveau dossier (2)", "New folder", "Untitled Folder (3)"]
)
def test_a_folder_nobody_named_is_never_the_series(folder: str) -> None:
    """A file manager's default name says nothing of the series: the file's own name does."""
    placed = place_file(f"{folder}/Ronde des Cerisiers T02.cbz")
    assert placed.series == "Ronde des Cerisiers" and placed.volume == "2"
    inside = place_file(f"Ronde des Cerisiers/{folder}/c003.cbz")
    assert inside.series == "Ronde des Cerisiers" and inside.number == "3"
    assert place_file("Cartographe du Vent/c001.cbz").series == "Cartographe du Vent"


@pytest.mark.req("EF-BIB-025")
def test_a_file_is_a_manga_by_its_tag_or_by_a_folder_called_manga() -> None:
    assert place_file("manga/One Piece/ch 1.cbz").is_manga
    assert place_file("Mangas/Series/ch 1.cbz").is_manga
    assert place_file("Series/ch 1.cbz", Embedded(origin="comicinfo", manga=True)).is_manga
    assert not place_file("Series/ch 1.cbz").is_manga
    assert not place_file("comics/Series/ch 1.cbz").is_manga


@pytest.mark.req("EF-BIB-025")
def test_a_bare_number_with_nothing_else_stays_the_title_the_file_gives() -> None:
    """`12.cbz` says « 12 » and nothing more: the name of the file is the title, not a guess at
    what its cover shows."""
    placed = place_file("12.cbz")
    assert (placed.series, placed.title) == ("12", "12")
