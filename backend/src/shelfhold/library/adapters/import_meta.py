"""What a file of the import folder says of itself, read without trusting it (EF-SRC-012).

A CBZ carries a `ComicInfo.xml`, an EPUB an OPF, a PDF an information dictionary. Each is read as
hostile input and **never raises**: a file with no such part, an empty or a broken one, a document
that declares an entity or a DTD, an unknown encoding, an archive that breaks a limit, all answer
with an empty `Embedded` (the path and the name then speak alone). Nothing is written and nothing
is extracted: the archive is opened through `safe_open_archive`, the XML through `safe_parse_xml`,
and the PDF is only searched in two bounded windows of its bytes (it is never parsed here: a PDF is
decoded in the worker only).

The cover is the first page of a CBZ (the natural order of the names), the declared cover of an EPUB
(`meta name="cover"` or the `cover-image` property); it is returned as the raw bytes of an image the
caller has to hand to the decode worker, never used as it is.
"""

import posixpath
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from urllib.parse import unquote

import structlog

from shelfhold.infrastructure.archives import (
    DEFAULT_LIMITS,
    ArchiveLimits,
    SafeArchive,
    UnsafeArchiveError,
    safe_open_archive,
)
from shelfhold.infrastructure.content_trust import (
    Destination,
    entry_extension,
    sanitize_upstream_text,
    sniff_image_kind,
)
from shelfhold.infrastructure.xml import Element, UnsafeXmlError, XmlLimits, safe_parse_xml
from shelfhold.library.domain.import_layout import MAX_NAME, Embedded, split_names

__all__ = ["MAX_COVER_BYTES", "Probe", "probe_file"]

log = structlog.get_logger(__name__)

MAX_COVER_BYTES: Final = 16 * 1024 * 1024
MAX_XML_BYTES: Final = 1024 * 1024
MAX_SUMMARY: Final = 4000
_XML = XmlLimits(max_bytes=MAX_XML_BYTES, max_depth=32, max_elements=20_000)
_IMAGES: Final = frozenset({"png", "jpg", "jpeg", "webp", "gif", "avif", "jxl"})
_DIGITS = re.compile(r"(\d+)")
_PDF_WINDOW: Final = 64 * 1024
_PDF_KEY = re.compile(rb"/(Title|Author)\s*(\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]*>)", re.DOTALL)
_PDF_ESCAPES: Final = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


@dataclass(frozen=True)
class Probe:
    """What was read of one file: what it says of itself, and the bytes of its cover page."""

    embedded: Embedded
    cover: bytes | None = None


def _text(value: str | None, limit: int = MAX_NAME * 2) -> str:
    if not value:
        return ""
    return sanitize_upstream_text(value, destination=Destination.PLAIN, max_length=limit).strip()


def _natural(name: str) -> list[object]:
    return [int(p) if p.isdigit() else p.casefold() for p in _DIGITS.split(name)]


def _first_of(parts: dict[str, list[Element]], name: str) -> Element | None:
    found = parts.get(name)
    return found[0] if found else None


def _first_text(dc: dict[str, list[Element]], name: str) -> str | None:
    node = _first_of(dc, name)
    return None if node is None else node.text


def _local(tag: object) -> str:
    return str(tag).rsplit("}", 1)[-1].casefold() if isinstance(tag, str) else ""


def _kids(root: Element) -> dict[str, list[Element]]:
    out: dict[str, list[Element]] = {}
    for child in root:
        out.setdefault(_local(child.tag), []).append(child)
    return out


# -- CBZ ---------------------------------------------------------------------------------------


def _first_page(archive: SafeArchive) -> bytes | None:
    names = [
        e.name
        for e in archive.entries
        if not e.is_dir and entry_extension(e.name) in _IMAGES and e.size <= MAX_COVER_BYTES
    ]
    for name in sorted(names, key=_natural):
        try:
            data = bytes(archive.read(name, max_bytes=MAX_COVER_BYTES))
        except (UnsafeArchiveError, KeyError, OSError):
            return None
        return data if sniff_image_kind(data[:16]) else None
    return None


