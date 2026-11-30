"""The operating commands (EF-INT-023) on the host CLI's two channels.

The socket of the running server serves `ops.*` methods; a stopped server leaves the CLI to call
the same functions itself, under the `flock`. Both take and return plain JSON values, so the CLI
prints one thing whichever channel answered. Every method here runs as the `local_cli` principal,
which is what lets the reserved exits (a secret, the lost keyring...) through: the uid that can
reach `/data` is the admin (R67).
"""

from __future__ import annotations

import os
import stat
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

from shelfhold.acquisition.application.request_lists import InvalidListError
from shelfhold.acquisition.application.requests import RequestRefusedError
from shelfhold.acquisition.application.tachibk_import import (
    TachibkImportError,
    TachibkRefusedError,
)
from shelfhold.export.domain.bindings import BindingError
from shelfhold.headless import HeadlessError
from shelfhold.i18n import t
from shelfhold.identity.public import Principal
from shelfhold.infrastructure.local_socket import Peer, RpcError, RpcFailure, call
from shelfhold.infrastructure.local_socket.server import APPLICATION_ERROR, INVALID_PARAMS
from shelfhold.interfaces.local_cli.principal import principal_for_peer
from shelfhold.ops import CodedRefusal, OpsError, OpsServices, user_of
from shelfhold.platform.import_tachibk.decode import Limits

__all__ = [
    "OPS_METHODS",
    "LocalChannel",
    "OpsChannel",
    "OpsRefusal",
    "SocketChannel",
    "run_ops_method",
]

Params = Mapping[str, Any]
OpsMethod = Callable[[OpsServices, Principal, Params], object]


