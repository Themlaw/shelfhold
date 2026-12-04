"""SQL storage of users, sessions, API keys and audit entries (tables of migration 0002)."""

import json
import secrets
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy import Engine

from shelfhold.i18n import DEFAULT_LANGUAGE
from shelfhold.identity.application.ports import (
    ApiKeyRecord,
    AuditEntry,
    ChildKavitaAccount,
    DeviceRecord,
    DeviceTokenRecord,
    KeyConflictError,
    NewApiKey,
    NewDeviceToken,
    NewPasskey,
    NewSession,
    OidcIdentityRecord,
    OidcIdentityView,
    OidcLastUnlink,
    OidcLink,
    OidcUnlink,
    PasskeyGoneError,
    PasskeyRecord,
    ProfileRecord,
    ProofWithdrawnError,
    RotationOutcome,
    SessionRecord,
    SourcePolicyRecord,
    UserRecord,
)
from shelfhold.identity.application.sessions import SessionView
from shelfhold.identity.domain.device import Device
from shelfhold.identity.domain.kavita_mapping import same_kavita_username
from shelfhold.identity.domain.policy import check_source_policy, effective_source_policy
from shelfhold.identity.domain.roles import ProfileError
from shelfhold.identity.domain.visibility import check_visibility, effective_visibility
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.event_sequence import invalidate_tokens
from shelfhold.infrastructure.identity_counter import DAMAGED, IdentityCounter
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.requesters import live_actor
from shelfhold.infrastructure.restore_notice import (
    RestoreNoticeData,
    notice_active,
    read_notice,
    write_notice,
)
from shelfhold.infrastructure.schema import (
    acquisition,
    catalog,
    coherence,
    identity,
    platform,
    reading,
)

_user = identity.user
_session = identity.session
_key = identity.api_key
_device = identity.device_token
_registry = identity.device  # M5 L02: the device a token belongs to
_passkey = identity.webauthn_credential
_oidc = identity.oidc_identity  # M5 L03
_tracker_allowance = platform.tracker_allowance
_tracker_link = platform.tracker_link  # M6 L13: a child keeps no tracker of her adult days


def _retire_devices(
    connection: sa.Connection, now: datetime, subject_user_id: str | None = None
) -> None:
    """The devices of a profile (or of all) are retired with their tokens, in the same transaction
    that revoked the tokens: a registry never lists an e-reader that nothing can open."""
    query = sa.update(_registry).where(_registry.c.revoked_at.is_(None))
    if subject_user_id is not None:
        query = query.where(_registry.c.subject_user_id == subject_user_id)
    connection.execute(query.values(revoked_at=now))


_account = identity.destination_account
_NO_SECRET = {
    "secret_kid": None,
    "secret_v": None,
    "secret_nonce": None,
    "secret_ct": None,
    "token_fingerprint": None,
}


def erase_accounts(
    connection: Any,
    user_id: str,
    *,
    now: datetime,
    entry: Callable[[str], AuditEntry] | None,
    destination_id: str | None = None,
) -> int:
    """Revoke the live accounts of a user (of one destination, or all), in the caller's
    transaction, one audit line each. The name is replaced by the row's own id, so that the
    account is free again for whoever it belongs to."""
    query = sa.select(_account.c.id, _account.c.shelf_destination_id).where(
        _account.c.user_id == user_id, _account.c.revoked_at.is_(None)
    )
    if destination_id is not None:
        query = query.where(_account.c.shelf_destination_id == destination_id)
    rows = connection.execute(query).all()
    for row in rows:
        connection.execute(
            sa.update(_account)
            .where(_account.c.id == row.id)
            .values(revoked_at=now, remote_user=f"~{row.id}", verified_at=None, **_NO_SECRET)
        )
        if entry is not None:
            connection.execute(audit_insert(entry(row.shelf_destination_id)))
    return len(rows)


def _user_of(row: Any) -> UserRecord:
    return UserRecord(
        id=row.u_id,
        username=row.u_username,
        role=row.u_role,
        password_hash=row.u_password_hash,
        can_rate=bool(row.u_can_rate),
        locale=row.u_locale,
    )


def _tell(conn: sa.Connection, user_id: str, what: str, now: datetime) -> None:
    """A security notice for the holder of an account, by the channel that already tells people
    what is new (M5 L04): a row of the notification digest, due now and urgent, which the sweep
    sends to the account's channels like any other. It says what happened to the account, never
    an identifier and never who did it. Quiet hours do not hold it back: it is the one notice a
    person must not find out about in the morning."""
    table = identity.notification_digest
    item = {"kind": "security", "what": what}
    held = conn.execute(
        sa.select(table.c.payload).where(table.c.user_id == user_id, table.c.due_at == now)
    ).scalar_one_or_none()
    if held is None:
        conn.execute(
            sa.insert(table).values(
                user_id=user_id,
                due_at=now,
                payload={"urgent": True, "attempts": 0, "items": [item]},
            )
        )
        return
    payload = dict(held)
    items = list(payload.get("items", []))
    if item not in items:
        items.append(item)
    conn.execute(
        sa.update(table)
        .where(table.c.user_id == user_id, table.c.due_at == now)
        .values(payload={**payload, "urgent": True, "items": items})
    )


# Labelled: joined with `session` or `api_key`, whose own `id` and `user_id` must not clash.
def _oidc_of(row: Any) -> OidcIdentityRecord:
    return OidcIdentityRecord(
        id=row.id, user_id=row.user_id, issuer=row.issuer, sub=row.sub, linked_at=row.linked_at
    )


_USER_COLUMNS = (
    _user.c.id.label("u_id"),
    _user.c.username.label("u_username"),
    _user.c.role.label("u_role"),
    _user.c.password_hash.label("u_password_hash"),
    _user.c.can_rate.label("u_can_rate"),
    _user.c.locale.label("u_locale"),
)


def revoke_all_credentials(
    connection: sa.Connection,
    *,
    now: datetime,
    notice: RestoreNoticeData | None = None,
    counter: IdentityCounter | None = None,
    counter_at_least: int = 0,
    keep_notice: bool = True,
) -> tuple[int, int, int | None]:
    """Every live session and API key closed, one audit line and the restore notice written: after
    a restore, the credentials of the backup are the ones of a past (a key revoked since would be
    live again). Returns `(sessions, api_keys, counter)`: the numbers closed, and the new value of
    the identity counter (to `publish` once the transaction has committed; None without one).
    A key is made again in one command; the audit line names no user and holds no secret."""
    sessions = connection.execute(
        sa.update(_session).where(_session.c.revoked_at.is_(None)).values(revoked_at=now)
    ).rowcount
    keys = connection.execute(
        sa.update(_key).where(_key.c.revoked_at.is_(None)).values(revoked_at=now)
    ).rowcount
    devices = connection.execute(  # an e-reader of the backup is a credential of a past, too
        sa.update(_device).where(_device.c.revoked_at.is_(None)).values(revoked_at=now)
    ).rowcount
    _retire_devices(connection, now)
    connection.execute(
        audit_insert(
            AuditEntry(
                actor_id=None,
                action="restore.credentials_revoked",
                target=f"sessions={sessions} api_keys={keys} device_tokens={devices}",
                at=now,
            )
        )
    )
    write_notice(
        connection,
        replace(
            notice or RestoreNoticeData(now.isoformat(), None, 0, 0),
            sessions=sessions,
            api_keys=keys,
        ),
        keep_existing=keep_notice,  # a notice nobody has seen yet is not replaced by a later one
    )
    value = counter.bump(connection, at_least=counter_at_least) if counter else None  # + the file
    return sessions, keys, value


def revoke_if_behind(
    connection: sa.Connection, counter: IdentityCounter, *, now: datetime
) -> tuple[int, int] | None:
    """The file of /data ahead of the database means the database was put back from an older
    state: every session and API key is revoked and the notice written, in the caller's
    transaction. Returns `(sessions, api_keys)` when it acted. Every write of identity runs this
    first (`SqlIdentityStore._changing`): a command that revokes something on a copied database,
    or a password rehashed at login, cannot bring the database level with the file unnoticed."""
    on_file = counter.file_value()
    if on_file is None or not (on_file == DAMAGED or on_file > counter.db_value(connection)):
        return None
    sessions, keys, _ = revoke_all_credentials(
        connection, now=now, counter=counter, counter_at_least=max(on_file, 0)
    )
    return sessions, keys


_LOCKED_RETRIES = 4


def reconcile_identity_counter(
    engine: Engine, counter: IdentityCounter, *, now: datetime
) -> tuple[int, int] | None:
    """At start, before any authenticated request. Returns `(sessions, api_keys)` when it revoked
    (see `revoke_if_behind`). Otherwise the file follows the database (a missing file is created).
    A database not migrated yet ("no such table") has nothing to compare; any other database
    error (a lock held by a shell, say) is retried and then stops the start: it is never skipped."""
    for attempt in range(_LOCKED_RETRIES + 1):
        try:
            with write_transaction(engine) as connection:
                acted = revoke_if_behind(connection, counter, now=now)
                value = counter.db_value(connection)
            break
        except sa.exc.OperationalError as error:
            if "no such table" in str(error.orig):
                return None
            if attempt == _LOCKED_RETRIES:
                raise
            time.sleep(0.5 * (attempt + 1))
    if acted is None:
        if counter.file_value() is None:
            counter.publish(value)
        else:
            counter.settle(value)
    else:
        counter.publish(value)  # the revocation committed: the file follows
    return acted


