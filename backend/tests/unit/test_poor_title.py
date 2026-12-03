"""EF-BIB-020: a title that is only the name of a file is told apart from a real one."""

import pytest

from shelfhold.catalog.domain.poor_title import is_poor_title

pytestmark = pytest.mark.req("EF-BIB-020")


@pytest.mark.parametrize(
    "title",
    ["12", "IMG", "FINAL", "Sans titre", "scan final", "Croquis et brouillons", "IMG_0042",
     "DSC 123", "  ", "", "Untitled 3", "Sans nom", "---", "Page 4", "07"],
)  # fmt: skip
def test_the_name_of_a_file_is_poor(title: str) -> None:
    assert is_poor_title(title)


@pytest.mark.parametrize(
    "title",
    ["Archipel des Lanternes", "Bleu Nuit", "Tome trois", "Le Petit Prince", "1984", "Akira",
     "Final Fantasy", "Le", "Éloge de la sieste", "300", "007", "Nouvelle", "Document", "Photo"],
)  # fmt: skip
def test_a_real_title_is_not(title: str) -> None:
    assert not is_poor_title(title)
