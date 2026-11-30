"""The operating services over a real instance (`shelfhold status`, the exit commands, the API).

Everything that needs the keyring or the network is opened at its first use: `status` reads the
database and never creates a keyring. A component that another lot has not connected yet is
`None` here and its exit answers `ops.exit_unavailable`.
"""

from __future__ import annotations

from collections.abc import Callable

import sqlalchemy as sa
from sqlalchemy import Engine

from shelfhold.acquisition.application.request_lists import RequestListService
from shelfhold.acquisition.application.tachibk_import import TachibkImportService
from shelfhold.acquisition.application.team_switch import TeamSwitchService
from shelfhold.composition import Composition, open_fsops
from shelfhold.config import Settings
from shelfhold.events.bus import EventBus
from shelfhold.export.application.roots import load_roots
from shelfhold.export.domain.path_map import PathMap
from shelfhold.export.targets.kavita.accounts_audit import ChildAccountsAuditor
from shelfhold.export.targets.kavita.audit import AccessAuditor
from shelfhold.export.targets.kavita.reinstall import InstanceService
from shelfhold.identity.public import child_kavita_accounts
from shelfhold.infrastructure.clock import Clock
from shelfhold.infrastructure.db import create_db_engine
from shelfhold.infrastructure.fsops import Fsops
from shelfhold.infrastructure.instance.generation import GenerationCounter
from shelfhold.infrastructure.schema import platform
from shelfhold.jobs.control import QueueControl
from shelfhold.jobs.daily_checks import connected_komga_clients, komga_accounts_audit
from shelfhold.jobs.window import MaintenanceWindow
from shelfhold.library.public import CachePolicy
from shelfhold.ops.acquire import AcquireOps
from shelfhold.ops.adoption import LibraryAdoptionExit
from shelfhold.ops.assembly import VolumeAssemblyOps
from shelfhold.ops.attach import AttachOps
from shelfhold.ops.backfill import BackfillOps
from shelfhold.ops.bulk import BulkOps
from shelfhold.ops.content import ContentOps
from shelfhold.ops.contributors import ContributorOps
from shelfhold.ops.dedup import DedupOps
from shelfhold.ops.destination_accounts import open_destination_accounts
from shelfhold.ops.detach import DetachOps
from shelfhold.ops.edition_merge import EditionMergeOps
from shelfhold.ops.editions import EditionOps
from shelfhold.ops.errors import ExitUnavailableError
from shelfhold.ops.events import BusTargetEvents
from shelfhold.ops.export_all import ExportAllOps
from shelfhold.ops.export_item import ExportItemOps
from shelfhold.ops.follows import FollowOps
from shelfhold.ops.import_folder import ImportOps
from shelfhold.ops.intents import IntentOps
from shelfhold.ops.kavita import KavitaTargetOps
from shelfhold.ops.kavita_accounts import KavitaAccountsOps
from shelfhold.ops.keyring import TombstoneKeyringExit
from shelfhold.ops.komga_accounts import KomgaAccountsOps
from shelfhold.ops.lazy_headless import LazyHeadless
from shelfhold.ops.library import LibraryOps
from shelfhold.ops.maintenance import MaintenanceOps
from shelfhold.ops.meta import MetaOps
from shelfhold.ops.normalize import NormalizeOps
from shelfhold.ops.page_formats import PageNormalizeOps
from shelfhold.ops.plugin_migration import PluginMigrationOps
from shelfhold.ops.rating import RatingOps
from shelfhold.ops.requests import build_service
from shelfhold.ops.resplit import ResplitOps
from shelfhold.ops.restore import RestoreCredentialsExit, RestoreGuardExit
from shelfhold.ops.revisions import RevisionOps
from shelfhold.ops.roots import RootOps
from shelfhold.ops.security import SecurityOps
from shelfhold.ops.series_migration import SeriesMigrationOps
from shelfhold.ops.services import OpsServices
from shelfhold.ops.sheet import SheetOps
from shelfhold.ops.source_list import SourceListOps
from shelfhold.ops.source_migration import SourceMigrationOps
from shelfhold.ops.target_list import TargetListOps
from shelfhold.ops.tombstone_screens import CatalogScreens
from shelfhold.ops.wizard import WizardOps
from shelfhold.ops.work_merge import WorkMergeOps

__all__ = ["open_ops"]


def _submitter(composition: Composition) -> Callable[[str, str], str]:
    """`(kind, dedupe key) -> job id`: the order of a person goes to the queue as a request, and an
    order already queued under the same key is the same job."""

    def submit(kind: str, dedupe_key: str) -> str:
        pools = composition.pools()
        if pools is None:
            raise ExitUnavailableError("the job queue is not running")
        return str(pools.submit(kind, dedupe_key=dedupe_key, priority_class="request").job_id)

    return submit


def _fsops(engine: Engine, umask: int) -> Fsops | None:
    try:
        with engine.connect() as connection:
            paths = [r.path_entry for r in connection.execute(sa.select(platform.physical_root))]
            if not paths:
                return None
            loaded = load_roots(connection, PathMap.same_path(paths))
    except sa.exc.OperationalError:  # not migrated yet: nothing is mounted
        return None
    return open_fsops(loaded, umask=umask, generation_source=GenerationCounter(engine).read)


