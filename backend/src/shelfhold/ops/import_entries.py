"""What the import folder decided about each file, for the « Import » screen (EF-SRC-012).

A read of the `import_entry` table, which the scan writes: the files seen and waiting for their
size and time to settle, the ones stored (and removed from the folder once a copy was read back),
and the ones refused with the closed code of the refusal. The paths are the folder's own names,
already made printable by the scan (`display_path`); they are data for the client, which shows them
as text. The entries of a Suwayomi tree import live in a namespace of their own and are left out.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Final
from urllib.parse import unquote

import sqlalchemy as sa
from sqlalchemy import Engine

from shelfhold.infrastructure.schema import storage
from shelfhold.plugin_host.adapters.meta.suwayomi.tree_import import ENTRY_PREFIX

__all__ = ["SCAN_JOB_KIND", "read_entries"]

SCAN_JOB_KIND: Final = "import.scan"  # the scheduled job of `import_jobs` (a test pins the two)
PER_STATE: Final = 200  # the lines of each state: a folder of thousands is read by its counts
STATES: Final = ("refused", "seen", "stored", "removed")  # what a person looks at first, in order


_ESCAPE: Final = re.compile(r"\\\\|\\x([0-9a-f]{2})|\\u([0-9a-f]{4})|\\U([0-9a-f]{8})")
# letters, marks, numbers, punctuation, symbols
_PRINTABLE: Final = frozenset({"L", "M", "N", "P", "S"})


def readable_path(shown: str) -> str:
    """The name a person wrote: the scan stores a path as printable ASCII, every other character as
    a visible escape (`Petit trait\\xe9`), which is safe but not how the file is called. A letter, a
    number, a mark, a punctuation or a symbol comes back as itself; a control, a direction mark, a
    separator or a lone surrogate (a name that is not valid text) stays as the escape."""

    def back(found: re.Match[str]) -> str:
        if found.group(0) == "\\\\":
            return "\\"
        code = int(next(g for g in found.groups() if g), 16)
        if code > 0x10FFFF:
            return found.group(0)
        char = chr(code)
        return char if unicodedata.category(char)[0] in _PRINTABLE else found.group(0)

    return _ESCAPE.sub(back, shown)


def read_entries(engine: Engine, *, per_state: int = PER_STATE) -> dict[str, Any]:
    table = storage.import_entry
    own = sa.not_(table.c.rel_path.startswith(ENTRY_PREFIX, autoescape=True))
    with engine.connect() as connection:
        counts = {
            row.state: int(row.n)
            for row in connection.execute(
                sa.select(table.c.state, sa.func.count().label("n"))
                .where(own)
                .group_by(table.c.state)
            )
        }
        entries: list[dict[str, Any]] = []
        for state in STATES:
            rows = connection.execute(
                sa.select(table)
                .where(own, table.c.state == state)
                .order_by(table.c.decided_at.desc().nulls_last(), table.c.first_seen_at.desc())
                .limit(per_state)
            )
            for row in rows:
                entries.append(
                    {
                        "path": readable_path(unquote(row.rel_path)),
                        "size": int(row.size),
                        "state": row.state,
                        "reason": row.reason, "first_seen_at": row.first_seen_at,
                        "decided_at": row.decided_at,
                    }
                )  # fmt: skip
    shown = {state: sum(1 for e in entries if e["state"] == state) for state in STATES}
    return {
        "counts": {state: counts.get(state, 0) for state in STATES},
        "entries": entries,
        "truncated": any(counts.get(state, 0) > shown[state] for state in STATES),
    }
