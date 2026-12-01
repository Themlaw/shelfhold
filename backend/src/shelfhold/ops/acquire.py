"""`source search`, `source filters`, `acquire` (EF-SRC-015, EF-SRC-004): one service for the host
CLI and the routes.

Searching and resolving a URL only read. Acquiring prepares the request (Work, Edition, binding,
Unit, Variant, `download_request`) and queues one job of the `request` class (the requests of
EF-INT-017): it runs before the catch-up batches and after nothing else asks for a place, like
every other request of a person. The file itself is downloaded by that job. Not reserved actions:
they ask for a file, they delete nothing. Every refusal is a problem of the catalog.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from shelfhold_sdk.refs import SeriesRef
from shelfhold_sdk.source import Capability, SourceError, SourceManifest

from shelfhold.acquisition.application.family_search import (
    FamilyPage,
    FamilyRef,
    FamilyRefs,
    FamilySearch,
    InvalidFamilyRefError,
    empty_page,
)
from shelfhold.acquisition.application.federated_search import (
    FederatedCursors,
    FederatedPage,
    FederatedSearch,
    FederatedSource,
    InvalidFederatedCursorError,
    format_of,
)
from shelfhold.acquisition.domain.request_target import InvalidTargetError, parse_target
from shelfhold.acquisition.public import (
    ACQUIRE_JOB_KIND,
    AcquireRefused,
    FollowIntent,
    NativeAcquirer,
    Watermark,
    acquire_dedupe_key,
    held_numbers,
    needs_confirmation,
)
from shelfhold.catalog.public import clean_terms, is_flagged, numbered_mark, visible_title
from shelfhold.identity.public import family_profile, family_search_mode, family_source_keys
from shelfhold.infrastructure.fetcher import FetchError
from shelfhold.infrastructure.observability.disk_guard import disk_usage
from shelfhold.infrastructure.schema import acquisition, catalog, identity
from shelfhold.ops.errors import CodedRefusal, ExitUnavailableError, InvalidChoiceError
from shelfhold.ops.reclaim import estimate_units, require_space
from shelfhold.ops.tombstone_screens import CatalogScreens
from shelfhold.plugin_host.errors import NoSourceForUrl, RefHasSecret
from shelfhold.plugin_host.rpc.protocol import PluginFailed
from shelfhold.plugin_host.settings import SourceSettings
from shelfhold.plugin_host.trust_card import trust_card

if TYPE_CHECKING:
    from shelfhold.composition import Composition

__all__ = ["AcquireOps"]

REQUEST_CLASS = "request"  # EF-INT-017: a person's request, ahead of the catch-up batches


class _KeepOpen:
    """What a shared link hands to the asks that would close it."""

    async def aclose(self) -> None:
        return None


class AcquireOps:
    def __init__(self, comp: Composition) -> None:
        self._comp = comp
        self._walks = FederatedCursors(comp.clock.now)  # the cursors of the federated search
        # the child's walks are kept apart: an adult's cursor is never a child's
        self._family_walks = FederatedCursors(comp.clock.now)
        self._family_refs = FamilyRefs(comp.clock.now)  # what "request" will resolve (L35)

    # -- the acquirer -------------------------------------------------------------------------

    def acquirer(self, *, connected_key: str | None = None, shared: Any = None) -> NativeAcquirer:
        comp = self._comp
        registry = comp.plugins()
        if registry is None:
            raise ExitUnavailableError("the sources are not loaded: the server is not running")
        # opened outside the loop: opening a link runs a loop of its own
        link = shared
        if link is None and connected_key == "suwayomi":
            link = comp.suwayomi()

        def connected(key: str) -> Any:
            return link if key == "suwayomi" else None

        return NativeAcquirer(
            comp.engine, comp.clock, comp.bus, registry, comp.source_fetchers(),
            staging_dir=comp.settings.data_dir / "tmp",
            max_bytes=comp.settings.received_cbz_max_bytes,
            source_settings=self._settings_of,
            source_secrets=self._secrets_of,
            connected=connected,
            work_screen=CatalogScreens(comp).open,
        )  # fmt: skip

    def _settings_of(self, plugin_id: str) -> dict[str, Any]:
        table = acquisition.source_config
        with self._comp.engine.connect() as connection:
            found = connection.execute(
                sa.select(table.c.settings).where(table.c.plugin_id == plugin_id)
            ).scalar_one_or_none()
        return dict(found or {})

    def _secrets_of(self, plugin_id: str) -> dict[str, str]:
        """The sealed secrets of a source (L07), opened for the host's own injection only."""
        comp = self._comp
        loaded = SourceSettings(comp.engine, comp.vault, now=comp.clock.now).load(plugin_id)
        return dict(loaded.values)

    @staticmethod
    def _refused(error: Exception) -> CodedRefusal:
        return CodedRefusal(str(getattr(error, "code", "fetch.error")), type(error).__name__)

    def _run(self, work: Any) -> Any:
        try:
            return self._comp.run(work)
        except (NoSourceForUrl, AcquireRefused, SourceError, RefHasSecret, FetchError) as error:
            raise self._refused(error) from None
        except PluginFailed:
            raise CodedRefusal("plugin.failed", "the plugin is gone") from None

    # -- the doors ----------------------------------------------------------------------------

    def filters(self, source_key: str) -> list[dict[str, Any]]:
        try:
            specs = self.acquirer(connected_key=source_key.partition(":")[0]).filters(source_key)
        except AcquireRefused as error:
            raise self._refused(error) from None
        except PluginFailed:
            raise CodedRefusal("plugin.failed", "the plugin is gone") from None
        return [s.model_dump(mode="json") for s in specs]

    def search(
        self, source_key: str, query: str, *, filters: dict[str, Any] | None, cursor: str | None
    ) -> dict[str, Any]:
        acquirer = self.acquirer(connected_key=source_key.partition(":")[0])
        page = self._run(acquirer.search(source_key, query, filters=filters, cursor=cursor))
        return {
            "items": [
                {"source_key": r.source_key, "remote_id": r.remote_id, "title": r.title}
                for r in page.items
            ],
            "next": page.next.token if page.next else None,
        }

    def followed_keys(self, page: FederatedPage) -> frozenset[tuple[str, str]]:
        """The series of a page of results that a follow request already holds (whoever made it):
        the search shows them as followed, whatever the screen remembers."""
        found = [
            e
            for group in page.items
            for e in (*group.editions, *(x for f in group.editions_by_format.values() for x in f))
        ]
        if not found:
            return frozenset()
        table = acquisition.follow_request
        with self._comp.engine.connect() as connection:
            rows = connection.execute(
                sa.select(table.c.source_key, table.c.remote_id).where(
                    table.c.source_key.in_({e.source_key for e in found}),
                    table.c.state != "unfollowed",  # an unfollowed series can be followed again
                )
            )
            return frozenset((r.source_key, r.remote_id) for r in rows)

    def family_requested(self, owner: str, page: FamilyPage) -> frozenset[str]:
        """The references of a child's results that she already asked for (a pending request on
        the same series): the button must say so after a reload, as the server does."""
        wanted: dict[str, tuple[str, str]] = {}
        for result in page.items:
            try:
                ref = self._family_refs.resolve(result.request_ref, owner=owner)
            except InvalidFamilyRefError:
                continue
            wanted[result.request_ref] = (ref.source_key, ref.remote_id)
        if not wanted:
            return frozenset()
        item, ask = acquisition.pending_source_item, identity.request
        with self._comp.engine.connect() as connection:
            asked = set(
                connection.execute(
                    sa.select(item.c.source_key, item.c.series_ref)
                    .select_from(item.join(ask, ask.c.target_value == item.c.id))
                    .where(
                        ask.c.requester_user_id == owner,
                        ask.c.target_kind == "source_ref",
                        ask.c.state == "pending",
                    )
                ).tuples()
            )
        return frozenset(token for token, key in wanted.items() if key in asked)

    def text_requested(self, owner: str, text: str) -> bool:
        """Whether this person already has a pending request for this very text."""
        try:
            target = parse_target("free_text", text)
        except InvalidTargetError:
            return False
        ask = identity.request
        with self._comp.engine.connect() as connection:
            return (
                connection.execute(
                    sa.select(ask.c.id).where(
                        ask.c.requester_user_id == owner,
                        ask.c.target_kind == target.kind,
                        ask.c.target_value == target.value,
                        ask.c.state == "pending",
                    )
                ).first()
                is not None
            )

    def federated_search(
        self, query: str, *, owner: str, cursor: str | None = None
    ) -> FederatedPage:
        """One query to every source that is switched on and searches (EF-SRC-005). A source that
        fails is reported, not raised; a cursor that is not ours is `invalid_cursor`."""
        comp = self._comp
        registry = comp.plugins()
        if registry is None:
            raise ExitUnavailableError("the sources are not loaded: the server is not running")
        # a Suwayomi the admin connected from the screen is searched without any switch to flip
        link = comp.suwayomi()  # opened outside the loop: opening a link runs a loop of its own
        # every round asks it again and each ask closes what it was handed: the asks get a link
        # whose close does nothing, and the search closes the real one when it is over
        shared = (
            None
            if link is None
            else SimpleNamespace(service=link.service, fetcher=link.fetcher, guarded=_KeepOpen())
        )
        acquirer = self.acquirer(shared=shared)
        sources: list[FederatedSource] = []
        if link is not None:
            manifest = link.service.manifest
            sources.append(
                FederatedSource("suwayomi", manifest.name, format_of(manifest.content_kinds))
            )
        with comp.engine.connect() as connection:
            for record in registry.active():
                manifest = record.manifest
                if not isinstance(manifest, SourceManifest):
                    continue
                if Capability.SEARCH not in manifest.capabilities:
                    continue
                sources.append(
                    FederatedSource(
                        record.key, manifest.name, format_of(manifest.content_kinds),
                        trust_card(record, connection).as_dict(),
                    )
                )  # fmt: skip
        service = FederatedSearch(acquirer, self._walks)
        try:
            page: FederatedPage = comp.run(
                service.search(sources, query, owner=owner, cursor=cursor)
            )
        except InvalidFederatedCursorError:
            raise CodedRefusal("invalid_cursor", "the cursor is not one this search gave") from None
        finally:
            if link is not None:
                comp.run(link.guarded.aclose())
        return page

    def family_search(self, query: str, *, owner: str, cursor: str | None = None) -> FamilyPage:
        """The family search of a child (EF-USR-014, EF-USR-018): the sources marked "family" that
        her policy leaves open, one title and the action "request" per result, the flagged ones
        dropped before a page is made. The profile is read here, from the database: in "hide" mode,
        or for a reader the rules do not know, not one source is asked."""
        comp = self._comp
        with comp.engine.connect() as connection:
            profile = family_profile(connection, owner)
            if family_search_mode(profile.scope, profile.hide_unrated_remote) != "reduced":  # type: ignore[arg-type]
                return empty_page()
            registry = comp.plugins()
            if registry is None:
                return empty_page()  # no source is loaded: nothing to search, nothing to say
            known = self._family_known(registry)
            open_keys = family_source_keys(connection, owner, "child", known)
        sources = [
            FederatedSource(key, manifest.name, format_of(manifest.content_kinds))
            for key, manifest in known.items()
            if key in open_keys
        ]
        terms = clean_terms(profile.subject_filter)

        def keep(ref: SeriesRef) -> bool:
            """Not flagged, and not a title the catalogue already rated: that one follows the
            catalogue (the one filter of L09), it is never an unrated result."""
            return not is_flagged(ref.title, ref.memo, terms) and not self._classified(ref)

        service = FamilySearch(
            self.acquirer(), self._family_walks, self._family_refs,
            keep=keep, title_of=visible_title,
        )  # fmt: skip
        try:
            page: FamilyPage = comp.run(service.search(sources, query, owner=owner, cursor=cursor))
        except InvalidFederatedCursorError:
            raise CodedRefusal("invalid_cursor", "the cursor is not one this search gave") from None
        return page

    @staticmethod
    def _family_known(registry: Any) -> dict[str, SourceManifest]:
        known: dict[str, SourceManifest] = {}
        for record in registry.active():
            manifest = record.manifest
            if (
                isinstance(manifest, SourceManifest)
                and Capability.SEARCH in manifest.capabilities
                and manifest.content_warning == "safe"  # one that says it is not for children
            ):  # is never asked for a child, whatever the admin ticked
                known[record.key] = manifest
        return known

    def family_door_open(self, owner: str, source_key: str) -> bool:
        """Whether this child may still ask for a result of this source now: the same rules as
        her search, read again (a source taken off the family list, a policy changed, the mode
        set to hide, all close the reference she holds). A request is made at this door only."""
        comp = self._comp
        registry = comp.plugins()
        if registry is None:
            return False
        with comp.engine.connect() as connection:
            profile = family_profile(connection, owner)
            if family_search_mode(profile.scope, profile.hide_unrated_remote) != "reduced":  # type: ignore[arg-type]
                return False
            known = self._family_known(registry)
            return source_key in family_source_keys(connection, owner, "child", known)

    def _classified(self, ref: SeriesRef) -> bool:
        """Whether the catalogue already holds this result as a rated Work or Edition. Its rating
        is the admin's decision: for a child the result is not "unrated", it is hidden (above her
        ceiling) or already in her catalogue (found by the local half), never offered again."""
        item, binding = acquisition.source_item, acquisition.source_binding
        work, edition = catalog.work, catalog.edition
        # A feed source (OPDS and the source built on it) names a book by the search page it is
        # on: `remote_id` is the path of that page, the book is `memo["entry"]`. That identity is
        # stable whatever the query, so it is the one that counts when the result has one.
        entry = ref.memo.get("entry")
        same_book = item.c.remote_id == ref.remote_id
        if isinstance(entry, str) and entry:
            same_book = sa.or_(same_book, sa.func.json_extract(item.c.memo, "$.entry") == entry)
        query = (
            sa.select(sa.literal(1))
            .select_from(
                item.join(binding, binding.c.source_item_id == item.c.id)
                .join(work, work.c.id == binding.c.work_id)
                .join(edition, edition.c.id == binding.c.edition_id)
            )
            .where(
                item.c.source_key == ref.source_key,
                same_book,
                sa.or_(work.c.rated_at.is_not(None), edition.c.rated_at.is_not(None)),
            )
            .limit(1)
        )
        with self._comp.engine.connect() as connection:
            return connection.execute(query).first() is not None

    def unit_count(self, source_key: str, remote_id: str) -> int:
        """What an approval shows before it asks a source for a series (EF-USR-010)."""
        ref = SeriesRef(source_key=source_key, remote_id=remote_id, title="")
        return int(self._run(self.acquirer().count_units(ref)))

    def series_estimate(
        self, source_key: str, remote_id: str, mode: str, from_number: str | None = None
    ) -> dict[str, Any]:
        """The « Ajouter » sheet's figures for one series, in one mode (EF-UX-006): the Units that
        follow would ask for. A source that cannot list its Units is an error, never zero."""
        acquirer = self.acquirer(connected_key=source_key.partition(":")[0])
        ref = SeriesRef(source_key=source_key, remote_id=remote_id, title="")
        listed = self._run(acquirer.list_units(ref))
        try:
            mark = FollowIntent(mode=mode, from_number=from_number).watermark()  # type: ignore[arg-type]
        except ValueError:
            raise InvalidChoiceError("from_number is not a number") from None
        with self._comp.engine.connect() as connection:
            held = held_numbers(connection, source_key, remote_id) if mode == "new_only" else set()
        units = 0
        for unit in listed:
            placed = numbered_mark(unit.number, unit.source_order)
            if placed is None:  # an extra: a follow starts with none of them
                continue
            where = Watermark.of(*placed)
            if mark.is_beyond(ordinal=where.ordinal, number=where.number) and (
                (where.ordinal, where.number) not in held
            ):
                units += 1
        size_bytes = estimate_units(self._comp, units)
        try:
            free_bytes = int(disk_usage(self._comp.settings.store_dir).free)
        except OSError:
            free_bytes = 0
        return {
            "mode": mode,
            "units": units,
            "size_bytes": int(size_bytes),
            "free_bytes": free_bytes,
            "needs_confirmation": needs_confirmation(units=units, size_bytes=size_bytes),
        }

    def resolve_family_ref(self, token: str, *, owner: str) -> FamilyRef:
        """What a reference of the family search stands for, for the child it was shown to (the
        request of L35 takes it); `invalid_ref` for any other."""
        try:
            return self._family_refs.resolve(token, owner=owner)
        except InvalidFamilyRefError:
            raise CodedRefusal("invalid_ref", "the reference is not one this search gave") from None

    def prepare(
        self,
        *,
        url: str | None,
        source_key: str | None,
        remote_id: str | None,
        unit: str | None,
        requester_user_id: str | None,
        visibility: str = "ops",
        units: int | None = None,
    ) -> Any:
        """Record what an acquisition names (the Work, its Edition, the request for the file)
        without queueing the download: nothing is fetched until `enqueue`."""
        if (url is None) == (source_key is None or remote_id is None):
            raise CodedRefusal("validation_failed", "give a URL, or a source and a series")
        # before the first write, whichever door it came by; the count of chapters, when the door
        # knows it (an approval), gives the estimate
        require_space(self._comp, estimate_units(self._comp, units))
        if self._comp.pools() is None:
            raise ExitUnavailableError("the job queue is not running")
        acquirer = self.acquirer()

        async def go() -> Any:
            ref = (
                await acquirer.resolve(url)
                if url is not None
                else SeriesRef(source_key=str(source_key), remote_id=str(remote_id), title="")
            )
            tombstones = self._comp.read_context()[2]
            return await acquirer.prepare(
                ref, unit=unit, requester_user_id=requester_user_id, visibility=visibility,
                tombstoned=lambda c: bool(tombstones.check(c, root_id=None).blocked),
            )  # fmt: skip

        return self._run(go())

    def enqueue(self, request_id: str | None) -> dict[str, Any]:
        """Queue the download of a prepared request (the class of a person's request)."""
        if request_id is not None:
            require_space(self._comp)  # a download queued on a full volume is refused, not started
        pools = self._comp.pools()
        if pools is None:
            raise ExitUnavailableError("the job queue is not running")
        if request_id is None:
            return {"state": "stored", "request_id": None, "job_id": None}
        job = pools.submit(
            ACQUIRE_JOB_KIND, dedupe_key=acquire_dedupe_key(request_id),
            priority_class=REQUEST_CLASS,
        )  # fmt: skip
        return {"state": "queued", "request_id": request_id, "job_id": job.job_id}

    def acquire(
        self,
        *,
        url: str | None,
        source_key: str | None,
        remote_id: str | None,
        unit: str | None,
        requester_user_id: str | None,
        visibility: str = "ops",
    ) -> dict[str, Any]:
        prepared = self.prepare(
            url=url, source_key=source_key, remote_id=remote_id, unit=unit,
            requester_user_id=requester_user_id, visibility=visibility,
        )  # fmt: skip
        return self.enqueue(prepared.request_id)
