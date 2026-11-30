"""ENF-SEC-010 / EF-USR-024: the exhaustive truth table `credential` x role x action.

The rows come from the registry of declared reserved actions plus one synthetic action per
`Effect`, so an action (or an effect) added later is covered without anyone remembering to. The
oracle below is written from the arbitrages (P3, P4), not by calling `authorize_reserved`.
"""

from datetime import UTC, datetime, timedelta
from itertools import product

import pytest
from hypothesis import given
from hypothesis import strategies as st

from shelfhold.identity.public import (
    CREDENTIAL_AXIS,
    NO_REAUTH_EFFECTS,
    RESERVED_ACTIONS,
    TABLE_ROLES,
    Allowed,
    Credential,
    CredentialNotAllowed,
    Effect,
    Principal,
    ReauthRequired,
    ReservedAction,
    RoleNotAllowed,
    authorize_reserved,
    credential_axis,
    truth_table,
)

T0 = datetime(2026, 11, 5, 9, 0, tzinfo=UTC)
FRESH_S = 900
ROLES = ("admin", "member", "child")
# P3: irreversible or secret-revealing. Spelled out here on purpose (not imported).
P3 = {
    "deletes_permanently",
    "erases_reserved_dir",
    "touches_secrets",
    "confirms_restore_deletion",
    "touches_tombstones",
    "reinits_storage",
    "accepts_admin_risk",  # the admin password of Kavita goes through it (L38)
    "settles_fs_intent",  # `intents resolve` frees the paths of an interrupted operation (L51)
    "migrates_identity",  # `normalize migrate` rewrites the identity keys of live rows (L55)
    "ends_own_sessions",  # M3 L07: `revoke-others`, fresh in every profile
    "acknowledges_restore",  # `restore acknowledge`: passkey logins come back with it
    "rewrites_exported_files",  # `revisions apply|force`: KOReader positions reset (M2 L17)
    "changes_coverage",  # `coverage resplit apply`: says which chapters a file carries (M2 L26)
    "records_legal_fact",  # `contributor set-died-for-france`: hides or shows a warning (L15b)
    "moves_instance_data",  # `export-all`, `import-all`: all profiles' data goes out or in (L37)
    "freezes_instance",  # `maintenance on|off` (M3 L13): a stolen session stops the household
    "rates_content",  # fresh session in every profile (porteur, 2026-11-11): a stolen session
    "enrols_passkey",  # must not file adult content as "0" nor add a passkey that outlives it
    "links_identity",  # M5 L03: nor tie an identity provider to an account, as a passkey does
    "unlinks_identity",  # M5 L04: nor remove the link, which closes the sessions it opened
    "manages_profiles",  # M3 L05: a stolen session makes no admin, lifts no child's ceiling
    "renames_exported_files",  # M3 L29: `plan.apply_rename` moves exported files and folders
}


def principal_for(axis: str, role: str = "admin") -> Principal:
    base = {"user_id": "u1", "username": "someone", "role": role, "can_rate": role == "admin"}
    match axis.split(":"):
        case ["fresh_session"]:
            return Principal(
                **base,
                credential=Credential.SESSION,
                session_id="s1",
                auth_time=T0 - timedelta(seconds=30),
            )
        case ["session"]:
            return Principal(
                **base,
                credential=Credential.SESSION,
                session_id="s1",
                auth_time=T0 - timedelta(hours=3),
            )
        case ["api_key", scope]:
            return Principal(**base, credential=Credential.API_KEY, key_id="k1", scopes=(scope,))
        case ["device_token"]:
            return Principal(**base, credential=Credential.DEVICE_TOKEN, key_id="d1")
        case ["local_cli"]:
            return Principal(**base, credential=Credential.LOCAL_CLI)
    raise AssertionError(axis)


