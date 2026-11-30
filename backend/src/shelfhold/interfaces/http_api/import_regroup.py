"""`/api/v1/imports/regroup`: gather the files imported one by one into series (EF-BIB-025).

The reserved action `import.regroup` (the same as `shelfhold import regroup`): a fresh admin
session,
never an API key, a device token, a member or a child. One route, two uses:

- `POST {"apply": false}` (the default) is the plan: the series that would be made or joined, the
  Works that would be gathered, the Works left as they are. Nothing is written;
- `POST {"apply": true}` does it, one series per transaction, for at most `budget_s` seconds
  (default 20, at most 120). The answer says how many series a next call still has to do
  (`remaining`): the screen calls again until it is 0. A call that finds nothing to do answers
  `series: 0, remaining: 0`; an interrupted run is finished by the next one.

Reading progress, favourites and notes of the Works gathered follow the series. Nothing in the
answer is a path of the host.
"""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from shelfhold.identity.public import RESERVED_ACTIONS, Principal
from shelfhold.interfaces.http_api.auth import reserved_action
from shelfhold.interfaces.http_api.ops import refusals
from shelfhold.ops import OpsServices

__all__ = ["build_import_regroup_router"]

_ACTION = RESERVED_ACTIONS["import.regroup"]
Regrouper = Annotated[Principal, Depends(reserved_action(_ACTION))]
MAX_BUDGET_S = 120.0


class RegroupIn(BaseModel):
    apply: bool = False
    budget_s: float = Field(default=20.0, gt=0, le=MAX_BUDGET_S)


class RegroupGroupOut(BaseModel):
    title: str
    units: int
    numbers: list[str]  # the place of each file in the series; empty: unnumbered
    authors: list[str]
    joins_existing: bool
    works: list[str]  # the Works that would be gathered


class RegroupDoneOut(BaseModel):
    title: str
    units: int
    merged: int
    work: str


class RegroupConflictOut(BaseModel):
    series: str
    work: str
    number: str


class RegroupOut(BaseModel):
    applied: bool
    groups: list[RegroupGroupOut] = []  # the plan (preview)
    merged_works: int
    alone: int = 0  # Works left as they are (a book of its own, or nothing to read)
    unreadable: int = 0
    series: int = 0  # applied: series made or joined
    done: list[RegroupDoneOut] = []
    # a place already taken in the series: left where it was
    conflicts: list[RegroupConflictOut] = []
    remaining: int = 0  # applied: series a next call still has to do


def build_import_regroup_router(get_ops: Callable[[], OpsServices]) -> APIRouter:
    router = APIRouter(prefix="/api/v1/imports", tags=["imports"])

    @router.post("/regroup")
    async def regroup(body: RegroupIn, _principal: Regrouper) -> RegroupOut:
        def run() -> dict[str, object]:
            with refusals():
                return get_ops().import_folder.regroup(apply=body.apply, budget_s=body.budget_s)

        return RegroupOut(**await run_in_threadpool(run))  # type: ignore[arg-type]

    return router
