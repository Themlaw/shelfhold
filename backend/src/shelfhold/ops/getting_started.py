"""The getting-started checklist: what a new instance still lacks, read from the instance itself.

Every step is a fact the database (and the keyring) already holds: a source is configured, a shelf
exists, a backup ran. Nothing is ticked by hand, except that the administrator may set a step
aside ("later") or, for the reader step alone, say that they read in Shelfhold. Those two choices
are the only thing this module writes, in one `app_setting` row: they decide how a step is
shown, never what the instance does. Only the account is required.

The shelves are the one step that asks two facts: a shelf exists **and** no series of a source
waits for one (`follow_notice`, one row per series, L92). A shelf that exists is not enough: a
library of series nobody can file is not a library.

Nothing in the answer is a secret, a path or an address.
"""

from __future__ import annotations

import json
from collections.abc import Collection
from typing import Any, Final, Literal

import sqlalchemy as sa
from sqlalchemy import Connection, Engine

from shelfhold.acquisition.application.discovery import LEGACY_SHELF_KEY
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.schema import acquisition, export, identity, platform
from shelfhold.ops.status import jurisdiction_report

__all__ = [
    "STEP_IDS",
    "Choice",
    "awaiting_shelf_count",
    "clear_choice",
    "getting_started",
    "remaining_count",
    "set_choice",
]

CHOICES_KEY = "onboarding.choices"  # {step id: "later" | "chosen"}
STEP_IDS: Final = (
    "account",
    "sources",
    "readers",
    "shelves",
    "devices",
    "profiles",
    "backup",
    "keyring",
    "jurisdiction",
)
Choice = Literal["later", "chosen"]
_CHOICES: Final = ("later", "chosen")
_CHOSEN_ALLOWED: Final = ("readers",)  # "I read in Shelfhold": the one step that has a third way
_REQUIRED: Final = ("account",)


def _read_choices(connection: Connection) -> dict[str, str]:
    raw = connection.execute(
        sa.select(platform.app_setting.c.value).where(platform.app_setting.c.key == CHOICES_KEY)
    ).scalar()
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        step: choice
        for step, choice in data.items()
        if step in STEP_IDS and choice in _CHOICES and step not in _REQUIRED
    }


def _write_choices(connection: Connection, choices: dict[str, str]) -> None:
    value = json.dumps(dict(sorted(choices.items())))
    table = platform.app_setting
    updated = connection.execute(
        sa.update(table).where(table.c.key == CHOICES_KEY).values(value=value)
    )
    if updated.rowcount == 0:
        connection.execute(sa.insert(table).values(key=CHOICES_KEY, value=value))


def set_choice(engine: Engine, step: str, choice: str) -> None:
    """Set a step aside (`later`) or, for the reader step, mark it `chosen`. A step the checklist
    does not know, the required one, or a choice the step does not offer is a `ValueError`."""
    if step not in STEP_IDS or step in _REQUIRED:
        raise ValueError("unknown step")
    if choice not in _CHOICES or (choice == "chosen" and step not in _CHOSEN_ALLOWED):
        raise ValueError("unknown choice")
    with write_transaction(engine) as connection:  # read and write under the lock: no lost choice
        choices = _read_choices(connection)
        choices[step] = choice
        _write_choices(connection, choices)


def clear_choice(engine: Engine, step: str) -> None:
    if step not in STEP_IDS or step in _REQUIRED:
        raise ValueError("unknown step")
    with write_transaction(engine) as connection:
        choices = _read_choices(connection)
        if choices.pop(step, None) is not None:
            _write_choices(connection, choices)


def _count(connection: Connection, query: sa.Select[Any]) -> int:
    return int(connection.execute(query).scalar_one())


def awaiting_shelf_count(
    connection: Connection, *, active_sources: Collection[str] | None = None
) -> int:
    """The series the sources hold that no shelf can take yet: one row per series in
    `follow_notice`, written by the follow cycle (EF-SRC-009). Read here, and by the home band,
    without asking the service anything.

    The key of a row names its source (`plugin:digest`): a row of a source that is off is kept
    but not counted, and the one row of the shape before L92 counts for none."""
    notice = acquisition.follow_notice
    query = (
        sa.select(sa.func.count())
        .select_from(notice)
        .where(notice.c.kind == "awaiting_shelf", notice.c.key_hash != LEGACY_SHELF_KEY)
    )
    if active_sources is not None:
        query = query.where(
            sa.or_(*(notice.c.key_hash.startswith(f"{source}:") for source in active_sources))
            if active_sources
            else sa.false()
        )
    return _count(connection, query)