def _live_fsops(
    engine: Engine, umask: int, clock: Clock, bus: EventBus
) -> Callable[[], Fsops | None]:
    def current() -> Fsops | None:
        fsops = _fsops(engine, umask)
        if fsops is not None and RestoreGuardExit(engine, lambda: fsops, clock, bus).waiting():
            fsops.freeze()  # restored behind: this process writes nothing under /library either
        return fsops

    return current


def open_ops(
    settings: Settings,
    *,
    engine: Engine | None = None,
    mount: bool = True,
    composition: Composition | None = None,
    revoke: Callable[[str], None] | None = None,
    flagged_names: Callable[[str], int] | None = None,
) -> OpsServices:
    """`mount=False`: the library is not opened (a read of the database, as `status` does).
    `composition`: the one of the running server; a command run by itself builds its own."""
    engine = engine or (
        composition.engine if composition else create_db_engine(settings.database_path)
    )
    composition = composition or Composition(settings, engine)
    clock, bus = composition.clock, composition.bus
    events = BusTargetEvents(engine, bus)
    targets = KavitaTargetOps(
        engine, clock=clock, client_for=composition.kavita_client,
        instance=InstanceService(engine, clock, events),
        auditor=AccessAuditor(engine, clock, events),
    )  # fmt: skip
    # The roots are read when an exit runs, not when this object is built: `target add` registers
    # a root while the server runs, and `series resume` / `target recheck` must see it.
    live = _live_fsops(engine, settings.umask, clock, bus) if mount else None

    # the restore guard only reads the sentinels against the database: `status` lists
    # `restored_behind` without mounting the library for writing
    def read_only() -> Fsops | None:
        return _fsops(engine, settings.umask)

    library = LibraryOps(composition)
    lazy_headless = LazyHeadless(settings)
    window = MaintenanceWindow.from_text(
        settings.maintenance_window_start, settings.maintenance_window_end, settings.timezone
    )
    requests = build_service(composition)
    return OpsServices(
        engine, clock=clock, bus=bus, fsops=live, targets=targets,
        headless=lazy_headless,
        keyring=TombstoneKeyringExit(settings, engine, clock, composition),
        restore=RestoreGuardExit(engine, read_only, clock, bus),
        credentials=RestoreCredentialsExit(engine, clock),
        library=library, adoption=LibraryAdoptionExit(engine, library),
        intents=IntentOps(composition), revisions=RevisionOps(composition),
        backfill=BackfillOps(composition), import_folder=ImportOps(composition),
        page_formats=PageNormalizeOps(composition),
        assembly=VolumeAssemblyOps(composition),
        normalize=NormalizeOps(composition),
        source_migration=SourceMigrationOps(composition), meta=MetaOps(composition),
        source_list=SourceListOps(composition), target_list=TargetListOps(composition),
        plugin_migration=PluginMigrationOps(composition),
        series_migration=SeriesMigrationOps(composition),
        content=ContentOps(composition),
        rating=RatingOps(engine, clock, fresh_auth_s=settings.fresh_auth_s),
        bulk=BulkOps(
            engine, clock, fresh_auth_s=settings.fresh_auth_s, pools=lambda: composition.pools()
        ),
        attach=AttachOps(
            engine, clock, bus, fresh_auth_s=settings.fresh_auth_s,
            screens=CatalogScreens(composition),
        ),
        edition_merge=EditionMergeOps(composition), work_merge=WorkMergeOps(composition),
        editions=EditionOps(composition),
        dedup=DedupOps(engine, CatalogScreens(composition)),
        resplit=ResplitOps(composition), contributors=ContributorOps(composition),
        export_items=ExportItemOps(composition), export_all=ExportAllOps(composition),
        wizard=WizardOps(composition),
        follows=FollowOps(composition), sheet=SheetOps(composition),
        acquire=AcquireOps(composition),
        requests=requests, request_lists=RequestListService(engine, clock, requests),
        tachibk_import=TachibkImportService(engine, clock),
        team_switch=TeamSwitchService(engine, clock, submit=_submitter(composition)),
        roots=RootOps(composition),
        kavita_accounts=KavitaAccountsOps(
            engine, ChildAccountsAuditor(engine, clock, events), clock=clock,
            targets=composition.kavita_targets, client_for=composition.kavita_client,
            children=lambda: child_kavita_accounts(engine),
        ),
        komga_accounts=KomgaAccountsOps(  # the `target.komga_audit` job, run on demand
            engine, clock=clock,
            job=komga_accounts_audit(engine, clock, events, connected_komga_clients(composition)),
            targets=composition.komga_targets,
        ),
        destination_accounts=open_destination_accounts(
            engine, composition.vault, clock=clock, fetcher_for=composition.network.one_shot
        ),
        maintenance=MaintenanceOps(
            engine, clock, fresh_auth_s=settings.fresh_auth_s, hardened=settings.auth_hardened,
            window=window,
            control=QueueControl(revoke=revoke),
        ),
        teardown=DetachOps(composition, lazy_headless, flagged_names=flagged_names),
        window=window,
        cache_policy=CachePolicy.from_settings(settings),  # M6 L12: the state of the caches
        security=SecurityOps(composition),
    )  # fmt: skip
