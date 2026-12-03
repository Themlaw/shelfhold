"""Titles that say nothing: the name a file was saved under, not the name of a book.

The rule is deliberately small and readable: a title is poor when it is empty, made of one to
three digits (and punctuation) only, or when every word of it is a filler word of a scan or a
camera (« IMG », « scan final », « Sans titre », « Croquis et brouillons »...). A title with one
real word in it is never poor. Nothing is hidden or deleted because of it: the list only changes
its order."""

from __future__ import annotations

import re
import unicodedata
from typing import Final

__all__ = ["is_poor_title"]

_FILLERS: Final = frozenset(
    {
        "img", "dsc", "dscn", "scan", "scans", "scanne", "scannes", "numerise", "page", "pages",
        "image", "images", "pic", "photo", "file", "fichier", "doc", "document", "final", "finale",
        "sans", "titre", "nom", "untitled", "no", "name", "new", "nouveau", "nouvelle", "brouillon",
        "brouillons", "croquis", "et", "copie", "copy", "test", "tmp", "temp", "unknown", "inconnu",
        "de", "du", "le", "la", "un", "une", "volume", "vol", "tome", "tomes",
    }
)  # fmt: skip
_WORDS: Final = re.compile(r"[^\W_]+", re.UNICODE)
_CAMERA: Final = re.compile(r"^(img|dsc|dscn|scan|page|image|pic|photo)\d+$")
# « tome », « volume » and the articles alone make no title poor on their own (« Le », « Tome 3 »),
# and a real word anywhere keeps the title (« Tome trois » keeps « trois »)
_ONLY_NUMBERING: Final = frozenset(
    {"volume", "vol", "tome", "tomes", "de", "du", "le", "la", "un", "une", "et"}
)


def _fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c)
    )


def is_poor_title(title: str | None) -> bool:
    """Whether `title` is the name of a file rather than the name of a book."""
    words = _WORDS.findall(_fold(title or ""))
    if not words:
        return True
    meaningful = [w for w in words if not w.isdigit()]
    if not meaningful:
        return len("".join(words)) <= 3  # « 12 » is a file number, « 1984 » is a book
    if all(w in _FILLERS or _CAMERA.match(w) for w in meaningful):
        return not all(w in _ONLY_NUMBERING for w in meaningful)
    return False
