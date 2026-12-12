"""Sources and the guarded Fetcher: SDK typed errors, SSRF guard, transport failures."""

from shelfhold.error_catalog import ErrorCode

CODES: tuple[ErrorCode, ...] = (
    ErrorCode("source.error", 502, "admin"),
    ErrorCode("source.broken", 502, "admin", event=True),
    ErrorCode("source.auth_required", 401, "admin"),
    ErrorCode("source.auth_expired", 503, "admin", event=True),
    ErrorCode("source.rate_limited", 503, "admin"),
    ErrorCode("source.content_removed", 410, "user"),
    ErrorCode("source.changed", 502, "admin"),
    ErrorCode("source.temporarily_unavailable", 503, "admin"),
    ErrorCode("source.version_unsupported", 503, "admin", event=True),
    # EF-SRC-035: a reference handed back by a source holds a secret or a userinfo part
    ErrorCode("source.ref_has_secret", 502, "admin", event=True),
    ErrorCode("source.not_loaded", 503, "admin", event=True),
    ErrorCode("source.downloads_dropped", 503, "admin", event=True),
    ErrorCode("source.auth_mode_unsupported", 503, "admin", event=True),
    ErrorCode("source.instance_changed", 409, "admin", event=True),
    # EF-EXP-010 (M4 L07): the tool reads a folder Shelfhold writes; the follow pauses
    ErrorCode("source.local_source_on_managed_root", 409, "admin"),
    # EF-SRC-026 (d): the global update settings of the tool leave out the series that are followed
    ErrorCode("source.update_filters_blocking", 409, "admin"),
    # EF-SRC-004: a pasted URL that no active plugin recognises
    ErrorCode("source.no_match", 422, "user"),
    # EF-SRC-015 (M2 L19): one-shot acquisition from a native source
    ErrorCode("source.not_configured", 409, "admin"),  # a required setting is missing or refused
    # EF-SRC-006 (M2 L22): the generic OPDS source
    ErrorCode("source.credential_origin", 502, "admin"),  # the credential would leave its origin
    ErrorCode("source.filter_invalid", 422, "user"),  # a search filter the source does not declare
    ErrorCode("acquire.unsupported_file", 422, "user"),  # a PDF, audio, or no file at all
    ErrorCode("acquire.unit_required", 422, "user"),  # several Units offered, none chosen
    ErrorCode("acquire.series_tombstoned", 409, "user"),  # the series was deleted on purpose
    ErrorCode(
        "acquire.work_tombstoned", 409, "user"
    ),  # the Work was deleted on purpose (EF-BIB-053)
    ErrorCode("acquire.tombstones_unavailable", 409, "admin"),  # the tombstones cannot be read
    ErrorCode("unit.stored", 409, "user", event=True),  # "rangé": the file is in the library
    # EF-SRC-013: a per-source setting refused (the field and a reason, never the value)
    ErrorCode("source.setting_invalid", 422, "admin"),
    # EF-SRC-013, EF-EXP-065: no loaded plugin, or no installed third-party plugin, by that key
    ErrorCode("plugin.unknown", 404, "admin"),
    # an isolated plugin (companion process) died during a call: not a 500, a coded refusal
    ErrorCode("plugin.failed", 502, "admin"),
    # EF-EXP-065 (5): only a declared trust value of a third-party plugin is attested
    ErrorCode("plugin.attestation_invalid", 422, "admin"),
    ErrorCode("plugin.attestation_not_needed", 409, "admin"),
    # M6 L07 (EF-SRC-017, D14): the signed plugin index — a repository is pinned by URL and key
    ErrorCode("plugin.index_invalid", 422, "admin"),
    ErrorCode("plugin.index_rollback", 409, "admin"),
    ErrorCode("plugin.index_expired", 409, "admin"),
    ErrorCode("plugin.index_not_found", 404, "admin"),
    ErrorCode("plugin.index_fingerprint_required", 422, "admin"),
    # M6 L06 (D13): the in-process mode keeps its typed phrase, which never crosses the wire
    ErrorCode("plugin.not_isolated", 409, "admin"),
    ErrorCode("plugin.enable_refused", 422, "admin"),  # the guard refused (files, state)
    # M6 L09a (EF-SRC-020, D15): the lifecycle of an installed plugin refused — a pinned
    # version, no previous kept version, a revoked key or wheel, a lower version (a rollback)
    ErrorCode("plugin.update_refused", 422, "admin"),
    ErrorCode("plugin.rollback_refused", 422, "admin"),
    ErrorCode("plugin.pin_refused", 422, "admin"),  # the pin itself was refused
    # M7 L6: the install of a plugin an index vouches for, and its removal, from the screen
    ErrorCode("plugin.install_refused", 422, "admin"),
    ErrorCode("plugin.remove_refused", 422, "admin"),
    # M6 L09b (EF-SRC-030): a host upgrade left an installed plugin out of api or min_host
    ErrorCode("plugin.incompatible", 409, "admin", event=True),
    # EF-SRC-003: a plugin's Fetcher asked for a host outside its DomainRules
    ErrorCode("source.domain_not_allowed", 403, "admin"),
    # EF-SRC-002: a plugin did network, disk or process I/O itself (the audit-hook detector)
    ErrorCode("source.forbidden_io", 403, "admin"),
    ErrorCode("source.dns_blocked", 502, "admin", event=True),
    ErrorCode("ssrf.blocked", 403, "admin"),
    ErrorCode("fetch.error", 502, "admin"),
    ErrorCode("fetch.dns_failed", 502, "admin"),
    ErrorCode("fetch.invalid_url", 422, "user"),
    ErrorCode("fetch.too_many_redirects", 502, "admin"),
    ErrorCode("fetch.unsafe_redirect", 502, "admin"),
    ErrorCode("fetch.too_large", 502, "admin"),
    ErrorCode("fetch.robots_disallowed", 403, "admin"),  # ENF-LEG-003
    ErrorCode("fetch.robots_unavailable", 503, "admin"),  # ENF-LEG-003
    ErrorCode("fetch.quota_exceeded", 429, "admin"),  # ENF-LEG-005
    ErrorCode("fetch.user_agent_not_identifiable", 500, "admin"),  # ENF-LEG-005
    ErrorCode("fetch.timeout", 504, "admin"),
    ErrorCode("fetch.unreachable", 502, "admin"),
    ErrorCode("source.fallback", 409, "admin", event=True),
    # EF-SRC-009: series of the Suwayomi library wait for an adult shelf to be filed on
    ErrorCode("series.awaiting_shelf", 409, "admin", event=True),
    # EF-SRC-009 (L93): a cycle filed series — an announcement, counted, never a title
    ErrorCode("series.arrived", 409, "admin", event=True),
    # EF-EXP-053: a backfill over 100 Units or 5 GiB starts only once the estimate is confirmed
    ErrorCode("backfill.confirmation_required", 409, "user"),
    # EF-SRC-029: following from Shelfhold is refused while the service is paused, and leaving the
    # series out of the service's library asks for a confirmation
    ErrorCode("follow.service_paused", 409, "admin"),
    ErrorCode("follow.confirmation_required", 409, "user"),
    # EF-SRC-027: the series left the upstream library (not a purge: EF-BIB-053 is apart).
    ErrorCode("series.removed_upstream", 409, "admin", event=True),
    # EF-USR-010 (M3 L35): requests. The answer for another profile's request is `not_found`, the
    # one of a request that does not exist; a child has no door but the reference of her search
    ErrorCode("request.not_found", 404, "user"),
    ErrorCode("request.not_pending", 409, "user"),
    ErrorCode("request.not_allowed", 403, "user"),
    ErrorCode("request.kind_not_allowed", 403, "user"),
    ErrorCode("request.invalid_ref", 422, "user"),
    ErrorCode("request.invalid_target", 422, "user"),
    ErrorCode("request.too_many_pending", 429, "user"),
    ErrorCode("request.invalid_list", 422, "user"),  # EF-USR-020: a list over a bound or not text
    ErrorCode(
        "import.tachibk_invalid", 422, "user"
    ),  # EF-INT-008: a backup over a bound, or not one
    ErrorCode("import.tachibk_schema", 422, "user"),  # a generation of the format this build lacks
    ErrorCode("import.tachibk_not_found", 404, "user"),  # no such batch or profile: one answer
    ErrorCode("import.tachibk_applied", 409, "admin"),  # a preview is applied once
    ErrorCode("import.tachibk_unavailable", 503, "admin"),  # the bounded reader could not run
    # EF-BIB-005 (M4 L35): the switch to the preferred team
    ErrorCode("team_switch.not_found", 404, "user"),  # no such edition or switch: one answer
    ErrorCode("team_switch.no_preferred_team", 409, "admin"),  # the Edition has no priority list
    ErrorCode("team_switch.stale", 409, "admin"),  # the preview is not what would be done now
    ErrorCode("request.invalid_reason", 422, "admin"),
    ErrorCode("request.choose_age", 422, "admin"),  # rating a child's request is approving it
    ErrorCode("request.confirmation_required", 409, "admin"),  # over 100 Units or 5 GiB
    ErrorCode("request.unresolved", 409, "admin"),  # a text or an ISBN the library does not hold
    ErrorCode("request.shelf_refused", 409, "admin"),
    # EF-USR-019 (M4 L30): put aside to be bought or borrowed, proposals of the source search
    ErrorCode("request.invalid_link", 422, "admin"),  # not a plain https address
    ErrorCode("request.nothing_to_propose", 409, "admin"),  # a result, or a Work the library holds
    # EF-BIB-014 (M4 L27): the migration of a series to another source
    ErrorCode("source_migration.collision", 422, "admin"),  # two numbers land on one place
    ErrorCode("source_migration.not_validated", 409, "admin"),  # applied before it was validated
    ErrorCode("source_migration.stale", 409, "admin"),  # not the table shown, or the Edition moved
    ErrorCode("source_migration.held_aside", 409, "admin", event=True),  # a release with no place
    ErrorCode("source_migration.invalid", 422, "admin"),  # a line, a target or a listing refused
    # EF-INT-005 (M4 L24): webhooks. The answer for a subscription that exists is, for anyone who
    # may not see it, the refusal of the door; for the administrator, one that is not there
    ErrorCode("webhook.not_found", 404, "admin"),
    ErrorCode("webhook.url_refused", 422, "admin"),  # an address that is wrong or leads somewhere
    ErrorCode("webhook.secret_unreadable", 503, "admin"),  # the sealed address cannot be opened
    ErrorCode("webhook.event_types", 422, "admin"),  # a type outside the closed list, or none
)
