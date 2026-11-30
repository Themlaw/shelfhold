"""`/api/v1/imports`: the import folder from the settings (EF-SRC-012, EF-INT-009).

- `GET /imports/folder` is what the folder decided, file by file (`import_entry`): the files taken
  in, the ones still settling, the ones refused with the reason in the words of the caller's
  language. Admin only: it names files. Whether the folder is on at all (`configured`) is part of
  the answer, so that the screen says so instead of showing an empty list.
- `POST /imports/scan` asks for the scan now: the scheduled job (`import scan`) is due at once and
  the server's next tick starts it. Nothing is read in the request.
- `POST /imports/tree` is `import tree <path> [--dry-run]`: an existing Suwayomi download tree is
  read from a folder of the server and filed, nothing downloaded again, the tree never changed.
  The reserved action `import.tree`: a fresh admin session, never a key. Preview first (`dry_run`),
  then the same call with `dry_run: false`.

The twin of each command calls the same service as the command, so no second door opens.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from shelfhold.i18n import negotiate, t_lang
from shelfhold.identity.public import RESERVED_ACTIONS, Principal
from shelfhold.interfaces.http_api.auth import reserved_action
from shelfhold.interfaces.http_api.ops import refusals
from shelfhold.interfaces.http_api.problems import ProblemError
from shelfhold.interfaces.http_api.stats import require_admin
from shelfhold.ops import OpsServices
from shelfhold.ops.errors import ExitUnavailableError
from shelfhold.ops.import_entries import SCAN_JOB_KIND, read_entries

__all__ = ["build_import_folder_router"]

Admin = Annotated[Principal, Depends(require_admin)]
_TREE = reserved_action(RESERVED_ACTIONS["import.tree"])
State = Literal["refused", "seen", "stored", "removed"]


class ImportEntryOut(BaseModel):
    path: str
    size: int
    state: State
    reason: str | None  # the closed code of a refusal
    message: str | None  # the same, in the caller's language
    first_seen_at: datetime
    decided_at: datetime | None


class ImportFolderOut(BaseModel):
    configured: bool
    folder: str | None = None  # where the folder is, as the server sees it: said on the screen
    counts: dict[str, int]
    entries: list[ImportEntryOut]
    truncated: bool  # more lines than the screen carries: the counts say how many


class ImportScanOut(BaseModel):
    queued: bool = True


class ImportTreeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=4096)  # an absolute folder of the server
    dry_run: bool = True


class ImportVerdictOut(BaseModel):
    path: str
    code: str | None
    message: str | None


class ImportOutcomeOut(BaseModel):
    path: str
    state: str
    code: str | None
    message: str | None
    kind: str | None


class ImportTreeOut(BaseModel):
    dry_run: bool
    ready: list[str]
    waiting: list[ImportVerdictOut]
    refused: list[ImportVerdictOut]
    outcomes: list[ImportOutcomeOut]


def _message(code: str | None, language: str) -> str | None:
    if not code:
        return None
    try:
        return t_lang(f"errors.{code}.title", language=language)
    except KeyError:  # a code with no text of its own is shown as the code alone
        return None


def _folder_of(get_ops: Callable[[], OpsServices]) -> str | None:
    """The folder to import from, or None. A host without the import service answers none, not 500."""
    try:
        folder = get_ops().import_folder.folder
    except ExitUnavailableError:
        return None
    return None if folder is None else str(folder)


def _configured(get_ops: Callable[[], OpsServices]) -> bool:
    return _folder_of(get_ops) is not None


def build_import_folder_router(
    get_ops: Callable[[], OpsServices], get_engine: Callable[[], Any]
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/imports", tags=["imports"])

    @router.get("/folder", response_model=ImportFolderOut, operation_id="import_folder_state")
    def folder(request: Request, _admin: Admin) -> ImportFolderOut:
        language = negotiate(request.headers.get("accept-language"))
        where = _folder_of(get_ops)
        seen = read_entries(get_engine())
        return ImportFolderOut(
            configured=where is not None,
            folder=where,
            counts=seen["counts"],
            entries=[
                ImportEntryOut(**e, message=_message(e["reason"], language))
                for e in seen["entries"]
            ],
            truncated=seen["truncated"],
        )

    @router.post(
        "/scan", status_code=202, response_model=ImportScanOut, operation_id="import_scan_now"
    )
    def scan_now(_admin: Admin) -> ImportScanOut:
        ops = get_ops()
        if not _configured(get_ops):
            raise ProblemError("import.not_configured")
        with refusals():
            ops.jobs_run_now(SCAN_JOB_KIND)
        return ImportScanOut()

    @router.post("/tree", response_model=ImportTreeOut, operation_id="import_tree")
    def tree(
        request: Request, body: ImportTreeIn, _principal: Annotated[Principal, Depends(_TREE)]
    ) -> ImportTreeOut:
        language = negotiate(request.headers.get("accept-language"))
        with refusals():
            report = get_ops().import_folder.tree(body.path, dry_run=body.dry_run)
        return ImportTreeOut(
            dry_run=report["dry_run"],
            ready=list(report["ready"]),
            waiting=[
                ImportVerdictOut(**v, message=_message(v["code"], language))
                for v in report["waiting"]
            ],
            refused=[
                ImportVerdictOut(**v, message=_message(v["code"], language))
                for v in report["refused"]
            ],
            outcomes=[
                ImportOutcomeOut(**o, message=_message(o["code"], language))
                for o in report["outcomes"]
            ],
        )

    return router
