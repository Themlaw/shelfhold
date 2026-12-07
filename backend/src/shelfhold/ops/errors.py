"""Refusals of the operating surface (EF-INT-023, EF-UX-003)."""

from shelfhold.error_catalog import ErrorCode

CODES: tuple[ErrorCode, ...] = (
    ErrorCode("instance.starting", 503, "user"),  # the late start-up behind a migration
    ErrorCode(
        "deletion.blocked", 409, "admin"
    ),  # L25: a Unit that may not be deleted at this level
    ErrorCode("ops.not_waiting", 409, "admin"),
    ErrorCode("ops.unknown_subject", 404, "admin"),
    ErrorCode("ops.audit_running", 409, "admin"),  # M3 L10: one accounts audit at a time
    ErrorCode("ops.exit_unavailable", 503, "admin"),
    ErrorCode("ops.invalid_choice", 422, "admin"),
    ErrorCode("ops.language_refused", 422, "admin"),
    ErrorCode("ops.preview_stale", 409, "admin"),
    ErrorCode("ops.still_waiting", 409, "admin"),
    ErrorCode("purge.collateral", 409, "admin"),
    ErrorCode("purge.busy", 409, "admin"),
    ErrorCode("purge.wal_busy", 409, "admin"),
    ErrorCode("root.blocked", 409, "admin"),
    # L25: the exits of a root that is not right (EF-EXP-064) and `--rebaseline-inodes` (EF-EXP-043)
    ErrorCode("root.unauthenticated", 409, "admin"),
    ErrorCode("root.busy", 409, "admin"),
    ErrorCode("rebaseline.refused", 409, "admin"),
    # M4 L28: why a bulk rating job ends without rating (the order is closed, nothing was written)
    ErrorCode("bulk.stale", 409, "admin"),  # a chosen Work no longer waits as the preview saw it
    ErrorCode("bulk.refused", 403, "admin"),  # the admin who ordered it lost the right meanwhile
    ErrorCode("bulk.unknown", 409, "admin"),  # the order is gone or was closed
)


class OpsError(Exception):
    """A refusal; `code` is the catalog code, the message never holds a secret."""

    code = "ops.not_waiting"

    def __init__(self, message: str = "") -> None:
        super().__init__(message or self.code)


class NotWaitingError(OpsError):
    """The thing is not in the state this command leaves: nothing was changed."""

    code = "ops.not_waiting"


class SourceNotConfiguredError(OpsError):
    """A required setting of the source has no value: it is not switched on (the code is the one
    of the acquisition catalog, 409)."""

    code = "source.not_configured"


class UnknownSubjectError(OpsError):
    code = "ops.unknown_subject"


class ExitUnavailableError(OpsError):
    """The service behind this exit is not connected in this instance (its lot is not merged,
    or the instance has no such component)."""

    code = "ops.exit_unavailable"


class AuditRunningError(OpsError):
    """An audit of the accounts is already running: nothing was started."""

    code = "ops.audit_running"


class InvalidChoiceError(OpsError):
    code = "ops.invalid_choice"


class LanguageRefusedError(OpsError):
    code = "ops.language_refused"


class StalePreviewError(OpsError):
    """The confirmation is not the fingerprint of what the command would do now: nothing was
    changed, look at the preview again."""

    code = "ops.preview_stale"


class StillWaitingError(OpsError):
    """The command ran and the cause is still there (the server still answers 403...): the state
    stays, with its reason."""

    code = "ops.still_waiting"


class CodedRefusal(OpsError):
    """A refusal of another lot's service, under the catalog code that service already carries."""

    def __init__(
        self, code: str, message: str = "", *, extensions: dict[str, object] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.extensions = extensions  # the figures of a refusal that has some (space, ...)
