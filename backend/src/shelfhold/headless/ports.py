"""What the headless configuration needs from the network, as ports (adapters in `adapters.py`)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

__all__ = [
    "ChannelValidator",
    "ExchangedKey",
    "KavitaKeyExchange",
    "KeyChecked",
    "KomgaProbe",
    "KomgaProbed",
    "ShelfLinkPort",
    "SuwayomiProbe",
]


@dataclass(frozen=True)
class ExchangedKey:
    """The named, expiring key of the dedicated Kavita account, and what Kavita said of itself."""

    value: str
    expires_at: datetime | None
    version: str | None
    key_id: int | None = None  # Kavita's own id of the key, to name it if it must be revoked
    username: str | None = None  # the account the key belongs to, as Kavita named it

    def __repr__(self) -> str:
        return f"ExchangedKey(<redacted>, expires_at={self.expires_at!r})"


@dataclass(frozen=True)
class KeyChecked:
    """What a look at Kavita with a credential found: the account it opens, its version (L91)."""

    username: str | None
    version: str | None


class KavitaKeyExchange(Protocol):
    def check_key(self, *, url: str, api_key: str) -> KeyChecked:
        """« Tester la connexion » with an Auth Key the admin pasted: the address answers, the key
        is accepted, the account is an administrator, and the version comes with it. Nothing is
        created and nothing is kept (L91). `TargetExchangeFailed`, with a closed `reason`, when
        any of it is refused: never the key in the message."""
        ...

    def check_password(self, *, url: str, username: str, password: str) -> KeyChecked:
        """The same look with an account and its password: the account Kavita names and the
        version it says it is; nothing is created, nothing is kept (L91)."""
        ...

    def exchange(
        self, *, url: str, username: str, password: str, key_name: str, expires_days: int
    ) -> ExchangedKey: ...

    def exchange_with_key(
        self, *, url: str, api_key: str, key_name: str, expires_days: int
    ) -> ExchangedKey:
        """The same exchange for an account that cannot sign in with a password (a Kavita that only
        takes OIDC): the Auth Key the admin pasted logs in (`{"apiKey": ...}`), the account must be
        an administrator, and a key of Shelfhold's own is created. The pasted key is not kept.
        `TargetExchangeFailed`, with a closed `reason`, when any of it is refused."""
        ...

    def revoke(self, *, url: str, username: str, password: str, key: str, key_name: str) -> bool:
        """Delete the old key at Kavita (found by value, else by name); False when not found."""

    def revoke_with_key(self, *, url: str, api_key: str, key: str, key_name: str) -> bool:
        """`revoke`, signed in with an Auth Key instead of a password."""

    def find_key_id(self, *, url: str, username: str, password: str, key: str) -> str | None:
        """The identifier of the key whose **value** is `key` (never found by name); None when
        the login was accepted and Kavita has no such key. A refused login or an unreachable
        Kavita raises `TargetExchangeFailed`: that is not "absent"."""

    def revoke_key_id(
        self, *, url: str, username: str, password: str, key_id: str, key: str | None = None
    ) -> str:
        """Delete the key with this identifier and no other: `revoked` (deleted now, or already
        gone: the identifier was recorded before the first try), `reused` (the identifier now
        names a key whose value is not `key`, the sealed one: left alone) or `failed`."""


@dataclass(frozen=True)
class KomgaProbed:
    """What Komga said of itself when the key was shown to it."""

    version: str | None


class KomgaProbe(Protocol):
    def probe(self, *, url: str, api_key: str) -> KomgaProbed:
        """Show the key to Komga (`/actuator/info`, an administrator's route, so a reply proves the
        role). `TargetExchangeFailed` for an address out of reach, a refused key or a key without
        the role: never the key in the message."""
        ...


class SuwayomiProbe(Protocol):
    roles_verified: bool  # `ui_login`: the roles of the account were read (False: not exposed)
    blocking_filters: list[str]  # the global update settings that leave out unread series

    def auth_mode(self, *, url: str, username: str | None, password: str | None) -> str: ...

    def disable_update_filters(
        self, *, url: str, mode: str, username: str | None, password: str | None
    ) -> list[str]:
        """Switch off the two global update filters (owner decision 2026-11-12), only once the admin
        confirmed. The names that still block afterwards; `ConnectionError` / `PermissionError`."""
        ...


class ChannelValidator(Protocol):
    def validate(self, url: str) -> str:
        """The URL when its scheme and destination are allowed; else `ValueError`."""
        ...


class ShelfLinkPort(Protocol):
    """Links a new destination to a Kavita library, audited first (EF-EXP-002, EF-EXP-055).

    Raises when children can read the library (`AdoptionRefused`)."""

    def link(self, target_id: str, destination_id: str, *, library_name: str) -> str: ...

    def make_folder(self, local: str) -> None:
        """Creates the folder of a destination, through the sole writer of the disk."""