class OpsRefusal(Exception):
    """A refusal of the services, with its catalog code (the message holds no secret)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class OpsChannel(Protocol):
    def call(self, method: str, **params: object) -> Any: ...


def _text(params: Params, name: str, *, required: bool = True) -> str:
    value = params.get(name)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not value:
        raise RpcError(INVALID_PARAMS, t("local_cli.param_invalid", name=name, expected="text"))
    return value


def _flag(params: Params, name: str) -> bool:
    value = params.get(name, False)
    if not isinstance(value, bool):
        raise RpcError(INVALID_PARAMS, t("local_cli.param_invalid", name=name, expected="boolean"))
    return value


def _waiting(items: list[Any]) -> list[dict[str, object]]:
    return [dict(vars(item)) for item in items]


def _status(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.status().as_dict()


def _missing_list(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return {"items": _waiting(ops.missing_list())}


def _missing_resolve(ops: OpsServices, by: Principal, p: Params) -> object:
    ops.missing_resolve(
        _text(p, "destination_id"), _text(p, "export_item_id"), _text(p, "action"),
        actor_id=user_of(by),
    )  # fmt: skip
    return {"ok": True}


def _series_resume(ops: OpsServices, _by: Principal, p: Params) -> object:
    ops.series_resume(_text(p, "export_series_id"))
    return {"ok": True}


def _jobs_list(ops: OpsServices, _by: Principal, p: Params) -> object:
    status = _text(p, "status", required=False) or None
    return {
        "items": [
            {"id": j.id, "kind": j.kind, "status": j.status, "error_code": j.error_code,
             "last_error": j.last_error, "attempts": j.attempts}
            for j in ops.jobs_list(status=status)
        ]
    }  # fmt: skip


def _jobs_run(ops: OpsServices, _by: Principal, p: Params) -> object:
    ops.jobs_run_now(_text(p, "kind"))
    return {"ok": True}


def _jobs_retry(ops: OpsServices, by: Principal, p: Params) -> object:
    ops.jobs_retry(_text(p, "job_id"), principal=by)
    return {"ok": True}


def _target_recheck(ops: OpsServices, _by: Principal, p: Params) -> object:
    outcome = ops.target_recheck(_text(p, "target_id"))
    return {"cleared": list(outcome.cleared), "denied": list(outcome.denied)}


def _target_remove_preview(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.teardown.remove_preview(
        destination_id=_text(p, "destination_id"), mode=_text(p, "mode")
    )


def _target_remove(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.teardown.remove(
        destination_id=_text(p, "destination_id"), mode=_text(p, "mode", required=False),
        typed=_optional(p, "typed"), give_up=_flag(p, "give_up"), principal=by,
    )  # fmt: skip


def _full_detach_preview(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.teardown.full_preview(target_id=_text(p, "target_id"))


def _full_detach(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.teardown.full(
        target_id=_text(p, "target_id"), typed=_optional(p, "typed"),
        credential=_optional(p, "credential"),
        discard_hidden_data=_flag(p, "discard_hidden_data"),
        discard_tombstone_journal=_flag(p, "discard_tombstone_journal"),
        key_gone=_flag(p, "key_gone"), give_up=_flag(p, "give_up"), principal=by,
    )  # fmt: skip


def _target_reconnect(ops: OpsServices, _by: Principal, p: Params) -> object:
    ops.target_reconnect(_text(p, "target_id"))
    return {"ok": True}


def _target_rotate_key(ops: OpsServices, _by: Principal, p: Params) -> object:
    key = p.get("api_key")
    if isinstance(key, str) and key:
        ops.target_rotate_key(_text(p, "target_id"), api_key=key)
    else:
        ops.target_rotate_key(_text(p, "target_id"), password=_text(p, "password"))
    return {"ok": True}


def _source_set_secret(ops: OpsServices, _by: Principal, p: Params) -> object:
    ops.source_set_secret(_text(p, "secret"))
    return {"ok": True}


def _source_recheck(ops: OpsServices, _by: Principal, _p: Params) -> object:
    ops.source_recheck()
    return {"ok": True}


def _source_reconnect(ops: OpsServices, _by: Principal, _p: Params) -> object:
    ops.source_reconnect()
    return {"ok": True}


def _edition_set_lang(ops: OpsServices, _by: Principal, p: Params) -> object:
    return {"lang": ops.edition_set_lang(_text(p, "edition_id"), _text(p, "lang"))}


def _edition_set_series_name(ops: OpsServices, _by: Principal, p: Params) -> object:
    series_id, name = ops.edition_set_series_name(_text(p, "edition_id"), _text(p, "name"))
    return {"export_series_id": series_id, "name": name}


def _restore_forget_root(ops: OpsServices, by: Principal, p: Params) -> object:
    ops.restore_forget_root(root_id=_text(p, "root_id"), confirm=_text(p, "confirm"), principal=by)
    return {"ok": True}


def _restore_adopt(ops: OpsServices, by: Principal, p: Params) -> object:
    ops.restore_adopt(confirm_deletion=_flag(p, "confirm_deletion"), principal=by)
    return {"ok": True}


def _accept_lost_keyring(ops: OpsServices, by: Principal, p: Params) -> object:
    waived = ops.tombstone_accept_lost_keyring(confirmation=_text(p, "confirmation"), principal=by)
    return {"waived": waived}


def _secrets_import(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.secrets_import(
        passphrase_file=_text(p, "passphrase_file"), in_file=_text(p, "in_file"), principal=by
    )


def _set_aside_journal(ops: OpsServices, by: Principal, p: Params) -> object:
    root = _text(p, "root_id", required=False) or None
    return {"aside": ops.tombstone_set_aside_journal(principal=by, root_id=root)}


def _tombstone_rekey(ops: OpsServices, by: Principal, p: Params) -> object:
    kids = [k for k in _text(p, "kids").split(",") if k]
    return ops.tombstone_rekey(principal=by, kids=kids)


def _tombstone_lift(ops: OpsServices, by: Principal, p: Params) -> object:
    seq = _count(p, "seq")
    if not seq:  # a sequence is a positive integer
        raise RpcError(INVALID_PARAMS, t("local_cli.param_invalid", name="seq", expected="integer"))
    return ops.tombstone_lift(seq=seq, typed=_text(p, "typed"), principal=by)


def _tombstone_list(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.tombstone_list()


def _empty_trash(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.trash_empty(typed=_text(p, "typed"), principal=by)


def _tombstone_flush(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return {"still_owed": ops.tombstone_flush()}


def _set_follow_from(ops: OpsServices, _by: Principal, p: Params) -> object:
    ops.adopt_set_follow_from(
        destination_id=_dest(p), series=_text(p, "series"),
        chapter=_text(p, "chapter"),
    )  # fmt: skip
    return {"ok": True}


def _set_coverage(ops: OpsServices, _by: Principal, p: Params) -> object:
    added = ops.adopt_set_coverage(
        destination_id=_dest(p), series=_text(p, "series"), volume=_text(p, "volume"),
        first=_text(p, "first"), last=_text(p, "last"),
    )  # fmt: skip
    return {"ok": True, "added": added}


def _confirm_migration(ops: OpsServices, _by: Principal, p: Params) -> object:
    ops.adopt_confirm_migration(destination_id=_dest(p), fingerprint=_text(p, "fingerprint"))
    return {"ok": True}


def _optional(params: Params, name: str) -> str | None:
    value = params.get(name)
    return _text(params, name) if value is not None else None


def _number(params: Params, name: str, default: float) -> float:
    value = params.get(name, default)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise RpcError(INVALID_PARAMS, t("local_cli.param_invalid", name=name, expected="number"))
    return float(value)


def _dest(params: Params) -> str:
    return _optional(params, "destination_id") or ""


def _pair_propose(ops: OpsServices, _by: Principal, p: Params) -> object:
    return {"proposals": ops.library.pair_propose(_dest(p))}


def _pair_confirm(ops: OpsServices, _by: Principal, p: Params) -> object:
    backfill = p.get("confirm_backfill")
    return ops.library.pair_confirm(
        _dest(p), _text(p, "export_series_id"),
        source_key=_text(p, "source_key"), remote_id=_text(p, "remote_id"),
        follow_from=_optional(p, "follow_from"),
        confirm_backfill=backfill if isinstance(backfill, int) else None,
    )  # fmt: skip


def _pair_decline(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.pair_decline(_text(p, "export_series_id"))


def _pair_auto(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.pair_auto(
        _dest(p), min_score=_number(p, "min_score", 0.9),
        fingerprint=_optional(p, "fingerprint"),
    )  # fmt: skip


def _migration_report(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.migration_report(_dest(p))


def _repatriate_plan(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.repatriate_plan(_dest(p), _optional(p, "source"))


def _repatriate_apply(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.repatriate_apply(
        _dest(p), fingerprint=_text(p, "fingerprint"),
        source=_optional(p, "source"),
    )  # fmt: skip


def _repatriate_check(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.repatriate_check(_dest(p))


def _give_back(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.give_back_upstream(
        shelf_id=_optional(p, "shelf_id"), edition_id=_optional(p, "edition_id")
    )


def _purge(ops: OpsServices, by: Principal, p: Params) -> object:
    kind = _text(p, "kind")
    if kind not in {"unit", "work"}:
        raise RpcError(
            INVALID_PARAMS, t("local_cli.param_invalid", name="kind", expected="unit|work")
        )
    return ops.library.purge(
        kind=kind, anchor_id=_text(p, "anchor_id"), typed=_optional(p, "typed"),
        principal=by,
    )  # fmt: skip


def _kept_ack(ops: OpsServices, by: Principal, _p: Params) -> object:
    return ops.library.kept_ack(principal=by)


def _settle_log(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.library.settle_log()


def _leftovers_plan(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.library.leftovers_plan()


def _leftovers_apply(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.library.leftovers_apply(if_match=_text(p, "if_match"), principal=by)


def _intents_list(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return {"items": ops.intents.list_open()}


def _intents_resolve(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.intents.resolve(
        _text(p, "intent_id"), action=_text(p, "action"), confirm=_optional(p, "confirm"),
        principal=by,
    )  # fmt: skip


def _revisions_list(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.revisions.list_pending()


def _revisions_apply(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.revisions.apply(
        confirm=_optional(p, "confirm"), include_read=bool(p.get("include_read")),
        principal=by,
    )  # fmt: skip


def _revisions_force(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.revisions.apply(
        confirm=_optional(p, "confirm"), include_read=bool(p.get("include_read")),
        force_ids=tuple(str(i) for i in p.get("force_ids") or ()), principal=by,
    )  # fmt: skip


def _normalize_migrate(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.normalize.migrate(_text(p, "name"), confirm=_optional(p, "confirm"), principal=by)


def _source_migrate_ids(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.source_migration.migrate_ids(
        _text(p, "source_key"), from_scheme=_text(p, "from_scheme"),
        to_scheme=_text(p, "to_scheme"), confirm=_optional(p, "confirm"), principal=by,
    )  # fmt: skip


def _plugin_migrate_to(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.plugin_migration.migrate_to(
        key=_text(p, "key"), replacement=_text(p, "replacement"), principal=by
    )


def _content_reneutralize(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.content.reneutralize(confirm=_optional(p, "confirm"))


def _meta_rebuild(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.meta.rebuild(unit=_optional(p, "unit"))


def _meta_check(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.meta.check()


def _meta_enrich(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.meta.enrich(
        _text(p, "target"), _optional(p, "provider") or "openlibrary", _optional(p, "title")
    )


def _meta_provider_key_set(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.meta.provider_key_set(_text(p, "provider"), _text(p, "key"))


def _meta_provider_key_clear(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.meta.provider_key_clear(_text(p, "provider"))


def _meta_provider_key_status(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.meta.provider_key_status()


def _meta_calendar(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.meta.release_calendar()


def _texts(params: Params, name: str) -> list[str]:
    value = params.get(name)
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise RpcError(INVALID_PARAMS, t("local_cli.param_invalid", name=name, expected="list"))
    return list(value)


def _meta_lock(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.editions.lock(
        _text(p, "edition"), _text(p, "field"), _optional(p, "value"),
        lang=_optional(p, "lang") or "und", on=_optional(p, "on") or "edition",
    )  # fmt: skip


def _meta_unlock(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.editions.unlock(
        _text(p, "edition"), _text(p, "field"),
        lang=_optional(p, "lang") or "und", on=_optional(p, "on") or "edition",
    )  # fmt: skip


def _edition_renumber_id(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.editions.renumber(
        _text(p, "edition"), _text(p, "provider"), _text(p, "old"), _text(p, "new"),
        id_scheme=_optional(p, "id_scheme"),
    )  # fmt: skip


def _edition_list(ops: OpsServices, _by: Principal, p: Params) -> object:
    limit, offset = _count(p, "limit"), _count(p, "offset")
    return ops.editions.listing(
        sort=_optional(p, "sort") or "title",
        limit=200 if limit is None else limit,
        offset=0 if offset is None else offset,
    )


def _coverage_resplit_propose(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.resplit.propose(_text(p, "parent"), _texts(p, "children"), principal=by)


def _coverage_resplit_apply(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.resplit.apply(
        _text(p, "parent"), _texts(p, "children"), confirm=_text(p, "confirm"), principal=by
    )


_DIED_FOR_FRANCE_ANSWERS: Mapping[str, bool | None] = {"yes": True, "no": False, "unknown": None}


def _contributor_set_died_for_france(ops: OpsServices, by: Principal, p: Params) -> object:
    answer = _text(p, "answer")
    if answer not in _DIED_FOR_FRANCE_ANSWERS:
        raise RpcError(INVALID_PARAMS, t("local_cli.param_invalid", name="answer", expected="text"))
    return ops.contributors.set_died_for_france(
        _text(p, "contributor"), _DIED_FOR_FRANCE_ANSWERS[answer], principal=by
    )


def _export_all(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.export_all.export_all(_text(p, "folder"), principal=by)


def _import_all(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.export_all.import_all(_text(p, "folder"), principal=by)


def _export_item_show(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.export_items.show(_text(p, "item"))


def _count(params: Params, name: str) -> int | None:
    value = params.get(name)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise RpcError(INVALID_PARAMS, t("local_cli.param_invalid", name=name, expected="integer"))
    return value


def _backfill_estimate(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.backfill.estimate(_text(p, "edition_id"), _text(p, "mode"))


def _backfill_start(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.backfill.start(
        _text(p, "edition_id"), _text(p, "mode"),
        confirm_units=_count(p, "confirm_units"), confirm_bytes=_count(p, "confirm_bytes"),
    )  # fmt: skip


def _import_scan(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.import_folder.scan(
        dry_run=_flag(p, "dry_run"), declared_purchase=_flag(p, "purchase")
    )


def _import_regroup(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.import_folder.regroup(apply=_flag(p, "apply"), budget_s=None)


def _assemble_volume(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.assembly.assemble(
        _text(p, "destination"), _text(p, "edition"), _text(p, "volume"),
        _text(p, "first"), _text(p, "last"),
    )  # fmt: skip


def _normalize_pages(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.page_formats.normalize(dry_run=_flag(p, "dry_run"))


def _import_tree(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.import_folder.tree(_text(p, "path"), dry_run=_flag(p, "dry_run"))


def _request_from_list(ops: OpsServices, by: Principal, p: Params) -> object:
    """`shelfhold request --from-list` (EF-USR-020): the text read by the command, bounded again by
    the parser. The list is the first admin's own; a method that names a profile is the other one,
    which is the reserved action."""
    if p.get("profile") is not None:
        raise RpcError(
            INVALID_PARAMS, t("local_cli.param_invalid", name="profile", expected="none")
        )
    return _import_list(ops, by, p, None)


def _request_from_list_for_profile(ops: OpsServices, by: Principal, p: Params) -> object:
    """The same for a named profile (a child): the reading shelf and the requests are made for
    her, which is a parental decision (`reading_shelf.attach`)."""
    for_user_id = ops.request_lists.profile_id(_text(p, "profile"))
    if for_user_id is None:
        raise CodedRefusal("request.not_found", t("local_cli.profile_unknown"))
    return _import_list(ops, by, p, for_user_id)


def _import_list(ops: OpsServices, by: Principal, p: Params, for_user_id: str | None) -> object:
    try:
        done = ops.request_lists.import_list(
            by,
            _text(p, "text"),
            name=_optional(p, "name"),
            for_user_id=for_user_id,
            host=True,
        )
    except InvalidListError as refused:
        raise CodedRefusal("request.invalid_list", refused.reason) from None
    except RequestRefusedError as refused:
        raise CodedRefusal(f"request.{refused.code}", refused.code) from None
    return {
        "id": done.id, "in_library": done.in_library, "requested": done.requested,
        "annotated": done.annotated, "collection_id": done.collection_id,
    }  # fmt: skip


def _import_tachibk_preview(ops: OpsServices, by: Principal, p: Params) -> object:
    """`shelfhold import tachibk <file>` (EF-INT-008): the file the admin names on the host, read
    here (at most the bound plus one byte, so that a file over it is refused and never cut), then
    read again as hostile by the bounded reader. A preview: nothing reaches the library."""
    limit = Limits().max_compressed
    try:  # opened without blocking or following a link, then checked on the descriptor itself
        fd = os.open(  # noqa: TID251 - a file the host admin names, read once, not under /data
            _text(p, "path"), os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC
        )
        with os.fdopen(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise OSError
            data = handle.read(limit + 1)
    except OSError:
        raise CodedRefusal("import.tachibk_invalid", "unreadable") from None
    profile = _optional(p, "profile")
    profile_id = None
    if profile is not None:
        profile_id = ops.tachibk_import.profile_id(profile)
        if profile_id is None:
            raise CodedRefusal("import.tachibk_not_found", t("local_cli.profile_unknown"))
    try:
        view = ops.tachibk_import.preview(by, data, profile_id=profile_id)
    except TachibkRefusedError as refused:
        raise CodedRefusal(refused.code, refused.reason) from None
    except TachibkImportError as refused:
        raise CodedRefusal(refused.code, refused.code) from None
    return {k: v for k, v in view.__dict__.items() if k != "items"}


def _import_tachibk_apply(ops: OpsServices, by: Principal, p: Params) -> object:
    try:
        done = ops.tachibk_import.apply(by, _text(p, "id"))
    except TachibkImportError as refused:
        raise CodedRefusal(refused.code, refused.code) from None
    return done.__dict__


def _follow(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.follows.follow(
        _text(p, "source_key"), _text(p, "remote_id"), requester_user_id=user_of(by)
    )


def _gap_ack(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.follows.gap_ack(
        _text(p, "edition_id"), _text(p, "number"),
        track=_text(p, "track"), segment=str(p.get("segment") or ""),
        undo=p.get("undo") is True, actor_id=user_of(by),
    )  # fmt: skip


def _follow_check(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.follows.check(_text(p, "edition_id"))


def _unfollow(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.follows.unfollow(
        _text(p, "source_key"), _text(p, "remote_id"),
        remove_upstream=_flag(p, "remove_upstream"), confirm=_flag(p, "confirm"),
    )  # fmt: skip


def _source_search(ops: OpsServices, _by: Principal, p: Params) -> object:
    filters = p.get("filters")
    return ops.acquire.search(
        _text(p, "source_key"), _text(p, "query", required=False),
        filters=dict(filters) if isinstance(filters, Mapping) else None,
        cursor=_optional(p, "cursor"),
    )  # fmt: skip


def _source_filters(ops: OpsServices, _by: Principal, p: Params) -> object:
    return {"filters": ops.acquire.filters(_text(p, "source_key"))}


def _acquire(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.acquire.acquire(
        url=_optional(p, "url"), source_key=_optional(p, "source_key"),
        remote_id=_optional(p, "remote_id"), unit=_optional(p, "unit"),
        requester_user_id=user_of(by),
    )  # fmt: skip


def _relink(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.library.relink(
        _text(p, "work_id"), source_key=_text(p, "source_key"), remote_id=_text(p, "remote_id"),
        lang=_optional(p, "lang"), replaces=_optional(p, "replaces"), principal=by,
    )  # fmt: skip


def _withdraw_plan(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.withdraw_plan(_optional(p, "shelf_id"), _optional(p, "destination_id"))


def _withdraw_apply(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.library.withdraw_apply(
        if_match=_text(p, "if_match"), shelf_id=_optional(p, "shelf_id"),
        destination_id=_optional(p, "destination_id"), principal=by,
    )  # fmt: skip


def _shelf_purge_upstream(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.library.shelf_purge_upstream(
        shelf=_text(p, "shelf"), enabled=bool(p.get("enabled")), principal=by
    )


def _shelf_link_mode(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.library.shelf_link_mode(
        shelf=_text(p, "shelf"), link_mode=_text(p, "link_mode"), principal=by
    )


def _rate(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.rating.rate(
        _text(p, "age"),
        work_id=_optional(p, "work_id"),
        edition_id=_optional(p, "edition_id"),
        principal=by,
    )


def _attach_list(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.attach.attachments()


def _attach_detach(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.attach.separate(_text(p, "attach_id"), principal=by)


def _attach_plan(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.attach.plan(_text(p, "attach_id"))


def _attach_confirm(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.attach.confirm(_text(p, "attach_id"), confirm=_text(p, "confirm"), principal=by)


def _attach_decline(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.attach.decline(_text(p, "attach_id"), principal=by)


def _edition_merge(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.edition_merge.merge(
        _text(p, "keep"), _text(p, "drop"), confirm=_optional(p, "confirm"), principal=by
    )


def _edition_merge_proposals(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.edition_merge.proposals(_text(p, "keep"), _text(p, "drop"), principal=by)


def _rate_pending(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.rating.pending(_text(p, "age"))


def _rate_batch(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.rating.rate_batch(_text(p, "age"), confirm=_text(p, "confirm"), principal=by)


def _root_takeover(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.root_takeover(_text(p, "root"), principal=by)


def _root_reinit(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.root_reinit(_text(p, "root"), principal=by)


def _root_restored(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.root_restored(_text(p, "root"), principal=by)


def _store_reinit(ops: OpsServices, by: Principal, _p: Params) -> object:
    return ops.store_reinit(principal=by)


def _restore_acknowledge(ops: OpsServices, by: Principal, _p: Params) -> object:
    return {"ok": True, "passkey_changes": ops.restore_acknowledge(principal=by)}


def _rebaseline_inodes(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.reconcile_rebaseline_inodes(_optional(p, "destination_id"))


def _probe(ops: OpsServices, _by: Principal, p: Params) -> object:
    return ops.library.probe(_text(p, "folder"))


def _maintenance_status(ops: OpsServices, _by: Principal, _p: Params) -> object:
    return ops.maintenance.status()


def _maintenance_on(ops: OpsServices, by: Principal, _p: Params) -> object:
    return ops.maintenance.enter(principal=by)


def _maintenance_off(ops: OpsServices, by: Principal, _p: Params) -> object:
    return ops.maintenance.leave(principal=by)


def _queue_pause(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.maintenance.pause(_optional(p, "source"), principal=by)


def _queue_resume(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.maintenance.resume(_optional(p, "source"), principal=by)


def _job_cancel(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.maintenance.cancel(_text(p, "job_id"), principal=by)


def _job_replay(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.maintenance.replay(_text(p, "job_id"), principal=by)


def _job_priority(ops: OpsServices, by: Principal, p: Params) -> object:
    return ops.maintenance.set_priority(
        _text(p, "job_id"), _text(p, "priority_class"), principal=by
    )


# method -> (implementation, the reserved action it performs, if any)
OPS_METHODS: Mapping[str, tuple[OpsMethod, str | None]] = {
    "ops.status": (_status, None),
    "ops.missing_list": (_missing_list, None),
    "ops.missing_resolve": (_missing_resolve, None),
    "ops.series_resume": (_series_resume, None),
    "ops.jobs_list": (_jobs_list, None),
    "ops.jobs_retry": (_jobs_retry, None),
    "ops.jobs_run": (_jobs_run, None),
    "ops.target_recheck": (_target_recheck, None),
    "ops.target_reconnect": (_target_reconnect, None),
    "ops.target_rotate_key": (_target_rotate_key, "target.rotate_key"),
    "ops.source_set_secret": (_source_set_secret, "source.set_secret"),
    "ops.source_recheck": (_source_recheck, None),
    "ops.source_reconnect": (_source_reconnect, None),
    "ops.edition_set_lang": (_edition_set_lang, None),
    "ops.edition_set_series_name": (_edition_set_series_name, None),
    "ops.restore_adopt": (_restore_adopt, "reconcile.confirm_deletion"),
    "ops.restore_forget_root": (_restore_forget_root, "reconcile.forget_root"),
    "ops.tombstone_accept_lost_keyring": (_accept_lost_keyring, "tombstone.accept_lost_keyring"),
    "ops.secrets_import": (_secrets_import, "secrets.import"),
    "ops.tombstone_set_aside_journal": (_set_aside_journal, "tombstone.set_aside_journal"),
    "ops.tombstone_rekey": (_tombstone_rekey, "tombstone.rekey"),
    "ops.tombstone_flush": (_tombstone_flush, None),
    "ops.tombstone_lift": (_tombstone_lift, "tombstone.lift"),
    "ops.trash_empty": (_empty_trash, "trash.empty"),
    "ops.tombstone_list": (_tombstone_list, None),
    "ops.adopt_set_follow_from": (_set_follow_from, None),
    "ops.adopt_set_coverage": (_set_coverage, None),
    "ops.adopt_confirm_migration": (_confirm_migration, None),
    "ops.pair_propose": (_pair_propose, None),
    "ops.pair_confirm": (_pair_confirm, None),
    "ops.pair_auto": (_pair_auto, None),
    "ops.pair_decline": (_pair_decline, None),
    "ops.migration_report": (_migration_report, None),
    "ops.repatriate_plan": (_repatriate_plan, None),
    "ops.repatriate_apply": (_repatriate_apply, None),
    "ops.repatriate_check": (_repatriate_check, None),
    "ops.detach_restore_upstream": (_give_back, None),
    "ops.target_remove_preview": (_target_remove_preview, None),
    "ops.target_remove": (_target_remove, "destination.remove_all"),
    "ops.detach_full_preview": (_full_detach_preview, None),
    "ops.detach_full": (_full_detach, "detach.full"),
    "ops.purge": (_purge, "purge.now"),
    "ops.kept_ack": (_kept_ack, "purge.now"),
    "ops.purge_checkpoint": (_settle_log, None),
    "ops.leftovers_plan": (_leftovers_plan, None),
    "ops.leftovers_apply": (_leftovers_apply, "purge.now"),
    "ops.probe": (_probe, None),
    "ops.withdraw_plan": (_withdraw_plan, None),
    "ops.withdraw_apply": (_withdraw_apply, "shelf.withdraw"),
    "ops.shelf_purge_upstream": (_shelf_purge_upstream, "shelf.purge_upstream"),
    "ops.shelf_link_mode": (_shelf_link_mode, None),
    "ops.relink": (_relink, None),
    "ops.rate": (_rate, "rate"),
    "ops.rate_pending": (_rate_pending, None),
    "ops.rate_batch": (_rate_batch, "rate"),
    "ops.attach_list": (_attach_list, None),
    "ops.attach_detach": (_attach_detach, "rate"),
    "ops.attach_plan": (_attach_plan, None),
    "ops.attach_confirm": (_attach_confirm, "rate"),
    "ops.attach_decline": (_attach_decline, None),
    "ops.edition_merge": (_edition_merge, "edition.merge"),
    "ops.edition_merge_proposals": (_edition_merge_proposals, "edition.merge"),
    "ops.root_takeover": (_root_takeover, "root.takeover"),
    "ops.root_reinit": (_root_reinit, "root.reinit"),
    "ops.root_restored": (_root_restored, None),
    "ops.store_reinit": (_store_reinit, "store.reinit"),
    "ops.restore_acknowledge": (_restore_acknowledge, "restore.acknowledge"),
    "ops.rebaseline_inodes": (_rebaseline_inodes, None),
    "ops.intents_list": (_intents_list, None),
    "ops.intents_resolve": (_intents_resolve, "intents.resolve"),
    "ops.revisions_list": (_revisions_list, None),
    "ops.revisions_apply": (_revisions_apply, "revisions.apply"),
    "ops.revisions_force": (_revisions_force, "revisions.force"),
    "ops.normalize_migrate": (_normalize_migrate, "normalize.migrate"),
    "ops.source_migrate_ids": (_source_migrate_ids, "source.migrate_ids"),
    "ops.plugin_migrate_to": (_plugin_migrate_to, "plugin.migrate_to"),
    "ops.content_reneutralize": (_content_reneutralize, None),
    "ops.meta_rebuild": (_meta_rebuild, None),
    "ops.meta_check": (_meta_check, None),
    "ops.meta_enrich": (_meta_enrich, None),
    "ops.meta_calendar": (_meta_calendar, None),
    # a provider key is a secret: the reserved action of the other secrets (`source.set_secret`)
    "ops.meta_provider_key_set": (_meta_provider_key_set, "source.set_secret"),
    "ops.meta_provider_key_clear": (_meta_provider_key_clear, "source.set_secret"),
    "ops.meta_provider_key_status": (_meta_provider_key_status, None),
    "ops.meta_lock": (_meta_lock, None),
    "ops.meta_unlock": (_meta_unlock, None),
    "ops.edition_renumber_id": (_edition_renumber_id, None),
    "ops.edition_list": (_edition_list, None),
    "ops.coverage_resplit_propose": (_coverage_resplit_propose, "coverage.resplit"),
    "ops.coverage_resplit_apply": (_coverage_resplit_apply, "coverage.resplit"),
    "ops.contributor_set_died_for_france": (
        _contributor_set_died_for_france,
        "contributor.set_died_for_france",
    ),
    "ops.export_all": (_export_all, "export.all"),
    "ops.import_all": (_import_all, "import.all"),
    "ops.export_item_show": (_export_item_show, None),
    "ops.backfill_estimate": (_backfill_estimate, None),
    "ops.backfill_start": (_backfill_start, None),
    "ops.import_scan": (_import_scan, None),
    "ops.import_tree": (_import_tree, None),
    "ops.import_regroup": (_import_regroup, "import.regroup"),
    "ops.normalize_pages": (_normalize_pages, None),
    "ops.assemble_volume": (_assemble_volume, None),
    "ops.import_tachibk_preview": (_import_tachibk_preview, "import.tachibk"),
    "ops.import_tachibk_apply": (_import_tachibk_apply, "import.tachibk"),
    "ops.request_from_list": (_request_from_list, None),
    "ops.request_from_list_for_profile": (_request_from_list_for_profile, "reading_shelf.attach"),
    "ops.follow": (_follow, None),
    "ops.unfollow": (_unfollow, None),
    "ops.follow_gap_ack": (_gap_ack, None),
    "ops.follow_check": (_follow_check, None),
    "ops.source_search": (_source_search, None),
    "ops.source_filters": (_source_filters, None),
    "ops.acquire": (_acquire, None),
    "ops.maintenance_status": (_maintenance_status, None),
    "ops.maintenance_on": (_maintenance_on, "maintenance.enter"),
    "ops.maintenance_off": (_maintenance_off, "maintenance.exit"),
    "ops.queue_pause": (_queue_pause, "queue.control"),
    "ops.queue_resume": (_queue_resume, "queue.control"),
    "ops.job_cancel": (_job_cancel, "queue.control"),
    "ops.job_replay": (_job_replay, "queue.control"),
    "ops.job_priority": (_job_priority, "queue.control"),
}


# What the operating surface may do without writing: reading, and the `status` of the maintenance
# mode. While the mode is on (EF-INT-018) these and `maintenance off` are the only methods that run;
# every other one, a method added tomorrow included, is refused (closed by default).
READS = frozenset(
    {
        "ops.status", "ops.missing_list", "ops.jobs_list", "ops.pair_propose",
        "ops.migration_report", "ops.repatriate_plan", "ops.repatriate_check",
        "ops.intents_list", "ops.withdraw_plan", "ops.backfill_estimate", "ops.meta_check",
        "ops.rate_pending", "ops.attach_list", "ops.source_search", "ops.source_filters",
        "ops.edition_list", "ops.export_item_show", "ops.maintenance_status",
        "ops.target_remove_preview", "ops.detach_full_preview", "ops.meta_provider_key_status",
    }
)  # fmt: skip
MAINTENANCE_OPEN = READS | {"ops.maintenance_off"}

# While the instance is `restored_behind` (the database older than the disks, EF-INT-026) nothing
# of the operating surface writes, even before the first start that follows the restore has frozen
# the roots; what stays: reading, the exits of the restore, and `secrets import` (its /data half).
READS_AND_RESTORE_EXITS = READS | {
    "ops.restore_adopt", "ops.restore_forget_root", "ops.restore_acknowledge",
    "ops.tombstone_set_aside_journal",
    "ops.secrets_import",
    "ops.tombstone_accept_lost_keyring",
}  # fmt: skip


def run_ops_method(ops: OpsServices, principal: Principal, method: str, params: Params) -> object:
    """One call, refusals as `RpcError` (the socket) with the catalog code in `data`."""
    implementation, _reserved = OPS_METHODS[method]
    try:
        if method not in MAINTENANCE_OPEN and ops.maintenance_active():
            raise CodedRefusal("maintenance.active", t("local_cli.maintenance_active"))
        if method not in READS_AND_RESTORE_EXITS and ops.restored_behind():
            raise CodedRefusal(
                "instance.restored_behind",
                t("local_cli.restored_behind"),
            )
        return implementation(ops, principal, params)
    except (OpsError, HeadlessError, BindingError) as error:
        raise RpcError(APPLICATION_ERROR, str(error), {"code": error.code}) from None


class LocalChannel:
    """The server is stopped: this process calls the services itself, as the host's admin."""

    def __init__(self, ops: OpsServices) -> None:
        self._principal = principal_for_peer(Peer(os.getpid(), os.getuid(), os.getgid()))
        self._ops = ops

    def call(self, method: str, **params: object) -> Any:
        try:
            return run_ops_method(self._ops, self._principal, method, params)
        except RpcError as error:
            code = (error.data or {}).get("code", "")
            raise OpsRefusal(str(code), str(error)) from None


class SocketChannel:
    def __init__(self, path: Path) -> None:
        self._path = path

    def call(self, method: str, **params: object) -> Any:
        try:
            return call(self._path, method, {k: v for k, v in params.items() if v is not None})
        except RpcFailure as failure:
            code = (failure.data or {}).get("code")
            if isinstance(code, str):
                raise OpsRefusal(code, failure.message) from None
            raise
