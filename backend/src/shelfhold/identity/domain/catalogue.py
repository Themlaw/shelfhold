"""The declared reserved actions and the classed exit commands (EF-USR-024, EF-INT-023, N2).

`RESERVED_ACTIONS` is the registry the truth table is generated from: a route or command that is
reserved declares its action here with its effects, and the rule follows from the effects. The list
is the enumeration of the specification (P3 and the other reserved effects); a routes' declaration
elsewhere must use these objects, so the name and the effects cannot drift apart.

`EXIT_ROUTES` classes the commands that leave a waiting state (EF-INT-023): reserved (fresh
session or local CLI, never a key) or not. A conditional exit gets one route per case.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from shelfhold.identity.domain.reserved import Effect, ReservedAction


def _action(name: str, *effects: Effect) -> ReservedAction:
    return ReservedAction(name, frozenset(effects))


_DECLARED = (
    # Permanent deletion
    _action("purge.now", Effect.DELETES_PERMANENTLY),
    _action("trash.empty", Effect.DELETES_PERMANENTLY),  # EF-BIB-030
    _action("unit.delete", Effect.DELETES_PERMANENTLY),  # EF-BIB-031: every managed copy
    _action("detach.full", Effect.DELETES_PERMANENTLY),  # EF-EXP-031
    # EF-SRC-009: turning on the erasure of the upstream download after a verified export. The
    # nightly deed acts only on a shelf where this was said, and still obeys EF-BIB-038.
    _action("shelf.purge_upstream", Effect.DELETES_PERMANENTLY),
    _action("destination.remove_all", Effect.DELETES_PERMANENTLY),
    _action("reserved_dir.erase", Effect.ERASES_RESERVED_DIR),
    _action("reconcile.confirm_deletion", Effect.CONFIRMS_RESTORE_DELETION),  # EF-BIB-053
    # Secrets
    _action("secrets.export", Effect.TOUCHES_SECRETS),
    _action("secrets.rotate", Effect.TOUCHES_SECRETS),
    _action("secrets.import", Effect.TOUCHES_SECRETS),
    _action("source.set_secret", Effect.TOUCHES_SECRETS),
    _action("target.rotate_key", Effect.TOUCHES_SECRETS),
    # M4 L46 (EF-EXP-020): the API key of a dedicated Komga administrator is handed over once and
    # sealed: fresh in every profile, never a key's
    _action("target.add_komga", Effect.TOUCHES_SECRETS),
    # Tombstones and storage
    _action("tombstone.lift", Effect.TOUCHES_TOMBSTONES),
    _action("tombstone.list", Effect.TOUCHES_TOMBSTONES),
    _action("tombstone.accept_lost_keyring", Effect.TOUCHES_TOMBSTONES),
    _action("tombstone.set_aside_journal", Effect.TOUCHES_TOMBSTONES),
    _action("tombstone.rekey", Effect.TOUCHES_TOMBSTONES),  # EF-BIB-054 (10): after a key leak
    # The way out of `restored_behind` for a root that will not come back (M2 L31): demoted to
    # read-only, typed, audited; a fresh session, never a key
    _action("reconcile.forget_root", Effect.REINITS_STORAGE),
    _action("root.takeover", Effect.REINITS_STORAGE),
    _action("root.reinit", Effect.REINITS_STORAGE),
    _action("store.takeover", Effect.REINITS_STORAGE),
    _action("store.reinit", Effect.REINITS_STORAGE),
    _action("config.path_map", Effect.REINITS_STORAGE),  # which folders are written (`path_map.*`)
    # File-system journal
    _action("intents.resolve", Effect.SETTLES_FS_INTENT),  # EF-INT-014
    # Exported files replaced by a source's revision (EF-BIB-043); `force` lifts the guard of
    # EF-BIB-024 for a quarantined one
    _action("revisions.apply", Effect.REWRITES_EXPORTED_FILES),
    _action("revisions.force", Effect.REWRITES_EXPORTED_FILES),
    # Identity keys
    _action("normalize.migrate", Effect.MIGRATES_IDENTITY),  # EF-BIB-054, ENF-OPS-021
    # M3 L27 (EF-SRC-022): the ids of a source's series change in bulk; preview and apply alike
    _action("source.migrate_ids", Effect.MIGRATES_IDENTITY),
    # M4 L27 (EF-BIB-014): a series moves to another source: the correspondence of numbers is
    # proposed, validated and applied; the Units it holds, and what every profile read on them,
    # stay. Propose, read, validate and apply are one action: a fresh admin session, never a key
    _action("source.migrate", Effect.MIGRATES_IDENTITY),
    # `edition merge`: one Edition takes the Units of another (EF-BIB-049); it also decides the
    # age and the filing of what it takes, so it is a parental decision too
    _action("edition.merge", Effect.MIGRATES_IDENTITY, Effect.PARENTAL_CONTROL),
    # M3 L22 (EF-BIB-019): merging two Works and "Séparer" decide the age of what they move, so
    # they are parental decisions too; the plan that moves an exported series changes only links
    _action("work.merge", Effect.MIGRATES_IDENTITY, Effect.PARENTAL_CONTROL),
    _action("work.separate", Effect.MIGRATES_IDENTITY, Effect.PARENTAL_CONTROL),
    _action("series.reassign", Effect.MIGRATES_IDENTITY),
    # a plan of renames (template change, reshelving, binding migration): M3 L29, EF-EXP-030
    _action("plan.apply_rename", Effect.RENAMES_EXPORTED_FILES),
    # `coverage resplit propose|apply`: a re-cut chapter is covered by its old Unit (EF-BIB-044)
    _action("coverage.resplit", Effect.CHANGES_COVERAGE),
    # `contributor set-died-for-france --yes|--no|--unknown` (M2 L15b, EF-SRC-024)
    _action("contributor.set_died_for_france", Effect.RECORDS_LEGAL_FACT),
    # The open export and its import (M3 L37, EF-INT-016): every profile's data leaves, or enters
    _action("export.all", Effect.MOVES_INSTANCE_DATA),
    _action("import.all", Effect.MOVES_INSTANCE_DATA),
    # M4 L24 (EF-INT-005): registering or removing a webhook sends the household's events to an
    # address outside the house and hands out a secret once: a fresh admin session, never a key
    _action("webhook.manage", Effect.MOVES_INSTANCE_DATA),
    # Sessions and the way back in (M3 L07, EF-USR-011): closing the session of ANOTHER profile,
    # and reading the kit that says how to recover. Own sessions are anyone's own and not here
    _action("session.list_all", Effect.MANAGES_CREDENTIALS),
    _action("session.revoke_other", Effect.MANAGES_CREDENTIALS),
    _action("session.revoke_others", Effect.ENDS_OWN_SESSIONS),  # an adult's own, never a child
    _action("recovery_kit.read", Effect.MANAGES_CREDENTIALS),
    # A member's own Kavita key (M4 L12, EF-USR-012, D8): pasting one is handing over a secret, so
    # it is fresh in every profile and never a key's; erasing one is undone by pasting it again
    _action("destination_account.bind", Effect.TOUCHES_SECRETS),
    _action("destination_account.revoke", Effect.MANAGES_CREDENTIALS),
    # The Apprise destination of one adult profile (M4 L39, EF-INT-021): the titles of their
    # notices go there, so it is handing over a secret (a URL with a token): fresh in every
    # profile, never a key's, never a child's
    _action("notify.profile_destination", Effect.TOUCHES_SECRETS),
    # M4 L46 (EF-LEC-014): turning the progress sync of a binding on makes the server hold, and
    # Shelfhold pull, what each profile has read there: instance data on the move, fresh, never a
    # key's. Turning it off is the same action: one door, one audit line
    _action("destination.sync_progress", Effect.MOVES_INSTANCE_DATA),
    # M6 L13 (EF-INT-010): a profile links the tracker of their own remote reading account: the
    # token is a secret handed over once and sealed to its row, so it is fresh in every profile
    # and never a key's. A child links one only where the admin allowed it (tracker.allow_child)
    _action("tracker.link", Effect.TOUCHES_SECRETS),
    # Removing the link erases the sealed token; linking the tracker again undoes it
    _action("tracker.unlink", Effect.MANAGES_CREDENTIALS),
    # Saying yes to the push: the profile's reading goes out to the remote service, as with the
    # progress sync of a binding. Saying no again is the same action: one door, one audit line
    _action("tracker.push_opt_in", Effect.MOVES_INSTANCE_DATA),
    # The admin's word that one tracker may be linked by one child profile: a parental decision
    _action("tracker.allow_child", Effect.PARENTAL_CONTROL),
    # Parental control
    _action("shelf.max_age_rating", Effect.PARENTAL_CONTROL),
    _action("shelf.allowed_profiles", Effect.PARENTAL_CONTROL),
    _action("profile.kavita_mapping", Effect.PARENTAL_CONTROL),  # EF-USR-017
    _action("target.recheck_child_exposure", Effect.PARENTAL_CONTROL),
    _action("shelf.choose_family", Effect.PARENTAL_CONTROL),  # EF-BIB-036: file on a family shelf
    _action("shelf.withdraw", Effect.PARENTAL_CONTROL),  # EF-BIB-037: apply a removal plan
    # M4 L06a (EF-EXP-002, EF-EXP-047): binding a shelf to a destination decides which server
    # holds what and who can read it there, so it is a parental decision of the admin's
    _action("shelf.bind_destination", Effect.PARENTAL_CONTROL),
    # M4 L26 (EF-INT-008): a backup of another reader app is read as a hostile file, then writes
    # series, read markers and tracker hints in a profile: data enters the instance, so it is a
    # fresh admin session (or the host's command line), never a key, a member or a child
    _action("import.tachibk", Effect.MOVES_INSTANCE_DATA),
    # EF-BIB-025: gathering the files imported one by one into series merges Works (their flags,
    # their credits, their lists follow the survivor) and renumbers their Units: a fresh admin
    # session, never a key, a member or a child; the plan is shown first and nothing is applied
    # without the flag
    _action("import.regroup", Effect.MOVES_INSTANCE_DATA),
    # A Suwayomi download tree taken in from a folder of the server: the admin names an absolute
    # path, and the files under it are read and filed (`import tree`): data enters, and the dry
    # run lists a folder of the host, so a fresh admin session, never a key
    _action("import.tree", Effect.MOVES_INSTANCE_DATA),
    # M4 L35 (EF-BIB-005): the switch to the preferred team replaces the files already served, so it
    # is a fresh admin session, never a key, a member or a child (preview, apply and report alike)
    _action("team.switch", Effect.REWRITES_EXPORTED_FILES),
    # M4 L31 (EF-USR-020): an imported list for a child makes her a reading shelf and requests in
    # her name, which is what she is shown and what she will ask for: a parental decision
    _action("reading_shelf.attach", Effect.PARENTAL_CONTROL),
    # M4 L18b (EF-EXP-025): promoting a profile's list in Kavita shows it, under her name, to every
    # account of the household that reads its series: a parental decision, never a key's
    _action("collection.kavita_promote", Effect.PARENTAL_CONTROL),
    # Household profiles (M3 L05, EF-USR-001, EF-USR-005): the role, the ceiling, the right to
    # classify and the per-source policy; a fresh session in every profile, never a key
    _action("profile.create", Effect.MANAGES_PROFILES),
    _action("profile.update", Effect.MANAGES_PROFILES),
    _action("profile.remove", Effect.MANAGES_PROFILES),
    _action("profile.export", Effect.MANAGES_PROFILES),  # M3 L08: one person's data, revealed
    # The admin sets another member's password (`admin reset-password`): the sessions, passkeys,
    # API keys and device tokens of that account end with it. A way into an account for good:
    # a fresh session in every profile, never a key
    _action("profile.reset_password", Effect.MANAGES_PROFILES, Effect.MANAGES_CREDENTIALS),
    _action("profile.source_policy", Effect.MANAGES_PROFILES),
    # M3 L40 (D13): the sources a child's search may reach are marked "family" by the admin, once
    # in the wizard and again from the settings; it is parental control and it is refused to a
    # stale session in every profile
    _action("source.mark_family", Effect.PARENTAL_CONTROL, Effect.MANAGES_PROFILES),
    # Classing needs a fresh session in every profile (porteur, 2026-11-11), and is refused to
    # every key and token
    _action("rate", Effect.RATES_CONTENT),
    # Approving a request (EF-USR-010): for a child's it is the rating of the book (B2), so it is
    # classed like `rate`: an admin session, fresh, holding the right to classify, never a key
    _action("request.approve", Effect.RATES_CONTENT),
    # Without freshness by default (P3), still refused to every key and token
    _action("request.unmask", Effect.UNMASKS_REQUEST),
    _action("keys.create", Effect.MANAGES_CREDENTIALS),
    _action("keys.rotate", Effect.MANAGES_CREDENTIALS),
    _action("keys.revoke", Effect.MANAGES_CREDENTIALS),
    _action(
        "restore.acknowledge", Effect.ACKNOWLEDGES_RESTORE
    ),  # passkeys, passwords after a restore
    _action("device_token.manage", Effect.MANAGES_CREDENTIALS),
    # M4 L46b: pairing an e-reader shows a new secret, once: a fresh session in every profile,
    # never a key or a token
    _action("device_token.issue", Effect.TOUCHES_SECRETS),
    # M5 L02 (D19): a rotation shows a new secret, once, and refuses the old one at once: the same
    # rule as pairing. Retiring a device ends every token it holds: the rule of the other
    # credential actions (a fresh session in the hardened profile only), never a key or a token
    _action("device_token.rotate", Effect.TOUCHES_SECRETS),
    _action("device.remove", Effect.MANAGES_CREDENTIALS),
    # M5 L03 (EF-USR-004): an OIDC identity linked to an account, by its owner or by an admin
    _action("oidc.link_own", Effect.LINKS_IDENTITY),
    _action("oidc.link_account", Effect.LINKS_IDENTITY),
    # M5 L04: removing a link closes a way in (and the sessions it opened). Whoever holds a stolen
    # session must not be able to cut the owner off from the provider, nor an admin to do it
    # unseen: fresh in every profile like the link, and the holder is told
    _action("oidc.unlink_own", Effect.UNLINKS_IDENTITY),
    _action("oidc.unlink_account", Effect.UNLINKS_IDENTITY),
    # A passkey is a persistent way in: adding one needs a fresh proof in every profile (porteur,
    # 2026-11-11); retiring one keeps the rule of the other credential actions (hardened only)
    _action("passkey.register", Effect.ENROLS_PASSKEY),
    _action("passkey.revoke", Effect.MANAGES_CREDENTIALS),
    _action("admin_risk.accept", Effect.ACCEPTS_ADMIN_RISK),
    # Maintenance mode (EF-INT-018): every write of the instance stops, so entering it and leaving
    # it are the admin's, on a fresh session or from the host CLI, never a key
    _action("maintenance.enter", Effect.FREEZES_INSTANCE),
    _action("maintenance.exit", Effect.FREEZES_INSTANCE),
    # The queue by hand (EF-INT-017): pause, resume, cancel, priority, replay
    _action("queue.control", Effect.CONTROLS_QUEUE),
    # Cancelling what protects the library (a security repair): fresh in every profile
    _action("queue.cancel_repair", Effect.FREEZES_INSTANCE),
    # Trust boundary (EF-EXP-065, D15): a third-party plugin's declared trust value; for
    # `access_partitioning` it is also parental control (which shelves may be bound to it)
    _action("plugin.attest", Effect.ATTESTS_TRUST),
    _action("plugin.attest_partitioning", Effect.ATTESTS_TRUST, Effect.PARENTAL_CONTROL),
    # M6 L07 (D14, EF-SRC-017): adding or removing an index repository pins or unpins the
    # signer of third-party code, and a removal resets the anti-rollback floor: the admin's
    # word, a fresh session or the host CLI, never a key
    _action("plugin.index_add", Effect.ACCEPTS_ADMIN_RISK),
    _action("plugin.index_remove", Effect.ACCEPTS_ADMIN_RISK),
    # M6 L06 (D13, EF-SRC-019): enabling an isolated plugin runs third-party code on the
    # admin's word; a fresh session or the host CLI, never a key, and the in-process mode
    # keeps its typed phrase besides (CLI-only: no phrase crosses the wire)
    _action("plugin.enable_isolated", Effect.ACCEPTS_ADMIN_RISK),
    # M6 L06: silencing a plugin is an admin gesture too (a plugin disabled in secret is a
    # silent outage), with its own name: the audit says what was done, not something else
    _action("plugin.disable_isolated", Effect.ACCEPTS_ADMIN_RISK),
    # M6 L08 (EF-SRC-017 passe 8, GAP-8-13): moving the state, the settings and the secrets of
    # a previous install to another signer's code is the admin's word, not the index's: the
    # signature vouches for the bytes, never for the secrets they will read
    _action("plugin.adopt_state", Effect.ACCEPTS_ADMIN_RISK),
    # M6 L09a (EF-SRC-020, D15): returning to the previous kept version puts code the index no
    # longer vouches for back in the library — the admin's word, a fresh session or the host
    # CLI, never a key
    _action("plugin.rollback", Effect.ACCEPTS_ADMIN_RISK),
    # M6 L09b (EF-BIB-054 (4), EF-SRC-030): a plugin's sources move to the replacement its
    # index named — an identity migration through the tombstones, the admin's word, never a key
    _action("plugin.migrate_to", Effect.MIGRATES_IDENTITY),
    # M7 L6: installing the plugin a pinned signed index vouches for puts third-party code on
    # the disk, and removing one retires its secrets and its bindings: the admin's word, a fresh
    # session or the host CLI, never a key. A wheel by hand stays on the host (no route)
    _action("plugin.install", Effect.ACCEPTS_ADMIN_RISK),
    _action("plugin.remove", Effect.ACCEPTS_ADMIN_RISK),
    # M7 L6 (EF-INT-015): `backup run` copies the whole instance and its keyring (sealed under the
    # passphrase) to a folder that leaves the house, and `backup verify` opens an archive with it:
    # a fresh admin session or the host CLI, never a key
    _action("backup.run", Effect.MOVES_INSTANCE_DATA),
    _action("backup.verify", Effect.MOVES_INSTANCE_DATA),
)

RESERVED_ACTIONS: Mapping[str, ReservedAction] = MappingProxyType(
    {action.name: action for action in _DECLARED}
)
if len(RESERVED_ACTIONS) != len(_DECLARED):  # pragma: no cover (import-time guard)
    raise RuntimeError("two reserved actions share a name")


@dataclass(frozen=True)
class ExitRoute:
    command: str  # as typed; a conditional exit carries its case in brackets
    waiting_state: str  # a `WaitingState` value
    reserved: ReservedAction | None  # None: not reserved (a key may run it)


def _exit(command: str, state: str, action: str | None = None) -> ExitRoute:
    return ExitRoute(command, state, RESERVED_ACTIONS[action] if action else None)


EXIT_ROUTES: tuple[ExitRoute, ...] = (
    # M1a
    _exit("missing resolve", "missing"),
    _exit("series resume", "paused_foreign_writer"),
    _exit("jobs list", "dead_letter"),
    _exit("jobs retry", "dead_letter"),
    _exit("target reconnect", "instance_changed"),
    _exit("target reconnect", "target_forbidden"),
    _exit("target reconnect", "library_type_changed"),  # EF-EXP-049: once Kavita's type is back
    _exit("target rotate-key", "key_expiring", "target.rotate_key"),
    _exit("jobs retry", "not_indexed"),
    _exit("source set-secret", "auth_expired", "source.set_secret"),
    _exit("adopt --confirm-migration", "adoption_refused"),
    _exit("target recheck", "permission_denied"),
    _exit("target recheck [child_exposure]", "child_exposure", "target.recheck_child_exposure"),
    _exit("source recheck", "auth_mode_unsupported"),
    _exit("adopt set-follow-from", "coverage_unknown"),
    _exit("edition set-lang", "language_unknown"),
    _exit("reconcile --adopt-after-restore", "restored_behind"),
    _exit(
        "reconcile --adopt-after-restore [confirm-deletion]",
        "restored_behind",
        "reconcile.confirm_deletion",
    ),
    _exit("reconcile --forget-root", "restored_behind", "reconcile.forget_root"),
    _exit("secrets import", "tombstone_key_unknown", "secrets.import"),
    _exit(
        "tombstone accept-lost-keyring", "tombstone_key_unknown", "tombstone.accept_lost_keyring"
    ),
    _exit("tombstone set-aside-journal", "restored_behind", "tombstone.set_aside_journal"),
    _exit("tombstone flush", "tombstone_lines_owed"),
    _exit("target recheck", "route_missing"),
    _exit("edition set-series-name", "series_name_collision"),
    _exit("target recheck", "mount_sentinel_missing"),
    # M1b
    _exit("rate", "rating_pending", "rate"),
    _exit("rate", "follow_suspended", "rate"),
    _exit("jobs list", "safeguard_backlog"),
    _exit("root takeover", "foreign_root", "root.takeover"),
    _exit("root reinit", "foreign_root", "root.reinit"),
    _exit("root takeover", "root_lost", "root.takeover"),
    _exit("root reinit", "root_lost", "root.reinit"),
    _exit("root takeover", "root_behind", "root.takeover"),
    _exit("root reinit", "root_behind", "root.reinit"),
    _exit("root restored", "root_behind"),
    _exit(
        "tombstone set-aside-journal", "tombstone_journal_truncated", "tombstone.set_aside_journal"
    ),  # D12: the journal is written again from the table
    _exit("store reinit", "store_lost", "store.reinit"),
    _exit("source reconnect", "source_instance_changed"),
    _exit("shelf withdraw", "withdrawal_pending", "shelf.withdraw"),
    _exit("restore acknowledge", "restored_credentials", "restore.acknowledge"),
    # M3
    _exit("maintenance off", "maintenance", "maintenance.exit"),
)
