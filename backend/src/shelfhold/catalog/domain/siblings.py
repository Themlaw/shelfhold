"""Sibling series: the titles that share a long prefix (EF-BIB-017, EF-BIB-004).

Five « Rascal Does Not Dream of … » are one series to a reader's eye, but five Works: nothing here
merges them. What the screen offers is a **selection** of them, and the rule that says which titles
form a group is this one, and only this one: the first words of at least `MIN_GROUP` titles, those
words being `MIN_PREFIX_WORDS` long and `MIN_PREFIX_CHARS` wide, each title going on beyond them.

The bound on the prefix is what keeps the short titles out: two books that begin alike (« One
Piece », « One Punch Man ») share one word and are two titles, and neither is a group. A title that
is the prefix itself (« Berserk » beside « Berserk Max ») never joins: the group is about what comes
*after* the common words.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

__all__ = [
    "MIN_GROUP",
    "MIN_PREFIX_CHARS",
    "MIN_PREFIX_WORDS",
    "sibling_groups",
    "words",
]

MIN_GROUP: Final = 3  # two titles that begin alike are a coincidence, three are a series
MIN_PREFIX_WORDS: Final = 3
MIN_PREFIX_CHARS: Final = 16

_WORD: Final = re.compile(r"\w+", re.UNICODE)

Group = tuple[str, list[tuple[str, str]]]  # the label, then (id, title) of each member


def words(title: str) -> list[str]:
    """The words of a title, in lower case: the case, the punctuation and the width do not count."""
    return [word.casefold() for word in _WORD.findall(title)]


def _written(title: str) -> list[str]:
    """The same words as the title spells them (case, accents kept)."""
    return _WORD.findall(title)


def sibling_groups(entries: Sequence[tuple[str, str]]) -> list[Group]:
    """The groups of titles that share a long prefix, in label order. A title belongs to at most
    one group, the one with the most members (then the longest prefix)."""
    folded = [(key, title, [word.casefold() for word in _written(title)]) for key, title in entries]
    candidates: dict[tuple[str, ...], list[int]] = {}
    for index, (_key, _title, folded_words) in enumerate(folded):
        # a title has to go on beyond the prefix: the prefix itself is not a sibling of anything
        for count in range(MIN_PREFIX_WORDS, len(folded_words)):
            prefix = tuple(folded_words[:count])
            if len(_label(_title, count)) < MIN_PREFIX_CHARS:
                continue  # too short to be a series: a coincidence of words
            candidates.setdefault(prefix, []).append(index)
    ranked = sorted(
        (
            (len(members), len(prefix), prefix, members)
            for prefix, members in candidates.items()
            if len(members) >= MIN_GROUP
        ),
        key=lambda row: (-row[0], -row[1], row[2]),
    )
    taken: set[int] = set()
    found: list[Group] = []
    for _size, _width, prefix, members in ranked:
        chosen = [index for index in members if index not in taken]
        if len(chosen) < MIN_GROUP:
            continue
        taken.update(chosen)
        label = _label(folded[chosen[0]][1], len(prefix))
        found.append((label, [(folded[i][0], folded[i][1]) for i in chosen]))
    return sorted(found, key=lambda group: group[0])


def _label(title: str, count: int) -> str:
    """The prefix as the title spells it: its first `count` words, joined by one space."""
    return " ".join(_written(title)[:count])