# Everything else, by hand. A new `Effect` must be placed in one of the two sets or CI fails:
# the default of an unclassified effect is the safe one (freshness required).
NON_P3 = {
    "parental_control",
    "unmasks_request",
    "manages_credentials",
    "attests_trust",  # D15 (M2 L07)
    "controls_queue",  # M3 L13: `queue pause|resume`, `jobs cancel|priority|replay`
}


@pytest.mark.req("EF-USR-024")
def test_every_effect_is_classed_p3_or_not_by_hand() -> None:
    assert {e.value for e in Effect} == P3 | NON_P3
    assert not (P3 & NON_P3)
    assert {Effect(v) for v in NON_P3} == NO_REAUTH_EFFECTS


@pytest.mark.req("EF-USR-024")
def test_an_unclassified_effect_would_require_freshness() -> None:
    stale = principal_for("session")
    action = ReservedAction("synthetic.new", frozenset({Effect.DELETES_PERMANENTLY}))
    assert isinstance(
        authorize_reserved(
            stale, action, now=T0, fresh_auth_s=FRESH_S, registry={action.name: action}
        ),
        ReauthRequired,
    )


def expected(
    axis: str, effects: frozenset[Effect], *, restricted: bool, hardened: bool, role: str = "admin"
) -> type[Allowed] | type[CredentialNotAllowed] | type[RoleNotAllowed] | type[ReauthRequired]:
    if axis not in ("local_cli", "fresh_session", "session"):
        return CredentialNotAllowed  # every key scope (admin included) and every device token
    if role != "admin":
        return RoleNotAllowed  # review PR #43 (M4): reserved means admin unless a route says so
    if Effect.ACKNOWLEDGES_RESTORE in effects and axis != "local_cli":
        return CredentialNotAllowed  # the host CLI only: no session, however fresh
    if axis == "local_cli":  # PR #49: the CLI is held to the role as well, never to freshness
        return Allowed
    needs_fresh = (
        hardened
        or bool({e.value for e in effects} & P3)
        or (Effect.PARENTAL_CONTROL in effects and restricted)
    )
    if axis == "fresh_session" or not needs_fresh:
        return Allowed
    return ReauthRequired


def synthetic_actions() -> list[ReservedAction]:
    return [ReservedAction(f"synthetic.{e.value}", frozenset({e})) for e in Effect]


ALL_ACTIONS = [*RESERVED_ACTIONS.values(), *synthetic_actions()]


@pytest.mark.req("EF-USR-024")
def test_axis_is_the_one_of_the_architecture() -> None:
    assert set(CREDENTIAL_AXIS) == {
        "fresh_session",
        "session",
        "api_key:read",
        "api_key:request",
        "api_key:admin",
        "device_token",
        "local_cli",
    }


@pytest.mark.req("EF-USR-024")
def test_registry_is_not_empty_and_every_effect_is_carried_by_a_declared_action() -> None:
    assert RESERVED_ACTIONS
    carried = set().union(*(a.effects for a in RESERVED_ACTIONS.values()))
    assert carried == set(Effect), (
        "an Effect no declared action uses: declare the action or drop it"
    )


@pytest.mark.req("EF-USR-024", "ENF-SEC-010")
@pytest.mark.parametrize("axis", CREDENTIAL_AXIS)
@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", ALL_ACTIONS, ids=lambda a: a.name)
@pytest.mark.parametrize("restricted", [False, True])
@pytest.mark.parametrize("hardened", [False, True])
def test_truth_table_cell(
    axis: str, role: str, action: ReservedAction, restricted: bool, hardened: bool
) -> None:
    verdict = authorize_reserved(
        principal_for(axis, role),
        action,
        now=T0,
        fresh_auth_s=FRESH_S,
        restricted_profile_exists=restricted,
        hardened=hardened,
        registry={**RESERVED_ACTIONS, action.name: action},
    )
    assert isinstance(
        verdict,
        expected(axis, action.effects, restricted=restricted, hardened=hardened, role=role),
    )


