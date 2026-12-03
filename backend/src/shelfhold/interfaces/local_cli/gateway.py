"""The identity commands of the host CLI, behind one interface with two channels.

`SocketIdentity` talks to the running server over the local socket (principal `local_cli`, audit
actor `local_cli:<uid>`); `LocalAuth` itself is the direct channel for a stopped server
(ENF-OPS-015). Errors cross the socket as codes and come back as the same exceptions.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from shelfhold.headless import (
    ConfigValue,
    HeadlessError,
    Plan,
    PlanChange,
    ShelfCreated,
    SourceAdded,
    SyncProgressSet,
    TargetAdded,
)
from shelfhold.headless.admin import ConfigValues, PathMapSpec
from shelfhold.identity.public import (
    PROFILE_ERRORS,
    AdminExistsError,
    CreatedApiKey,
    CreatedDeviceToken,
    ProfileError,
    ProfileRecord,
    UnknownUserError,
)
from shelfhold.infrastructure.local_socket import RpcFailure, call

_VALUE_ERRORS = frozenset(
    {
        "invalid_username", "password_too_short", "password_too_long", "invalid_expiry",
        "unknown_reference", "invalid_scope", "scope_requires_admin", "subject_not_allowed",
        "subject_required", "key_scope_read_only_conflict",
    }
)  # fmt: skip


class KeyView(Protocol):
    @property
    def prefix(self) -> str: ...
    @property
    def name(self) -> str | None: ...
    @property
    def scopes(self) -> tuple[str, ...]: ...
    @property
    def read_only(self) -> bool: ...
    @property
    def created_at(self) -> datetime: ...
    @property
    def expires_at(self) -> datetime | None: ...
    @property
    def last_used_at(self) -> datetime | None: ...
    @property
    def revoked_at(self) -> datetime | None: ...


class DeviceTokenView(Protocol):
    """What a listing of device tokens carries: never the secret or the digest that verifies it."""

    @property
    def public_id(self) -> str: ...
    @property
    def device_id(self) -> str | None: ...
    @property
    def profile(self) -> str: ...
    @property
    def name(self) -> str | None: ...
    @property
    def created_at(self) -> datetime: ...
    @property
    def expires_at(self) -> datetime | None: ...
    @property
    def last_used_at(self) -> datetime | None: ...
    @property
    def revoked_at(self) -> datetime | None: ...


class IdentityCommands(Protocol):
    def create_admin(self, username: str, password: str) -> str: ...
    def reset_password(self, username: str, password: str) -> int: ...
    def acknowledge_passkeys(self, through: str) -> int: ...
    def revoke_sessions(
        self, *, username: str | None = None, session_id: str | None = None
    ) -> int: ...
    def create_api_key(
        self, *, name: str | None, read_only: bool = False, expires_days: int | None = None,
        scope: str | None = None, subject_username: str | None = None,
    ) -> CreatedApiKey: ...  # fmt: skip
    def rotate_api_key(
        self, prefix: str, *, expires_days: int | None = None
    ) -> CreatedApiKey | None: ...
    def api_keys(self) -> Sequence[KeyView]: ...
    def revoke_api_key(self, prefix: str) -> bool: ...
    def create_device_token(
        self, *, subject_username: str, name: str | None = None, expires_days: int | None = None,
        kind: str | None = None,
    ) -> CreatedDeviceToken: ...  # fmt: skip
    def rotate_device(
        self, device_id: str, *, expires_days: int | None = None
    ) -> CreatedDeviceToken | None: ...
    def retire_device(self, device_id: str) -> bool: ...
    def device_tokens(self) -> Sequence[DeviceTokenView]: ...
    def revoke_device_token(self, public_id: str) -> bool: ...
    def profile_add(
        self, username: str, password: str, role: str, *,
        max_age_rating: int | None = None, can_rate: bool | None = None,
    ) -> str: ...  # fmt: skip
    def profile_list(self) -> Sequence[ProfileRecord]: ...
    def profile_set(
        self, profile_id: str, *, role: str | None = None, max_age_rating: int | None = None,
        can_rate: bool | None = None,
    ) -> object: ...  # fmt: skip
    def profile_remove(self, profile_id: str) -> None: ...
    def profile_export(self, profile_id: str) -> dict[str, Any]: ...
    def profile_policy_set(self, profile_id: str, source_key: str, policy: str) -> object: ...
    def profile_set_kavita_username(self, profile_id: str, name: str | None) -> object: ...
    def profile_set_language(self, profile_id: str, language: str) -> object: ...


@dataclass(frozen=True)
class _Key:
    prefix: str
    name: str | None
    scopes: tuple[str, ...]
    read_only: bool
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None


@dataclass(frozen=True)
class _DeviceToken:
    public_id: str
    device_id: str | None
    profile: str
    name: str | None
    created_at: datetime
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None


def _when(value: object) -> datetime | None:
    return datetime.fromisoformat(value) if isinstance(value, str) else None


def _created_token(raw: object) -> CreatedDeviceToken:
    if not isinstance(raw, dict):
        raise ValueError("malformed_reply")
    segment = raw.get("kobo_sync_segment")
    return CreatedDeviceToken(
        public_id=raw["public_id"],
        secret=raw["secret"],
        subject_user_id=raw["subject_user_id"],
        expires_at=_when(raw["expires_at"]),
        device_id=raw.get("device_id", ""),
        kobo_sync_segment=segment if isinstance(segment, str) else None,
    )


def _created(raw: object) -> CreatedApiKey:
    if not isinstance(raw, dict):
        raise ValueError("malformed_reply")
    return CreatedApiKey(
        value=raw["value"], prefix=raw["prefix"], expires_at=_when(raw["expires_at"])
    )


class SocketIdentity:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _call(self, method: str, **params: object) -> object:
        try:
            return call(self._path, method, {k: v for k, v in params.items() if v is not None})
        except RpcFailure as failure:
            code = (failure.data or {}).get("code")
            if code == "unknown_user":
                raise UnknownUserError from None
            if code == "admin_exists":
                raise AdminExistsError from None
            if code in _VALUE_ERRORS:
                raise ValueError(code) from None
            if code in PROFILE_ERRORS:
                raise ProfileError(str(code)) from None
            if code == "key_rotation_failed":
                raise RuntimeError("api_key_prefix_exhausted") from None
            raise

    def create_admin(self, username: str, password: str) -> str:
        return str(self._call("identity.create_admin", username=username, password=password))

    def reset_password(self, username: str, password: str) -> int:
        return int(str(self._call("identity.reset_password", username=username, password=password)))

    def acknowledge_passkeys(self, through: str) -> int:
        return int(str(self._call("identity.acknowledge_passkeys", through=through)))

    def revoke_sessions(self, *, username: str | None = None, session_id: str | None = None) -> int:
        return int(
            str(self._call("identity.sessions_revoke", username=username, session_id=session_id))
        )

    def create_api_key(
        self, *, name: str | None, read_only: bool = False, expires_days: int | None = None,
        scope: str | None = None, subject_username: str | None = None,
    ) -> CreatedApiKey:  # fmt: skip
        return _created(
            self._call(
                "identity.keys_create",
                name=name,
                read_only=read_only,
                expires_days=expires_days,
                scope=scope,
                subject=subject_username,
            )
        )

    def rotate_api_key(
        self, prefix: str, *, expires_days: int | None = None
    ) -> CreatedApiKey | None:
        raw = self._call("identity.keys_rotate", prefix=prefix, expires_days=expires_days)
        return None if raw is None else _created(raw)

    def api_keys(self) -> Sequence[KeyView]:
        rows = self._call("identity.keys_list")
        if not isinstance(rows, list):
            raise ValueError("malformed_reply")
        return [
            _Key(
                prefix=row["prefix"],
                name=row["name"],
                scopes=tuple(row["scopes"]),
                read_only=row["read_only"],
                created_at=datetime.fromisoformat(row["created_at"]),
                expires_at=_when(row["expires_at"]),
                last_used_at=_when(row["last_used_at"]),
                revoked_at=_when(row["revoked_at"]),
            )
            for row in rows
        ]

    def revoke_api_key(self, prefix: str) -> bool:
        return bool(self._call("identity.keys_revoke", prefix=prefix))

    def create_device_token(
        self, *, subject_username: str, name: str | None = None, expires_days: int | None = None,
        kind: str | None = None,
    ) -> CreatedDeviceToken:  # fmt: skip
        raw = self._call(
            "identity.device_tokens_create",
            subject=subject_username,
            name=name,
            expires_days=expires_days,
            kind=kind,
        )
        return _created_token(raw)

    def rotate_device(
        self, device_id: str, *, expires_days: int | None = None
    ) -> CreatedDeviceToken | None:
        raw = self._call(
            "identity.device_tokens_rotate", device_id=device_id, expires_days=expires_days
        )
        return None if raw is None else _created_token(raw)

    def retire_device(self, device_id: str) -> bool:
        return bool(self._call("identity.devices_remove", device_id=device_id))

    def device_tokens(self) -> Sequence[DeviceTokenView]:
        rows = self._call("identity.device_tokens_list")
        if not isinstance(rows, list):
            raise ValueError("malformed_reply")
        return [
            _DeviceToken(
                public_id=row["public_id"],
                device_id=row.get("device_id"),
                profile=row["profile"],
                name=row["name"],
                created_at=datetime.fromisoformat(row["created_at"]),
                expires_at=_when(row["expires_at"]),
                last_used_at=_when(row["last_used_at"]),
                revoked_at=_when(row["revoked_at"]),
            )
            for row in rows
        ]

    def revoke_device_token(self, public_id: str) -> bool:
        return bool(self._call("identity.device_tokens_revoke", public_id=public_id))

    def profile_add(
        self, username: str, password: str, role: str, *,
        max_age_rating: int | None = None, can_rate: bool | None = None,
    ) -> str:  # fmt: skip
        return str(
            self._call(
                "identity.profile_add",
                username=username,
                password=password,
                role=role,
                max_age_rating=max_age_rating,
                can_rate=can_rate,
            )
        )

    def profile_list(self) -> Sequence[ProfileRecord]:
        rows = self._call("identity.profile_list")
        if not isinstance(rows, list):
            raise ValueError("malformed_reply")
        return [
            ProfileRecord(
                id=row["id"],
                username=row["username"],
                role=row["role"],
                max_age_rating=row["max_age_rating"],
                can_rate=bool(row["can_rate"]),
            )
            for row in rows
        ]

    def profile_set(
        self, profile_id: str, *, role: str | None = None, max_age_rating: int | None = None,
        can_rate: bool | None = None,
    ) -> object:  # fmt: skip
        return self._call(
            "identity.profile_set", profile_id=profile_id, role=role,
            max_age_rating=max_age_rating, can_rate=can_rate,
        )  # fmt: skip

    def profile_remove(self, profile_id: str) -> None:
        self._call("identity.profile_remove", profile_id=profile_id)

    def profile_export(self, profile_id: str) -> dict[str, Any]:
        document = self._call("identity.profile_export", profile_id=profile_id)
        if not isinstance(document, dict):
            raise ValueError("malformed_reply")
        return document

    def profile_policy_set(self, profile_id: str, source_key: str, policy: str) -> None:
        self._call(
            "identity.profile_policy", profile_id=profile_id, source_key=source_key, policy=policy
        )

    def profile_set_language(self, profile_id: str, language: str) -> None:
        self._call("identity.profile_language", profile_id=profile_id, language=language)

    def profile_set_kavita_username(self, profile_id: str, name: str | None) -> None:
        self._call("identity.profile_kavita", profile_id=profile_id, kavita_username=name)


# -- headless configuration ---------------------------------------------------------------------


class RemoteRefusal(HeadlessError):
    """A refusal of the running server, with the catalog code it sent (a binding refusal, a
    headless one...). The message holds no secret: the server wrote it."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class HeadlessCommands(Protocol):
    """What the `config`, `target`, `source` and `shelf` commands use; `HeadlessAdmin` is the
    direct channel (server stopped), `SocketHeadless` the one of a running server."""

    def get(self, key: str) -> ConfigValue: ...
    def set(self, key: str, value: str) -> ConfigValue: ...
    def list(self) -> ConfigValues: ...
    def apply_text(
        self, text: str, *, base_dir: Path, dry_run: bool = False,
        secrets: Mapping[str, str] | None = None,
    ) -> Plan: ...  # fmt: skip
    def target_add_kavita(
        self, *, name: str, url: str, accept_admin_risk: bool, username: str = "",
        password: str = "", path_map: PathMapSpec | None = None, api_key: str | None = None,
    ) -> TargetAdded: ...  # fmt: skip
    def target_add_komga(
        self, *, name: str, url: str, api_key: str, path_map: PathMapSpec | None = None
    ) -> TargetAdded: ...
    def target_add_cwa(self, *, name: str, path_map: PathMapSpec | None) -> TargetAdded: ...
    def target_add_kobo(self, *, name: str, path_map: PathMapSpec | None) -> TargetAdded: ...
    def destination_sync_progress(
        self, *, destination_id: str, enabled: bool
    ) -> SyncProgressSet: ...
    def source_add_suwayomi(
        self, *, url: str, secret: str | None, fix_suwayomi_settings: bool = False
    ) -> SourceAdded: ...
    def source_confirm_roles(self) -> bool: ...
    def shelf_create(
        self, *, name: str, max_age: str, target: str, subpath: str = "", phrase: str | None = None
    ) -> ShelfCreated: ...  # fmt: skip


