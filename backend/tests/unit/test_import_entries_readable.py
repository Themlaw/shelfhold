"""The names the import screen shows are the names people wrote (EF-SRC-012).

The scan stores a path as printable ASCII, every other character as a visible escape, which is
safe in a database and in a log. The screen was showing that storage form: « Petit trait\\xe9 de la
sieste.epub ». It shows the name again, and keeps the escape for what must stay one (a control, a
direction mark, a name that is not valid text).
"""

import pytest

from shelfhold.library.adapters.import_scan import display_path
from shelfhold.ops.import_entries import readable_path

pytestmark = pytest.mark.req("EF-SRC-012")


@pytest.mark.parametrize(
    "name",
    [
        "Petit traité de la sieste.epub",
        "Le Marché des Brumes.cbz",
        "進撃の巨人/第1巻.cbz",
        "Ça 100 % — « ok ».pdf",
        "Œuvres/Ñandú.cbz",
        "plain.cbz",
        "back\\slash x41.cbz",
    ],
)
def test_a_name_comes_back_as_written(name: str) -> None:
    assert readable_path(display_path(name)) == name


def test_what_is_not_text_stays_an_escape() -> None:
    for risky in ("a‮b.cbz", "tab\there.cbz", "bad\udce9byte.cbz", "line\u2028sep.cbz"):
        shown = display_path(risky)
        assert readable_path(shown) == shown  # controls, direction marks, surrogates: still escaped
    assert readable_path("Petit trait\\xe9") == "Petit traité"
    assert readable_path("Cap\\u00e9") == "Capé"
    assert readable_path("a\\\\xe9") == "a\\xe9"  # an escaped backslash then text, not an escape