@pytest.mark.req("EF-USR-024")
def test_a_route_may_name_the_other_roles_it_admits() -> None:
    action = RESERVED_ACTIONS["keys.create"]
    member = principal_for("fresh_session", "member")
    assert isinstance(authorize_reserved(member, action, now=T0), RoleNotAllowed)
    allowed = authorize_reserved(
        member, action, now=T0, allowed_roles=frozenset({"admin", "member"})
    )
    assert isinstance(allowed, Allowed)
    key = principal_for("api_key:admin", "member")  # a key is refused first, whatever the role
    assert isinstance(
        authorize_reserved(key, action, now=T0, allowed_roles=frozenset({"member"})),
        CredentialNotAllowed,
    )


@pytest.mark.req("EF-USR-024", "ENF-SEC-010")
@given(
    effects=st.frozensets(st.sampled_from(list(Effect)), min_size=1),
    axis=st.sampled_from(CREDENTIAL_AXIS),
    role=st.sampled_from(ROLES),
    restricted=st.booleans(),
    hardened=st.booleans(),
    fresh_s=st.integers(min_value=60, max_value=3600),
)
def test_truth_table_credential_axis_exhaustive(
    effects: frozenset[Effect], axis: str, role: str, restricted: bool, hardened: bool, fresh_s: int
) -> None:
    action = ReservedAction("synthetic.mixed", effects)
    principal = principal_for(axis, role)
    verdict = authorize_reserved(
        principal, action, now=T0, fresh_auth_s=fresh_s,
        restricted_profile_exists=restricted, hardened=hardened,
        registry={action.name: action},
    )  # fmt: skip
    # The "session" row is 3 h old, always beyond any `fresh_s` drawn here.
    assert isinstance(
        verdict, expected(axis, effects, restricted=restricted, hardened=hardened, role=role)
    )
    assert credential_axis(principal, now=T0, fresh_auth_s=fresh_s) == axis


@pytest.mark.req("EF-USR-024")
@pytest.mark.parametrize("axis", CREDENTIAL_AXIS)
def test_credential_axis_label_round_trips(axis: str) -> None:
    assert credential_axis(principal_for(axis), now=T0, fresh_auth_s=FRESH_S) == axis


@pytest.mark.req("EF-USR-024", "ENF-SEC-010")
def test_table_covers_every_cell() -> None:
    cells = list(product(CREDENTIAL_AXIS, ROLES, ALL_ACTIONS))
    assert len(cells) == len(CREDENTIAL_AXIS) * len(ROLES) * len(ALL_ACTIONS)
    names = [a.name for a in ALL_ACTIONS]
    assert len(names) == len(set(names))


# --- the table generated from the registry, with its `fresh_auth_s` column (EF-USR-022, K5) ------