def _config(raw: object) -> ConfigValue:
    if not isinstance(raw, dict):
        raise ValueError("malformed_reply")
    return ConfigValue(raw["key"], raw["value"], raw["source"], raw.get("default"),
                       raw.get("overridden_by"), raw.get("warning"))  # fmt: skip


class SocketHeadless:
    def __init__(self, path: Path) -> None:
        self._path = path

    def _call(self, method: str, **params: object) -> object:
        try:
            return call(self._path, method, {k: v for k, v in params.items() if v is not None})
        except RpcFailure as failure:
            code = (failure.data or {}).get("code")
            if isinstance(code, str):
                raise RemoteRefusal(code, failure.message) from None
            raise

    def get(self, key: str) -> ConfigValue:
        return _config(self._call("config.get", key=key))

    def set(self, key: str, value: str) -> ConfigValue:
        return _config(self._call("config.set", key=key, value=value))

    def list(self) -> ConfigValues:
        rows = self._call("config.list")
        if not isinstance(rows, list):
            raise ValueError("malformed_reply")
        return [_config(row) for row in rows]

    def apply_text(
        self, text: str, *, base_dir: Path, dry_run: bool = False,
        secrets: Mapping[str, str] | None = None,
    ) -> Plan:  # fmt: skip
        raw = self._call("config.apply", text=text, base_dir=str(base_dir), dry_run=dry_run,
                         secrets=dict(secrets or {}))  # fmt: skip
        if not isinstance(raw, dict):
            raise ValueError("malformed_reply")
        return Plan(
            tuple(
                PlanChange(
                    c["kind"], c["subject"], c["action"], c["before"], c["after"], c.get("secret")
                )
                for c in raw["changes"]
            )
        )

    def target_add_kavita(
        self, *, name: str, url: str, accept_admin_risk: bool, username: str = "",
        password: str = "", path_map: PathMapSpec | None = None, api_key: str | None = None,
    ) -> TargetAdded:  # fmt: skip
        raw = self._call("target.add", kind="kavita", name=name, url=url, username=username or None,
                         password=password or None, accept_admin_risk=accept_admin_risk,
                         path_map=path_map, api_key=api_key)  # fmt: skip
        if not isinstance(raw, dict):
            raise ValueError("malformed_reply")
        return TargetAdded(raw["id"], raw["name"], raw["created"], _when(raw["key_expires_at"]))

    def target_add_komga(
        self, *, name: str, url: str, api_key: str, path_map: PathMapSpec | None = None
    ) -> TargetAdded:
        raw = self._call("target.add_komga", name=name, url=url, api_key=api_key,
                         path_map=path_map)  # fmt: skip
        if not isinstance(raw, dict):
            raise ValueError("malformed_reply")
        return TargetAdded(raw["id"], raw["name"], raw["created"])

    def target_add_cwa(self, *, name: str, path_map: PathMapSpec | None) -> TargetAdded:
        raw = self._call("target.add_cwa", name=name, path_map=path_map)
        if not isinstance(raw, dict):
            raise ValueError("malformed_reply")
        return TargetAdded(raw["id"], raw["name"], raw["created"])

    def target_add_kobo(self, *, name: str, path_map: PathMapSpec | None) -> TargetAdded:
        raw = self._call("target.add_kobo", name=name, path_map=path_map)
        if not isinstance(raw, dict):
            raise ValueError("malformed_reply")
        return TargetAdded(raw["id"], raw["name"], raw["created"])

    def destination_sync_progress(self, *, destination_id: str, enabled: bool) -> SyncProgressSet:
        raw = self._call("destination.sync_progress", destination_id=destination_id,
                         enabled=enabled)  # fmt: skip
        if not isinstance(raw, dict):
            raise ValueError("malformed_reply")
        return SyncProgressSet(raw["destination_id"], bool(raw["sync_progress"]))

    def source_confirm_roles(self) -> bool:
        return bool(self._call("source.confirm_roles"))

    def source_add_suwayomi(
        self, *, url: str, secret: str | None, fix_suwayomi_settings: bool = False
    ) -> SourceAdded:
        raw = self._call("source.add", kind="suwayomi", url=url, secret=secret,
                         fix_suwayomi_settings=fix_suwayomi_settings)  # fmt: skip
        if not isinstance(raw, dict):
            raise ValueError("malformed_reply")
        return SourceAdded(raw["id"], raw["auth_mode"], raw["created"])

    def shelf_create(
        self, *, name: str, max_age: str, target: str, subpath: str = "", phrase: str | None = None
    ) -> ShelfCreated:
        raw = self._call("shelf.create", name=name, max_age=max_age, target=target,
                         subpath=subpath, phrase=phrase)  # fmt: skip
        if not isinstance(raw, dict):
            raise ValueError("malformed_reply")
        return ShelfCreated(raw["shelf_id"], raw["destination_id"], raw["created"])