def audit_insert(entry: AuditEntry) -> sa.Insert:
    """The audit line as an INSERT: a caller with a transaction of its own writes it in there, so
    the action and its trace commit or fail together (EF-USR-016)."""
    return sa.insert(identity.audit).values(
        id=new_ulid(),
        actor_id=live_actor(entry.actor_id),  # a user deleted since: a fresh token, never her id
        action=entry.action,
        target=entry.target,
        at=entry.at,
        session_id=entry.session_id,
        auth_time=entry.auth_time,
    )


def _passkey_of(row: Any) -> PasskeyRecord:
    return PasskeyRecord(
        id=row.id,
        user_id=row.user_id,
        credential_id=bytes(row.credential_id),
        public_key=bytes(row.public_key),
        sign_count=row.sign_count,
        transports=tuple(row.transports or ()),
        aaguid=row.aaguid,
        name=row.name,
        created_at=row.created_at,
        rp_id=row.rp_id,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
    )


def _selection_documents(found: list[Any]) -> list[Any]:
    """The query of a saved selection is a document of its own in the export, not a text in a text;
    one that is not valid JSON (the table checks it is) would be kept as it is."""
    for item in found:
        text = item.pop("query_json")
        try:
            item["query"] = json.loads(text)
        except ValueError:
            item["query"] = text
    return found


def _words_of(raw: object) -> tuple[str, ...]:
    """The words stored for a profile: text only (the column is JSON, whatever was written)."""
    if not isinstance(raw, list):
        return ()
    return tuple(w for w in raw if isinstance(w, str))


def _require_admin_caller(conn: sa.Connection, actor_id: str | None) -> None:
    """The caller is still an admin, read under the lock that writes (no demotion slips in)."""
    if actor_id is None:  # the host: nobody to re-check
        return
    role = conn.execute(sa.select(_user.c.role).where(_user.c.id == actor_id)).scalar()
    if role != "admin":
        raise ProfileError("not_allowed")


def _admin_count(conn: sa.Connection) -> int:
    return int(conn.execute(sa.select(sa.func.count()).where(_user.c.role == "admin")).scalar_one())


class _NoLiveKeyError(Exception):
    pass


def child_kavita_accounts(engine: Engine) -> Sequence[ChildKavitaAccount]:
    """The children and the account each declared, for the audit of Kavita (read only)."""
    return SqlIdentityStore(engine).child_kavita_accounts()