def _comicinfo(archive: SafeArchive) -> Embedded:
    name = next(
        (
            e.name
            for e in archive.entries
            if not e.is_dir and e.name.rsplit("/", 1)[-1].casefold() == "comicinfo.xml"
        ),
        None,
    )
    if name is None:
        return Embedded()
    try:
        root = safe_parse_xml(archive.read(name, max_bytes=MAX_XML_BYTES), limits=_XML)
    except (UnsafeArchiveError, UnsafeXmlError, KeyError, OSError):
        return Embedded()
    fields = {tag: _text(nodes[0].text, MAX_SUMMARY) for tag, nodes in _kids(root).items()}
    writer = fields.get("writer") or fields.get("penciller") or fields.get("creator")
    manga = fields.get("manga", "").casefold()
    direction = "rtl" if manga == "yesandrighttoleft" else ("ltr" if manga in ("no", "yes") else "")
    return Embedded(
        origin="comicinfo",
        series=_text(fields.get("series")),
        title=_text(fields.get("title")),
        number=_text(fields.get("number"), 32),
        volume=_text(fields.get("volume"), 16),
        authors=split_names(writer) if writer else (),
        summary=fields.get("summary", ""),
        language=_text(fields.get("languageiso"), 16),
        direction=direction,
        age=_text(fields.get("agerating"), 32),
        manga=manga in ("yes", "yesandrighttoleft"),
    )


# -- EPUB --------------------------------------------------------------------------------------


def _member(base: str, href: str) -> str | None:
    """The name of an archive member that `href` (as written in the OPF) names, or None for a
    reference that leaves the archive."""
    target = posixpath.normpath(
        posixpath.join(posixpath.dirname(base), unquote(href.split("#")[0]))
    )
    if target.startswith(("../", "/")) or target in ("", ".", ".."):
        return None
    return target


def _opf_path(archive: SafeArchive) -> str | None:
    try:
        root = safe_parse_xml(
            archive.read("META-INF/container.xml", max_bytes=MAX_XML_BYTES), limits=_XML
        )
    except (UnsafeArchiveError, UnsafeXmlError, KeyError, OSError):
        return None
    for node in root.iter():
        if _local(node.tag) == "rootfile" and node.get("full-path"):
            return _member("", str(node.get("full-path")))
    return None


def _series_of(metadata: Element) -> tuple[str, str]:
    """(series, position): calibre's own pair, else the EPUB 3 collection that is a series."""
    name = index = ""
    collections: dict[str, str] = {}
    refines: dict[str, dict[str, str]] = {}
    for node in metadata:
        if _local(node.tag) != "meta":
            continue
        if node.get("name") == "calibre:series":
            name = name or _text(node.get("content"))
        elif node.get("name") == "calibre:series_index":
            index = index or _text(node.get("content"), 16)
        prop = node.get("property")
        if prop == "belongs-to-collection":
            collections[str(node.get("id") or "")] = _text(node.text)
        elif prop in ("collection-type", "group-position") and node.get("refines"):
            target = str(node.get("refines")).lstrip("#")
            refines.setdefault(target, {})[prop] = _text(node.text, 16)
    if name:
        return name, index
    for ident, title in collections.items():
        kind = refines.get(ident, {}).get("collection-type", "series")
        if title and kind == "series":
            return title, refines.get(ident, {}).get("group-position", "")
    return "", ""


def _epub(archive: SafeArchive, *, with_cover: bool = True) -> Probe:
    path = _opf_path(archive)
    if path is None:
        return Probe(Embedded())
    try:
        root = safe_parse_xml(archive.read(path, max_bytes=MAX_XML_BYTES * 8), limits=XmlLimits())
    except (UnsafeArchiveError, UnsafeXmlError, KeyError, OSError):
        return Probe(Embedded())
    parts = _kids(root)
    metadata = _first_of(parts, "metadata")
    if metadata is None:
        return Probe(Embedded())
    dc: dict[str, list[Element]] = {}
    for node in metadata:
        dc.setdefault(_local(node.tag), []).append(node)
    series, position = _series_of(metadata)
    creators = [
        _text(n.text)
        for n in dc.get("creator", [])
        if (n.get("{http://www.idpf.org/2007/opf}role") or "aut").casefold() == "aut"
    ]
    spine = _first_of(parts, "spine")
    direction = (
        "rtl" if spine is not None and spine.get("page-progression-direction") == "rtl" else ""
    )
    embedded = Embedded(
        origin="opf",
        series=series,
        title=_text(_first_text(dc, "title")),
        number=position,
        authors=tuple(c for c in creators if c)[:8],
        summary=_text(_first_text(dc, "description"), MAX_SUMMARY),
        language=_text(_first_text(dc, "language"), 16),
        direction=direction,
    )
    return Probe(embedded, _epub_cover(archive, path, metadata, parts) if with_cover else None)


