"""What the screen of the readers shows of each destination server: its address, the account that
holds the key, when the key expires, the folders it reads and the state it waits in.

Nothing secret: the sealed key never leaves the vault, and the address is the admin's own (only an
admin reads this).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import sqlalchemy as sa

from shelfhold.export.application.target_health import TargetHealth
from shelfhold.infrastructure.schema import export

if TYPE_CHECKING:
    from shelfhold.composition import Composition

__all__ = ["TargetListOps"]


class TargetListOps:
    def __init__(self, comp: Composition) -> None:
        self._comp = comp

    def overview(self) -> dict[str, dict[str, Any]]:
        """By target id."""
        target, binding, shelf = export.export_target, export.shelf_destination, export.shelf
        with self._comp.engine.connect() as connection:
            rows = connection.execute(
                sa.select(
                    target.c.id,
                    target.c.config,
                    target.c.path_map,
                    target.c.health,
                    target.c.version_seen,
                )
            ).all()
            shelves: dict[str, list[str]] = {}
            for link in connection.execute(
                sa.select(binding.c.target_id, shelf.c.name)
                .select_from(binding.join(shelf, binding.c.shelf_id == shelf.c.id))
                .order_by(shelf.c.name)
            ):
                shelves.setdefault(link.target_id, []).append(link.name)
        found: dict[str, dict[str, Any]] = {}
        for row in rows:
            config = row.config if isinstance(row.config, dict) else {}
            health = TargetHealth.from_json(row.health) if row.health else TargetHealth()
            expires = health.key_expires_at
            if expires is None and config.get("key_expires_at"):
                expires = _moment(config["key_expires_at"])
            found[row.id] = {
                "url": config.get("url"),
                "account": config.get("username") or None,
                "key_expires_at": expires.isoformat() if expires else None,
                "waiting_state": health.waiting_state.value if health.waiting_state else None,
                "version": row.version_seen,
                "roots": [
                    {"local": str(e.get("local", "")), "remote": str(e.get("remote", ""))}
                    for e in (row.path_map or [])
                    if isinstance(e, dict)
                ],
                "shelves": shelves.get(row.id, []),
            }
        return found


def _moment(raw: object) -> Any:
    from datetime import datetime

    try:
        return datetime.fromisoformat(str(raw))
    except ValueError:
        return None
