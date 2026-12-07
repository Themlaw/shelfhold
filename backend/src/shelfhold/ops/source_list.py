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
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from shelfhold.infrastructure.schema import acquisition
from shelfhold.integrations.apprise.channels import ROW_ID as NOTIFICATIONS_ROW
from shelfhold.ops.errors import InvalidChoiceError
from shelfhold.ops.wizard import FAMILY_PROPOSED
from shelfhold.plugin_host.registry import PluginOrigin, PluginStatus

if TYPE_CHECKING:
    from shelfhold.composition import Composition

__all__ = ["SWITCHABLE", "SourceListOps", "apply_saved_switches"]

# What each key is, for the words on the screen; a key that is in none of these is a module.
_SERVICES: Final = frozenset({"suwayomi", "lncrawl"})
_CATALOGS: Final = frozenset({"opds"})
# The sources the admin may switch on or off from the screen: the free libraries and the OPDS
# catalogue. The connected services keep their own door (their address, their account).
SWITCHABLE: Final = (*FAMILY_PROPOSED, "opds")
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

    def set_active(self, key: str, active: bool) -> bool:
        """Switch a free library or the OPDS catalogue on or off, now and after a restart: the
        choice is kept in the settings row of the source (`enabled`) and read again at start-up.
        Anything else is refused before anything is written."""
        if key not in SWITCHABLE:
            raise InvalidChoiceError("only a free library or the OPDS catalogue may be switched")
        table = acquisition.source_config
        now = self._comp.clock.now()
        with self._comp.engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE").begin() as c:
            c.execute(
                sqlite_insert(table)
                .values(plugin_id=key)
                .on_conflict_do_nothing(index_elements=["plugin_id"])
            )
            stored = c.execute(sa.select(table.c.settings).where(table.c.plugin_id == key)).scalar()
            merged = {**(stored if isinstance(stored, dict) else {}), "enabled": active}
            c.execute(
                sa.update(table)
                .where(table.c.plugin_id == key)
                .values(settings=merged, updated_at=now)
            )
        registry = self._comp.plugins()
        if registry is not None:
            registry.set_active(key, active)
        return active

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


def apply_saved_switches(engine: Any, registry: Any) -> None:
    """At start-up: what the admin switched from the screen is applied over `active_sources`."""
    table = acquisition.source_config
    with engine.connect() as connection:
        rows = connection.execute(
            sa.select(table.c.plugin_id, table.c.settings).where(table.c.plugin_id.in_(SWITCHABLE))
        ).all()
    for row in rows:
        if isinstance(row.settings, dict) and isinstance(row.settings.get("enabled"), bool):
            registry.set_active(row.plugin_id, row.settings["enabled"])
