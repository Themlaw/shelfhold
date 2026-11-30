"""The one-time setup code of an instance that has no setup secret in its compose.

A new instance with no administrator and no `SHELFHOLD_SETUP_TOKEN` makes a code at start-up and
writes it once to its log: whoever can read the log of the container can create the first account,
and nobody else. The code lives in memory only (never on disk, never in the database, never in an
answer of the API), a restart makes a new one, and it is spent as soon as an administrator exists.
The secret of the compose, when there is one, always comes first.
"""

import secrets
import string
import threading

from shelfhold.identity.domain.tokens import same_secret

__all__ = ["SETUP_CODE_LENGTH", "SetupCode"]

SETUP_CODE_LENGTH = 32  # ~190 bits, letters and digits only: a double click selects all of it
_ALPHABET = string.ascii_letters + string.digits


class SetupCode:
    """The code of this process: made once per start, gone once used or once an account exists."""

    def __init__(self) -> None:
        self._value: str | None = None
        self._lock = threading.Lock()

    def issue(self) -> str:
        """A new code (a previous one is dropped). Returned once, for the log line."""
        code = "".join(secrets.choice(_ALPHABET) for _ in range(SETUP_CODE_LENGTH))
        with self._lock:
            self._value = code
        return code

    def current(self) -> str | None:
        with self._lock:
            return self._value

    def active(self) -> bool:
        return self.current() is not None

    def matches(self, presented: str) -> bool:
        """Constant-time comparison; False when no code is live."""
        value = self.current()
        return value is not None and same_secret(presented, value)

    def clear(self) -> None:
        with self._lock:
            self._value = None