def _facts(
    connection: Connection,
    *,
    keyring_exported: bool,
    active_sources: Collection[str] | None,
    awaiting_shelf: int,
) -> dict[str, dict[str, int | bool]]:
    """What the instance holds for each step: a count, or whether it is done. `active_sources` is
    the keys of the sources that are switched on: a row left by marking a library "family" while
    the library is off is no source at work. None counts every row."""
    role = identity.user.c.role
    jurisdiction = jurisdiction_report(connection)
    shelves = _count(connection, sa.select(sa.func.count()).select_from(export.shelf))
    return {
        "account": {
            "count": _count(
                connection,
                sa.select(sa.func.count()).where(role == "admin").select_from(identity.user),
            )
        },
        "sources": {
            "count": _count(
                connection,
                sa.select(sa.func.count())
                .select_from(acquisition.source_config)
                .where(acquisition.source_config.c.plugin_id.in_(sorted(active_sources)))
                if active_sources is not None
                else sa.select(sa.func.count()).select_from(acquisition.source_config),
            )
        },
        "readers": {
            "count": _count(
                connection, sa.select(sa.func.count()).select_from(export.export_target)
            )
        },
        "shelves": {
            # a shelf that exists and no series waiting for one: the step is done on both
            "count": shelves,
            "done": bool(shelves) and awaiting_shelf == 0,
        },
        "devices": {
            "count": _count(
                connection,
                sa.select(sa.func.count())
                .select_from(identity.device)
                .where(identity.device.c.revoked_at.is_(None)),
            )
        },
        "profiles": {
            "count": _count(
                connection,
                sa.select(sa.func.count())
                .select_from(identity.user)
                .where(role.in_(("member", "child"))),
            )
        },
        "backup": {
            "count": _count(
                connection,
                sa.select(sa.func.count())
                .select_from(platform.backup_run)
                .where(platform.backup_run.c.state == "ok"),
            )
        },
        "keyring": {"done": keyring_exported},
        "jurisdiction": {"done": bool((jurisdiction or {}).get("confirmed"))},
    }


def getting_started(
    engine: Engine, *, keyring_exported: bool, active_sources: Collection[str] | None = None
) -> dict[str, object]:
    """`{"steps": [{"id", "state", "count"}...], "remaining": n}`.

    `state` is `done` (the instance holds it), `chosen` (the administrator said so), `later` (set
    aside) or `todo`. `remaining` counts the steps still `todo`: the number the menu shows.
    `awaiting_shelf` is the number of series a source holds that no shelf can take yet: the home
    band reads it to say how many series wait for a shelf."""
    with engine.connect() as connection:
        awaiting_shelf = awaiting_shelf_count(connection, active_sources=active_sources)
        facts = _facts(
            connection,
            keyring_exported=keyring_exported,
            active_sources=active_sources,
            awaiting_shelf=awaiting_shelf,
        )
        choices = _read_choices(connection)
    steps: list[dict[str, object]] = []
    remaining = 0
    for step in STEP_IDS:
        fact = facts[step]
        count = fact.get("count")
        done = bool(fact["done"]) if "done" in fact else bool(count)
        if done:
            state = "done"
        elif choices.get(step) == "chosen":
            state = "chosen"
        elif choices.get(step) == "later":
            state = "later"
        else:
            state = "todo"
            remaining += 1
        entry: dict[str, object] = {"id": step, "state": state}
        if isinstance(count, int):
            entry["count"] = count
        steps.append(entry)
    return {"steps": steps, "remaining": remaining, "awaiting_shelf": awaiting_shelf}


def remaining_count(engine: Engine, *, keyring_exported: bool) -> int:
    return int(str(getting_started(engine, keyring_exported=keyring_exported)["remaining"]))
