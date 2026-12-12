"""L93: la vignette d'une série arrivée d'une source devient sa couverture (EF-BIB-020, EF-SRC-009).

Suwayomi donne une vignette par série (`SeriesRef.cover`, une `ImageRequest`). L'hôte la télécharge
bornée, la décode et la ré-encode dans le worker (ENF-SEC-003), la garde comme champ `cover` de
l'Édition avec la provenance `source` : un fournisseur de métadonnées peut la remplacer ensuite,
une valeur verrouillée ou tapée à la main ne l'est jamais.
"""

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import sqlalchemy as sa
from shelfhold_sdk.metadata import FieldProposal, Provenance
from shelfhold_sdk.refs import ImageRequest, SeriesRef

from shelfhold.acquisition.application.series_cover import cover_from_source
from shelfhold.catalog.application.fields import propose_fields, read_field
from shelfhold.catalog.domain.provenance import FieldKey
from shelfhold.infrastructure.db import write_transaction
from shelfhold.infrastructure.ids import new_ulid
from shelfhold.infrastructure.imaging import ImageKind, caps_for
from shelfhold.infrastructure.schema import acquisition
from tests.follow_env import BASE_URL, follow_bench
from tests.import_corpus import png
from tests.integration.test_schema_catalog import add_edition, add_work

COVER_ROWS = (
    "SELECT entity_id, provider, provenance, value, locked FROM metadata_field "
    "WHERE entity_type = 'edition' AND field = 'cover' ORDER BY entity_id"
)


class _Guarded:
    """Le `GuardedFetcher` vu par le téléchargement d'une couverture : la borne et les en-têtes."""

    def __init__(self, body: bytes, *, status: int = 200) -> None:
        self.body = body
        self.status = status
        self.calls: list[dict[str, Any]] = []

    async def download(
        self,
        url: str,
        sink: Any,
        *,
        max_bytes: int,
        headers: dict[str, str] | None = None,
        referer: str | None = None,
    ) -> Any:
        self.calls.append(
            {"url": url, "max_bytes": max_bytes, "headers": dict(headers or {}), "referer": referer}
        )
        if 200 <= self.status < 300:
            sink.write(self.body)
        size = self.body.__len__() if 200 <= self.status < 300 else 0
        return type("Download", (), {"status": self.status, "size": size})()


def _request(url: str = f"{BASE_URL}/api/v1/manga/1/thumbnail") -> ImageRequest:
    return ImageRequest(url=url)


@pytest.mark.req("EF-BIB-020", "ENF-SEC-003")
def test_the_source_cover_is_downloaded_bounded_and_reencoded(tmp_path: Path) -> None:
    """La borne de l'hôte est celle d'une couverture, et les octets gardés sont ceux du worker."""
    guarded = _Guarded(png(11))
    fetch = cover_from_source(guarded, data_dir=tmp_path)

    reference = asyncio.run(fetch(_request()))

    assert reference is not None and reference.startswith("covers/")
    assert guarded.calls[0]["max_bytes"] == caps_for(ImageKind.COVER).max_bytes
    stored = tmp_path / reference
    assert stored.is_file()
    assert stored.read_bytes() != guarded.body  # ré-encodé, jamais les octets reçus


@pytest.mark.req("EF-BIB-020")
def test_a_cover_the_host_cannot_have_is_no_cover(tmp_path: Path) -> None:
    """Une réponse qui n'est pas 2xx, une image que le worker refuse, une référence qui n'est pas
    un GET : pas de couverture, et jamais une erreur du cycle."""
    refused = cover_from_source(_Guarded(png(1), status=404), data_dir=tmp_path)
    assert asyncio.run(refused(_request())) is None
    garbage = cover_from_source(_Guarded(b"not an image"), data_dir=tmp_path)
    assert asyncio.run(garbage(_request())) is None
    posted = ImageRequest(url=f"{BASE_URL}/api/v1/manga/1/thumbnail", method="POST")
    assert asyncio.run(cover_from_source(_Guarded(png(1)), data_dir=tmp_path)(posted)) is None


@pytest.mark.req("EF-SRC-035")
def test_a_refused_credential_is_no_cover_and_never_a_failed_cycle(tmp_path: Path) -> None:
    """La pose de l'identifiant peut refuser (origine, session expirée) : pas de couverture, et la
    découverte continue."""
    from shelfhold.infrastructure.fetcher.errors import InvalidFetchUrl

    def authorize(url: str, headers: dict[str, str]) -> tuple[str, dict[str, str]]:
        raise InvalidFetchUrl("the credential is only sent to the declared service origin")

    guarded = _Guarded(png(4))
    fetch = cover_from_source(guarded, data_dir=tmp_path, authorize=authorize)
    assert asyncio.run(fetch(_request())) is None
    assert guarded.calls == []  # rien n'est parti


