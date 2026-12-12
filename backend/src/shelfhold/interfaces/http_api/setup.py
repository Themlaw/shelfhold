"""`/api/v1/setup/*`: the routes of the first-run wizard behind the screens "Kavita" and
"Dossier" (L39, EF-UX-001, EF-UX-002).

The Kavita connection of the second screen is `POST /api/v1/targets` (`headless.py`): the
credentials are exchanged for a named, expiring key and never stored, logged or answered; the
wizard adds no second door for them. Here: the state the screens read, the shared-folder probe
that Kavita reads, the adoption of an existing library (preview, then confirmation on the
fingerprint) and the making of a new one.

Every route is the admin's, never a key (`admin_risk.accept`, the reserved
action of the Kavita connection itself): the member, the child and a key are refused, and so is
an admin whose session is stale. Each call leaves a line in the audit.
"""

from collections.abc import Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from shelfhold.export.domain.bindings import BindingError
from shelfhold.headless import HeadlessAdmin
from shelfhold.headless.actor import Actor
from shelfhold.headless.admin import SHELF_SUBPATH_PATTERN, shelf_subpath
from shelfhold.headless.errors import HeadlessError
from shelfhold.identity.public import RESERVED_ACTIONS, Principal, audit_actor
from shelfhold.infrastructure.http_headers import attachment_disposition
from shelfhold.interfaces.http_api.auth import require_admin_surface, reserved_action
from shelfhold.interfaces.http_api.ops import refusals
from shelfhold.interfaces.http_api.problems import ProblemError
from shelfhold.ops import OpsServices

__all__ = ["build_setup_router"]

_RISK = RESERVED_ACTIONS["admin_risk.accept"]
Admin = Annotated[Principal, Depends(reserved_action(_RISK))]  # one line in the audit per call
# The two writes of part 2 that are reserved actions of their own, with their own audit line: the
# keyring leaves the instance (a fresh session, never a key) and the sources a child may search
# are chosen (parental control)
# The shelf of the wizard is the parental decision of `shelf create` and `POST /shelves` (the age
# ceiling of a new shelf): the same reserved action, so the audit and the rules of freshness are
# theirs, not those of an acceptance of risk.
CeilingAdmin = Annotated[
    Principal, Depends(reserved_action(RESERVED_ACTIONS["shelf.max_age_rating"]))
]
KeyringAdmin = Annotated[Principal, Depends(reserved_action(RESERVED_ACTIONS["secrets.export"]))]
FamilyAdmin = Annotated[Principal, Depends(reserved_action(RESERVED_ACTIONS["source.mark_family"]))]


class WizardTargetOut(BaseModel):
    id: str
    name: str
    kind: str  # the server's kind, for the words of the screen (« Kavita »), never an address
    key_expires_at: str | None  # when the dedicated key lapses; the key itself is never shown


class WizardDestinationOut(BaseModel):
    id: str
    target_id: str
    adopted: bool
    linked: bool


class WizardShelfOut(BaseModel):
    name: str
    phrase: str  # the sentence the admin reads: where the files of this shelf go
    created: bool  # the instance holds it (else it is one the wizard proposes to make)
    linked: bool  # a reader reads it: a destination of this shelf exists
    adult: bool  # no ceiling, or 18+: a series of a source may be filed on it (EF-EXP-050)


class WizardFollowingOut(BaseModel):
    """What a source brings: the size of the library its last cycle listed (L92)."""

    key: str
    series: int


class WizardSourceOut(BaseModel):
    key: str
    family: bool  # open to the family search of a child (D13)


class WizardJurisdictionOut(BaseModel):
    country: str  # what the locale suggested until the admin confirms it
    confirmed: bool


class WizardStateOut(BaseModel):
    targets: list[WizardTargetOut]
    destinations: list[WizardDestinationOut]
    first_run: bool
    shelves: list[WizardShelfOut]
    sources: list[WizardSourceOut]
    following: list[WizardFollowingOut]  # the sources that follow series, with how many
    awaiting_shelf: int  # the series a source holds that no shelf can take yet (EF-SRC-009)
    keyring_exported: bool  # the server's word: the screen never decides it
    jurisdiction: WizardJurisdictionOut


class WizardWriteProbeOut(BaseModel):
    ok: bool
    cause: str | None
    failed_step: str | None


class WizardProbeOut(BaseModel):
    ok: bool
    write: WizardWriteProbeOut
    kavita_read: bool | Literal["no_library"] | None  # None: not asked (the write failed)
    yaml_hint: str | None  # the exact compose block that fixes what failed


class WizardVerdictOut(BaseModel):
    kind: Literal["under_library", "outside_library"]
    copy_needed: bool
    action: str


class WizardRootOut(BaseModel):
    path: str
    present: bool


