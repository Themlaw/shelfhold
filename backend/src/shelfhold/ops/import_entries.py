"""What the import folder decided about each file, for the « Import » screen (EF-SRC-012).

A read of the `import_entry` table, which the scan writes: the files seen and waiting for their
size and time to settle, the ones stored (and removed from the folder once a copy was read back),
and the ones refused with the closed code of the refusal. The paths are the folder's own names,
already made printable by the scan (`display_path`); they are data for the client, which shows them
as text. The entries of a Suwayomi tree import live in a namespace of their own and are left out.
"""

from __future__ import annotations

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
                        "path": unquote(row.rel_path), "size": int(row.size), "state": row.state,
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
