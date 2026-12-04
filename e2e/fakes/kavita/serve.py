"""Simulated Kavita over HTTP for the E2E (EF-INT-024): the in-process fake of the backend tests
behind a socket, plus what an in-process fake does not need.

- the set-up routes of `shelfhold target add kavita` (login by account or by Auth Key, the
  administrator's user list, named key), which the operating
  client's allow-list refuses and the fake therefore does not know;
- a scan that really looks at the shared library volume: a `scan-folder` call makes Kavita index
  the CBZ that Shelfhold wrote there, so "readable in Kavita" is proved by the files on disk.

GET /_fake/state is the test's window on it (never used by Shelfhold).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import httpx2

from tests.fakes.kavita import API_KEY, FakeKavita
from tests.fakes.kavita.server import member  # type: ignore[import-not-found]

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from httpshell import serve  # noqa: E402
from kavita_collections import seen_by  # noqa: E402

LIBRARY_ROOT = Path(os.environ.get("FAKE_LIBRARY_ROOT", "/library"))
ADMIN = os.environ.get("FAKE_KAVITA_USER", "shelfhold")
PASSWORD = os.environ.get("FAKE_KAVITA_PASSWORD_VALUE", "synthetic-kavita-password")
TOKEN = "synthetic-session-token"  # noqa: S105

fake = FakeKavita()
fake.libraries = []  # a fresh installation: `shelf create` makes the library
keys: list[dict[str, object]] = []


def _json(payload: object, status: int = 200) -> tuple[int, dict[str, str], bytes]:
    return status, {"content-type": "application/json"}, json.dumps(payload).encode()


def _books(folder: Path, *, deep: bool = True) -> list[Path]:
    """The files Kavita indexes: comic archives and EPUB (a Books library, M2)."""
    walk = folder.rglob if deep else folder.glob
    return [p for pattern in ("*.cb[zr]", "*.epub") for p in walk(pattern)]


def _scan(body: bytes) -> None:
    """Index what is on disk under the scanned folder, one series per folder holding CBZ."""
    folder = json.loads(body).get("folderPath") or ""
    root = Path(folder)
    if not root.is_dir():
        return
    library = next(
        (
            lib
            for lib in fake.libraries
            if any(folder == f or folder.startswith(f.rstrip("/") + "/") for f in lib["folders"])
        ),
        None,
    )
    if library is None:
        return
    for directory in sorted({p.parent for p in _books(root)}):
        if any(part.startswith(".") for part in directory.relative_to(root).parts):
            continue  # Kavita is told to ignore the reserved area; the fake agrees
        files = sorted(str(p) for p in _books(directory, deep=False))
        fake.discover(str(directory), files, library_id=library["id"])


def handle(method: str, target: str, headers: dict[str, str], body: bytes):  # type: ignore[no-untyped-def]
    path = target.split("?", 1)[0]
    if path == "/_fake/state":
        return _json({"series": fake.series, "files": {str(k): v for k, v in fake.files.items()},
                      "libraries": fake.libraries, "violations": fake.violations,
                      "scans": fake.scans, "keys": keys,
                      "ages": {str(k): v for k, v in fake.ages.items()},
                      "progress": [{"account": a, "chapter": c, "page": p["page"]}
                                   for (a, c), p in fake.member_progress.items()]})  # fmt: skip
    lowered = path.lower()
    if path == "/_fake/foreign_series" and method == "POST":
        # a series Kavita holds from another source, in the first library: ?name=<name>
        from urllib.parse import parse_qs, urlsplit

        name = parse_qs(urlsplit(target).query)["name"][0]
        library = fake.libraries[0]
        folder = f"{library['folders'][0].rstrip('/')}/elsewhere/{name}"
        fake.add_series(name, folder, [f"{folder}/1.cbz"], library_id=library["id"])
        return _json({})
    if path == "/_fake/child" and method == "POST":
        # a restricted account (?name=<n>&library=<id>[&age=<rating>&unknowns=0]): it reads only
        # the libraries it was given, like a child account of the household
        from urllib.parse import parse_qs, urlsplit

        query = parse_qs(urlsplit(target).query)
        fake.users.append(
            member(query["name"][0], libraries=tuple(int(i) for i in query.get("library", [])),
                   age_rating=int(query.get("age", ["-1"])[0]),
                   include_unknowns=query.get("unknowns", ["1"])[0] != "0")
        )  # fmt: skip
        return _json({})
    if path == "/_fake/visible" and method == "GET":
        # what ?name=<n> can read: the series of its libraries (never an unlisted library)
        from urllib.parse import parse_qs, urlsplit

        name = parse_qs(urlsplit(target).query)["name"][0]
        user = next(u for u in fake.users if u["username"] == name)
        allowed = {lib["id"] for lib in user["libraries"]}
        ceiling = user["ageRestriction"]["ageRating"]
        unknowns = user["ageRestriction"]["includeUnknowns"]

        def readable(
            series: dict[str, object],
        ) -> bool:  # Kavita's own rule for a restricted account
            age = int(fake.ages[int(series["id"])]["ageRating"])  # type: ignore[call-overload]
            return ceiling < 0 or (unknowns if age == 0 else age <= ceiling)

        return _json([s["name"] for s in fake.series if s["libraryId"] in allowed and readable(s)])
    if path == "/_fake/collections" and method == "GET":
        # what ?name=<n> is shown of the collections and reading lists (EF-EXP-025)
        from urllib.parse import parse_qs, urlsplit

        return _json(seen_by(fake, parse_qs(urlsplit(target).query)["name"][0]))
    if path == "/_fake/member-key" and method == "POST":
        # a key of the account ?name=<n> (the account itself is made by /_fake/child): the key is
        # handed to the test, which pastes it where the member pastes theirs (L12, EF-USR-012)
        from urllib.parse import parse_qs, urlsplit

        name = parse_qs(urlsplit(target).query)["name"][0]
        return _json({"key": fake.add_member_key(name, age_rating=None)})
    if path == "/_fake/read" and method == "POST":
        # the account ?name=<n> read ?page=<p> of the chapter of ?file=<path>: what Kavita's own
        # reader leaves behind, stamped with Kavita's clock (the pull of EF-EXP-026 reads this)
        from urllib.parse import parse_qs, urlsplit

        query = parse_qs(urlsplit(target).query)
        fake.read_in_kavita(
            query["name"][0], fake.chapter_id(query["file"][0]), int(query["page"][0])
        )
        return _json({})
    if path == "/_fake/index" and method == "POST":
        # Kavita looks at a folder of the shared volume: ?folder=<path> (as a scan would)
        from urllib.parse import parse_qs, urlsplit

        _scan(json.dumps({"folderPath": parse_qs(urlsplit(target).query)["folder"][0]}).encode())
        return _json({})
    if lowered == "/hubs/messages":
        # this simulated Kavita hosts no hub: Shelfhold's listener finds the upgrade refused, so
        # the hub is down and the polling alone confirms the arrival (EF-EXP-034, M4 L37)
        return 404, {}, b"Not Found"
    if (method, lowered) == ("POST", "/api/account/login"):
        data = json.loads(body or b"{}")
        if "username" not in data or "password" not in data:  # Kavita's DTO requires both
            return 400, {}, b'{"title":"One or more validation errors occurred.","status":400}'
        if data.get("apiKey"):  # an Auth Key alone signs in, as in Kavita (OIDC-only installations)
            if not fake.key_is_valid(data["apiKey"]):
                return 401, {}, b"Unauthorized"
            return _json({"username": ADMIN, "token": TOKEN})
        if data.get("username") != ADMIN or data.get("password") != PASSWORD:
            return 401, {}, b"Unauthorized"
        return _json({"username": ADMIN, "token": TOKEN, "apiKey": "default-key-never-read"})
    if lowered == "/api/account/create-auth-key" and method == "POST":
        if headers.get("authorization") != f"Bearer {TOKEN}":
            return 401, {}, b"Unauthorized"
        asked = json.loads(body or b"{}")
        entry = {"id": len(keys) + 1, "name": asked.get("name"), "key": API_KEY,
                 "expiresAtUtc": asked.get("expiresUtc")}  # fmt: skip
        keys.append(entry)
        return _json(entry)
    if lowered == "/api/users" and method == "GET" and "authorization" in headers:
        # the administrator's route, which the set-up client calls with the session token of an
        # Auth Key sign-in; with `x-api-key` (the operating client) it is the in-process fake's
        if headers.get("authorization") != f"Bearer {TOKEN}":
            return 401, {}, b"Unauthorized"
        return _json(fake.users)
    if lowered == "/api/account/auth-keys" and method == "GET":
        return _json(keys)
    if lowered == "/api/account/auth-key" and method == "DELETE":
        keys.clear()
        return 200, {}, b""
    if lowered == "/api/library/scan-folder" and headers.get("x-api-key") == API_KEY:
        _scan(body)
    request = httpx2.Request(method, f"http://kavita.test{target}", headers=headers, content=body)
    response = fake.handle(request)
    return response.status_code, {k: v for k, v in response.headers.items()
                                  if k.lower() == "content-type"}, response.content  # fmt: skip


if __name__ == "__main__":
    serve("127.0.0.1", int(os.environ.get("PORT", "5000")), handle, "fake-kavita")
