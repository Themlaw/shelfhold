"""Headless configuration: refusals with stable catalog codes (EF-INT-024, EF-UX-003)."""

from shelfhold.error_catalog import ErrorCode

CODES: tuple[ErrorCode, ...] = (
    ErrorCode("target.admin_risk_not_accepted", 409, "admin"),
    ErrorCode("target.exchange_failed", 502, "admin"),
    ErrorCode("target.conflict", 409, "admin"),
    ErrorCode("target.unknown", 404, "admin"),
    ErrorCode("target.root_missing", 422, "admin"),
    ErrorCode("destination.sync_unsupported", 409, "admin"),
    ErrorCode("config.unknown_key", 404, "admin"),
    ErrorCode("config.invalid_value", 422, "admin"),
    ErrorCode("config.key_readonly", 409, "admin"),
    ErrorCode("config.file_invalid", 422, "admin"),
    ErrorCode("source.conflict", 409, "admin"),
    ErrorCode("shelf.conflict", 409, "admin"),
    ErrorCode("source.unreachable", 502, "admin"),
    ErrorCode("source.address_not_found", 502, "admin"),
    ErrorCode("source.timeout", 502, "admin"),
)


class HeadlessError(Exception):
    """A refusal; `code` is the catalog code, the message never holds a secret."""

    code = "config.invalid_value"

    def __init__(self, message: str = "") -> None:
        super().__init__(message or self.code)


class AdminRiskNotAccepted(HeadlessError):
    """The Kavita key is the key of an administrator account: whoever holds it can do anything in
    Kavita (ENF-SEC-013). The command stops on the warning until `--accept-admin-risk`."""

    code = "target.admin_risk_not_accepted"

    def __init__(self) -> None:
        super().__init__(
            "the Kavita key belongs to an administrator account and gives full control of Kavita;"
            " confirm with --accept-admin-risk"
        )


class TargetExchangeFailed(HeadlessError):
    """`reason`: a closed word the problem carries (`unreachable`, `password_refused`,
    `password_disabled`, `key_refused`, `key_login_unavailable`, `not_admin`,
    `key_not_created`, `key_name_taken`), never free text."""

    code = "target.exchange_failed"

    def __init__(self, message: str = "", reason: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason


class TargetRootOverlapsLocalSource(HeadlessError):
    """A native folder root that holds or sits in the local source of Suwayomi (EF-EXP-010)."""

    code = "target.root_overlaps_local_source"


class TargetLocalSourceUnknown(HeadlessError):
    """The local source of Suwayomi is unread or cannot be told apart from the root."""

    code = "target.local_source_unknown"


class TargetConflict(HeadlessError):
    code = "target.conflict"


class TargetRootMissing(HeadlessError):
    """The folder a shelf needs, and the root above it, are not on the disk: nothing was made,
    and the message names the folder the machine waits for (EF-UX-001, L91)."""

    code = "target.root_missing"


class UnknownTarget(HeadlessError):
    code = "target.unknown"


class UnknownConfigKey(HeadlessError):
    code = "config.unknown_key"


class InvalidConfigValue(HeadlessError):
    code = "config.invalid_value"


class ReadOnlyConfigKey(HeadlessError):
    code = "config.key_readonly"


class ConfigFileError(HeadlessError):
    code = "config.file_invalid"


class SourceConflict(HeadlessError):
    code = "source.conflict"


class SourceAuthModeUnsupported(HeadlessError):
    """The server asks for a login this release cannot do (EF-SRC-031)."""

    code = "source.auth_mode_unsupported"


class SourceUpdateFiltersBlocking(HeadlessError):
    """Suwayomi's global update excludes unread or not started series: it would never refresh the
    series Shelfhold follows (EF-SRC-026 d). The source is not added until it is corrected."""

    code = "source.update_filters_blocking"


class ShelfConflict(HeadlessError):
    code = "shelf.conflict"


class SourceUnreachable(HeadlessError):
    code = "source.unreachable"


class SourceAddressNotFound(HeadlessError):
    """The name of the address does not resolve."""

    code = "source.address_not_found"


class SourceTimeout(HeadlessError):
    """Nothing answered within the one deadline of the test of an address."""

    code = "source.timeout"


class DestinationNotWritable(HeadlessError):
    """The folder of the new shelf refuses the probe: the message holds the cause (errno, owner,
    mode, uid) and the exact fix, host commands and compose block (EF-UX-002)."""

    code = "target.permission_denied"


class ShelfExposedToChildren(HeadlessError):
    """The audit before the link names accounts that must not read the library (EF-EXP-055)."""

    code = "target.child_exposure"

    def __init__(self, accounts: tuple[str, ...]) -> None:
        super().__init__("library exposed to children: " + ", ".join(accounts))
        self.accounts = accounts


class DestinationCannotSync(HeadlessError):
    """The progress sync reads and writes the reading position on the server: only a destination
    that keeps one per account (Kavita) can take it. Komga, a drop box and a native folder cannot
    (M4 L46)."""

    code = "destination.sync_unsupported"
