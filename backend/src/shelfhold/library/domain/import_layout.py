"""What a file of the import folder is, read from its path and from what it says of itself
(EF-SRC-012, EF-BIB-025).

Pure: no storage, no file. The inputs are the relative path of the file (`Series/Volume 2/x.cbz`)
and an `Embedded` (what the ComicInfo, the OPF or the PDF information says); the answer is a
`Placement`: the series the file belongs to, its place in it (a volume, a chapter, an extra), a
title, an author, a summary.

The sources are read **field by field**, in this order, the first to speak wins:

1. what the file says of itself (`Embedded`): the series, the number, the volume, the authors, the
   summary, the language, the reading direction;
2. the folders: the nearest folder that is neither technical (`Specials`, `Extras`, `Downloads`...)
   nor a volume folder (`Volume 2`, `Vol. 02`, `Tome 2`, `T02`, `v2`) is the series. A folder above
   it is a container (a source, an author, `manga`) and is never read as a series; the volume
   folder gives the volume number;
3. the name of the file: `Ch. 12`, `Chapter 12`, `c012`, `#12`, `Vol.2`, `v02`, `T2`, `Tome 02`,
   `12.5`, a range `1-3`; a group written as `[Team]` or `Team_` in front, the extension, the
   quality tags (`(Digital)`, `[1080p]`) and a year do not count.

When the folder and the file disagree on the name of the series the file wins and the other name is
kept as an alternative title. Nothing here guesses a number out of a word: an `Extra`, a `1a`, a
`10.5` that is not a number of a chapter is an unnumbered unit with its own title.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Final

__all__ = [
    "Embedded",
    "Placement",
    "authors_compatible",
    "canonical_number",
    "name_key",
    "place_file",
    "series_key",
    "split_names",
]

PURCHASE_DIR: Final = "achats"  # the folder the admin declares a purchase with: not a series
MAX_SERIES: Final = 200
MAX_AUTHORS: Final = 8
MAX_NAME: Final = 120
MAX_NUMBER_DIGITS: Final = 6
_EXTENSIONS: Final = (".cbz", ".epub", ".pdf", ".zip")

# folders that say what is inside, not which series: never a series name
TECHNICAL_FOLDERS: Final = frozenset(
    {
        "special", "specials", "extra", "extras", "bonus", "omake", "omakes", "annual", "annuals",
        "oneshot", "oneshots", "one shot", "one shots", "one-shot", "one-shots", "scans",
        "chapters", "chapter", "chapitres", "volumes", "volume", "tomes", "books", "ebooks",
        "epub", "epubs", "cbz", "pdf", "pdfs", "manga", "mangas", "comics", "comic", "bd", "bds",
        "livres", "library", "bibliotheque", "downloads", "download", "telechargements", "import",
        "incoming", "tmp", "temp", "new", "nouveau", "nouveaux", "misc", "other", "unsorted",
        "sources", "source", "inbox", "a trier", "to sort", "covers", "cover", "images", "raw",
        "raws", "scanlation", "scanlations",
        # the name a file manager gives a folder nobody named: it says nothing of the series
        "nouveau dossier", "new folder", "untitled folder", "dossier sans titre", "sans titre",
        "untitled", "nuevo carpeta", "nueva carpeta", "neuer ordner",
    }
)  # fmt: skip
# the folders whose name says what kind of book is under them: a CBZ there is a manga
MANGA_FOLDERS: Final = frozenset({"manga", "mangas"})
_TRACK_FOLDERS: Final = {
    "special": "Special", "specials": "Special", "extra": "Extra", "extras": "Extra",
    "bonus": "Extra", "omake": "Extra", "omakes": "Extra", "annual": "Annual",
    "annuals": "Annual", "oneshot": "Oneshot", "oneshots": "Oneshot", "one shot": "Oneshot",
    "one shots": "Oneshot", "one-shot": "Oneshot", "one-shots": "Oneshot",
}  # fmt: skip

_NUM = r"\d{1,6}(?:\.\d{1,3})?"
_VOLUME_FOLDER = re.compile(
    rf"^(?:vol(?:ume)?s?|tome|tomo|band|book|livre|t|v)\s*[.\-_ ]*\s*0*({_NUM})(?:\W.*)?$",
    re.IGNORECASE,
)
_CHAPTER_FOLDER = re.compile(
    rf"^(?:ch(?:apter|apitre|ap)?s?|episode|ep)\s*[.\-_ ]*\s*0*({_NUM})(?:\W.*)?$", re.IGNORECASE
)
_COPY_NUMBER = re.compile(r"\s*\(\d{1,3}\)$")
_BRACKETS = re.compile(r"\[[^\]]*\]|\{[^}]*\}")
_TRAILING_PAREN = re.compile(r"(?:\s*\([^()]*\))+\s*$")
_ID_SUFFIX = re.compile(r"\s*\(\d{1,9}\)\s*$")  # Calibre: `Title (123)`
_YEAR_TAG = re.compile(r"\((?:19|20)\d{2}\)")
_VOLUME = re.compile(
    rf"(?<![A-Za-z0-9])(?:vol(?:ume)?s?|tome|tomo|band)\s*[.\-_ ]*\s*0*({_NUM})"
    rf"(?:\s*[-\u2013]\s*0*({_NUM}))?(?![A-Za-z0-9])|"
    rf"(?<![A-Za-z0-9])[vVtT]0*({_NUM})(?![A-Za-z0-9.])",
    re.IGNORECASE,
)
_CHAPTER = re.compile(
    rf"(?<![A-Za-z0-9])(?:ch(?:apter|apitre|ap)?s?|episode|ep)\s*[.\-_ ]*\s*#?\s*0*({_NUM})"
    rf"(?:\s*[-\u2013]\s*0*({_NUM}))?(?![A-Za-z0-9])|"
    rf"(?<![A-Za-z0-9])c0*({_NUM})(?![A-Za-z0-9])|"
    rf"#\s*0*({_NUM})(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_BARE_TRAILING = re.compile(rf"(?:^|[\s_\-.])0*({_NUM})(?:\s*[-\u2013]\s*0*({_NUM}))?\s*$")
_TRACK_WORD = re.compile(
    r"(?<![A-Za-z])(special|extra|omake|bonus|annual|one[\s-]?shot)s?(?![A-Za-z])", re.IGNORECASE
)
_MARKER = re.compile(
    r"(?<![A-Za-z0-9])(?:vol(?:ume)?s?|tome|tomo|band|ch(?:apter|apitre|ap)?s?|episode|ep)"
    r"\s*[.\-_ ]*\s*#?\s*\d",
    re.IGNORECASE,
)
_GROUP_PREFIX = re.compile(r"^([^_\s]{1,40})_(?=\S)")
_SEPARATORS = " \t-_.,:;|/~"


def series_key(title: str) -> str:
    """What two spellings of one series share: NFKC, case folded, only letters and digits (so
    `one piece`, `One  Piece` and `One-Piece` are one). Every script counts as letters."""
    folded = unicodedata.normalize("NFKC", title).casefold()
    return "".join(c for c in folded if c.isalnum())


def name_key(name: str) -> str:
    """The key of a person's name: the words, folded and sorted, so `Asano Inio` and `Inio Asano`
    (and `ASANO inio`) are one."""
    folded = unicodedata.normalize("NFKC", name).casefold()
    words = "".join(c if c.isalnum() else " " for c in folded).split()
    return " ".join(sorted(words))


def authors_compatible(left: tuple[str, ...], right: tuple[str, ...]) -> bool:
    """False only when both sides name authors and no name is shared: two series of one title by
    two different people are two series. Nobody named on one side: nothing says they differ."""
    mine = {k for k in map(name_key, left) if k}
    theirs = {k for k in map(name_key, right) if k}
    return not mine or not theirs or bool(mine & theirs)


def canonical_number(raw: str) -> str | None:
    """`012` -> `12`, `10.50` -> `10.5`, `1,5` -> `1.5`; None for anything that is not a plain
    decimal number (`Extra`, `1a`, `-3`, `1e5`, `١٢`) or that is too long to be a chapter."""
    text = raw.strip().replace(",", ".")
    if not re.fullmatch(rf"[0-9]{{1,{MAX_NUMBER_DIGITS}}}(?:\.[0-9]{{1,3}})?", text):
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    if value < 0:
        return None
    return format(value.normalize(), "f") if value else "0"


@dataclass(frozen=True)
class Embedded:
    """What a file says of itself. Every field may be empty: nothing is required of it."""

    origin: str = ""  # `comicinfo`, `opf`, `pdf`: where it was read
    series: str = ""
    title: str = ""
    number: str = ""  # as written: `12`, `10.5`, `Extra`
    volume: str = ""
    authors: tuple[str, ...] = ()
    summary: str = ""
    language: str = ""
    direction: str = ""  # `rtl`, `ltr` or ``
    age: str = ""  # an AgeRating tag as written: only ever a suggestion
    manga: bool = False  # the file's own `Manga` tag says so (`Yes`, `YesAndRightToLeft`)


@dataclass(frozen=True)
class Placement:
    """Where a file goes: one series, one place in it."""

    series: str  # what the series is called
    key: str  # `series_key(series)`
    number: str | None  # the main-track number (`12`, `12.5`), None: unnumbered
    track_word: str  # `Special`, `Extra`...: the track the number belongs to; empty: the main one
    volume: str | None
    kind: str  # `volume`, `chapter`: what the file is
    title: str  # the title of the unit
    authors: tuple[str, ...] = ()
    summary: str = ""
    language: str = ""
    direction: str = ""
    age: str = ""
    aliases: tuple[str, ...] = ()  # the other names the series was found under
    origins: dict[str, str] = field(default_factory=dict)  # field -> `embedded`, `folder`, `name`
    is_manga: bool = False  # the file says so, or sits under a folder called `manga`

    @property
    def raw_number(self) -> str | None:
        """The number as the numbering normalizer takes it (`Special 3`), None when unnumbered."""
        if self.number is None:
            return None
        return f"{self.track_word} {self.number}" if self.track_word else self.number


# -- names -------------------------------------------------------------------------------------


def _squash(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def _clean_name(text: str) -> str:
    """A name for a person: tags in brackets, a year and a Calibre id taken out, spaces squashed."""
    text = _BRACKETS.sub(" ", text)
    text = _YEAR_TAG.sub(" ", text)
    text = _ID_SUFFIX.sub("", _squash(text))
    return _squash(text).strip(_SEPARATORS)


def _stem(name: str) -> str:
    lower = name.lower()
    for extension in _EXTENSIONS:
        if lower.endswith(extension):
            return name[: -len(extension)]
    return name


def split_names(raw: str) -> tuple[str, ...]:
    """`A, B; C & D` -> the names, each squashed, none empty, no more than `MAX_AUTHORS`."""
    out: list[str] = []
    for part in re.split(r"\s*(?:[;,&/]|\band\b|\bet\b|\bund\b)\s*", raw):
        name = _squash(part).strip(_SEPARATORS)
        if name and name not in out:
            out.append(name[:MAX_NAME])
    return tuple(out[:MAX_AUTHORS])


@dataclass(frozen=True)
class _Read:
    """What the name of a file (or of a folder) tells."""

    series: str = ""
    number: str | None = None  # a chapter, or the bare number that ends a name
    volume: str | None = None
    end: str | None = None  # the end of a range
    track_word: str = ""
    marked: bool = False  # a marker word (`Ch.`, `Vol.`) was found


def _first(match: re.Match[str]) -> tuple[str | None, str | None]:
    groups = [g for g in match.groups() if g is not None]
    start = groups[0] if groups else None
    end = groups[1] if len(groups) > 1 else None
    return canonical_number(start) if start else None, canonical_number(end) if end else None


def _strip_group(stem: str) -> str:
    """`Team_Chapter 12` -> `Chapter 12`: the prefix is a group only when a marker follows it."""
    found = _GROUP_PREFIX.match(stem)
    if found and _MARKER.match(stem[found.end() :]):
        return stem[found.end() :]
    return stem


def read_name(stem: str) -> _Read:
    """The series part, the number, the volume and the track word a name carries."""
    text = _squash(_BRACKETS.sub(" ", stem))
    text = _strip_group(text.replace("\u00a0", " "))
    while True:  # `(Digital) (2019)` after the number: tags, not a name
        stripped = _TRAILING_PAREN.sub("", text)
        if stripped == text:
            break
        text = stripped
    if " " not in text or ("_" in text and not re.search(r"\s_|_\s", text)):
        text = text.replace("_", " ")
    text = _squash(_YEAR_TAG.sub(" ", text))
    track = ""
    word = _TRACK_WORD.search(text)
    if word:
        track = word.group(1).split()[0].split("-")[0].capitalize()
        track = "Oneshot" if track.lower().startswith("one") else track
        track = "Extra" if track in ("Omake", "Bonus") else track
    volume_match = _VOLUME.search(text)
    chapter_match = _CHAPTER.search(text)
    volume = end = number = None
    cut = len(text)
    if volume_match:
        volume, vend = _first(volume_match)
        cut = min(cut, volume_match.start())
        end = vend
    if chapter_match:
        number, cend = _first(chapter_match)
        cut = min(cut, chapter_match.start())
        end = cend if cend else end
    marked = bool(volume_match or chapter_match)
    if not marked:
        bare = _BARE_TRAILING.search(text)
        if bare:
            number, end = _first(bare)
            cut = bare.start() if number is not None else cut
    series = text[:cut].strip(_SEPARATORS)
    if not series and marked:  # `Vol 3 - One Piece`: the name comes after the number
        after = max((m.end() for m in (volume_match, chapter_match) if m), default=0)
        series = text[after:].strip(_SEPARATORS)
    return _Read(series, number, volume, end, track, marked)


def _folder_name(name: str) -> str:
    return _clean_name(name.replace("_", " ") if " " not in name else name)


def _folder_kind(name: str) -> tuple[str, str]:
    """(`technical`, track word), (`volume`, number), (`chapter`, number) or (`series`, name)."""
    plain = _squash(name)
    key = unicodedata.normalize("NFKD", plain).casefold()
    key = "".join(c for c in key if not unicodedata.combining(c)).strip(_SEPARATORS)
    key = _COPY_NUMBER.sub("", key)  # `nouveau dossier (2)`: the copy a file manager numbers
    if key in TECHNICAL_FOLDERS:
        return "technical", _TRACK_FOLDERS.get(key, "")
    volume = _VOLUME_FOLDER.match(plain)
    if volume:
        number = canonical_number(volume.group(1))
        if number is not None:
            return "volume", number
    chapter = _CHAPTER_FOLDER.match(plain)
    if chapter:
        number = canonical_number(chapter.group(1))
        if number is not None:
            return "chapter", number
    return "series", _folder_name(plain)


def _bounded(text: str, limit: int) -> str:
    return _squash(text)[:limit].strip()


def _pick_volume(value: str) -> str | None:
    """A volume as an embedded tag writes it. A four-digit one is a year (US comics), not a tome."""
    number = canonical_number(value) if value.strip() else None
    if number is None or Decimal(number) >= 1000:
        return None
    return number


def place_file(rel: str, embedded: Embedded | None = None, kind: str = "cbz") -> Placement:
    """The series and the place of the file at `rel` (`/`-separated, relative to the import
    folder), given what the file says of itself."""
    said = embedded or Embedded()
    parts = [p for p in rel.split("/") if p]
    if parts and parts[0] == PURCHASE_DIR and len(parts) > 1:
        parts = parts[1:]  # the declaration of a purchase is not a place
    name = parts[-1] if parts else "import"
    folders = parts[:-1]
    stem = _stem(name)
    read = read_name(stem)
    origins: dict[str, str] = {}

    folder_series, folder_volume, folder_chapter, folder_track = "", None, None, ""
    in_manga_folder = any(_squash(f).casefold() in MANGA_FOLDERS for f in folders)
    for folder in reversed(folders):  # from the file upward: the nearest decides
        what, value = _folder_kind(folder)
        if what == "volume" and folder_volume is None:
            folder_volume = value
        elif what == "chapter" and folder_chapter is None:
            folder_chapter = value
        elif what == "technical":
            folder_track = folder_track or value
        elif what == "series":
            folder_series = value
            break

    # the series: the file's own word, then the folder, then the name
    series = _bounded(said.series, MAX_SERIES)
    book_name = ""
    if kind in ("epub", "pdf") and said.title.strip():
        named = read_name(said.title)
        book_name = _bounded(
            named.series if named.marked and named.series else said.title, MAX_SERIES
        )
    aliases: list[str] = []
    if series:
        origins["series"] = "embedded"
        if folder_series and series_key(folder_series) != series_key(series):
            aliases.append(folder_series)  # the folder's name for it: kept, never the series
    elif book_name and (
        not folder_series or series_key(book_name).startswith(series_key(folder_series))
    ):  # a book is called by its title: a folder (Calibre cuts it short) may only start it
        series, origins["series"] = book_name, "title"
        if folder_series and series_key(folder_series) != series_key(series):
            aliases.append(folder_series)
    elif folder_series:
        series, origins["series"] = folder_series, "folder"
        if read.marked and read.series and series_key(read.series) != series_key(series):
            aliases.append(read.series)
    elif read.series:
        series, origins["series"] = read.series, "name"
    else:
        series, origins["series"] = _bounded(said.title, MAX_SERIES) or _clean_name(stem), "title"
    series = _bounded(series, MAX_SERIES) or "import"

    # the number: what the file says, then the volume folder, then the name
    track_word = read.track_word or folder_track
    number: str | None = None
    unit_kind = "chapter"
    said_number = said.number.strip()
    if said_number:
        number = canonical_number(said_number)
        if number is not None:
            origins["number"] = "embedded"
    volume = _pick_volume(said.volume)
    if volume is not None:
        origins["volume"] = "embedded"
    if number is None and not said_number:
        if read.number is not None:
            number, origins["number"] = read.number, "name"
        elif folder_chapter is not None:
            number, origins["number"] = folder_chapter, "folder"
    if volume is None:
        if read.volume is not None:
            volume, origins["volume"] = read.volume, "name"
        elif folder_volume is not None:
            volume, origins["volume"] = folder_volume, "folder"
    if number is None and not said_number and volume is not None and not track_word:
        number, unit_kind = volume, "volume"  # a volume with no chapter: the volume is the place
        origins["number"] = origins.get("volume", "name")
    elif number is None and kind in ("epub", "pdf") and not said_number and not track_word:
        unit_kind = "volume" if volume is not None else "chapter"

    title = _bounded(said.title, MAX_SERIES)
    if not title:
        title = _clean_name(_strip_group(_squash(stem))) or series
    if number is None and said_number and said_number not in title:
        title = _bounded(f"{title} ({said_number})", MAX_SERIES)  # `Extra`, `1a`: kept, never lost
    return Placement(
        series=series,
        key=series_key(series),
        number=number,
        track_word=track_word if number is not None else "",
        volume=volume,
        kind=unit_kind,
        title=title,
        authors=tuple(a for a in (_bounded(x, MAX_NAME) for x in said.authors) if a)[:MAX_AUTHORS],
        summary=said.summary,
        language=said.language,
        direction=said.direction,
        age=said.age,
        aliases=tuple(aliases[:4]),
        origins=origins,
        is_manga=said.manga or in_manga_folder,
    )
