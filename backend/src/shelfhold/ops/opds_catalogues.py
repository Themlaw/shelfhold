"""The OPDS catalogues of the admin (EF-SRC-006): any number of them, each with a name, an
address, an optional sign-in and a switch.

A catalogue is a source of its own, under its own key: the first keeps `opds` (what a single
catalogue was before, with its settings and its sealed secret where they are), the others are
`opds-<8 hex>`. Each one is a row of `source_config` (name, address, sign-in, `enabled`) and its
sealed secret in `source_secret`, as every source; the registry holds one record per catalogue, so
the search, the requests, the health and the settings routes see them as they see any source.
Nothing here returns a secret: the list says only whether one is set.
"""

from __future__ import annotations

import re
import secrets
from typing import TYPE_CHECKING, Any, Final

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from shelfhold.infrastructure.schema import acquisition
from shelfhold.ops.errors import InvalidChoiceError, UnknownSubjectError
from shelfhold.plugin_host.adapters.native.opds.source import NotConfigured, OpdsSource
from shelfhold.plugin_host.native_sources import opds_source
from shelfhold.plugin_host.registry import PluginCandidate, PluginOrigin, PluginStatus
from shelfhold.plugin_host.settings import (
    SettingsSchema,
    SettingValueError,
    SourceSettings,
    parse_settings_schema,
)

if TYPE_CHECKING:
    from shelfhold.composition import Composition
    from shelfhold.headless.actor import Actor

__all__ = ["BASE_KEY", "OpdsCatalogueOps", "is_catalogue_key", "load_saved_catalogues"]

BASE_KEY: Final = "opds"
_PREFIX: Final = "opds-"
_KEY = re.compile(r"^opds-[0-9a-f]{8}$")
_AUTHS: Final = ("none", "basic", "api_key_header", "api_key_query", "api_key_path")
_LABEL_MAX: Final = 120
_PLAIN: Final = ("label", "base_url", "auth", "username")
_LOADED: Final = frozenset({PluginStatus.LOADED, PluginStatus.LOADED_SHIM})


def is_catalogue_key(key: str) -> bool:
    """`opds`, or `opds-` and eight hex digits: nothing else is a catalogue of the admin."""
    return key == BASE_KEY or _KEY.match(key) is not None


def _candidate(key: str, label: str | None) -> PluginCandidate:
    return PluginCandidate(
        key=key,
        origin=PluginOrigin.FIRST_PARTY,
        load=lambda: opds_source(key, label or None),
    )


def _schema() -> SettingsSchema:
    from shelfhold.plugin_host.adapters.native.opds.source import SETTINGS_SCHEMA

    return parse_settings_schema(SETTINGS_SCHEMA)


def load_saved_catalogues(engine: Any, registry: Any) -> None:
    """At start-up: one record for every other catalogue the admin added, named as she named it
    (the first catalogue, `opds`, is a candidate of the host like any other native source)."""
    table = acquisition.source_config
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                sa.select(table.c.plugin_id, table.c.settings).where(
                    table.c.plugin_id.like(_PREFIX + "%")
                )
            ).all()
    except sa.exc.OperationalError:  # a database not migrated yet holds no catalogue
        return
    candidates = [
        _candidate(row.plugin_id, _label_of(row.settings))
        for row in rows
        if _KEY.match(row.plugin_id)
    ]
    if candidates:
        registry.load_all(candidates)


def _label_of(settings: Any) -> str | None:
    label = settings.get("label") if isinstance(settings, dict) else None
    return label.strip() or None if isinstance(label, str) else None