def _epub_cover(
    archive: SafeArchive, opf: str, metadata: Element, parts: dict[str, list[Element]]
) -> bytes | None:
    wanted = next(
        (
            n.get("content")
            for n in metadata
            if _local(n.tag) == "meta" and n.get("name") == "cover"
        ),
        None,
    )
    manifest = _first_of(parts, "manifest")
    if manifest is None:
        return None
    href = None
    for item in manifest:
        if _local(item.tag) != "item" or not item.get("href"):
            continue
        properties = str(item.get("properties") or "").split()
        if "cover-image" in properties or (wanted and item.get("id") == wanted):
            href = str(item.get("href"))
            break
    member = _member(opf, href) if href else None
    if member is None:
        return None
    try:
        data = bytes(archive.read(member, max_bytes=MAX_COVER_BYTES))
    except (UnsafeArchiveError, KeyError, OSError):
        return None
    return data if sniff_image_kind(data[:16]) else None


# -- PDF ---------------------------------------------------------------------------------------


def _pdf_string(raw: bytes) -> str:
    if raw.startswith(b"<"):
        digits = re.sub(rb"\s", b"", raw[1:-1])
        if len(digits) % 2:
            digits += b"0"
        data = bytes.fromhex(digits.decode("ascii"))
    else:
        out = bytearray()
        body, i = raw[1:-1], 0
        while i < len(body):
            char = body[i : i + 1]
            if char == b"\\" and i + 1 < len(body):
                nxt = body[i + 1 : i + 2]
                octal = re.match(rb"[0-7]{1,3}", body[i + 1 : i + 4])
                if octal:
                    out.append(int(octal.group(0), 8) & 0xFF)
                    i += 1 + len(octal.group(0))
                    continue
                out += _PDF_ESCAPES.get(nxt, nxt)
                i += 2
                continue
            out += char
            i += 1
        data = bytes(out)
    if data.startswith((b"\xfe\xff", b"\xff\xfe")):
        return data.decode("utf-16", "replace")
    return (
        data.decode("utf-8", "replace")
        if data.isascii() or _is_utf8(data)
        else data.decode("latin-1")
    )


def _is_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _pdf(path: Path) -> Embedded:
    """The `/Title` and `/Author` of the information dictionary, searched in the first and the last
    64 KiB; a PDF that keeps them in a compressed stream says nothing here."""
    try:
        with path.open("rb") as stream:
            head = stream.read(_PDF_WINDOW)
            size = stream.seek(0, 2)
            stream.seek(max(0, size - _PDF_WINDOW))
            tail = stream.read(_PDF_WINDOW)
    except OSError:
        return Embedded()
    found: dict[str, str] = {}
    for window in (tail, head):
        for match in _PDF_KEY.finditer(window):
            try:
                found.setdefault(match.group(1).decode("ascii"), _pdf_string(match.group(2)))
            except (ValueError, UnicodeError):
                continue
    title, author = _text(found.get("Title")), _text(found.get("Author"))
    if not title and not author:
        return Embedded()
    return Embedded(origin="pdf", title=title, authors=split_names(author) if author else ())


# -- the door ----------------------------------------------------------------------------------


def probe_file(
    staged: Path, kind: str, *, limits: ArchiveLimits = DEFAULT_LIMITS, with_cover: bool = True
) -> Probe:
    """What `staged` (a `cbz`, `epub` or `pdf` whose kind was read from its bytes) says of
    itself, and its cover page. Never raises: a file that says nothing is an empty `Probe`."""
    try:
        if kind == "pdf":
            return Probe(_pdf(staged))
        if kind not in ("cbz", "epub"):
            return Probe(Embedded())
        with safe_open_archive(staged, name=f"import.{kind}", limits=limits) as archive:
            if kind == "epub":
                return _epub(archive, with_cover=with_cover)
            return Probe(_comicinfo(archive), _first_page(archive) if with_cover else None)
    except (UnsafeArchiveError, UnsafeXmlError, OSError, ValueError, KeyError):
        log.info("import.meta_unreadable", kind=kind)
        return Probe(Embedded())