class SqlIdentityStore:
    def __init__(self, engine: Engine, counter: IdentityCounter | None = None) -> None:
        self._engine = engine
        self._counter = counter

    @contextmanager
    def _changing(self, *, immediate: bool = False) -> Iterator[sa.Connection]:
        """A transaction that revokes a credential or changes a password: it also adds one to the
        identity counter (in the database, same transaction; the file is written first, see
        `IdentityCounter.bump`). A database found behind the file is revoked before the change."""
        engine = (
            self._engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
            if immediate
            else self._engine
        )
        value: int | None = None
        with write_transaction(engine) as conn:
            if self._counter is not None:
                revoke_if_behind(conn, self._counter, now=datetime.now(UTC))
            yield conn
            if self._counter is not None:
                value = self._counter.bump(conn)
        if self._counter is not None and value is not None:
            self._counter.publish(value)  # committed

    def restore_notice_active(self) -> bool:
        with self._engine.connect() as conn:
            return notice_active(conn)

    def password_login_suspended(self) -> bool:
        """A restore warning is up and the live passwords were not carried over."""
        with self._engine.connect() as conn:
            notice = read_notice(conn)
        return notice is not None and not notice.passwords_carried

    # --- users -------------------------------------------------------------------------------

    def _one_user(self, where: sa.ColumnElement[bool]) -> UserRecord | None:
        with self._engine.connect() as conn:
            row = conn.execute(sa.select(*_USER_COLUMNS).where(where)).first()
        return _user_of(row) if row else None

    def user_by_name(self, username: str) -> UserRecord | None:
        return self._one_user(_user.c.username == username)  # NOCASE collation

    def user_by_id(self, user_id: str) -> UserRecord | None:
        return self._one_user(_user.c.id == user_id)

    def oidc_user(self, issuer: str, sub: str) -> UserRecord | None:
        """The account the person `sub` of `issuer` is linked to (None: nobody, never created)."""
        query = (
            sa.select(*_USER_COLUMNS)
            .join(_oidc, _oidc.c.user_id == _user.c.id)
            .where(_oidc.c.issuer == issuer, _oidc.c.sub == sub)
        )
        with self._engine.connect() as conn:
            row = conn.execute(query).first()
        return None if row is None else _user_of(row)

    def oidc_identity_of(self, user_id: str, issuer: str) -> OidcIdentityRecord | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                sa.select(_oidc).where(_oidc.c.user_id == user_id, _oidc.c.issuer == issuer)
            ).first()
        return None if row is None else _oidc_of(row)

    def oidc_identities_of(self, user_id: str) -> list[OidcIdentityView]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                sa.select(_oidc.c.issuer, _oidc.c.linked_at)
                .where(_oidc.c.user_id == user_id)
                .order_by(_oidc.c.linked_at)
            ).all()
            actor = conn.execute(
                sa.select(identity.audit.c.actor_id)
                .where(identity.audit.c.action == "oidc.linked", identity.audit.c.target == user_id)
                .order_by(identity.audit.c.at.desc(), identity.audit.c.id.desc())
                .limit(1)
            ).first()
        by_other = None if actor is None else actor[0] != user_id
        return [OidcIdentityView(r.issuer, r.linked_at, by_other) for r in rows]

    def link_oidc_identity(
        self,
        *,
        user_id: str,
        issuer: str,
        sub: str,
        now: datetime,
        audit: AuditEntry,
        admin_actor: str | None = None,
    ) -> OidcLink:
        """One transaction under the write lock: the role is read where the row is written, so an
        account turned into a child profile meanwhile is refused, and two links of one person
        cannot both be made."""
        engine = self._engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
        with write_transaction(engine) as conn:
            role = conn.execute(sa.select(_user.c.role).where(_user.c.id == user_id)).scalar()
            if role is None:
                return OidcLink.NO_ACCOUNT
            if role == "child":
                return OidcLink.CHILD
            if admin_actor is not None and role == "admin" and user_id != admin_actor:
                return OidcLink.ADMIN_TARGET  # an admin never takes another admin's account
            owner = conn.execute(
                sa.select(_oidc.c.user_id).where(_oidc.c.issuer == issuer, _oidc.c.sub == sub)
            ).scalar()
            if owner is not None:
                return OidcLink.UNCHANGED if owner == user_id else OidcLink.SUBJECT_TAKEN
            held = conn.execute(
                sa.select(_oidc.c.id).where(_oidc.c.user_id == user_id, _oidc.c.issuer == issuer)
            ).first()
            if held is not None:
                return OidcLink.ACCOUNT_HAS_ANOTHER
            conn.execute(
                sa.insert(_oidc).values(
                    id=new_ulid(), user_id=user_id, issuer=issuer, sub=sub, linked_at=now
                )
            )
            conn.execute(self._audit_insert(audit))
            if admin_actor is not None and admin_actor != user_id:
                _tell(conn, user_id, "identity_linked_by_admin", now)  # M5 L04 (#362 MIN-B)
        return OidcLink.LINKED

    def unlink_oidc_identity(
        self,
        *,
        user_id: str,
        issuer: str,
        now: datetime,
        audit: AuditEntry,
        by_user_id: str,
    ) -> OidcUnlink:
        """One transaction under the write lock: the rule (an admin unlinks her own account or a
        non-admin's, never another admin's), the link, the sessions the provider opened for this
        account, the audit line and the notice to the holder. A session is the provider's when what
        proved it last is the provider (`session.proof`), whatever the audit still holds."""
        engine = self._engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
        with write_transaction(engine) as conn:
            role = conn.execute(sa.select(_user.c.role).where(_user.c.id == user_id)).scalar()
            if role is None:
                return OidcUnlink.NO_ACCOUNT
            if role == "admin" and user_id != by_user_id:
                return OidcUnlink.ADMIN_TARGET
            gone = conn.execute(
                sa.delete(_oidc).where(_oidc.c.user_id == user_id, _oidc.c.issuer == issuer)
            ).rowcount
            if not gone:
                return OidcUnlink.NOT_LINKED
            conn.execute(
                sa.update(_session)
                .where(
                    _session.c.user_id == user_id,
                    _session.c.revoked_at.is_(None),
                    _session.c.proof == "provider",
                )
                .values(revoked_at=now)
            )
            conn.execute(self._audit_insert(audit))
            # always told, the holder's own unlink included: a stolen fresh session could do it
            by_other = by_user_id != user_id
            _tell(
                conn,
                user_id,
                "identity_unlinked_by_admin" if by_other else "identity_unlinked",
                now,
            )
        return OidcUnlink.UNLINKED

    def oidc_last_unlink(self, user_id: str) -> OidcLastUnlink | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                sa.select(identity.audit.c.actor_id, identity.audit.c.at)
                .where(
                    identity.audit.c.action == "oidc.unlinked", identity.audit.c.target == user_id
                )
                .order_by(identity.audit.c.at.desc(), identity.audit.c.id.desc())
                .limit(1)
            ).first()
        return None if row is None else OidcLastUnlink(row.at, row.actor_id != user_id)

    def session_is_live(self, session_id: str, *, now: datetime) -> bool:
        with self._engine.connect() as conn:
            row = conn.execute(
                sa.select(_session.c.id).where(
                    _session.c.id == session_id,
                    _session.c.revoked_at.is_(None),
                    _session.c.absolute_expiry > now,
                )
            ).first()
        return row is not None

    def admins(self) -> Sequence[UserRecord]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                sa.select(*_USER_COLUMNS).where(_user.c.role == "admin").order_by(_user.c.id)
            ).all()
        return [_user_of(row) for row in rows]

    def has_role(self, role: str) -> bool:
        with self._engine.connect() as conn:
            return (
                conn.execute(sa.select(_user.c.id).where(_user.c.role == role)).first() is not None
            )

    def insert_user(
        self,
        *,
        id: str,
        username: str,
        role: str,
        password_hash: str,
        now: datetime,
        max_age_rating: int | None = None,
        only_if_no_admin: bool = False,
        locale: str = DEFAULT_LANGUAGE,
    ) -> bool:
        """A child never has a NULL ceiling (NULL is not "all ages"): without one, the strictest
        (0) is laid down, whoever calls. `only_if_no_admin` is the first account: the check and the
        insert share one write lock, so two requests at once make one administrator, never two
        (False: one exists, nothing was written). `locale` is the language of the interface of the
        new account (ENF-I18N-001): the instance's, unless the caller says otherwise."""
        if role == "child" and max_age_rating is None:
            max_age_rating = 0
        with write_transaction(self._engine) as conn:
            if (
                only_if_no_admin
                and conn.execute(sa.select(_user.c.id).where(_user.c.role == "admin")).first()
            ):
                return False
            conn.execute(
                sa.insert(_user).values(
                    id=id,
                    username=username,
                    role=role,
                    can_rate=role == "admin",
                    password_hash=password_hash,
                    created_at=now,
                    max_age_rating=max_age_rating,
                    locale=locale,
                )
            )
        return True

    def delete_user(
        self, user_id: str, *, keep_one_admin: bool = False, actor_id: str | None = None
    ) -> str | None:
        """Delete the account and keep its traces under one pseudonym (EF-USR-013, ENF-OPS-009).

        In one transaction the user row goes (its sessions, keys and passkeys with it) and every
        place that named it by id (`audit.actor_id` and `target`) takes the same
        random token `deleted:<hex>`: the entries are not removed and keep their date, their
        action and their order, and one person's entries stay linked to each other without
        naming anyone. (`event` is append-only and holds the id only 90 days, an opaque ULID whose
        user is gone.) The audit has no hash chain; if one is added, the pseudonym replaces the
        id outside the hashed fields. Returns the pseudonym, or None if there was no such user.
        """
        pseudonym = f"deleted:{secrets.token_hex(8)}"
        with self._changing(immediate=keep_one_admin) as conn:
            if keep_one_admin:
                _require_admin_caller(
                    conn, actor_id
                )  # decided here, in the transaction that deletes (no race)
                role = conn.execute(sa.select(_user.c.role).where(_user.c.id == user_id)).scalar()
                if role == "admin" and _admin_count(conn) <= 1:
                    raise ProfileError("last_admin")
            gone = conn.execute(sa.delete(_user).where(_user.c.id == user_id)).rowcount
            if not gone:
                return None
            audit = identity.audit
            conn.execute(
                sa.update(audit).where(audit.c.actor_id == user_id).values(actor_id=pseudonym)
            )
            # whatever the form of the target (`<id>`, `<id>|<what>`, `user=<id> session=<id>`):
            # a ULID is confused with nothing, so the id is replaced wherever it stands
            conn.execute(
                sa.update(audit)
                .where(sa.func.instr(audit.c.target, user_id) > 0)
                .values(target=sa.func.replace(audit.c.target, user_id, pseudonym))
            )
            keys = identity.idempotency_key  # 24 hours of replayable answers: not a trace to keep
            conn.execute(sa.delete(keys).where(keys.c.actor_id == user_id))
            self._unname(conn, user_id, pseudonym)
        return pseudonym

    @staticmethod
    def _unname(conn: sa.Connection, user_id: str, pseudonym: str) -> None:
        """What the foreign keys do not reach: the columns that name a user without being one
        (EF-USR-013: after a deletion no row outside the audit carries the id).

        - the decision of an admin on a request keeps the pseudonym (who decided stays one
          person, not a name);
        - a ticket of a download or a follow request stays for the admin (its outcome still
          matters) but belongs to nobody. Its visibility is NOT changed: a `private` ticket stays
          `private` with no owner, so the admin still sees it masked and unmasking stays the
          reserved, audited action it is (`request.unmask`); the household never sees it;
        - the waiver of a lost keyring (`tombstone_lost_kid`) and the pause of the queue
          (`app_setting`) name the admin who made them: the token replaces the id; so does the
          payload of a queued digest that cites her as the owner of an item;
        - the events that name her, as the actor or anywhere in the payload, are erased (the
          table is append-only for UPDATE, its DELETE is the retention's), and the removals that
          this cannot tell are told by cutting every `?since=` token (L11).
        """
        request = identity.request
        conn.execute(
            sa.update(request).where(request.c.decided_by == user_id).values(decided_by=pseudonym)
        )
        for table in (acquisition.download_request, acquisition.follow_request):
            conn.execute(
                sa.update(table)
                .where(table.c.requester_user_id == user_id)
                .values(requester_user_id=None)
            )
        lost = coherence.tombstone_lost_kid
        conn.execute(sa.update(lost).where(lost.c.actor_id == user_id).values(actor_id=pseudonym))
        for document, column in (("app_setting", "value"), ("notification_digest", "payload")):
            conn.execute(  # the text of the document, so that the JSON stays valid
                sa.text(
                    f"UPDATE {document} SET {column} = replace({column}, :id, :token) "  # noqa: S608
                    f"WHERE instr({column}, :id) > 0"
                ),
                {"id": user_id, "token": pseudonym},
            )
        event = platform.event
        mentioned = sa.or_(
            event.c.actor_id == user_id,
            sa.func.instr(sa.cast(event.c.payload, sa.String), user_id) > 0,
        )
        if conn.execute(sa.delete(event).where(mentioned)).rowcount:
            invalidate_tokens(conn)

    def export_rows(self, user_id: str, *, limit: int) -> dict[str, Any] | None:
        """Everything that is hers and that the export holds, as rows of plain values (EF-USR-013).

        Chosen column by column, so that what proves or opens something is never read: no password
        hash, no session token or secret, no key hash, no passkey material. The titles are not
        read either: a Work is named by its identifier, so a child's export cannot carry a title
        that she may not see. Each list stops at `limit` rows and the sections that were cut are
        named in `truncated` (years of reading positions are tens of thousands of rows)."""
        truncated: list[str] = []

        def rows(
            conn: sa.Connection, section: str, table: sa.Table, where: Any, *names: str
        ) -> list[Any]:
            columns = [table.c[name] for name in names]
            found = conn.execute(
                sa.select(*columns).where(where).order_by(columns[0]).limit(limit + 1)
            ).all()
            if len(found) > limit:
                truncated.append(section)
                found = found[:limit]
            return [dict(zip(names, row, strict=True)) for row in found]

        with self._engine.connect() as conn:
            user = conn.execute(
                sa.select(
                    _user.c.created_at, _user.c.locale, _user.c.timezone, _user.c.title_lang_pref,
                    _user.c.theme, _user.c.color_scheme, _user.c.notify_mode, _user.c.quiet_start,
                    _user.c.quiet_end, _user.c.kavita_username,
                ).where(_user.c.id == user_id)
            ).first()  # fmt: skip
            if user is None:
                return None
            policy, state = identity.profile_source_policy, identity.user_state
            request, digest = identity.request, identity.notification_digest
            audit, positions = identity.audit, reading.reading_position
            conflict = reading.reading_conflict
            setting = reading.reader_setting
            follow, download = acquisition.follow_request, acquisition.download_request
            token, account = identity.device_token, identity.destination_account
            notify, listing = identity.notify_destination, identity.request_list_import
            collection, item = catalog.collection, catalog.collection_item
            saved = catalog.saved_selection
            marker, hint = acquisition.read_marker, acquisition.tracker_hint
            src_account, backup = acquisition.source_account, acquisition.tachibk_import
            # a key issued FOR her (a device token), or one of hers that is for nobody else: the
            # keys that an admin issued for a child belong to the child's export, not the admin's
            own_keys = sa.or_(
                _key.c.subject_user_id == user_id,
                sa.and_(_key.c.subject_user_id.is_(None), _key.c.user_id == user_id),
            )
            return {
                "account": dict(user._mapping),
                "source_policies": rows(
                    conn, "source_policies", policy, policy.c.user_id == user_id,
                    "source_key", "policy", "updated_at",
                ),
                "user_state": rows(
                    conn, "user_state", state, state.c.user_id == user_id,
                    "work_id", "followed", "favorite", "read_at", "stamp",
                ),
                "requests": rows(
                    conn, "requests", request, request.c.requester_user_id == user_id,
                    "id", "target_kind", "target_value", "state", "reject_reason", "visibility",
                    "work_id", "edition_id", "decided_at", "arrived_at", "created_at",
                    "updated_at",
                ),
                "follow_requests": rows(
                    conn, "follow_requests", follow, follow.c.requester_user_id == user_id,
                    "id", "source_key", "remote_id", "state", "visibility", "created_at",
                    "updated_at",
                ),
                "download_requests": rows(
                    conn, "download_requests", download, download.c.requester_user_id == user_id,
                    "id", "target_kind", "state", "visibility", "requested_at", "updated_at",
                ),
                "notification_digests": rows(  # when one is due; what it says is not a title
                    conn, "notification_digests", digest, digest.c.user_id == user_id, "due_at"
                ),
                "reading_positions": rows(
                    conn, "reading_positions", positions, positions.c.user_id == user_id,
                    "id", "carrier_type", "carrier_id", "content_hash", "locator", "percent",
                    "client_ts", "server_ts", "device_id", "source", "read_units", "undone_units",
                ),
                "reading_conflicts": rows(
                    conn, "reading_conflicts", conflict, conflict.c.user_id == user_id,
                    "id", "carrier_type", "carrier_id", "winner_position_id",
                    "loser_position_id", "choice", "created_at", "resolved_at",
                ),
                "reader_settings": rows(  # M5 L13: her choices of the reader, place by place
                    conn, "reader_settings", setting, setting.c.user_id == user_id,
                    "id", "scope", "device_id", "kind", "key", "value", "updated_at",
                ),
                # M5 L21: her stored queries (a name and the closed grammar; no Work, no result)
                "saved_selections": _selection_documents(
                    rows(
                        conn, "saved_selections", saved, saved.c.owner_user_id == user_id,
                        "id", "name", "query_json", "created_at", "updated_at",
                    )
                ),
                "sessions": rows(
                    conn, "sessions", _session, _session.c.user_id == user_id,
                    "id", "created_at", "last_seen_at", "auth_time", "absolute_expiry",
                    "user_agent_label", "ip", "revoked_at",
                ),
                "api_keys": rows(
                    conn, "api_keys", _key, own_keys,
                    "id", "name", "prefix", "scopes", "read_only", "created_at", "expires_at",
                    "last_used_at", "revoked_at",
                ),
                "passkeys": rows(
                    conn, "passkeys", _passkey, _passkey.c.user_id == user_id,
                    "id", "name", "created_at", "last_used_at", "revoked_at",
                ),
                # what M4 added (J-FLUX-1). Never a secret: no digest of a token, no sealed column,
                # no fingerprint; a notice destination is told only as present.
                "device_tokens": rows(
                    conn, "device_tokens", token, token.c.subject_user_id == user_id,
                    "id", "public_id", "name", "expires_at", "last_used_at", "revoked_at",
                    "created_at",
                ),
                # M5 L02: the devices are data of the profile; their tokens stay as above
                "devices": rows(
                    conn, "devices", _registry, _registry.c.subject_user_id == user_id,
                    "id", "label", "kind", "created_at", "last_seen_at", "revoked_at",
                ),
                "collections": rows(
                    conn, "collections", collection, collection.c.owner_id == user_id,
                    "id", "kind", "name", "source", "public_approved_at", "created_at",
                ),
                "collection_items": rows(
                    conn, "collection_items", item,
                    item.c.collection_id.in_(
                        sa.select(collection.c.id).where(collection.c.owner_id == user_id)
                    ),
                    "id", "collection_id", "position", "work_id", "number", "added_at",
                ),
                "destination_accounts": rows(
                    conn, "destination_accounts", account, account.c.user_id == user_id,
                    "id", "shelf_destination_id", "remote_user", "verified_at", "revoked_at",
                    "created_at",
                ),
                "notify_destinations": rows(  # present or not: where it goes is a secret
                    conn, "notify_destinations", notify, notify.c.user_id == user_id,
                    "id", "created_at", "updated_at",
                ),
                "read_markers": rows(
                    conn, "read_markers", marker, marker.c.user_id == user_id,
                    "id", "pending_item_id", "chapter_ref", "number", "read", "last_page",
                    "created_at",
                ),
                "tracker_hints": rows(
                    conn, "tracker_hints", hint, hint.c.user_id == user_id,
                    "id", "pending_item_id", "tracker", "remote_id", "last_chapter", "created_at",
                ),
                # M6 L13: the trackers she linked — the plugin's name and when, her accord to
                # the push; never the token, its envelope or its fingerprint
                "tracker_links": rows(
                    conn, "tracker_links", _tracker_link, _tracker_link.c.user_id == user_id,
                    "id", "plugin_key", "linked_at", "push_enabled", "created_at",
                ),
                "request_list_imports": rows(
                    conn, "request_list_imports", listing, listing.c.user_id == user_id,
                    "id", "name", "collection_id", "created_at",
                ),
                "source_accounts": rows(  # which service she signed in to, never the session
                    conn, "source_accounts", src_account, src_account.c.user_id == user_id,
                    "id", "plugin_id", "kind", "auth_mode", "auth_kind", "session_expires_at",
                    "created_at",
                ),
                "tachibk_imports": rows(  # that a backup was read, not what it held
                    conn, "tachibk_imports", backup, backup.c.user_id == user_id,
                    "id", "schema_version", "state", "created_at", "applied_at",
                ),
                "audit": rows(
                    conn, "audit", audit, audit.c.actor_id == user_id, "at", "action", "target"
                ),
                "truncated": truncated,
            }  # fmt: skip

    # --- household profiles (M3 L05, EF-USR-001, EF-USR-005) ---------------------------------

    @staticmethod
    def _profile_of(row: Any) -> ProfileRecord:
        return ProfileRecord(
            id=row.id,
            username=row.username,
            role=row.role,
            max_age_rating=row.max_age_rating,
            can_rate=bool(row.can_rate),
            visibility=row.visibility,
            hide_unrated_remote=row.hide_unrated_remote is not False,  # the safe side
            subject_filter=_words_of(row.subject_filter),
            language=row.locale,
        )

    def profiles(self) -> Sequence[ProfileRecord]:
        columns = (_user.c.id, _user.c.username, _user.c.role, _user.c.max_age_rating,
                   _user.c.can_rate, _user.c.visibility, _user.c.hide_unrated_remote,
                   _user.c.subject_filter, _user.c.locale)  # fmt: skip
        with self._engine.connect() as conn:
            rows = conn.execute(sa.select(*columns).order_by(_user.c.created_at, _user.c.id)).all()
        return [self._profile_of(row) for row in rows]

    def profile(self, user_id: str) -> ProfileRecord | None:
        return next((p for p in self.profiles() if p.id == user_id), None)

    def create_profile(
        self, *, id: str, username: str, role: str, password_hash: str,
        max_age_rating: int | None, can_rate: bool, now: datetime, max_admins: int,
        actor_id: str | None = None,
    ) -> None:  # fmt: skip
        with self._changing(immediate=True) as conn:
            _require_admin_caller(conn, actor_id)
            taken = conn.execute(sa.select(_user.c.id).where(_user.c.username == username)).first()
            if taken is not None:  # NOCASE: "Mum" and "mum" are one name
                raise ProfileError("username_taken")
            if role == "admin" and _admin_count(conn) >= max_admins:
                raise ProfileError("too_many_admins")
            conn.execute(
                sa.insert(_user).values(
                    id=id,
                    username=username,
                    role=role,
                    can_rate=can_rate,
                    max_age_rating=max_age_rating,
                    password_hash=password_hash,
                    created_at=now,
                )
            )

    def update_profile(
        self, user_id: str, *, expected_role: str, expected_max_age_rating: int | None,
        expected_can_rate: bool, role: str, max_age_rating: int | None, can_rate: bool,
        max_admins: int, now: datetime, actor_id: str | None = None,
        revoked_audit: Callable[[str], AuditEntry] | None = None,
    ) -> ProfileRecord:  # fmt: skip
        with self._changing(immediate=True) as conn:
            _require_admin_caller(conn, actor_id)
            row = conn.execute(
                sa.select(_user.c.role, _user.c.max_age_rating, _user.c.can_rate).where(
                    _user.c.id == user_id
                )
            ).first()
            if row is None:
                raise ProfileError("not_found")
            current = row.role
            if (current, row.max_age_rating, bool(row.can_rate)) != (
                expected_role,
                expected_max_age_rating,
                expected_can_rate,
            ):  # a write made since it was read: the last one never wins silently
                raise ProfileError("changed_meanwhile")
            admins = _admin_count(conn)
            if current == "admin" and role != "admin" and admins <= 1:
                raise ProfileError("last_admin")
            if current != "admin" and role == "admin" and admins >= max_admins:
                raise ProfileError("too_many_admins")
            conn.execute(
                sa.update(_user)
                .where(_user.c.id == user_id)
                .values(role=role, max_age_rating=max_age_rating, can_rate=can_rate)
            )
            if current != role:  # a changed role starts again: no session or key of the old one
                policies = identity.profile_source_policy  # nor a policy of the old one: D14 again
                conn.execute(sa.delete(policies).where(policies.c.user_id == user_id))
                conn.execute(  # nor the family search of the old role: back to hide, no words
                    sa.update(_user)
                    .where(_user.c.id == user_id)
                    .values(hide_unrated_remote=True, subject_filter=[])
                )
                # the admin's word for a child was said for the role she had: a new role needs a
                # new word (a demoted adult, or a child who was a member in between, keeps none)
                lapsed = conn.execute(
                    sa.delete(_tracker_allowance).where(_tracker_allowance.c.user_id == user_id)
                ).rowcount
                if lapsed:
                    conn.execute(
                        audit_insert(
                            AuditEntry(
                                actor_id=actor_id,
                                action="tracker.allowance_cleared_role_change",
                                target=user_id,
                                at=now,
                            )
                        )
                    )
                if role == "child":  # a child is never linked to a provider (M5 L03)
                    gone = conn.execute(sa.delete(_oidc).where(_oidc.c.user_id == user_id)).rowcount
                    if gone:
                        conn.execute(
                            audit_insert(
                                AuditEntry(
                                    actor_id=actor_id,
                                    action="oidc.unlinked_role_change",
                                    target=user_id,
                                    at=now,
                                )
                            )
                        )
                    # nor to a reading tracker (M6 L13): the link — the sealed token with it —
                    # and its push leave with the role that made them
                    gone = conn.execute(
                        sa.delete(_tracker_link).where(_tracker_link.c.user_id == user_id)
                    ).rowcount
                    if gone:
                        conn.execute(
                            audit_insert(
                                AuditEntry(
                                    actor_id=actor_id,
                                    action="tracker.unlinked_role_change",
                                    target=user_id,
                                    at=now,
                                )
                            )
                        )
                if role != "child":  # only a child is audited by her Kavita account (M3 L10)
                    conn.execute(
                        sa.update(_user).where(_user.c.id == user_id).values(kavita_username=None)
                    )
                conn.execute(
                    sa.update(_session)
                    .where(_session.c.user_id == user_id, _session.c.revoked_at.is_(None))
                    .values(revoked_at=now)
                )
                conn.execute(
                    sa.update(_key)
                    .where(_key.c.user_id == user_id, _key.c.revoked_at.is_(None))
                    .values(revoked_at=now)
                )
                # nor the Kavita keys of the old one: a key was pasted for a role, in the same
                # transaction, one audit line each (EF-USR-012)
                erase_accounts(conn, user_id, now=now, entry=revoked_audit)
                closed = conn.execute(  # an e-reader of the old role: same rule, same transaction
                    sa.update(_device)
                    .where(_device.c.subject_user_id == user_id, _device.c.revoked_at.is_(None))
                    .values(revoked_at=now)
                ).rowcount
                _retire_devices(conn, now, user_id)
                if closed:
                    conn.execute(
                        audit_insert(
                            AuditEntry(
                                actor_id=actor_id,
                                action="device_token.revoked_role_change",
                                target=f"{user_id} device_tokens={closed}",
                                at=now,
                            )
                        )
                    )
            written = conn.execute(
                sa.select(_user.c.id, _user.c.username, _user.c.role, _user.c.max_age_rating,
                          _user.c.can_rate, _user.c.visibility, _user.c.hide_unrated_remote,
                          _user.c.subject_filter, _user.c.locale).where(_user.c.id == user_id)
            ).one()  # fmt: skip
            return self._profile_of(written)  # what this transaction wrote, never a later read

    def source_family(self, source_key: str) -> bool:
        config = acquisition.source_config
        with self._engine.connect() as conn:
            row = conn.execute(
                sa.select(config.c.family_safe).where(config.c.plugin_id == source_key)
            ).first()
        return bool(row[0]) if row else False  # a source nobody configured is not a family one

    def set_source_policy(
        self, user_id: str, source_key: str, policy: str, *, now: datetime,
        actor_id: str | None = None,
    ) -> SourcePolicyRecord:  # fmt: skip
        """The role and the family mark are read under the lock that writes the row: the rule of
        a child (nothing but "forbidden" off a family source) holds at the moment of writing."""
        table = identity.profile_source_policy
        config = acquisition.source_config
        with self._changing(immediate=True) as conn:
            _require_admin_caller(conn, actor_id)
            role = conn.execute(sa.select(_user.c.role).where(_user.c.id == user_id)).scalar()
            if role is None:
                raise ProfileError("not_found")
            family = conn.execute(
                sa.select(config.c.family_safe).where(config.c.plugin_id == source_key)
            ).scalar()
            check_source_policy(role, policy, family=bool(family))
            conn.execute(
                sa.delete(table).where(table.c.user_id == user_id, table.c.source_key == source_key)
            )
            conn.execute(
                sa.insert(table).values(
                    user_id=user_id, source_key=source_key, policy=policy, updated_at=now
                )
            )
            return SourcePolicyRecord(
                source_key=source_key,
                policy=policy,
                effective=effective_source_policy(role, policy, family=bool(family)),
            )  # the row written, read from this transaction

    def visibility_state(self, user_id: str) -> tuple[str, str | None] | None:
        """`(role, stored visibility)` of a profile; None: no such profile."""
        with self._engine.connect() as conn:
            row = conn.execute(
                sa.select(_user.c.role, _user.c.visibility).where(_user.c.id == user_id)
            ).first()
        return None if row is None else (row[0], row[1])

    def set_visibility(
        self,
        user_id: str,
        visibility: object,
        *,
        actor_id: str | None = None,
        by_admin: bool = False,
        audit: Callable[[str, str], AuditEntry | None] | None = None,
    ) -> tuple[str, str]:
        """Store the choice of a profile: `(visibility that held, visibility that holds)`. The role
        is read under the lock that writes, so a child just demoted or promoted meets the rule of
        her role now (`ProfileError`: `invalid_visibility`, `child_visibility_household`).
        `by_admin`: the caller is an admin, re-read under the same lock (`not_allowed`)."""
        immediate = self._engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
        with immediate.begin() as conn:
            if by_admin:
                _require_admin_caller(conn, actor_id)
            row = conn.execute(
                sa.select(_user.c.role, _user.c.visibility).where(_user.c.id == user_id)
            ).first()
            if row is None:
                raise ProfileError("not_found")
            before = effective_visibility(row.role, row.visibility)
            chosen = check_visibility(row.role, visibility)
            conn.execute(sa.update(_user).where(_user.c.id == user_id).values(visibility=chosen))
            after = effective_visibility(row.role, chosen)
            entry = None if audit is None else audit(before, after)
            if entry is not None:  # the change and its trace stand or fall together
                conn.execute(self._audit_insert(entry))
        return before, after

    def set_language(
        self, user_id: str, language: str, *, actor_id: str | None = None,
        audit: Callable[[str | None, str], AuditEntry | None] | None = None,
    ) -> tuple[str | None, str]:  # fmt: skip
        """The language of a child profile and its audit entry stand or fall together; the admin
        caller and the role of the profile are read under the lock that writes."""
        immediate = self._engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
        with immediate.begin() as conn:
            _require_admin_caller(conn, actor_id)
            row = conn.execute(
                sa.select(_user.c.role, _user.c.locale).where(_user.c.id == user_id)
            ).first()
            if row is None:
                raise ProfileError("not_found")
            if row.role != "child":  # an adult chooses their own, on the account page
                raise ProfileError("language_only_for_child")
            if row.locale == language:
                return row.locale, language
            conn.execute(sa.update(_user).where(_user.c.id == user_id).values(locale=language))
            entry = None if audit is None else audit(row.locale, language)
            if entry is not None:
                conn.execute(self._audit_insert(entry))
        return row.locale, language

    def set_family_search(
        self, user_id: str, hide_unrated_remote: bool, subject_filter: tuple[str, ...], *,
        actor_id: str | None = None,
        audit: Callable[[ProfileRecord, ProfileRecord], AuditEntry | None] | None = None,
    ) -> tuple[ProfileRecord, ProfileRecord]:  # fmt: skip
        """The change and its audit entry stand or fall together; the admin caller is re-read
        under the lock that writes."""
        columns = (_user.c.id, _user.c.username, _user.c.role, _user.c.max_age_rating,
                   _user.c.can_rate, _user.c.visibility, _user.c.hide_unrated_remote,
                   _user.c.subject_filter, _user.c.locale)  # fmt: skip
        immediate = self._engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
        with immediate.begin() as conn:
            _require_admin_caller(conn, actor_id)
            row = conn.execute(sa.select(*columns).where(_user.c.id == user_id)).first()
            if row is None:
                raise ProfileError("not_found")
            if row.role != "child":  # only a child has a family search: nothing is left to wake up
                raise ProfileError("not_a_child")
            before = self._profile_of(row)
            conn.execute(
                sa.update(_user)
                .where(_user.c.id == user_id)
                .values(
                    hide_unrated_remote=hide_unrated_remote, subject_filter=list(subject_filter)
                )
            )
            after = self._profile_of(
                conn.execute(sa.select(*columns).where(_user.c.id == user_id)).one()
            )
            entry = None if audit is None else audit(before, after)
            if entry is not None:
                conn.execute(self._audit_insert(entry))
        return before, after

    def set_kavita_username(
        self, user_id: str, name: str | None, *, actor_id: str | None = None,
        audit: Callable[[bool, bool], AuditEntry | None] | None = None,
        now: datetime | None = None,
        revoked_audit: Callable[[str], AuditEntry] | None = None,
    ) -> tuple[bool, bool]:  # fmt: skip
        """Name (or clear) the Kavita account of a child: `(was mapped, is mapped)`.

        A key sealed for the account that was declared opens that account and no other: when the
        name changes, the child's keys are revoked in the same transaction (EF-USR-012).

        The caller is re-read as an admin under the lock that writes, the role of the profile is
        read there too, and no other profile may hold the same name (Kavita does not tell "Lea"
        from "lea"). The change and its audit entry stand or fall together; naming what is
        already named writes nothing."""
        immediate = self._engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
        with immediate.begin() as conn:
            _require_admin_caller(conn, actor_id)
            row = conn.execute(
                sa.select(_user.c.role, _user.c.kavita_username).where(_user.c.id == user_id)
            ).first()
            if row is None:
                raise ProfileError("not_found")
            if row.role != "child":  # the audit is of children: an adult has nothing to compare
                raise ProfileError("not_a_child")
            was = row.kavita_username is not None
            if row.kavita_username == name:
                return was, was
            same = (
                row.kavita_username is not None
                and name is not None
                and same_kavita_username(row.kavita_username, name)
            )  # only the case differs: Kavita sees one account, the keys stay valid
            if name is not None and not same:
                held = conn.execute(
                    sa.select(_user.c.kavita_username).where(
                        _user.c.id != user_id, _user.c.kavita_username.is_not(None)
                    )
                ).scalars()
                if any(same_kavita_username(other, name) for other in held):
                    raise ProfileError("kavita_username_taken")
            conn.execute(sa.update(_user).where(_user.c.id == user_id).values(kavita_username=name))
            if now is not None and not same:
                erase_accounts(conn, user_id, now=now, entry=revoked_audit)
            entry = None if audit is None else audit(was, name is not None)
            if entry is not None:
                conn.execute(self._audit_insert(entry))
        return was, name is not None

    def child_kavita_accounts(self) -> Sequence[ChildKavitaAccount]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                sa.select(_user.c.id, _user.c.max_age_rating, _user.c.kavita_username)
                .where(_user.c.role == "child")
                .order_by(_user.c.id)
            )
            return [
                ChildKavitaAccount(
                    profile_id=row.id,
                    # a child with no readable ceiling is audited as the strictest, never as free
                    max_age=0 if row.max_age_rating is None else int(row.max_age_rating),
                    kavita_username=row.kavita_username,
                )
                for row in rows
            ]

    def source_policy_state(
        self, user_id: str, source_key: str
    ) -> tuple[str, str | None, bool] | None:
        """`(role, stored policy, family mark)` of a profile for a source in ONE statement: a
        child just demoted never meets the default of a member. None: no such profile."""
        table = identity.profile_source_policy
        config = acquisition.source_config
        query = (
            sa.select(_user.c.role, table.c.policy, config.c.family_safe)
            .select_from(_user)
            .outerjoin(
                table, sa.and_(table.c.user_id == _user.c.id, table.c.source_key == source_key)
            )
            .outerjoin(config, config.c.plugin_id == source_key)
            .where(_user.c.id == user_id)
        )
        with self._engine.connect() as conn:
            row = conn.execute(query).first()
        return None if row is None else (row[0], row[1], bool(row[2]))

    def stored_source_policies(self, user_id: str) -> dict[str, str]:
        table = identity.profile_source_policy
        with self._engine.connect() as conn:
            rows = conn.execute(
                sa.select(table.c.source_key, table.c.policy)
                .where(table.c.user_id == user_id)
                .order_by(table.c.source_key)
            ).all()
        return {row.source_key: row.policy for row in rows}

    def replace_password_hash(self, user_id: str, expected: str, password_hash: str) -> bool:
        with self._changing() as conn:
            return (
                conn.execute(
                    sa.update(_user)
                    .where(_user.c.id == user_id, _user.c.password_hash == expected)
                    .values(password_hash=password_hash)
                ).rowcount
                > 0
            )

    # --- passkeys (EF-USR-025) ---------------------------------------------------------------

    def insert_passkey(self, passkey: NewPasskey, audit: AuditEntry | None = None) -> bool:
        try:
            with write_transaction(self._engine) as conn:
                conn.execute(
                    sa.insert(_passkey).values(
                        id=passkey.id,
                        user_id=passkey.user_id,
                        credential_id=passkey.credential_id,
                        public_key=passkey.public_key,
                        sign_count=passkey.sign_count,
                        transports=list(passkey.transports),
                        aaguid=passkey.aaguid,
                        rp_id=passkey.rp_id,
                        name=passkey.name,
                        created_at=passkey.now,
                    )
                )
                if audit is not None:  # the registration and its trace stand or fall together
                    conn.execute(self._audit_insert(audit))
        except sa.exc.IntegrityError:
            return False
        return True

    def passkeys_of(self, user_id: str) -> Sequence[PasskeyRecord]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                sa.select(_passkey)
                .where(_passkey.c.user_id == user_id, _passkey.c.revoked_at.is_(None))
                .order_by(_passkey.c.created_at, _passkey.c.id)
            ).all()
        return [_passkey_of(row) for row in rows]

    def passkey_by_credential(self, credential_id: bytes) -> PasskeyRecord | None:
        with self._engine.connect() as conn:
            row = conn.execute(
                sa.select(_passkey).where(_passkey.c.credential_id == credential_id)
            ).first()
        return _passkey_of(row) if row else None

    def record_passkey_use(self, passkey_id: str, *, sign_count: int, now: datetime) -> bool:
        # The counter moves forward in the statement itself: of two concurrent presentations of
        # the same assertion only one finds `sign_count < :new` (0 stays 0: no counter).
        advanced = _passkey.c.sign_count < sign_count
        with write_transaction(self._engine) as conn:
            result = conn.execute(
                sa.update(_passkey)
                .where(
                    _passkey.c.id == passkey_id,
                    _passkey.c.revoked_at.is_(None),
                    sa.or_(
                        advanced, sa.and_(_passkey.c.sign_count == 0, sa.literal(sign_count) == 0)
                    ),
                )
                .values(sign_count=sign_count, last_used_at=now)
            )
        return result.rowcount == 1

    def revoke_passkey(self, user_id: str, passkey_id: str, *, now: datetime) -> str:
        with self._changing(immediate=True) as conn:
            live = (
                conn.execute(
                    sa.select(_passkey.c.id).where(
                        _passkey.c.user_id == user_id, _passkey.c.revoked_at.is_(None)
                    )
                )
                .scalars()
                .all()
            )
            if passkey_id not in live:
                return "not_found"
            password = conn.execute(
                sa.select(_user.c.password_hash).where(_user.c.id == user_id)
            ).scalar_one_or_none()
            if password is None and len(live) <= 1:
                return "last_factor"
            conn.execute(
                sa.update(_passkey).where(_passkey.c.id == passkey_id).values(revoked_at=now)
            )
            conn.execute(  # what that passkey opened goes with it
                sa.update(_session)
                .where(_session.c.passkey_id == passkey_id, _session.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )
        return "revoked"

    def passkey_registrations_since_acknowledgement(self) -> list[tuple[str, str, str, datetime]]:
        """`(reference, username, passkey name, registered at)`; the reference is the id of the
        audit line of the registration, the one `acknowledge-passkeys --through` takes."""
        audit, user = identity.audit, _user
        with self._engine.connect() as conn:
            last = conn.execute(
                sa.select(sa.func.max(audit.c.target)).where(
                    audit.c.action == "passkey.registrations_acknowledged"
                )
            ).scalar_one()
            query = (
                sa.select(audit.c.id, user.c.username, _passkey.c.name, audit.c.at)
                .select_from(
                    audit.join(_passkey, _passkey.c.id == audit.c.target).join(
                        user, user.c.id == _passkey.c.user_id
                    )
                )
                .where(audit.c.action == "passkey.registered")
                .order_by(audit.c.id)
            )
            if last is not None:
                query = query.where(audit.c.id > last)
            return [(r.id, r.username, r.name, r.at) for r in conn.execute(query)]

    def passkey_rp_ids(self) -> set[str]:
        with self._engine.connect() as conn:
            rows = conn.execute(
                sa.select(_passkey.c.rp_id)
                .where(_passkey.c.revoked_at.is_(None), _passkey.c.rp_id.is_not(None))
                .distinct()
            ).scalars()
            return {str(rp_id) for rp_id in rows}

    def reset_credentials(
        self, user_id: str, password_hash: str, *, now: datetime
    ) -> tuple[int, int, int]:
        """`(sessions, passkeys, api keys)` closed with the new password, in one transaction."""
        with self._changing(immediate=True) as conn:
            conn.execute(
                sa.update(_user).where(_user.c.id == user_id).values(password_hash=password_hash)
            )
            passkeys = conn.execute(
                sa.update(_passkey)
                .where(_passkey.c.user_id == user_id, _passkey.c.revoked_at.is_(None))
                .values(revoked_at=now)
            ).rowcount
            sessions = conn.execute(
                sa.update(_session)
                .where(_session.c.user_id == user_id, _session.c.revoked_at.is_(None))
                .values(revoked_at=now)
            ).rowcount
            keys = conn.execute(
                sa.update(_key)
                .where(_key.c.user_id == user_id, _key.c.revoked_at.is_(None))
                .values(revoked_at=now)
            ).rowcount
            conn.execute(  # a lost e-reader goes with the rest: the profile's tokens close too
                sa.update(_device)
                .where(_device.c.subject_user_id == user_id, _device.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            _retire_devices(conn, now, user_id)
        return int(sessions), int(passkeys), int(keys)

    # --- sessions ----------------------------------------------------------------------------

    def change_password(
        self,
        user_id: str,
        expected: str,
        password_hash: str,
        *,
        now: datetime,
        session: NewSession,
        audit: AuditEntry,
        also_close: str | None = None,
    ) -> bool:
        """One transaction, under the write lock: the hash is replaced only while the stored one
        is still `expected` (a reset that committed since wins: False, nothing written); the
        sessions opened by a password go; the new session and the audit line are written."""
        with self._changing(immediate=True) as conn:
            changed = conn.execute(
                sa.update(_user)
                .where(_user.c.id == user_id, _user.c.password_hash == expected)
                .values(password_hash=password_hash)
            ).rowcount
            if not changed:
                return False
            conn.execute(
                sa.update(_session)
                .where(
                    _session.c.user_id == user_id,
                    _session.c.revoked_at.is_(None),
                    sa.or_(
                        sa.and_(_session.c.passkey_id.is_(None), _session.c.proof == "local"),
                        _session.c.id == also_close,  # the one this browser held: replaced
                    ),
                )
                .values(revoked_at=now)
            )
            self._insert_session(conn, session)
            conn.execute(self._audit_insert(audit))
        return True

    def insert_session(self, session: NewSession) -> None:
        # the write lock is taken first whenever the proof can be withdrawn meanwhile: a passkey
        # revoked or a password reset between the check and the insert must not leave a session
        guarded = (
            session.passkey_id is not None
            or session.password_hash is not None
            or session.oidc is not None
        )
        engine = (
            self._engine.execution_options(shelfhold_begin="BEGIN IMMEDIATE")
            if guarded
            else self._engine
        )
        with write_transaction(engine) as conn:
            self._insert_session(conn, session)

    @staticmethod
    def _insert_session(conn: sa.Connection, session: NewSession) -> None:
        if session.password_hash is not None:
            stored = conn.execute(
                sa.select(_user.c.password_hash).where(_user.c.id == session.user_id)
            ).scalar()
            if stored != session.password_hash:  # reset (or removed) since it was checked
                raise ProofWithdrawnError
        if session.oidc is not None:  # still this account's identity, and not a child profile
            issuer, sub = session.oidc
            live = conn.execute(
                sa.select(_oidc.c.id)
                .join(_user, _user.c.id == _oidc.c.user_id)
                .where(
                    _oidc.c.user_id == session.user_id,
                    _oidc.c.issuer == issuer,
                    _oidc.c.sub == sub,
                    _user.c.role != "child",
                )
            ).first()
            if live is None:
                raise ProofWithdrawnError
        if session.passkey_id:  # the write lock is held: no revocation can come in between
            live = conn.execute(
                sa.select(_passkey.c.id).where(
                    _passkey.c.id == session.passkey_id, _passkey.c.revoked_at.is_(None)
                )
            ).first()
            if live is None:
                raise PasskeyGoneError
        conn.execute(
            sa.insert(_session).values(
                id=session.id,
                user_id=session.user_id,
                token_hash=session.token_hash,
                csrf_secret=session.csrf_secret,
                created_at=session.now,
                last_seen_at=session.now,
                auth_time=session.auth_time or session.now,
                absolute_expiry=session.absolute_expiry,
                remember=session.remember,
                ip=session.ip,
                user_agent_label=session.device,
                passkey_id=session.passkey_id,
                proof=session.proof,
            )
        )

    def session_by_token_hash(self, token_hash: str) -> SessionRecord | None:
        query = (
            sa.select(_session, *_USER_COLUMNS)
            .join(_user, _user.c.id == _session.c.user_id)
            .where(_session.c.token_hash == token_hash)
        )
        with self._engine.connect() as conn:
            row = conn.execute(query).first()
        if row is None:
            return None
        return SessionRecord(
            id=row.id,
            user=_user_of(row),
            csrf_secret=row.csrf_secret,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            auth_time=row.auth_time,
            absolute_expiry=row.absolute_expiry,
            remember=bool(row.remember),
            revoked_at=row.revoked_at,
            proof=row.proof,
        )

    def touch_session(self, session_id: str, *, now: datetime, absolute_expiry: datetime) -> None:
        with write_transaction(self._engine) as conn:
            conn.execute(
                sa.update(_session)
                .where(_session.c.id == session_id, _session.c.revoked_at.is_(None))
                .values(last_seen_at=now, absolute_expiry=absolute_expiry)
            )

    def rotate_session(
        self,
        session_id: str,
        *,
        token_hash: str,
        csrf_secret: str,
        now: datetime,
        auth_time: datetime | None = None,
        proof: str = "local",
    ) -> bool:
        """`auth_time`: when the proof was given (a provider's sign-in a moment ago), `now` unless
        said; `proof`: what gave it. False when the session is closed: nothing was changed."""
        with write_transaction(self._engine) as conn:
            return (
                conn.execute(
                    sa.update(_session)
                    .where(_session.c.id == session_id, _session.c.revoked_at.is_(None))
                    .values(
                        token_hash=token_hash,
                        csrf_secret=csrf_secret,
                        auth_time=auth_time or now,
                        proof=proof,
                        last_seen_at=now,
                    )
                ).rowcount
                > 0
            )

    def revoke_session_by_token_hash(self, token_hash: str, *, now: datetime) -> None:
        with self._changing() as conn:
            conn.execute(
                sa.update(_session)
                .where(_session.c.token_hash == token_hash, _session.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )

    def revoke_sessions(
        self, *, now: datetime, user_id: str | None = None, session_id: str | None = None
    ) -> int:
        query = sa.update(_session).where(_session.c.revoked_at.is_(None))
        if user_id is not None:
            query = query.where(_session.c.user_id == user_id)
        if session_id is not None:
            query = query.where(_session.c.id == session_id)
        with self._changing() as conn:
            return conn.execute(query.values(revoked_at=now)).rowcount

    def live_sessions(self, *, now: datetime, user_id: str | None = None) -> Sequence[SessionView]:
        query = (
            sa.select(_session, _user.c.username.label("u_username"), _user.c.role.label("u_role"))
            .join(_user, _user.c.id == _session.c.user_id)
            .where(_session.c.revoked_at.is_(None), _session.c.absolute_expiry > now)
            .order_by(_session.c.last_seen_at.desc(), _session.c.id)
        )
        if user_id is not None:
            query = query.where(_session.c.user_id == user_id)
        with self._engine.connect() as conn:
            rows = conn.execute(query).all()
        return [
            SessionView(
                id=row.id,
                user_id=row.user_id,
                username=row.u_username,
                role=row.u_role,
                device=row.user_agent_label,
                ip=row.ip,
                created_at=row.created_at,
                auth_time=row.auth_time,
                last_seen_at=row.last_seen_at,
                absolute_expiry=row.absolute_expiry,
                remember=row.remember,
            )
            for row in rows
        ]

    def revoke_session_of(self, user_id: str, session_id: str, *, now: datetime) -> bool:
        query = sa.update(_session).where(
            _session.c.id == session_id,
            _session.c.user_id == user_id,
            _session.c.revoked_at.is_(None),
        )
        with self._changing() as conn:
            return conn.execute(query.values(revoked_at=now)).rowcount > 0

    # --- device tokens (M4 L46) --------------------------------------------------------------

    def insert_device_token(self, token: NewDeviceToken, audit: AuditEntry) -> None:
        try:
            with self._changing() as conn:
                conn.execute(
                    sa.insert(_registry).values(
                        id=token.device_id,
                        subject_user_id=token.subject_user_id,
                        label=token.name,
                        kind=token.kind,
                        created_at=token.now,
                    )
                )
                conn.execute(
                    sa.insert(_device).values(
                        id=token.id,
                        device_id=token.device_id,
                        public_id=token.public_id,
                        name=token.name,
                        subject_user_id=token.subject_user_id,
                        issued_by=token.issued_by,
                        secret_digest=token.secret_digest,
                        created_at=token.now,
                        expires_at=token.expires_at,
                    )
                )
                conn.execute(self._audit_insert(audit))
        except sa.exc.IntegrityError as error:
            if "device_token.public_id" in str(error.orig):  # a taken identifier, drawn again
                raise KeyConflictError from error
            raise

    def _device_tokens(
        self, where: sa.ColumnElement[bool] | None = None
    ) -> list[DeviceTokenRecord]:
        query = (
            sa.select(_device, *_USER_COLUMNS, _registry.c.revoked_at.label("device_revoked_at"))
            .join(_user, _user.c.id == _device.c.subject_user_id)
            .outerjoin(_registry, _registry.c.id == _device.c.device_id)
        )
        if where is not None:
            query = query.where(where)
        with self._engine.connect() as conn:
            rows = conn.execute(query.order_by(_device.c.created_at, _device.c.id)).all()
        return [
            DeviceTokenRecord(
                id=row.id,
                public_id=row.public_id,
                name=row.name,
                subject=_user_of(row),
                issued_by=row.issued_by,
                created_at=row.created_at,
                expires_at=row.expires_at,
                last_used_at=row.last_used_at,
                revoked_at=row.revoked_at,
                secret_digest=row.secret_digest,
                device_id=row.device_id,
                device_revoked_at=row.device_revoked_at,
            )
            for row in rows
        ]

    def device_token_by_public_id(self, public_id: str) -> DeviceTokenRecord | None:
        found = self._device_tokens(_device.c.public_id == public_id)
        return found[0] if found else None

    def device_tokens(self) -> Sequence[DeviceTokenRecord]:
        return self._device_tokens()

    def touch_device_token(self, token_id: str, *, now: datetime) -> None:
        with write_transaction(self._engine) as conn:
            conn.execute(
                sa.update(_device).where(_device.c.id == token_id).values(last_used_at=now)
            )
            conn.execute(  # the device is seen when one of its tokens is accepted
                sa.update(_registry)
                .where(
                    _registry.c.id
                    == sa.select(_device.c.device_id)
                    .where(_device.c.id == token_id)
                    .scalar_subquery()
                )
                .values(last_seen_at=now)
            )

    def revoke_device_token(self, public_id: str, *, now: datetime) -> bool:
        with self._changing(immediate=True) as conn:
            held = conn.execute(
                sa.select(_device.c.device_id).where(_device.c.public_id == public_id)
            ).scalar()
            result = conn.execute(
                sa.update(_device)
                .where(_device.c.public_id == public_id, _device.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            if result.rowcount > 0 and held is not None:  # the last live token retires the device
                still = conn.execute(
                    sa.select(sa.func.count())
                    .select_from(_device)
                    .where(_device.c.device_id == held, _device.c.revoked_at.is_(None))
                ).scalar()
                if not still:
                    conn.execute(
                        sa.update(_registry)
                        .where(_registry.c.id == held, _registry.c.revoked_at.is_(None))
                        .values(revoked_at=now)
                    )
        return result.rowcount > 0

    # --- devices (M5 L02) --------------------------------------------------------------------

    def _devices(self, where: sa.ColumnElement[bool] | None = None) -> list[DeviceRecord]:
        live = sa.and_(_device.c.device_id == _registry.c.id, _device.c.revoked_at.is_(None))
        query = (
            sa.select(
                _registry,
                *_USER_COLUMNS,
                _device.c.public_id,
                _device.c.expires_at,
                _device.c.secret_digest,
            )
            .join(_user, _user.c.id == _registry.c.subject_user_id)
            .outerjoin(_device, live)
        )
        if where is not None:
            query = query.where(where)
        with self._engine.connect() as conn:
            rows = conn.execute(query.order_by(_registry.c.created_at, _registry.c.id)).all()
        found: dict[str, DeviceRecord] = {}
        for row in rows:
            found.setdefault(
                row.id,
                DeviceRecord(
                    device=Device(
                        id=row.id,
                        subject_user_id=row.subject_user_id,
                        label=row.label,
                        kind=row.kind,
                        created_at=row.created_at,
                        last_seen_at=row.last_seen_at,
                        revoked_at=row.revoked_at,
                    ),
                    subject=_user_of(row),
                    public_id=row.public_id,
                    expires_at=row.expires_at,
                    secret_digest=row.secret_digest or "",
                ),
            )
        return list(found.values())

    def devices(self, subject_user_id: str | None = None) -> Sequence[DeviceRecord]:
        where = _registry.c.subject_user_id == subject_user_id if subject_user_id else None
        return self._devices(where)

    def device_by_id(self, device_id: str) -> DeviceRecord | None:
        found = self._devices(_registry.c.id == device_id)
        return found[0] if found else None

    def rotate_device_secret(
        self,
        device_id: str,
        *,
        expected_digest: str,
        secret_digest: str,
        expires_at: datetime | None,
        now: Callable[[], datetime],
        audit: AuditEntry,
    ) -> RotationOutcome:
        """Compare and swap, in one write transaction with its audit line. The live token of the
        device is read again under the lock: gone (retired, revoked) is `gone`; a digest other than
        the one the caller saw is `conflict` (another rotation won meanwhile: nothing is written,
        so only the secret that is shown lives); an expiry now past, with no new one given, is
        `expired` (a secret that would be refused as it is typed is never made)."""
        with self._changing(immediate=True) as conn:
            live = conn.execute(
                sa.select(_device.c.id, _device.c.secret_digest, _device.c.expires_at)
                .join(_registry, _registry.c.id == _device.c.device_id)
                .where(
                    _device.c.device_id == device_id,
                    _device.c.revoked_at.is_(None),
                    _registry.c.revoked_at.is_(None),
                )
            ).first()
            if live is None:
                return "gone"
            if live.secret_digest != expected_digest:
                return "conflict"
            if expires_at is None and live.expires_at is not None and now() >= live.expires_at:
                return "expired"
            values: dict[str, Any] = {"secret_digest": secret_digest}
            if expires_at is not None:
                values["expires_at"] = expires_at
            swapped = conn.execute(
                sa.update(_device)
                .where(_device.c.id == live.id, _device.c.secret_digest == expected_digest)
                .values(**values)
            )
            if swapped.rowcount == 0:  # cannot happen under the lock; refuse rather than show it
                return "conflict"
            conn.execute(self._audit_insert(audit))
        return "rotated"

    def retire_device(self, device_id: str, *, now: datetime, audit: AuditEntry) -> bool:
        with self._changing() as conn:
            result = conn.execute(
                sa.update(_registry)
                .where(_registry.c.id == device_id, _registry.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            if result.rowcount == 0:
                return False
            conn.execute(
                sa.update(_device)
                .where(_device.c.device_id == device_id, _device.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            conn.execute(self._audit_insert(audit))
        return True

    # --- API keys ----------------------------------------------------------------------------

    def insert_api_key(self, key: NewApiKey) -> None:
        with write_transaction(self._engine) as conn:
            conn.execute(
                sa.insert(_key).values(
                    id=key.id,
                    user_id=key.user_id,
                    name=key.name,
                    prefix=key.prefix,
                    hash=key.hash,
                    scopes=list(key.scopes),
                    read_only=key.read_only,
                    created_at=key.now,
                    expires_at=key.expires_at,
                    subject_user_id=key.subject_user_id,
                    issued_by=key.issued_by,
                )
            )

    def _keys(self, where: sa.ColumnElement[bool] | None = None) -> list[ApiKeyRecord]:
        query = sa.select(_key, *_USER_COLUMNS).join(_user, _user.c.id == _key.c.user_id)
        if where is not None:
            query = query.where(where)
        with self._engine.connect() as conn:
            rows = conn.execute(query.order_by(_key.c.created_at, _key.c.id)).all()
        subjects = {
            sid: self.user_by_id(sid)
            for sid in {r.subject_user_id for r in rows if r.subject_user_id}
        }
        return [
            ApiKeyRecord(
                id=row.id,
                subject=subjects.get(row.subject_user_id),
                issued_by=row.issued_by,
                user=_user_of(row),
                name=row.name,
                prefix=row.prefix,
                hash=row.hash,
                scopes=tuple(row.scopes),
                read_only=bool(row.read_only),
                created_at=row.created_at,
                expires_at=row.expires_at,
                last_used_at=row.last_used_at,
                revoked_at=row.revoked_at,
            )
            for row in rows
        ]

    def api_key_by_prefix(self, prefix: str) -> ApiKeyRecord | None:
        found = self._keys(_key.c.prefix == prefix)
        return found[0] if found else None

    def api_keys(self) -> Sequence[ApiKeyRecord]:
        return self._keys()

    def touch_api_key(self, key_id: str, *, now: datetime) -> None:
        with write_transaction(self._engine) as conn:
            conn.execute(sa.update(_key).where(_key.c.id == key_id).values(last_used_at=now))

    def revoke_api_key(self, prefix: str, *, now: datetime) -> bool:
        with self._changing() as conn:
            result = conn.execute(
                sa.update(_key)
                .where(_key.c.prefix == prefix, _key.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )
        return result.rowcount > 0

    def rotate_api_key(self, old_prefix: str, new: NewApiKey, *, audit: AuditEntry) -> bool:
        try:
            with self._changing() as conn:  # one transaction: both or neither
                revoked = conn.execute(
                    sa.update(_key)
                    .where(_key.c.prefix == old_prefix, _key.c.revoked_at.is_(None))
                    .values(revoked_at=new.now)
                )
                if revoked.rowcount != 1:
                    raise _NoLiveKeyError
                conn.execute(
                    sa.insert(_key).values(
                        id=new.id,
                        user_id=new.user_id,
                        name=new.name,
                        prefix=new.prefix,
                        hash=new.hash,
                        scopes=list(new.scopes),
                        read_only=new.read_only,
                        created_at=new.now,
                        expires_at=new.expires_at,
                        subject_user_id=new.subject_user_id,
                        issued_by=new.issued_by,
                    )
                )
                conn.execute(self._audit_insert(audit))
        except _NoLiveKeyError:  # the block was rolled back: nothing was written
            return False
        except sa.exc.IntegrityError as error:
            raise KeyConflictError from error
        return True

    # --- audit -------------------------------------------------------------------------------

    def audit_targets(self, action: str, *, since: datetime) -> list[str]:
        audit = identity.audit
        query = (
            sa.select(audit.c.target)
            .where(audit.c.action == action, audit.c.at >= since, audit.c.target.is_not(None))
            .distinct()
            .order_by(audit.c.target)
        )
        with self._engine.connect() as conn:
            return [str(target) for (target,) in conn.execute(query)]

    @staticmethod
    def _audit_insert(entry: AuditEntry) -> sa.Insert:
        return audit_insert(entry)

    def audit(self, entry: AuditEntry) -> None:
        with write_transaction(self._engine) as conn:
            conn.execute(self._audit_insert(entry))