# One line per declared action, written by hand: "p3" (fresh by default), "parental" (fresh once a
# restricted profile exists) or "none" (fresh only in the hardened profile). An action added to
# `RESERVED_ACTIONS` with no line here fails the test below: a reserved action cannot ship without
# its row in the table.
FRESHNESS_LINE = {
    **dict.fromkeys(
        (
            "purge.now",
            "trash.empty",
            "unit.delete",
            "detach.full",
            "destination.remove_all",
            "reserved_dir.erase",
            "reconcile.confirm_deletion",
            "reconcile.forget_root",
            "secrets.export",
            "secrets.rotate",
            "secrets.import",
            "source.set_secret",
            "target.rotate_key",
            "target.add_komga",  # M4 L46: the key of a Komga administrator is handed over
            "destination.sync_progress",  # M4 L46: what each profile read goes to the server
            "tombstone.lift",
            "tombstone.list",
            "tombstone.accept_lost_keyring",
            "tombstone.set_aside_journal",
            "tombstone.rekey",
            "root.takeover",
            "root.reinit",
            "store.takeover",
            "store.reinit",
            "config.path_map",
            "intents.resolve",
            "revisions.apply",
            "revisions.force",
            "normalize.migrate",
            "source.migrate_ids",  # M3 L27: the ids of a source's series, in bulk
            "plugin.migrate_to",  # M6 L09b: a plugin's sources move to its named replacement
            "source.migrate",  # M4 L27: a series moves to another source (EF-BIB-014)
            "edition.merge",
            "work.merge",  # M3 L22: the age and the shelves of what a merge moves
            "work.separate",
            "series.reassign",
            "plan.apply_rename",  # M3 L29: exported files and series folders change name
            "coverage.resplit",  # M2 L26: which chapters a file carries
            "contributor.set_died_for_france",  # M2 L15b: a legal fact about a person
            "export.all",  # M3 L37: every profile's data leaves the instance
            "webhook.manage",  # M4 L24: events leave the house to a registered address
            "import.all",  # M3 L37: a whole instance comes in
            "import.regroup",  # EF-BIB-025: flat imports gathered in series, Works merged
            "import.tachibk",  # M4 L26: another app's backup writes series and markers in a profile
            "team.switch",  # M4 L35: served files are replaced by the preferred team's
            "restore.acknowledge",
            "admin_risk.accept",
            "shelf.purge_upstream",
            "rate",  # porteur 2026-11-11: fresh in every profile
            "request.approve",  # M3 L35: for a child's request, approving is rating (B2)
            "passkey.register",  # same: a stolen session adds no passkey that outlives it
            "profile.create",  # M3 L05: fresh in every profile (EF-USR-022), not only with a child
            "profile.update",
            "profile.remove",
            "profile.export",  # M3 L08: one person's data, revealed
            "profile.reset_password",  # lot 5: another account's sessions and keys end
            "import.tree",  # lot 5: a host folder is read and its files taken in
            "profile.source_policy",
            "source.mark_family",  # M3 L40 (D13): which sources a child's search reaches
            "maintenance.enter",  # M3 L13: a stolen session freezes every write of the instance
            "maintenance.exit",
            "queue.cancel_repair",  # M3 L13: a stolen session stops what protects the library
            "session.revoke_others",  # M3 L07: a stolen session must not lock the owner out
            "destination_account.bind",  # M4 L12: a member's Kavita key is a secret
            "notify.profile_destination",  # M4 L39: an Apprise URL with a token, sealed
            "device_token.issue",  # M4 L46b: the secret of an e-reader is shown once
            "device_token.rotate",  # M5 L02: a new secret of an e-reader is shown once
            "plugin.index_add",  # M6 L07: the signer of third-party code is pinned (D14)
            "plugin.index_remove",  # M6 L07: unpinned, and the anti-rollback floor resets
            "oidc.link_own",  # M5 L03: a way in that outlives the session that added it
            "oidc.link_account",  # M5 L03: the admin adds one for another account
            "oidc.unlink_own",  # M5 L04: a stolen session must not cut the owner off
            "oidc.unlink_account",  # M5 L04: nor an admin do it unseen
            "plugin.enable_isolated",  # M6 L06 (D13): third-party code runs on the admin's word
            "plugin.disable_isolated",  # M6 L06: silencing a plugin is an admin gesture too
            "plugin.adopt_state",  # M6 L08: a previous signer's held data moves on this word
            "plugin.rollback",  # M6 L09a: code the index no longer vouches for comes back
            "plugin.install",  # M7 L6: third-party code an index vouches for lands on disk
            "plugin.remove",  # M7 L6: a plugin's secrets and bindings are retired
            "backup.run",  # M7 L6: the whole instance and its keyring leave for the backup folder
            "backup.verify",  # M7 L6: an archive is opened with the passphrase
            "tracker.link",  # M6 L13: a remote account's token is a secret, sealed
            "tracker.push_opt_in",  # M6 L13: the profile's reading goes out to the tracker
        ),
        "p3",
    ),
    **dict.fromkeys(
        (
            "shelf.max_age_rating",
            "shelf.allowed_profiles",
            "shelf.choose_family",
            "shelf.withdraw",
            "shelf.bind_destination",  # M4 L06a: which server holds a shelf, and who reads it
            "reading_shelf.attach",  # M4 L31: a reading shelf and requests made for a child
            "collection.kavita_promote",  # M4 L18b: a profile list shown to the household
            "profile.kavita_mapping",
            "target.recheck_child_exposure",
            "plugin.attest_partitioning",  # D15: which shelves a third-party target may serve
            "tracker.allow_child",  # M6 L13: a tracker allowed to one child profile
        ),
        "parental",
    ),
    **dict.fromkeys(
        (
            "request.unmask",
            "keys.create",
            "keys.rotate",
            "keys.revoke",
            "device_token.manage",
            "device.remove",  # M5 L02: retiring an e-reader ends all its tokens
            "passkey.revoke",
            "plugin.attest",  # D15: freshness only in the hardened profile
            "queue.control",  # M3 L13: reversible; freshness only in the hardened profile
            "session.list_all",  # M3 L07: a read of every profile's sessions
            "session.revoke_other",  # M3 L07: undone by signing in again; hardened profile only
            "recovery_kit.read",  # M3 L07: a page with no secret in it
            "destination_account.revoke",  # M4 L12: erases a key, undone by pasting it again
            "tracker.unlink",  # M6 L13: erases a sealed token, undone by linking it again
        ),
        "none",
    ),
}
PROFILES = list(product([False, True], [False, True]))  # (restricted, hardened)


