"""Corpora of import folders, built on the fly (EF-SRC-012, EF-BIB-025).

Every file is synthetic and tiny: a CBZ of one to three real PNG pages (each of its own colour, so
the page a cover was made from can be told) with an optional ComicInfo, an EPUB with an OPF. A
`Case` is a layout (how the owner arranged the folder) crossed with a difficulty (how much of the
truth the files hold), and says what must come out: the series, the places in them, the author, the
cover. The names and titles are invented or in the public domain.
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from shelfhold_sdk.testing.corpus.trapped_epubs.build import Member, epub_bytes, xhtml

from tests.library_env import cbz_bytes

BOMB = (
    b'<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol">'
    b'<!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">]>'
    b"<ComicInfo><Series>&lol2;</Series></ComicInfo>"
)

HAS_COVER = -1  # `Want.cover`: some cover exists (an EPUB's own picture is not told by colour)

LAYOUTS = ("kavita", "komga", "suwayomi", "calibre", "flat", "mixed")
DIFFICULTIES = ("easy", "medium", "hard")


# -- pages and archives ------------------------------------------------------------------------


def colour(seed: int) -> tuple[int, int, int]:
    """The colour of a page: distinct for distinct seeds, far enough for a lossy re-encode."""
    digest = hashlib.sha256(f"page:{seed}".encode()).digest()
    return (40 + digest[0] % 170, 40 + digest[1] % 170, 40 + digest[2] % 170)


def png(seed: int, size: int = 8) -> bytes:
    """A real, tiny, single-colour PNG."""

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    row = b"\x00" + bytes(colour(seed)) * size
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(row * size))
        + chunk(b"IEND", b"")
    )


def comicinfo(**fields: str) -> bytes:
    """`comicinfo(Series="X", Number="3")` -> the XML a CBZ carries."""
    body = "".join(f"<{k}>{escape(v)}</{k}>" for k, v in fields.items())
    return f'<?xml version="1.0" encoding="utf-8"?><ComicInfo>{body}</ComicInfo>'.encode()


def cbz(
    seed: int, info: bytes | None = None, *, pages: tuple[str, ...] = ("p1.png", "p2.png")
) -> bytes:
    """A CBZ whose first page has the colour of `seed`; the next ones, the following seeds."""
    return cbz_bytes(tuple((name, png(seed + i)) for i, name in enumerate(pages)), info)


def opf(
    title: str,
    *,
    authors: tuple[str, ...] = (),
    series: str = "",
    index: str = "",
    collection: tuple[str, str] | None = None,
    lang: str = "en",
    summary: str = "",
    cover: bool = True,
    rtl: bool = False,
) -> bytes:
    meta = [f"<dc:title>{escape(title)}</dc:title>", f"<dc:language>{lang}</dc:language>"]
    meta += [f"<dc:creator>{escape(a)}</dc:creator>" for a in authors]
    if summary:
        meta.append(f"<dc:description>{escape(summary)}</dc:description>")
    if series:
        meta.append(f'<meta name="calibre:series" content="{escape(series)}"/>')
        meta.append(f'<meta name="calibre:series_index" content="{index}"/>')
    if collection:
        name, position = collection
        meta.append(f'<meta property="belongs-to-collection" id="c1">{escape(name)}</meta>')
        meta.append('<meta refines="#c1" property="collection-type">series</meta>')
        meta.append(f'<meta refines="#c1" property="group-position">{position}</meta>')
    if cover:
        meta.append('<meta name="cover" content="cover-img"/>')
    direction = ' page-progression-direction="rtl"' if rtl else ""
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<dc:identifier id="id">urn:uuid:00000000-0000-0000-0000-000000000001</dc:identifier>'
        + "".join(meta)
        + "</metadata><manifest>"
        '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
        '<item id="ch1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="css" href="style.css" media-type="text/css"/>'
        '<item id="cover" href="cover.png" media-type="image/png"/>'
        '<item id="cover-img" href="img/cover.png" media-type="image/png" '
        'properties="cover-image"/>'
        f'</manifest><spine{direction}><itemref idref="ch1"/></spine></package>'
    ).encode()


def epub(
    title: str,
    *,
    authors: tuple[str, ...] = (),
    series: str = "",
    index: str = "",
    collection: tuple[str, str] | None = None,
    lang: str = "en",
    summary: str = "",
    seed: int = 1,
    rtl: bool = False,
    opf_bytes: bytes | None = None,
) -> bytes:
    document = opf_bytes or opf(
        title, authors=authors, series=series, index=index, collection=collection, lang=lang,
        summary=summary, rtl=rtl,
    )  # fmt: skip
    return epub_bytes(
        xhtml(f"<p>{escape(title)}</p>"), opf_bytes=document,
        extra=[Member("OEBPS/img/cover.png", png(seed), deflate=False)],
    )  # fmt: skip


# -- the cases ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Drop:
    rel: str
    data: bytes


@dataclass(frozen=True)
class Want:
    """One series that must exist: its title, the places of its Units in order (a number, or `~`
    and the title of a Unit that has none), its author, whether it has a summary, and the seed
    of the page its cover must come from (`HAS_COVER`: any; None: not asked for)."""

    title: str
    units: tuple[str, ...]
    author: str | None = None
    summary: bool = False
    cover: int | None = None
    direction: str | None = None
    language: str | None = None


@dataclass(frozen=True)
class Case:
    layout: str
    difficulty: str
    name: str
    drops: tuple[Drop, ...]
    want: tuple[Want, ...]
    kept: tuple[str, ...] = ()  # files that must be refused and stay in the folder
    limit: str = ""  # a known limit: what is not resolved, said in words; `want` is what happens
    also: tuple[str, ...] = ()  # more series titles that exist and are not measured


def _chapters(
    base: str, folder: str, numbers: list[str], *, info: bool, first_seed: int = 100, **extra: str
) -> tuple[Drop, ...]:
    out = []
    for i, n in enumerate(numbers):
        fields = {"Series": base, "Number": n, **extra} if info else None
        out.append(
            Drop(
                f"{folder}/Alpha_Chapter {n}.cbz",
                cbz(first_seed + 10 * i, comicinfo(**fields) if fields else None),
            )
        )
    return tuple(out)


def kavita() -> list[Case]:
    easy = Case(
        "kavita", "easy", "full ComicInfo, volume and chapter in the name",
        (
            Drop("Berserk Test/Berserk Test Vol. 01 Ch. 001.cbz", cbz(
                100, comicinfo(Series="Berserk Test", Number="1", Volume="1", Writer="Kentaro M",
                               Summary="A swordsman.", Manga="YesAndRightToLeft"))),
            Drop("Berserk Test/Berserk Test Vol. 01 Ch. 002.cbz", cbz(
                110, comicinfo(Series="Berserk Test", Number="2", Volume="1", Writer="Kentaro M"))),
            Drop("Berserk Test/Berserk Test Vol. 02 Ch. 003.cbz", cbz(
                120, comicinfo(Series="Berserk Test", Number="3", Volume="2", Writer="Kentaro M"))),
        ),
        (Want("Berserk Test", ("1", "2", "3"), "Kentaro M", True, 100, "rtl"),),
    )  # fmt: skip
    medium = Case(
        "kavita", "medium", "volume folders, names only, one ComicInfo with a series and no number",
        (
            Drop("Vinland Test/Vol. 1/Vinland Test v01 c001.cbz", cbz(200)),
            Drop("Vinland Test/Vol. 1/Vinland Test v01 c002.cbz", cbz(210)),
            Drop("Vinland Test/Volume 2/c003.cbz", cbz(220)),
            Drop("Vinland Test/Vol 02/Vinland Test v02 c004.cbz",
                 cbz(230, comicinfo(Series="Vinland Test", Writer="Makoto Y"))),
        ),
        (Want("Vinland Test", ("1", "2", "3", "4"), "Makoto Y", False, 200),),
    )  # fmt: skip
    hard = Case(
        "kavita", "hard", "folder against ComicInfo, odd numbers, junk, a broken archive",
        (
            Drop("Gantz Test/Gantz Test 001.cbz", cbz(
                300, comicinfo(Series="Gantz  Test", Number="001", Writer="Hiroya O"))),
            Drop("Gantz Test/Gantz Test 002.cbz", cbz(
                310, comicinfo(Series="GANTZ TEST", Number="2", Writer="hiroya o"))),
            Drop("Gantz Test/Gantz Test 10.5.cbz", cbz(
                320, comicinfo(Series="gantz test", Number="10.5"))),
            Drop("Gantz Test/bonus.cbz", cbz(
                330, comicinfo(Series="Gantz Test", Number="Extra", Title="Omake"))),
            Drop("Gantz Test/odd.cbz", cbz(
                340, comicinfo(Series="Gantz Test", Number="1a", Title="Odd one"))),
            Drop("Gantz Test/readme.txt", b"read me"),
            Drop("Gantz Test/Thumbs.db", b"\x00thumbs"),
            Drop("Gantz Test/.DS_Store", b"\x00\x00\x00\x01Bud1"),
            Drop("Gantz Test/broken.cbz", b"PK\x03\x04 this is not a real archive at all"),
            Drop("Gantz Test/bomb.cbz", cbz(350, BOMB)),
        ),
        (Want("Gantz Test", ("1", "2", "10.5", "~Omake (Extra)", "~Odd one (1a)"), "Hiroya O"),),
        kept=(
            "Gantz Test/readme.txt", "Gantz Test/Thumbs.db", "Gantz Test/broken.cbz",
            "Gantz Test/bomb.cbz",
        ),
    )  # fmt: skip
    return [easy, medium, hard]


def komga() -> list[Case]:
    easy = Case(
        "komga", "easy", "one folder per series, tomes as files, ComicInfo",
        (
            Drop("Komga Alpha/Komga Alpha 01.cbz", cbz(
                400, comicinfo(Series="Komga Alpha", Number="1", Volume="1", Writer="Aya N"))),
            Drop("Komga Alpha/Komga Alpha 02.cbz", cbz(
                410, comicinfo(Series="Komga Alpha", Number="2", Volume="2", Writer="Aya N"))),
            Drop("Komga Beta/Komga Beta 01.cbz", cbz(
                420, comicinfo(Series="Komga Beta", Number="1", Writer="Ren K"))),
        ),
        (
            Want("Komga Alpha", ("1", "2"), "Aya N", False, 400),
            Want("Komga Beta", ("1",), "Ren K", False, 420),
        ),
    )  # fmt: skip
    medium = Case(
        "komga", "medium", "tomes named by hand, no metadata, numbers that sort badly as text",
        (
            Drop("Komga Gamma/Tome 1.cbz", cbz(500)),
            Drop("Komga Gamma/Tome 2.cbz", cbz(510)),
            Drop("Komga Gamma/Tome 10.cbz", cbz(520)),
            Drop("Komga Delta/Livre 01.cbz", cbz(530)),
            Drop("Komga Delta/T02.cbz", cbz(540)),
        ),
        (
            Want("Komga Gamma", ("1", "2", "10"), None, False, 500),
            Want("Komga Delta", ("1", "2"), None, False, 530),
        ),
    )  # fmt: skip
    hard = Case(
        "komga", "hard", "two series of one title by two authors, a name written two ways",
        (
            Drop("Twin Test (Aya)/Twin Test 1.cbz", cbz(
                600, comicinfo(Series="Twin Test", Number="1", Writer="Aya N"))),
            Drop("Twin Test (Aya)/Twin Test 2.cbz", cbz(
                610, comicinfo(Series="Twin Test", Number="2", Writer="Aya N"))),
            Drop("Twin Test (Ren)/Twin Test 1.cbz", cbz(
                620, comicinfo(Series="twin test", Number="1", Writer="Ren K"))),
            Drop(
                "Caf\u00e9 Test/Caf\u00e9 Test 1.cbz",
                cbz(630, comicinfo(Series="Caf\u00e9 Test")),
            ),
            # the same name, decomposed, in another folder
            Drop("Elsewhere/Cafe\u0301 Test/Cafe\u0301 Test 2.cbz", cbz(640)),
        ),
        (
            Want("Twin Test", ("1", "2"), "Aya N", False, 600),
            Want("twin test", ("1",), "Ren K", False, 620),
            Want("Café Test", ("1", "2"), None, False, 630),
        ),
    )  # fmt: skip
    return [easy, medium, hard]


def suwayomi() -> list[Case]:
    easy = Case(
        "suwayomi", "easy", "the production case: Series/Scanlator_Chapter N with a full ComicInfo",
        _chapters(
            "Goodnight Punpun Test", "Goodnight Punpun Test", ["1", "2", "3", "103", "147"],
            info=True, Writer="Inio A", Summary="A boy and a bird.", LanguageISO="en",
        ),
        (Want("Goodnight Punpun Test", ("1", "2", "3", "103", "147"), "Inio A", True, 100,
              language="en"),),
    )  # fmt: skip
    medium = Case(
        "suwayomi", "medium", "a source folder above the series, names only",
        (
            *_chapters("", "[Source Site] (EN)/Dungeon Test", ["1", "2", "10"], info=False,
                       first_seed=700),
            *_chapters("", "Dungeon Other", ["5", "6"], info=False, first_seed=750),
        ),
        (
            Want("Dungeon Test", ("1", "2", "10"), None, False, 700),
            Want("Dungeon Other", ("5", "6"), None, False, 750),
        ),
    )  # fmt: skip
    hard = Case(
        "suwayomi", "hard", "other groups, ranges, decimals, a second scanlator for one chapter",
        (
            Drop("Hunter Test/Alpha_Chapter 1.cbz", cbz(800)),
            Drop("Hunter Test/Beta_Chapter 2.cbz", cbz(810)),
            Drop("Hunter Test/[Team X] Ch. 3-4.cbz", cbz(820)),
            Drop("Hunter Test/Gamma_Chapter 5.5 (Digital).cbz", cbz(830)),
            Drop("Hunter Test/Alpha_Chapter 6.cbz", cbz(840)),
            Drop("Hunter Test/Delta_Chapter 6.cbz", cbz(845)),
            Drop("Hunter Test/Alpha_Chapter 7.cbz", cbz(850, comicinfo(Series="Hunter Test"))),
        ),
        (Want("Hunter Test", ("1", "2", "3", "5.5", "6", "7"), None, False, 800),),
    )  # fmt: skip
    return [easy, medium, hard]


def calibre() -> list[Case]:
    easy = Case(
        "calibre", "easy", "Author/Title (id)/Title - Author.epub with a calibre series",
        (
            Drop("Jules Verne Test/Voyage Test (12)/Voyage Test - Jules Verne Test.epub", epub(
                "Voyage Test", authors=("Jules Verne Test",), series="Voyages Test", index="1",
                summary="A long voyage.", seed=900)),
            Drop("Jules Verne Test/Retour Test (13)/Retour Test - Jules Verne Test.epub", epub(
                "Retour Test", authors=("Jules Verne Test",), series="Voyages Test", index="2",
                seed=910)),
            Drop("Jules Verne Test/Voyage Test (12)/metadata.opf", b"<package/>"),
        ),
        (Want("Voyages Test", ("1", "2"), "Jules Verne Test", True, HAS_COVER),),
        kept=("Jules Verne Test/Voyage Test (12)/metadata.opf",),
    )  # fmt: skip
    medium = Case(
        "calibre", "medium", "title and author only: every book is a series of one",
        (
            Drop("Hugo Test/Les Mis Test (7)/Les Mis Test - Hugo Test.epub", epub(
                "Les Mis Test", authors=("Hugo Test",))),
            Drop("Hugo Test/Notre Test (8)/Notre Test - Hugo Test.epub", epub(
                "Notre Test", authors=("Hugo Test",), seed=2)),
        ),
        (
            Want("Les Mis Test", ("~Les Mis Test",), "Hugo Test", False, HAS_COVER),
            Want("Notre Test", ("~Notre Test",), "Hugo Test", False, HAS_COVER),
        ),
    )  # fmt: skip
    hard = Case(
        "calibre", "hard", "EPUB 3 collection, Japanese and emoji titles, a series by two authors",
        (
            Drop("Anon/Saga Test (1)/Saga Test v1.epub", epub(
                "Saga Test 1", authors=("Anon A",), collection=("Saga Test", "1"), seed=3)),
            Drop("Anon/Saga Test (2)/Saga Test v2.epub", epub(
                "Saga Test 2", authors=("Anon A",), collection=("Saga Test", "2"), seed=4)),
            Drop("Anon/Saga Test (3)/Saga Test v3.epub", epub(
                "Saga Test 3", authors=("Anon B",), collection=("Saga Test", "3"), seed=5)),
            Drop(
                "山田/吾輩 (5)/吾輩は猫である.epub",
                epub("吾輩は猫である", authors=("夏目漱石",), seed=6),
            ),
            Drop("Emoji/Book \U0001f4da (6)/Book \U0001f4da.epub", epub(
                "Book \U0001f4da", authors=("E Moji",), seed=7)),
        ),
        (
            Want("Saga Test", ("1", "2"), "Anon A", False, HAS_COVER),
            Want("Saga Test", ("3",), "Anon B", False, HAS_COVER),
            Want("吾輩は猫である", ("~吾輩は猫である",), "夏目漱石"),
            Want("Book \U0001f4da", ("~Book \U0001f4da",), "E Moji"),
        ),
    )  # fmt: skip
    return [easy, medium, hard]


def flat() -> list[Case]:
    easy = Case(
        "flat", "easy", "everything in the root, the files say what they are",
        (
            Drop("a.cbz", cbz(1000, comicinfo(Series="Flat Easy", Number="2", Writer="Z Z"))),
            Drop("b.cbz", cbz(1010, comicinfo(Series="Flat Easy", Number="1", Writer="Z Z"))),
            Drop("c.cbz", cbz(1020, comicinfo(Series="Flat Other", Number="1"))),
        ),
        (Want("Flat Easy", ("1", "2"), "Z Z", False, 1010),
         Want("Flat Other", ("1",), None, False, 1020)),
    )  # fmt: skip
    medium = Case(
        "flat", "medium", "everything in the root, only the names",
        (
            Drop("One Piece Flat 001.cbz", cbz(1100)),
            Drop("One Piece Flat 002.cbz", cbz(1110)),
            Drop("Vol 3 - One Piece Flat.cbz", cbz(1120)),
            Drop("Dune Flat.epub", epub("Dune Flat", authors=("Frank H",), seed=8)),
        ),
        (
            Want("One Piece Flat", ("1", "2", "3"), None, False, 1100),
            Want("Dune Flat", ("~Dune Flat",), "Frank H"),
        ),
    )  # fmt: skip
    hard = Case(
        "flat", "hard", "case, spaces and a title that ends with a number",
        (
            Drop("one piece flat 001.cbz", cbz(1200)),
            Drop("ONE  PIECE FLAT 002.cbz", cbz(1210)),
            Drop("One_Piece_Flat_003.cbz", cbz(1220)),
            Drop("Mob Psycho Flat 100.cbz", cbz(1230)),
        ),
        (
            Want("one piece flat", ("1", "2", "3"), None, False, 1200),
            Want("Mob Psycho Flat", ("100",), None, False, 1230),
        ),
        limit="a title that ends with a number is read as a chapter of the series before it "
        "(`Mob Psycho Flat 100` is chapter 100 of `Mob Psycho Flat`); only the name speaks",
    )  # fmt: skip
    return [easy, medium, hard]


def mixed() -> list[Case]:
    parts = [c for build in (kavita, komga, suwayomi, calibre, flat) for c in build()]
    out = []
    for difficulty in DIFFICULTIES:
        chosen = [c for c in parts if c.difficulty == difficulty]
        drops = tuple(d for c in chosen for d in c.drops)
        want = tuple(w for c in chosen for w in c.want)
        kept = tuple(k for c in chosen for k in c.kept)
        limits = "; ".join(c.limit for c in chosen if c.limit)
        out.append(
            Case("mixed", difficulty, "every layout in one folder", drops, want, kept, limits)
        )
    return out


def corpus() -> list[Case]:
    return [c for build in (kavita, komga, suwayomi, calibre, flat, mixed) for c in build()]


@dataclass
class Report:
    """What a run measured, by layout and difficulty."""

    rows: dict[tuple[str, str], tuple[int, int, int]] = field(default_factory=dict)

    def add(self, case: Case, ok: bool) -> None:
        good, total, limits = self.rows.get((case.layout, case.difficulty), (0, 0, 0))
        self.rows[(case.layout, case.difficulty)] = (
            good + int(ok),
            total + 1,
            limits + int(bool(case.limit)),
        )

    def text(self) -> str:
        lines = ["layout     " + "".join(f"{d:>14}" for d in DIFFICULTIES)]
        for layout in LAYOUTS:
            cells = []
            for d in DIFFICULTIES:
                good, total, limits = self.rows.get((layout, d), (0, 0, 0))
                note = f" ({limits} limit)" if limits else ""
                cells.append(f"{good}/{total}{note}".rjust(14))
            lines.append(f"{layout:<10} " + "".join(cells))
        return "\n".join(lines)