class WizardToCheckOut(BaseModel):
    """A file whose first page or archive the decode worker or the safe opener refused: adopted
    all the same, never touched, for the admin to look at (`reason` is a code of a closed list)."""

    path: str
    reason: str


class WizardPreviewOut(BaseModel):
    fingerprint: str
    library_ref: str
    series: int
    files: int
    child_library: bool
    to_check: list[WizardToCheckOut]
    download_dir: WizardVerdictOut | None
    roots: list[WizardRootOut]


class WizardPreviewAccepted(BaseModel):
    """Body of the 202 of a preview that takes longer than a request may: ask `status_url`."""

    job_id: str
    status_url: str


class WizardPreviewStatusOut(BaseModel):
    status: Literal["running", "done"]
    job_id: str
    preview: WizardPreviewOut | None  # the report, once `done`


class WizardAdoptOut(BaseModel):
    adopted_files: int
    already_adopted: int
    series: int
    library_ref: str
    linked: bool


class WizardLibraryOut(BaseModel):
    library_ref: str
    linked: bool


class WizardDestinationIn(BaseModel):
    destination_id: str = Field(min_length=1)


class WizardPreviewIn(WizardDestinationIn):
    library_ref: str | None = None  # the Kavita library to adopt; by default the one on the folder
    download_dir: str | None = Field(default=None, min_length=1)  # where Suwayomi writes


class WizardAdoptIn(WizardDestinationIn):
    fingerprint: str = Field(min_length=1)  # what the preview showed: nothing else is adopted
    library_ref: str | None = None


class WizardLibraryIn(WizardDestinationIn):
    name: str = Field(min_length=1, max_length=128)
    library_type: str | None = None


class WizardShelfMakeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=128)
    target: str = Field(default="kavita", min_length=1, max_length=128)  # the name the wizard gave
    # "18+", "13+", "X": as on the host; "keep": a shelf that already exists, with its own ceiling
    max_age: str = Field(pattern=r"^(X|\d{1,2}\+?|keep)$")
    # one folder under the shared one, as `shelf create --subpath` takes it; never a path. Left
    # out, the server derives it from `name` (`shelf_subpath`): a name is not a path
    subpath: str | None = Field(default=None, pattern=SHELF_SUBPATH_PATTERN)


class WizardShelfMadeOut(BaseModel):
    shelf_id: str
    destination_id: str
    created: bool  # false: the shelf was already there, bound the same way


class KeyringExportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # In the body, never in a URL. Its length is the service's to judge, and no refusal carries
    # it back: the validation errors name where and what kind, never the input (`problems.py`).
    passphrase: str = Field(min_length=1, max_length=1024, repr=False)


class SourceFamilyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_keys: list[str] = Field(max_length=16)  # the sources that are family; the rest are not


class SourceFamilyOut(BaseModel):
    family: list[str]


class StepOut(BaseModel):
    id: Literal[
        "account", "sources", "readers", "shelves", "devices", "profiles", "backup", "keyring",
        "jurisdiction",
    ]  # fmt: skip
    state: Literal["done", "chosen", "later", "todo"]
    count: int | None = None  # what the instance holds for the step, when it is a count


class GettingStartedOut(BaseModel):
    steps: list[StepOut]
    remaining: int  # the steps still to do: what the menu shows
    awaiting_shelf: int = 0  # the series waiting for a shelf: the home band reads it (L92)


class StepChoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    choice: Literal["later", "chosen"]  # `chosen` only for the readers ("I read in Shelfhold")