def line_needs_fresh(name: str, *, restricted: bool, hardened: bool) -> bool:
    line = FRESHNESS_LINE[name]
    return hardened or line == "p3" or (line == "parental" and restricted)


@pytest.mark.req("EF-USR-022", "ENF-SEC-010")
def test_every_reserved_action_has_its_line_in_the_table() -> None:
    assert set(FRESHNESS_LINE) == set(RESERVED_ACTIONS), (
        "a reserved action without a line (or a line without its action)"
    )


@pytest.mark.req("EF-USR-022", "EF-USR-024", "ENF-SEC-010")
@pytest.mark.parametrize(("restricted", "hardened"), PROFILES)
def test_generated_table_covers_every_action_role_and_credential(
    restricted: bool, hardened: bool
) -> None:
    rows = truth_table(
        now=T0, fresh_auth_s=FRESH_S, restricted_profile_exists=restricted, hardened=hardened
    )
    keys = [(r.action, r.role, r.credential) for r in rows]
    assert len(keys) == len(set(keys))
    assert set(keys) == set(product(RESERVED_ACTIONS, TABLE_ROLES, CREDENTIAL_AXIS))
    for row in rows:
        want = expected(
            row.credential, RESERVED_ACTIONS[row.action].effects,
            restricted=restricted, hardened=hardened, role=row.role,
        )  # fmt: skip
        assert row.outcome == want.__name__, row
        needs = line_needs_fresh(row.action, restricted=restricted, hardened=hardened)
        # the column: the age a session must prove, whatever the verdict of this cell
        assert row.fresh_auth_s == (FRESH_S if needs else None), row


@pytest.mark.req("EF-USR-022", "ENF-SEC-010")
def test_generated_table_picks_up_an_action_added_later() -> None:
    extra = ReservedAction("synthetic.later", frozenset({Effect.DELETES_PERMANENTLY}))
    rows = truth_table(
        now=T0, fresh_auth_s=FRESH_S, registry={**RESERVED_ACTIONS, extra.name: extra}
    )
    later = [r for r in rows if r.action == "synthetic.later"]
    assert len(later) == len(TABLE_ROLES) * len(CREDENTIAL_AXIS)
    assert {r.fresh_auth_s for r in later} == {FRESH_S}


@pytest.mark.req("EF-USR-022", "ENF-SEC-010")
def test_table_roles_are_the_three_roles_and_the_integration_role() -> None:
    assert TABLE_ROLES == ("admin", "member", "child", "integration")
