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
from shelfhold.ops.errors import InvalidChoiceError, SourceNotConfiguredError, UnknownSubjectError
from shelfhold.ops.opds_catalogues import OpdsCatalogueOps, is_catalogue_key
from shelfhold.ops.wizard import FAMILY_PROPOSED
from shelfhold.plugin_host.registry import PluginOrigin, PluginStatus
from shelfhold.plugin_host.settings import write_audit

if TYPE_CHECKING:
    from shelfhold.composition import Composition
    from shelfhold.headless.actor import Actor

__all__ = ["SWITCHABLE", "SourceListOps", "apply_saved_switches"]

# What each key is, for the words on the screen; a key that is in none of these is a module.
_SERVICES: Final = frozenset({"suwayomi", "lncrawl"})
# The sources the admin may switch on or off from the screen: the free libraries, her OPDS
# catalogues (`opds`, `opds-<id>`) and Suwayomi once it is connected. The other connected services
# keep their own door (their address, their account).
SWITCHABLE: Final = (*FAMILY_PROPOSED, "opds")
_LOADED: Final = frozenset({PluginStatus.LOADED, PluginStatus.LOADED_SHIM})


def kind_of(key: str, origin: PluginOrigin | None) -> str:
    if key in _SERVICES:
        return "service"
    if key in FAMILY_PROPOSED:
        return "library"
    if is_catalogue_key(key):
        return "catalog"
    return "module" if origin is PluginOrigin.THIRD_PARTY or origin is None else "builtin"


class SourceListOps:
    def __init__(self, comp: Composition) -> None:
        self._comp = comp
        self.catalogues = OpdsCatalogueOps(comp)  # her OPDS catalogues: add, edit, delete, list

    def set_active(self, key: str, active: bool, actor: Actor) -> bool:
        """Switch a free library, an OPDS catalogue or Suwayomi on or off, now and after a restart:
        the choice is kept in the settings row of the source (`enabled`) and read again at
        start-up, with a line of the audit that names the source and the choice. Anything else is
        refused before anything is written, and so is a source that is not loaded or that lacks a
        required setting (a free library has no default address: Gutenberg needs its mirror)."""
        if not _switchable(key):
            raise InvalidChoiceError("only a free library, a catalogue or Suwayomi may be switched")
        registry = self._comp.plugins()
        record = registry.get(key) if registry is not None else None
        if (
            registry is not None
            and key != "suwayomi"
            and (record is None or record.status not in _LOADED)
        ):
            raise InvalidChoiceError("this source is not loaded")
        table = acquisition.source_config
        now = self._comp.clock.now()
        with self._comp.engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE").begin() as c:
            stored = c.execute(sa.select(table.c.settings).where(table.c.plugin_id == key)).scalar()
            plain = stored if isinstance(stored, dict) else {}
            # a row the admin made: no row, no source
            if (key == "suwayomi" or is_catalogue_key(key)) and (
                stored is None or (key == "opds" and not plain.get("base_url"))
            ):
                raise UnknownSubjectError("no such source")
            if active and _missing(record, plain):
                raise SourceNotConfiguredError("a required setting is not set")
            c.execute(
                sqlite_insert(table)
                .values(plugin_id=key)
                .on_conflict_do_nothing(index_elements=["plugin_id"])
            )
            c.execute(
                sa.update(table)
                .where(table.c.plugin_id == key)
                .values(settings={**plain, "enabled": active}, updated_at=now)
            )
            write_audit(c, "source.switched", f"{key}:{'on' if active else 'off'}", actor)
        if registry is not None and key != "suwayomi":  # Suwayomi is no plugin of the registry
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
                loaded = row is not None
                active = row is not None and settings.get("enabled") is not False
                if row is not None and not active:
                    state, code = "off", None
            elif record is None:  # a row with no code behind it any more
                state, code = "not_loaded", "source.not_loaded"
            elif not loaded:
                state, code, reason = "not_loaded", "source.not_loaded", record.reason
            elif not active:
                state, code = "off", None
            unset = key in FAMILY_PROPOSED and loaded and bool(_missing(record, settings))
            if unset and active:  # on, but it would refuse everything: never shown as answering
                state, code = "degraded", "source.not_configured"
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
                    "configured": not unset,
                }
            )
        return found


def _missing(record: Any, plain: dict[str, Any]) -> list[str]:
    """The required settings of the manifest that have no value (none for a source with no
    schema, and none when the registry does not know the source)."""
    schema = getattr(getattr(record, "manifest", None), "settings_schema", None) or {}
    return [k for k in schema.get("required", []) if not str(plain.get(k) or "").strip()]


def _switchable(key: str) -> bool:
    return key in SWITCHABLE or key == "suwayomi" or is_catalogue_key(key)


def _is_source(record: Any) -> bool:
    manifest = record.manifest
    return manifest is None or getattr(manifest, "kind", "source") == "source"


def apply_saved_switches(engine: Any, registry: Any) -> None:
    """At start-up: what the admin switched from the screen is applied over `active_sources`."""
    table = acquisition.source_config
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                sa.select(table.c.plugin_id, table.c.settings).where(
                    sa.or_(table.c.plugin_id.in_(SWITCHABLE), table.c.plugin_id.like("opds-%"))
                )
            ).all()
    except sa.exc.OperationalError:  # a database not migrated yet holds no switch
        return
    for row in rows:
        if isinstance(row.settings, dict) and isinstance(row.settings.get("enabled"), bool):
            registry.set_active(row.plugin_id, row.settings["enabled"])
