"""The thumbnail a source hands over, kept as the cover of its series (EF-BIB-020, EF-SRC-009).

A connected service that gives one image per series (`SeriesRef.cover`) has it taken by the host:
downloaded bounded, like the cover a metadata provider hands over (`catalog.application.enrich`),
then decoded and re-encoded by the worker — what is kept is what the worker produced, never the
bytes that came (ENF-SEC-003). The download and the decode happen before any transaction opens.

A service that does not answer, a credential the host refuses to place, a response that is not 2xx
or an image the worker refuses is no cover: the series exists all the same, and the next look asks
nothing again (a cover is not worth a cycle).

The store is content-addressed, so the same picture is one file; `discard` is what a discovery calls
when it loses the race — the image it downloaded for a series another cycle has just created must
not stay orphaned under `/data`.
"""

from __future__ import annotations

import asyncio
import io
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Protocol

from shelfhold_sdk.refs import ImageRequest

from shelfhold.infrastructure.cover_store import CoverStore
from shelfhold.infrastructure.fetcher.errors import FetchError
from shelfhold.infrastructure.imaging import (
    ImageKind,
    ImageRejected,
    WorkerLimits,
    caps_for,
    make_thumbnail,
)

__all__ = ["COVER_MAX_EDGE", "CoverFetch", "Downloading", "SourceCover", "cover_from_source"]

COVER_MAX_EDGE = 1200  # the same edge as the cover a provider hands over

# what a source's reference points at -> the reference of a cover the worker produced, or None
CoverFetch = Callable[[ImageRequest], Awaitable[str | None]]
# the host puts the credential of the service back in the request (EF-SRC-035)
Authorize = Callable[[str, dict[str, str]], tuple[str, dict[str, str]]]


class Downloading(Protocol):
    """The one call this module makes on a `GuardedFetcher`: a bounded GET into a sink."""

    async def download(
        self,
        url: str,
        sink: Any,
        *,
        max_bytes: int,
        headers: dict[str, str] | None = None,
        referer: str | None = None,
    ) -> Any: ...


class SourceCover:
    """The covers of one service: what the discovery awaits, and what it erases."""

    def __init__(
        self,
        fetcher: Downloading,
        *,
        data_dir: Path,
        authorize: Authorize | None = None,
        limits: WorkerLimits | None = None,
    ) -> None:
        self._fetcher = fetcher
        self._store = CoverStore(data_dir)
        self._authorize = authorize
        self._limits = limits
        self._caps = caps_for(ImageKind.COVER)

    async def __call__(self, request: ImageRequest) -> str | None:
        if request.method != "GET" or request.body is not None:
            return None  # a reference that is not a plain image is not opened
        sink = io.BytesIO()
        try:
            url, headers = request.url, dict(request.headers)
            if self._authorize is not None:  # the credential may be refused (origin, session)
                url, headers = self._authorize(url, headers)
            done = await self._fetcher.download(
                url, sink, max_bytes=self._caps.max_bytes, headers=headers,
                referer=request.referer,
            )  # fmt: skip
        except (FetchError, OSError):
            return None  # the service (or its credential) did not answer: no cover this cycle
        if not 200 <= int(getattr(done, "status", 0)) < 300:
            return None
        try:
            thumbnail = await asyncio.to_thread(
                make_thumbnail, sink.getvalue(), ImageKind.COVER,
                max_edge=COVER_MAX_EDGE, fmt="webp", limits=self._limits,
            )  # fmt: skip
        except (ImageRejected, OSError, ValueError):
            return None  # the worker refused it: there is no cover, and no fallback
        return self._store.put(thumbnail.data)

    def discard(self, reference: str) -> None:
        """Erase a cover this store wrote for a series that was not created after all."""
        self._store.discard(reference)


def cover_from_source(
    fetcher: Downloading,
    *,
    data_dir: Path,
    authorize: Authorize | None = None,
    limits: WorkerLimits | None = None,
) -> SourceCover:
    """The cover of a series of this service, from the reference the service gave."""
    return SourceCover(fetcher, data_dir=data_dir, authorize=authorize, limits=limits)
