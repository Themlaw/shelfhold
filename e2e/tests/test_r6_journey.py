"""R6 (L91): the assistant connects a reader, and the shelf finds its folder.

One administrator's journey on the image, with the bench's simulated Kavita: the key he made in
Kavita is tested before it is pasted (accepted once, refused once), it becomes the key of that
reader with no key of Shelfhold's own created in its place, the wizard's shelf lands on a folder
the volume does not have yet (the folder is made) or is refused with the folder named when nothing
is mounted above it (`target.root_missing`, never a 500), and the wizard finally adds a plain
folder.

Everything goes through the routes the screen calls (session and CSRF) or through the
administrator's own command; nothing is written by hand in the volumes, and `egress-watch` ends
as empty as it began (ENF-PRIV-001).
"""

from __future__ import annotations

import pytest
from journey import KAVITA_URL, Journey

# the key the simulated Kavita already knows, as the one the administrator made in Kavita
PASTED = "synthetic-admin-key-0001"
UNKNOWN = "synthetic-key-kavita-does-not-know"
# the first reader: its map names a folder the volume does not carry yet, under /library
MISSING_ROOT = "/library/manga"
# ...and the second one a folder whose parent is absent too (no volume mounted there at all)
UNMOUNTED_ROOT = "/library/absent/deep"
FOLDER_ROOT = "/library/native"


def on_disk(j: Journey, path: str) -> bool:
    """Whether the path is on the volume, as the container sees it."""
    done = j.compose("exec", "-T", "shelfhold", "find", path, "-maxdepth", "0", check=False)
    return done.returncode == 0 and done.stdout.strip() != ""


def add_reader(j: Journey, name: str, root: str) -> str:
    """A Kavita reader connected with a pasted key, its map naming `root`: the target's id."""
    [(code, made)] = j.api(
        (
            "POST",
            "/api/v1/targets",
            {
                "kind": "kavita",
                "name": name,
                "url": KAVITA_URL,
                "api_key": PASTED,
                "accept_admin_risk": True,
                "path_map": [{"local": root, "remote": "/manga", "mode": "rw"}],
            },
        )
    )
    assert code == 201, (code, made)
    return str(made["id"])  # type: ignore[index]


@pytest.mark.e2e_timeout(600)
@pytest.mark.req("EF-INT-024", "EF-UX-001", "EF-EXP-059")
def test_r6_journey_the_assistant_connects_a_reader_and_its_shelf(journey: Journey) -> None:
    j = journey
    j.create_admin()
    assert j.kavita()["keys"] == []  # nothing has been created in Kavita yet

    # 1. « Tester la connexion »: the accepted key says the account and the version, the unknown
    #    one is refused with a reason the screen can say, and nothing is stored
    [(code, seen)] = j.api(
        ("POST", "/api/v1/targets/kavita/test", {"url": KAVITA_URL, "api_key": PASTED})
    )
    assert code == 200, (code, seen)
    assert seen["account"] == "shelfhold" and seen["version"]  # type: ignore[index]
    [(code, refused)] = j.api(
        ("POST", "/api/v1/targets/kavita/test", {"url": KAVITA_URL, "api_key": UNKNOWN})
    )
    assert code == 502, (code, refused)
    assert refused["code"] == "target.exchange_failed" and refused["reason"] == "key_refused"
    assert UNKNOWN not in str(refused) and PASTED not in str(seen)
    assert j.sql("select count(*) from export_target") == [(0,)]  # a look adds nothing
    assert j.kavita()["keys"] == []  # ...and creates no key

    # 2. the pasted key becomes the key of the reader: no key of Shelfhold's own in its place
    add_reader(j, "kavita", MISSING_ROOT)
    assert j.kavita()["keys"] == []
    [(code, listed)] = j.api(("GET", "/api/v1/targets"))
    assert code == 200, (code, listed)
    [reader] = [r for r in listed["items"] if r["name"] == "kavita"]  # type: ignore[index]
    assert reader["account"] == "shelfhold" and PASTED not in str(reader)

    # 3. the wizard's shelf on a folder the volume does not carry yet: the folder is made
    assert not on_disk(j, MISSING_ROOT)
    [(code, made)] = j.api(
        (
            "POST",
            "/api/v1/setup/shelf",
            {"name": "Livres", "target": "kavita", "max_age": "18+", "subpath": "livres"},
        )
    )  # fmt: skip
    assert code == 201, (code, made)
    assert on_disk(j, MISSING_ROOT + "/livres")  # the shelf's folder, before the first export

    # 4. ...and on a folder with nothing mounted above it: a readable refusal, nothing written on
    #    the container's own disk (the parent of the declared folder does not exist)
    add_reader(j, "kavita2", UNMOUNTED_ROOT)
    [(code, refused)] = j.api(
        (
            "POST",
            "/api/v1/setup/shelf",
            {"name": "Romans", "target": "kavita2", "max_age": "18+", "subpath": "romans"},
        )
    )  # fmt: skip
    assert code == 422, (code, refused)
    assert refused["code"] == "target.root_missing"  # type: ignore[index]
    assert UNMOUNTED_ROOT in str(refused)  # the folder the machine waits for, named
    assert not on_disk(j, "/library/absent")
    assert j.sql("select count(*) from shelf where name = 'Romans'") == [(0,)]

    # 5. the wizard also offers a plain folder: it is added as it is
    [(code, added)] = j.api(
        (
            "POST",
            "/api/v1/targets/native-folder",
            {
                "name": "Mihon",
                "path_map": [{"local": FOLDER_ROOT, "remote": "/native", "mode": "rw"}],
            },
        )
    )  # fmt: skip
    assert code == 201, (code, added)
    assert j.sql("select kind from export_target where name = 'Mihon'") == [("native_folder",)]
    assert j.egress() == []
