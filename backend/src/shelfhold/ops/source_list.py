"""The list of the sources of the instance, with the state of each (the screen "Sources").

Every source the host knows, whether it was added by the admin (Suwayomi, a module) or ships with
the host (the free libraries, a catalog, a connected lncrawl): is it switched on, does it answer,
is it paused, may a child search it. It reads the database and the registry loaded at start-up;
nothing leaves, no setting value and no secret is in it (the address of Suwayomi is: it is the
admin's own, and only an admin reads this list).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Final

import sqlalchemy as sa

from shelfhold.infrastructure.schema import acquisition
from shelfhold.integrations.apprise.channels import ROW_ID as NOTIFICATIONS_ROW
from shelfhold.ops.wizard import FAMILY_PROPOSED
from shelfhold.plugin_host.registry import PluginOrigin, PluginStatus

if TYPE_CHECKING:
    from shelfhold.composition import Composition

__all__ = ["SourceListOps"]

# What each key is, for the words on the screen; a key that is in none of these is a module.
_SERVICES: Final = frozenset({"suwayomi", "lncrawl"})
_CATALOGS: Final = frozenset({"opds"})
_LOADED: Final = frozenset({PluginStatus.LOADED, PluginStatus.LOADED_SHIM})


def kind_of(key: str, origin: PluginOrigin | None) -> str:
    if key in _SERVICES:
        return "service"
    if key in FAMILY_PROPOSED:
        return "library"
    if key in _CATALOGS:
        return "catalog"
    return "module" if origin is PluginOrigin.THIRD_PARTY or origin is None else "builtin"


class SourceListOps:
    def __init__(self, comp: Composition) -> None:
        self._comp = comp

    def listed(self) -> list[dict[str, Any]]:
        from shelfhold.ops.health import source_state  # health imports the services: no cycle here

        registry = self._comp.plugins()
        records = {r.key: r for r in (registry.records if registry is not None else [])}
        table = acquisition.source_config
        with self._comp.engine.connect() as connection:
            rows = {
                r.plugin_id: r
                for r in connection.execute(
                    sa.select(
                        table.c.plugin_id, table.c.health, table.c.family_safe, table.c.settings
                    )
                    .where(table.c.plugin_id != NOTIFICATIONS_ROW)
                    .order_by(table.c.plugin_id)
                )
            }
        keys = sorted(set(rows) | {k for k, r in records.items() if _is_source(r)})
        found: list[dict[str, Any]] = []
        for key in keys:
            row, record = rows.get(key), records.get(key)
            health = row.health if row is not None and isinstance(row.health, dict) else {}
            settings = row.settings if row is not None and isinstance(row.settings, dict) else {}
            state, code, since = source_state(health)
            loaded = record is not None and record.status in _LOADED
            active = bool(registry is not None and registry.is_active(key))
            reason: str | None = None
            if key == "suwayomi":
                loaded, active = row is not None, row is not None
            elif record is None:  # a row with no code behind it any more
                state, code = "not_loaded", "source.not_loaded"
            elif not loaded:
                state, code, reason = "not_loaded", "source.not_loaded", record.reason
            elif not active:
                state, code = "off", None
            found.append(
                {
                    "key": key,
                    "kind": kind_of(key, record.origin if record is not None else None),
                    "state": state,
                    "code": code,
                    "since": since,
                    "loaded": loaded,
                    "active": active,
                    "family": bool(row.family_safe) if row is not None else False,
                    "family_proposed": key in FAMILY_PROPOSED,
                    "reason": reason,
                    "auth_mode": settings.get("auth_mode") if key == "suwayomi" else None,
                    "base_url": settings.get("base_url") if key == "suwayomi" else None,
                    "roles_unverified": bool(settings.get("roles_unverified")),
                    "has_settings": key != "suwayomi" and loaded,
                }
            )
        return found


def _is_source(record: Any) -> bool:
    manifest = record.manifest
    return manifest is None or getattr(manifest, "kind", "source") == "source"