@pytest.mark.req("EF-BIB-020")
def test_the_cover_of_a_lost_race_is_erased(tmp_path: Path) -> None:
    """La création perd la course (un autre cycle a créé la série) : l'image téléchargée pour rien
    ne reste pas dans `/data`."""
    fetch = cover_from_source(_Guarded(png(5)), data_dir=tmp_path)
    request = _request()
    reference = asyncio.run(fetch(request))
    assert reference is not None and (tmp_path / reference).is_file()
    fetch.discard(reference)  # type: ignore[attr-defined]
    assert not (tmp_path / reference).exists()
    fetch.discard("covers/../../etc/passwd")  # une référence qui n'est pas de ce magasin


def _lost_race(bench: Any, covers: Any, *, cover_in_the_way: str | None = None) -> None:
    """Run a cycle whose creation always loses the race: another cycle creates the series between
    the listing of its Units and its creation, with `cover_in_the_way` for the cover it holds."""
    discovery = bench.new_cycle(covers=covers)._discovery  # the cycle's own wiring, its gates
    now = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)

    async def list_units(ref: Any) -> list[Any]:
        with write_transaction(bench.lib.engine) as connection:
            work_id = add_work(connection)
            edition_id = add_edition(connection, work_id)
            if cover_in_the_way is not None:
                propose_fields(
                    connection, {"edition": edition_id},
                    [FieldProposal(
                        entity_type="edition", field="cover", value=cover_in_the_way,
                        confidence=0.5,
                        provenance=Provenance(provider="suwayomi", fetched_at=now),
                    )],
                    now=now, origin="source",
                )  # fmt: skip
            item_id = new_ulid()
            connection.execute(
                sa.insert(acquisition.source_item).values(
                    id=item_id, plugin_id="suwayomi", source_key=ref.source_key,
                    remote_id=ref.remote_id,
                )
            )  # fmt: skip
            connection.execute(
                sa.insert(acquisition.source_binding).values(
                    id=new_ulid(), work_id=work_id, edition_id=edition_id,
                    source_item_id=item_id, priority=1, active=True,
                )
            )  # fmt: skip
        return []

    async def sub_sources() -> list[Any]:
        return []

    library = [
        SeriesRef(source_key="suwayomi:7001", remote_id="/series-alpha", title="Series Alpha",
                  cover=ImageRequest(url=f"{BASE_URL}/api/v1/manga/101/thumbnail")),
    ]  # fmt: skip
    found = asyncio.run(discovery.run(library, list_units, sub_sources))
    assert found.created == 0


@pytest.mark.req("EF-BIB-020")
def test_a_discovery_that_loses_the_race_erases_the_cover_it_took() -> None:
    """Le cycle qui découvre efface la vignette des séries qu'un autre cycle vient de créer."""
    erased: list[str] = []

    async def covers(_request: ImageRequest) -> str | None:
        return "covers/" + "e" * 64 + ".webp"

    covers.discard = erased.append  # type: ignore[attr-defined]

    with follow_bench(seeded=False, adult_shelf=True) as bench:
        _lost_race(bench, covers)
    assert erased == ["covers/" + "e" * 64 + ".webp"]


@pytest.mark.req("EF-BIB-020")
def test_a_cover_the_winner_also_took_is_not_erased() -> None:
    """Le magasin est adressé par le contenu : deux séries de la même image partagent le même
    fichier, donc une couverture qu'une Édition porte déjà n'est jamais effacée."""
    erased: list[str] = []
    reference = "covers/" + "f" * 64 + ".webp"

    async def covers(_request: ImageRequest) -> str | None:
        return reference

    covers.discard = erased.append  # type: ignore[attr-defined]

    with follow_bench(seeded=False, adult_shelf=True) as bench:
        _lost_race(bench, covers, cover_in_the_way=reference)
    assert erased == []  # l'autre série la porte : elle reste


