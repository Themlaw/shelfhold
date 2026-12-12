"""The production adapters of the two ports: one-shot calls through the guarded Fetcher.

Kavita: the exchange of the administrator's credentials for a named, expiring key is setup, not
operation: it uses two routes that are not on the allow-list of the client (`docs/kavita-routes.md`,
section "Routes de mise en place"). The account's own API key is never read or kept; the
password is sent once, in a JSON body, to the declared address only.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from shelfhold.export.targets.kavita.errors import (
    TargetError,
    TargetForbidden,
    TargetKeyRevoked,
    TargetUnreachable,
)
from shelfhold.export.targets.kavita.routes import (
    CREATE_AUTH_KEY,
    DELETE_AUTH_KEY,
    LIST_AUTH_KEYS,
    LOGIN,
    USERS,
)
from shelfhold.export.targets.komga.client import KomgaClient
from shelfhold.export.targets.komga.credentials import KomgaKey
from shelfhold.headless.errors import TargetExchangeFailed
from shelfhold.headless.ports import ExchangedKey, KeyChecked, KomgaProbed
from shelfhold.infrastructure.clock import SystemClock
from shelfhold.infrastructure.fetcher import FetchError, GuardedFetcher

SERVER_INFO = "/api/Server/server-info-slim"
KEY_LENGTH = 32  # RotateAuthKeyRequestDto: 8 to 32


def _key_login(api_key: str) -> dict[str, str]:
    """The sign-in body of an Auth Key. Kavita's login DTO marks `username` and `password` as
    required: without them it answers 400 (a validation error) before it ever reads the key, so
    they are sent empty; a wrong key is then a 401."""
    return {"username": "", "password": "", "apiKey": api_key}


class _KeyIdReused(Exception):
    """The identifier on record now names a key whose value is not the sealed one."""


def _json(body: bytes) -> dict[str, Any]:
    try:
        loaded = json.loads(body)
    except ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


# What a Kavita that only takes OIDC answers to a password: its own words differ from one release to
# the next, so the sentence is recognised by what it says (password / disabled / OIDC), not quoted.
_PASSWORD_DISABLED = re.compile(
    r"password.{0,60}(disabled|not allowed|oidc)|oidc|disabled.{0,40}password", re.I
)


def _login_refusal(login: Any) -> TargetExchangeFailed:
    """The refusal of a password login: told apart from a wrong password when Kavita says that
    passwords are not taken at all (Kavita 0.9.1 and later, behind an OIDC provider)."""
    if login.status in (400, 401, 403):
        text = login.body[:2000].decode("utf-8", "replace")
        if _PASSWORD_DISABLED.search(text):
            return TargetExchangeFailed(
                "Kavita does not take passwords", reason="password_disabled"
            )
    return TargetExchangeFailed("Kavita refused these credentials", reason="password_refused")


FetcherFactory = Callable[[str], GuardedFetcher]  # the address the admin gave -> its Fetcher


class HttpKavitaKeyExchange:
    def __init__(
        self, fetchers: FetcherFactory, *, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._fetchers = fetchers
        self._now = clock or (lambda: datetime.now(UTC))

    def check_key(self, *, url: str, api_key: str) -> KeyChecked:
        """« Tester la connexion » with a pasted Auth Key: signed in once, for this call only, and
        never kept nor logged (L91)."""
        try:
            fetcher = self._fetchers(url)
            return asyncio.run(
                self._check(fetcher, url.rstrip("/"), _key_login(api_key), api_key=api_key)
            )
        except FetchError:  # unreachable, refused by the SSRF guard or by the DNS blocklist
            raise TargetExchangeFailed(
                "Kavita cannot be reached at this address", reason="unreachable"
            ) from None

    def check_password(self, *, url: str, username: str, password: str) -> KeyChecked:
        """The same look with the administrator's account: the account Kavita names and the
        version it says it is (L91)."""
        try:
            fetcher = self._fetchers(url)
            return asyncio.run(
                self._check(
                    fetcher,
                    url.rstrip("/"),
                    {"username": username, "password": password},
                    account=username,
                )
            )
        except FetchError:
            raise TargetExchangeFailed(
                "Kavita cannot be reached at this address", reason="unreachable"
            ) from None

    def exchange(
        self, *, url: str, username: str, password: str, key_name: str, expires_days: int
    ) -> ExchangedKey:
        try:
            fetcher = self._fetchers(url)
            return asyncio.run(
                self._exchange(fetcher, url.rstrip("/"), username, password, key_name, expires_days)
            )
        except FetchError:  # unreachable, refused by the SSRF guard or by the DNS blocklist
            raise TargetExchangeFailed(
                "Kavita cannot be reached at this address", reason="unreachable"
            ) from None

    def exchange_with_key(
        self, *, url: str, api_key: str, key_name: str, expires_days: int
    ) -> ExchangedKey:
        try:
            fetcher = self._fetchers(url)
            return asyncio.run(
                self._exchange_key(fetcher, url.rstrip("/"), api_key, key_name, expires_days)
            )
        except FetchError:
            raise TargetExchangeFailed(
                "Kavita cannot be reached at this address", reason="unreachable"
            ) from None

    def revoke_with_key(self, *, url: str, api_key: str, key: str, key_name: str) -> bool:
        try:
            fetcher = self._fetchers(url)
            return asyncio.run(
                self._revoke(fetcher, url.rstrip("/"), "", "", key, key_name, api_key=api_key)
            )
        except FetchError:
            raise TargetExchangeFailed(
                "Kavita cannot be reached at this address", reason="unreachable"
            ) from None

    def revoke(self, *, url: str, username: str, password: str, key: str, key_name: str) -> bool:
        try:
            fetcher = self._fetchers(url)
            return asyncio.run(
                self._revoke(fetcher, url.rstrip("/"), username, password, key, key_name)
            )
        except FetchError:
            raise TargetExchangeFailed("Kavita cannot be reached at this address") from None

    def find_key_id(self, *, url: str, username: str, password: str, key: str) -> str | None:
        try:
            fetcher = self._fetchers(url)
            found = asyncio.run(self._keys(fetcher, url.rstrip("/"), username, password, None))
        except FetchError:
            raise TargetExchangeFailed("Kavita cannot be reached at this address") from None
        row = next((i for i in found if i.get("key") == key), None)
        return None if row is None else str(row["id"])

    def revoke_key_id(
        self, *, url: str, username: str, password: str, key_id: str, key: str | None = None
    ) -> str:
        try:
            fetcher = self._fetchers(url)
            asked = asyncio.run(
                self._keys(fetcher, url.rstrip("/"), username, password, key_id, key)
            )
        except FetchError:
            raise TargetExchangeFailed("Kavita cannot be reached at this address") from None
        except _KeyIdReused:
            return "reused"
        return "revoked" if asked == [] else "failed"

    async def _keys(
        self,
        fetcher: GuardedFetcher,
        base: str,
        username: str,
        password: str,
        drop: str | None,
        expected: str | None = None,
    ) -> list[dict[str, Any]]:
        """Log in and list the account's keys; with `drop`, delete that identifier and only it
        (nothing is deleted when it is not in the list, or when `expected`, the sealed value, is
        given and the key now behind that identifier has another value). Returns the rows (empty
        after a deletion that went through, or when the identifier was already gone)."""
        try:
            login = await fetcher.post(
                base + LOGIN.path, json={"username": username, "password": password}
            )
            token = _json(login.body).get("token") if login.status == 200 else None
            if not isinstance(token, str) or not token:
                raise TargetExchangeFailed("Kavita refused these credentials")
            auth = {"Authorization": f"Bearer {token}"}
            listed = await fetcher.get(base + LIST_AUTH_KEYS.path, headers=auth)
            try:
                items = json.loads(listed.body) if listed.status == 200 else []
            except ValueError:
                items = []
            if listed.status != 200:
                raise TargetExchangeFailed("Kavita did not list the keys")
            rows = [i for i in items if isinstance(i, dict) and isinstance(i.get("id"), int)]
            if drop is None:
                return rows
            row = next((i for i in rows if str(i["id"]) == drop), None)
            if row is None:
                return []  # already gone
            if expected is not None and not hmac.compare_digest(
                str(row.get("key", "")).encode(), expected.encode()
            ):
                raise _KeyIdReused  # the identifier now names another key: it is not ours to delete
            gone = await fetcher.delete(
                base + DELETE_AUTH_KEY.path, headers=auth, params={"authKeyId": int(drop)}
            )
            return [] if 200 <= gone.status < 300 else rows
        finally:
            await fetcher.aclose()

    async def _revoke(
        self,
        fetcher: GuardedFetcher,
        base: str,
        username: str,
        password: str,
        key: str,
        name: str,
        *,
        api_key: str | None = None,
    ) -> bool:
        try:
            body = _key_login(api_key) if api_key else {"username": username, "password": password}
            login = await fetcher.post(base + LOGIN.path, json=body)
            token = _json(login.body).get("token") if login.status == 200 else None
            if not isinstance(token, str) or not token:
                raise TargetExchangeFailed("Kavita refused these credentials")
            auth = {"Authorization": f"Bearer {token}"}
            listed = await fetcher.get(base + LIST_AUTH_KEYS.path, headers=auth)
            try:
                items = json.loads(listed.body) if listed.status == 200 else []
            except ValueError:
                items = []
            rows = [i for i in items if isinstance(i, dict) and isinstance(i.get("id"), int)]
            found = next((i for i in rows if i.get("key") == key), None) or next(
                (i for i in rows if name and i.get("name") == name), None
            )
            if found is None:
                return False
            gone = await fetcher.delete(
                base + DELETE_AUTH_KEY.path, headers=auth, params={"authKeyId": found["id"]}
            )
            return 200 <= gone.status < 300
        finally:
            await fetcher.aclose()

    async def _check(
        self,
        fetcher: GuardedFetcher,
        base: str,
        body: dict[str, str],
        *,
        api_key: str | None = None,
        account: str | None = None,
    ) -> KeyChecked:
        """Sign in once, prove the account is an administrator (`/api/Users`) and read the version
        of the server: the look of « Tester la connexion », with nothing created (L91)."""
        try:
            login = await fetcher.post(base + LOGIN.path, json=body)
            document = _json(login.body)
            token = document.get("token") if login.status == 200 else None
            if not isinstance(token, str) or not token:
                if api_key is not None:
                    if login.status in (401, 403):
                        raise TargetExchangeFailed("Kavita refused this key", reason="key_refused")
                    # a Kavita that cannot sign in with a key did not judge the key: not its fault
                    raise TargetExchangeFailed(
                        "Kavita did not take the key sign-in", reason="key_login_unavailable"
                    )
                raise _login_refusal(login)
            signed = {"Authorization": f"Bearer {token}"}
            probe = await fetcher.get(base + USERS.path, headers=signed)  # an administrator's route
            if probe.status in (401, 403):
                raise TargetExchangeFailed(
                    "this account is not an administrator of Kavita", reason="not_admin"
                )
            if probe.status != 200:
                raise TargetExchangeFailed(
                    "Kavita did not answer the check", reason="key_login_unavailable"
                )
            # the version, read with the key the admin pasted (as the exchange reads it with the
            # key it created): the same route, the same header
            shown = {"x-api-key": api_key} if api_key is not None else signed
            info = await fetcher.get(base + SERVER_INFO, headers=shown)

            version = _json(info.body).get("kavitaVersion") if info.status == 200 else None
            named = document.get("username") or account
            return KeyChecked(
                named if isinstance(named, str) and named else None,
                version if isinstance(version, str) else None,
            )
        finally:
            await fetcher.aclose()

    async def _exchange(
        self,
        fetcher: GuardedFetcher,
        base: str,
        username: str,
        password: str,
        key_name: str,
        expires_days: int,
    ) -> ExchangedKey:
        try:
            return await self._run(fetcher, base, username, password, key_name, expires_days)
        finally:
            await fetcher.aclose()

    async def _run(
        self,
        fetcher: GuardedFetcher,
        base: str,
        username: str,
        password: str,
        key_name: str,
        expires_days: int,
    ) -> ExchangedKey:
        login = await fetcher.post(
            base + LOGIN.path, json={"username": username, "password": password}
        )
        token = _json(login.body).get("token") if login.status == 200 else None
        if not isinstance(token, str) or not token:
            raise _login_refusal(login)
        return await self._create_key(
            fetcher, base, token, key_name, expires_days, _json(login.body).get("username")
        )

    async def _exchange_key(
        self, fetcher: GuardedFetcher, base: str, api_key: str, key_name: str, expires_days: int
    ) -> ExchangedKey:
        """The pasted Auth Key signs in, for this call only: it is never sealed nor logged (the
        guarded fetcher names the route and never the body)."""
        try:
            login = await fetcher.post(base + LOGIN.path, json=_key_login(api_key))
            document = _json(login.body)
            token = document.get("token") if login.status == 200 else None
            if not isinstance(token, str) or not token:
                if login.status in (401, 403):
                    raise TargetExchangeFailed("Kavita refused this key", reason="key_refused")
                # a Kavita that cannot sign in with a key (an old release, a proxy in the way, a
                # server error) did not judge the key: that is not the key's fault
                raise TargetExchangeFailed(
                    "Kavita did not take the key sign-in", reason="key_login_unavailable"
                )
            auth = {"Authorization": f"Bearer {token}"}
            probe = await fetcher.get(base + USERS.path, headers=auth)  # an administrator's route
            if probe.status in (401, 403):
                raise TargetExchangeFailed(
                    "this key does not belong to an administrator", reason="not_admin"
                )
            if probe.status != 200:
                raise TargetExchangeFailed(
                    "Kavita did not answer the check", reason="key_login_unavailable"
                )
            return await self._create_key(
                fetcher, base, token, key_name, expires_days, document.get("username")
            )
        finally:
            await fetcher.aclose()

    async def _create_key(
        self,
        fetcher: GuardedFetcher,
        base: str,
        token: str,
        key_name: str,
        expires_days: int,
        username: object,
    ) -> ExchangedKey:
        expires = self._now() + timedelta(days=expires_days)
        created = await fetcher.post(
            base + CREATE_AUTH_KEY.path,
            json={"name": key_name, "keyLength": KEY_LENGTH, "expiresUtc": expires.isoformat()},
            headers={"Authorization": f"Bearer {token}"},
        )
        document = _json(created.body)
        key = document.get("key") if created.status == 200 else None
        if not isinstance(key, str) or not key:
            if created.status in (400, 409):
                # Kavita refuses a name another key already holds with a 400: the account did
                # nothing wrong, and the way out is to revoke the key of that name (L91)
                raise TargetExchangeFailed(
                    f"Kavita refused the name {key_name!r} of the key: an auth key of that name"
                    " already exists. Revoke it in Kavita (user settings, auth keys), then"
                    " connect again",
                    reason="key_name_taken",
                )
            raise TargetExchangeFailed(
                "Kavita did not create the key (is the account an admin?)", reason="key_not_created"
            )
        info = await fetcher.get(base + SERVER_INFO, headers={"x-api-key": key})
        version = _json(info.body).get("kavitaVersion") if info.status == 200 else None
        raw = document.get("expiresAtUtc")
        try:
            when = datetime.fromisoformat(str(raw).replace("Z", "+00:00")) if raw else expires
        except ValueError:
            when = expires
        key_id = document.get("id")
        return ExchangedKey(
            key,
            when,
            version if isinstance(version, str) else None,
            key_id if isinstance(key_id, int) else None,
            username if isinstance(username, str) and username else None,
        )


class HttpKomgaProbe:
    """One look at Komga with the key an admin gave: the same guarded Fetcher as Kavita's exchange,
    the same client as the export (so the routes are the allow-listed ones, the key travels in
    `X-API-Key` only). The key is never kept here: the caller seals it."""

    def __init__(self, fetchers: FetcherFactory) -> None:
        self._fetchers = fetchers

    def probe(self, *, url: str, api_key: str) -> KomgaProbed:
        try:
            fetcher = self._fetchers(url)
        except FetchError:  # refused by the SSRF guard before any request
            raise TargetExchangeFailed(
                "Komga cannot be reached at this address", reason="unreachable"
            ) from None
        try:
            return KomgaProbed(asyncio.run(self._probe(fetcher, url, api_key)))
        except TargetKeyRevoked:  # 401: a key this Komga does not know
            raise TargetExchangeFailed("Komga refused this key", reason="key_refused") from None
        except TargetForbidden:  # 403: a key, but not an administrator's
            raise TargetExchangeFailed(
                "this account is not an administrator of Komga", reason="not_admin"
            ) from None
        except TargetUnreachable:  # asleep, refused, timed out: no judgement on the key
            raise TargetExchangeFailed(
                "Komga cannot be reached at this address", reason="unreachable"
            ) from None
        except (TargetError, FetchError):  # a 404, a 5xx, an unreadable answer
            raise TargetExchangeFailed(
                "Komga did not answer the check", reason="key_login_unavailable"
            ) from None

    @staticmethod
    async def _probe(fetcher: GuardedFetcher, url: str, api_key: str) -> str | None:
        try:
            client = KomgaClient(fetcher, url, KomgaKey(api_key), clock=SystemClock())
            return await client.probe()
        finally:
            await fetcher.aclose()