def build_setup_router(
    get_ops: Callable[[], OpsServices], get_admin: Callable[[], HeadlessAdmin]
) -> APIRouter:
    router = APIRouter(prefix="/api/v1/setup", tags=["setup"])

    @router.get("/state")
    def wizard_state(_admin: Admin) -> WizardStateOut:
        with refusals():
            return WizardStateOut(**get_ops().wizard.state())

    @router.get("/steps")
    def getting_started(
        _admin: Annotated[Principal, Depends(require_admin_surface)],
    ) -> GettingStartedOut:
        """The checklist of a new instance, read from the instance itself. A read: no fresh
        session. The administrator alone (a member, a child and a read-only key are refused)."""
        with refusals():
            return GettingStartedOut(**get_ops().wizard.getting_started())

    @router.put("/steps/{step}", status_code=204)
    def set_step_choice(
        step: str, body: StepChoiceIn, _admin: Annotated[Principal, Depends(require_admin_surface)]
    ) -> Response:
        """Set a step aside, or say that one reads in Shelfhold. It changes how the checklist
        shows the step and nothing the instance does, so it is no reserved action and leaves no
        audit line."""
        with refusals():
            get_ops().wizard.set_step_choice(step, body.choice)
        return Response(status_code=204)

    @router.delete("/steps/{step}", status_code=204)
    def clear_step_choice(
        step: str, _admin: Annotated[Principal, Depends(require_admin_surface)]
    ) -> Response:
        with refusals():
            get_ops().wizard.clear_step_choice(step)
        return Response(status_code=204)

    @router.post("/shelf", status_code=201)
    def wizard_shelf(
        body: WizardShelfMakeIn,
        principal: CeilingAdmin,  # the reserved action of every other door that makes a shelf
    ) -> WizardShelfMadeOut:
        """The shelf linked to the reader the screen names (`target`, its name; `kavita` when the
        screen says nothing), made as `shelfhold shelf create` makes it (same service): the age
        ceiling and the family cap, the folder under a registered root, the reader's library and
        the audit of who may read it. The folder is `subpath` or, left out, the name made plain
        (`shelf_subpath`). The guard is that of `POST /shelves` (the reserved action
        `shelf.max_age_rating`: an admin session, never a key).
        """
        try:
            made = get_admin().shelf_create(
                name=body.name, max_age=body.max_age, target=body.target,
                subpath=body.subpath or shelf_subpath(body.name),
                actor=Actor(audit_actor(principal), principal.session_id, principal.auth_time),
            )  # fmt: skip
        except HeadlessError as error:
            # the folder of a shelf may be missing on a fresh install: the refusal names the one
            # the machine waits for (L91), and it is a sentence of ours, never the client's
            raise ProblemError(error.code, detail=str(error)) from None
        except BindingError as error:
            raise ProblemError(getattr(error, "code", "config.invalid_value")) from None
        return WizardShelfMadeOut(
            shelf_id=made.shelf_id, destination_id=made.destination_id, created=made.created
        )

    @router.post("/probe")
    def wizard_probe(body: WizardDestinationIn, _admin: Admin) -> WizardProbeOut:
        with refusals():
            return WizardProbeOut(**get_ops().wizard.probe(body.destination_id))

    @router.post(
        "/adoption/preview",
        response_model=None,
        responses={200: {"model": WizardPreviewOut}, 202: {"model": WizardPreviewAccepted}},
    )
    def wizard_adoption_preview(body: WizardPreviewIn, _admin: Admin) -> Any:
        """The preview probes the first page of every archive of the library in the decode
        worker, which takes minutes for a large one: it is a background task. A library read
        within a few seconds is answered `200` with the report; else `202`, and the report is
        read at `GET /adoption/preview/{job_id}` (M4 L36)."""
        with refusals():
            state = get_ops().wizard.adoption_preview_start(
                body.destination_id,
                library_ref=body.library_ref,
                download_dir=body.download_dir,
            )
        if state["status"] == "done":
            return WizardPreviewOut(**state["preview"])
        url = f"/api/v1/setup/adoption/preview/{state['job_id']}"
        accepted = WizardPreviewAccepted(job_id=state["job_id"], status_url=url)
        return JSONResponse(accepted.model_dump(), status_code=202, headers={"Location": url})

    @router.get("/adoption/preview/{job_id}")
    def wizard_adoption_preview_status(job_id: str, _admin: Admin) -> WizardPreviewStatusOut:
        with refusals():
            state = get_ops().wizard.adoption_preview_status(job_id)
        preview = WizardPreviewOut(**state["preview"]) if state["preview"] else None
        return WizardPreviewStatusOut(
            status=state["status"], job_id=state["job_id"], preview=preview
        )

    @router.post("/adoption/confirm")
    def wizard_adoption_confirm(body: WizardAdoptIn, _admin: Admin) -> WizardAdoptOut:
        with refusals():
            return WizardAdoptOut(
                **get_ops().wizard.adopt(
                    body.destination_id, fingerprint=body.fingerprint, library_ref=body.library_ref
                )
            )

    @router.post("/library", status_code=201)
    def wizard_new_library(body: WizardLibraryIn, _admin: Admin) -> WizardLibraryOut:
        with refusals():
            return WizardLibraryOut(
                **get_ops().wizard.create_library(
                    body.destination_id, name=body.name, library_type=body.library_type
                )
            )

    @router.post(
        "/keyring-export",
        response_class=PlainTextResponse,
        responses={200: {"content": {"text/plain": {}}}},
    )
    def wizard_keyring_export(body: KeyringExportIn, _admin: KeyringAdmin) -> PlainTextResponse:
        """The keyring as an age file under the passphrase, once, as a download (Q25). Neither
        kept nor replayed: the route is a reserved action, so its answer is never stored."""
        with refusals():
            armored = get_ops().wizard.export_keyring(body.passphrase)
        return PlainTextResponse(
            armored,
            headers={
                "Cache-Control": "no-store",
                "Content-Disposition": attachment_disposition("keyring.age"),
            },
        )

    @router.put("/sources/family")
    def wizard_mark_family(body: SourceFamilyIn, _admin: FamilyAdmin) -> SourceFamilyOut:
        with refusals():
            return SourceFamilyOut(family=get_ops().wizard.mark_family(body.source_keys))

    return router
