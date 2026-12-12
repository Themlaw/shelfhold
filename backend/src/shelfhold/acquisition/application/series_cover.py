"""The thumbnail a source hands over, kept as the cover of its series (EF-BIB-020, EF-SRC-009).

A connected service that gives one image per series (`SeriesRef.cover`) has it taken by the host:
downloaded bounded, like the cover a metadata provider hands over (`catalog.application.enrich`),
then decoded and re-encoded by the worker — what is kept is what the worker produced, never the
bytes that came (ENF-SEC-003). The download and the decode happen before any transaction opens.

A service that does not answer, a response that is not 2xx or an image the worker refuses is no
cover: the series exists all the same, and the next look asks nothing again (a cover is not worth a
cycle).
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

__all__ = ["COVER_MAX_EDGE", "CoverFetch", "Downloading", "cover_from_source"]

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


def cover_from_source(
    fetcher: Downloading,
    *,
    data_dir: Path,
    authorize: Authorize | None = None,
    limits: WorkerLimits | None = None,
) -> CoverFetch:
    """The cover of a series of this service, from the reference the service gave."""
    store = CoverStore(data_dir)
    caps = caps_for(ImageKind.COVER)

    async def fetch(request: ImageRequest) -> str | None:
        if request.method != "GET" or request.body is not None:
            return None  # a reference that is not a plain image is not opened
        url, headers = request.url, dict(request.headers)
        if authorize is not None:
            url, headers = authorize(url, headers)
        sink = io.BytesIO()
        try:
            done = await fetcher.download(
                url, sink, max_bytes=caps.max_bytes, headers=headers, referer=request.referer
            )
        except (FetchError, OSError):
            return None  # the service did not answer: no cover this cycle
        if not 200 <= int(getattr(done, "status", 0)) < 300:
            return None
        try:
            thumbnail = await asyncio.to_thread(
                make_thumbnail, sink.getvalue(), ImageKind.COVER,
                max_edge=COVER_MAX_EDGE, fmt="webp", limits=limits,
            )  # fmt: skip
        except (ImageRejected, OSError, ValueError):
            return None  # the worker refused it: there is no cover, and no fallback
        return store.put(thumbnail.data)

    return fetch