class OpdsCatalogueOps:
    def __init__(self, comp: Composition) -> None:
        self._comp = comp

    def _settings(self) -> SourceSettings:
        comp = self._comp
        return SourceSettings(comp.engine, comp.vault, now=comp.clock.now)

    # -- reading -------------------------------------------------------------------------------

    def listed(self) -> list[dict[str, Any]]:
        """Every catalogue, the first added first: its name, address, sign-in, switch and state.
        Whether a secret is set is a yes or no; the secret itself is never read here."""
        from shelfhold.ops.health import source_state

        registry = self._comp.plugins()
        config, secret = acquisition.source_config, acquisition.source_secret
        with self._comp.engine.connect() as connection:
            rows = connection.execute(
                sa.select(
                    config.c.plugin_id, config.c.settings, config.c.health, config.c.created_at
                )
                .where(
                    sa.or_(config.c.plugin_id == BASE_KEY, config.c.plugin_id.like(_PREFIX + "%"))
                )
                .order_by(config.c.created_at, config.c.plugin_id)
            ).all()
            held = {
                r.plugin_id
                for r in connection.execute(
                    sa.select(secret.c.plugin_id).where(secret.c.kind == "secret")
                )
            }
        found: list[dict[str, Any]] = []
        for row in rows:
            settings = row.settings if isinstance(row.settings, dict) else {}
            if not is_catalogue_key(row.plugin_id) or not settings.get("base_url"):
                continue  # `opds` before it was ever given an address is no catalogue yet
            health = row.health if isinstance(row.health, dict) else {}
            state, code, since = source_state(health)
            record = registry.get(row.plugin_id) if registry is not None else None
            loaded = record is not None and record.status in _LOADED
            active = bool(
                loaded
                and settings.get("enabled", True)
                and registry is not None
                and registry.is_active(row.plugin_id)
            )
            if not loaded:
                state, code = "not_loaded", "source.not_loaded"
            elif not active:
                state, code = "off", None
            found.append(
                {
                    "key": row.plugin_id,
                    "label": _label_of(settings),
                    "base_url": str(settings.get("base_url")),
                    "auth": str(settings.get("auth") or "none"),
                    "username": settings.get("username")
                    if isinstance(settings.get("username"), str)
                    else None,
                    "secret_set": row.plugin_id in held,
                    "active": active,
                    "state": state,
                    "code": code,
                    "since": since,
                }
            )
        return found

    # -- writing -------------------------------------------------------------------------------

    def add(
        self,
        *,
        label: str | None,
        base_url: str,
        auth: str,
        username: str | None,
        actor: Actor,
    ) -> dict[str, Any]:
        """A new catalogue, switched on; its secret is set on its own (the reserved action of every
        source secret). The first one takes the key `opds` while that one holds no address."""
        values = self._checked(label, base_url, auth, username)
        key = self._free_key()
        self._write(key, values, actor, enabled=True)
        self._register(key, values.get("label"), on=True)
        return self._one(key)

    def update(
        self,
        key: str,
        *,
        label: str | None,
        base_url: str,
        auth: str,
        username: str | None,
        actor: Actor,
    ) -> dict[str, Any]:
        self._known(key)
        values = self._checked(label, base_url, auth, username)
        self._write(key, values, actor, enabled=None)
        registry = self._comp.plugins()
        was_on = bool(registry is not None and registry.is_active(key))
        self._register(key, values.get("label"), on=was_on)
        return self._one(key)

    def remove(self, key: str) -> None:
        """Delete a catalogue with its sealed secret. What was fetched from it stays in the
        library, with its provenance as it was written."""
        self._known(key)
        config, secret = acquisition.source_config, acquisition.source_secret
        with self._comp.engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE").begin() as c:
            c.execute(sa.delete(secret).where(secret.c.plugin_id == key))
            if key == BASE_KEY:  # the host's own record stays: only what the admin gave goes
                c.execute(sa.update(config).where(config.c.plugin_id == key).values(settings={}))
            else:
                c.execute(sa.delete(config).where(config.c.plugin_id == key))
        registry = self._comp.plugins()
        if registry is not None:
            if key == BASE_KEY:  # the record stays, named as the host names it, and off
                self._register(key, None, on=False)
            else:
                registry.remove(key)

    # -- parts ---------------------------------------------------------------------------------

    def _known(self, key: str) -> None:
        if not is_catalogue_key(key) or not any(c["key"] == key for c in self.listed()):
            raise UnknownSubjectError("no such catalogue")

    def _one(self, key: str) -> dict[str, Any]:
        return next(c for c in self.listed() if c["key"] == key)

    def _checked(
        self, label: str | None, base_url: str, auth: str, username: str | None
    ) -> dict[str, Any]:
        text = (label or "").strip()
        if len(text) > _LABEL_MAX:
            raise InvalidChoiceError("the name is too long")
        if auth not in _AUTHS:
            raise InvalidChoiceError("unknown way of signing in")
        user = (username or "").strip()
        if auth == "basic" and not user:
            raise InvalidChoiceError("the account needs a user name")
        try:
            OpdsSource(lambda *a, **k: None).configured({"base_url": base_url, "auth": auth})
        except NotConfigured as error:
            raise InvalidChoiceError(str(error)) from None
        return {
            "label": text or None,
            "base_url": base_url.strip(),
            "auth": auth,
            "username": user if auth == "basic" else None,
        }

    def _free_key(self) -> str:
        """`opds` while it holds no address, else a new `opds-<8 hex>` nobody holds."""
        held = {c["key"] for c in self.listed()}
        if BASE_KEY not in held:
            return BASE_KEY
        table = acquisition.source_config
        while True:
            key = _PREFIX + secrets.token_hex(4)
            with self._comp.engine.connect() as connection:
                taken = connection.execute(
                    sa.select(table.c.plugin_id).where(table.c.plugin_id == key)
                ).first()
            if key not in held and taken is None:
                return key

    def _write(
        self, key: str, values: dict[str, Any], actor: Actor, *, enabled: bool | None
    ) -> None:
        try:
            self._settings().set_values(key, _schema(), values, actor=actor)
        except SettingValueError as error:
            raise InvalidChoiceError(f"{error.field}: {error.reason}") from None
        if enabled is None:
            return
        table = acquisition.source_config
        with self._comp.engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE").begin() as c:
            c.execute(
                sqlite_insert(table)
                .values(plugin_id=key)
                .on_conflict_do_nothing(index_elements=["plugin_id"])
            )
            stored = c.execute(sa.select(table.c.settings).where(table.c.plugin_id == key)).scalar()
            merged = {**(stored if isinstance(stored, dict) else {}), "enabled": enabled}
            c.execute(
                sa.update(table)
                .where(table.c.plugin_id == key)
                .values(settings=merged, updated_at=self._comp.clock.now())
            )

    def _register(self, key: str, label: str | None, *, on: bool) -> None:
        """The record of the catalogue, named as the admin named it, in the running registry."""
        registry = self._comp.plugins()
        if registry is None:
            return
        registry.remove(key)
        registry.load_all([_candidate(key, label)])
        registry.set_active(key, on)