@pytest.mark.req("EF-SRC-035")
def test_the_credential_of_the_service_is_added_by_the_host(tmp_path: Path) -> None:
    """La vignette d'un service connecté demande son identifiant : l'hôte l'ajoute, la référence
    n'en porte pas."""
    guarded = _Guarded(png(2))
    seen: list[tuple[str, dict[str, str]]] = []

    def authorize(url: str, headers: dict[str, str]) -> tuple[str, dict[str, str]]:
        seen.append((url, dict(headers)))
        return url, {**headers, "Authorization": "Basic ****"}

    reference = asyncio.run(
        cover_from_source(guarded, data_dir=tmp_path, authorize=authorize)(_request())
    )

    assert reference is not None
    assert seen and seen[0][0].endswith("/api/v1/manga/1/thumbnail")
    assert guarded.calls[0]["headers"]["Authorization"] == "Basic ****"


@pytest.mark.req("EF-BIB-020", "EF-SRC-009")
def test_a_discovered_series_takes_the_cover_of_its_source() -> None:
    """Le cycle passe la vignette de chaque série arrivée, et le champ est écrit avec `source`."""
    asked: list[ImageRequest] = []

    async def covers(request: ImageRequest) -> str | None:
        asked.append(request)
        return "covers/" + "a" * 64 + ".webp"

    with follow_bench(seeded=False, adult_shelf=True) as bench:
        report = asyncio.run(bench.new_cycle(covers=covers).run())
        assert report.created == 2
        ids = [str(manga["id"]) for manga in bench.server.state["mangas"] if manga["inLibrary"]]
        assert [request.url for request in asked] == [
            f"{BASE_URL}/api/v1/manga/{manga}/thumbnail" for manga in sorted(ids, key=int)
        ]
        rows = bench.rows(COVER_ROWS)
        assert [json.loads(row["value"]) for row in rows] == ["covers/" + "a" * 64 + ".webp"] * 2
        assert {(row["provider"], row["provenance"], row["locked"]) for row in rows} == {
            ("suwayomi", "source", 0)
        }


@pytest.mark.req("EF-BIB-020")
def test_a_cover_the_worker_refuses_leaves_the_series_without_one() -> None:
    """Une vignette refusée n'empêche pas la série d'exister : elle n'a simplement pas de
    couverture."""

    async def covers(_request: ImageRequest) -> str | None:
        return None

    with follow_bench(seeded=False, adult_shelf=True) as bench:
        report = asyncio.run(bench.new_cycle(covers=covers).run())
        assert report.created == 2
        assert bench.rows(COVER_ROWS) == []


@pytest.mark.req("EF-BIB-013", "EF-BIB-020")
def test_a_provider_replaces_the_cover_of_the_source() -> None:
    """La couverture de la source n'est pas verrouillée : un fournisseur la remplace, et une
    valeur tapée à la main, elle, ne l'est jamais."""

    async def covers(_request: ImageRequest) -> str | None:
        return "covers/" + "b" * 64 + ".webp"

    with follow_bench(seeded=False, adult_shelf=True) as bench:
        asyncio.run(bench.new_cycle(covers=covers).run())
        rows = bench.rows(COVER_ROWS)
        edition_id = str(rows[0]["entity_id"])
        now = datetime(2026, 11, 6, 9, 0, tzinfo=UTC)

        def provider_says(value: str) -> Any:
            with write_transaction(bench.lib.engine) as connection:
                return propose_fields(
                    connection, {"edition": edition_id},
                    [FieldProposal(
                        entity_type="edition", field="cover", value=value, confidence=0.9,
                        provenance=Provenance(provider="anilist", fetched_at=now),
                    )],
                    now=now,
                )  # fmt: skip

        provider_says("covers/" + "c" * 64 + ".webp")
        with bench.lib.engine.connect() as connection:
            stored = read_field(connection, FieldKey("edition", edition_id, "cover"))
        assert stored is not None
        assert json.loads(stored.value) == "covers/" + "c" * 64 + ".webp"
        assert (stored.provider, stored.provenance) == ("anilist", "provider")

        with write_transaction(bench.lib.engine) as connection:
            connection.execute(
                sa.text(
                    "UPDATE metadata_field SET provider = 'admin', provenance = 'manual', "
                    "locked = 1 WHERE entity_type = 'edition' "
                    "AND entity_id = :e AND field = 'cover'"
                ),
                {"e": edition_id},
            )
        provider_says("covers/" + "d" * 64 + ".webp")
        with bench.lib.engine.connect() as connection:
            kept = read_field(connection, FieldKey("edition", edition_id, "cover"))
        assert kept is not None
        assert json.loads(kept.value) == "covers/" + "c" * 64 + ".webp"  # rien n'a bougé
