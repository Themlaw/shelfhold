"""ENF-I18N-003 (Z3-c): the sort key drops the article of the language of the Edition."""

import pytest

from shelfhold.catalog.domain.sort_key import sort_key

pytestmark = pytest.mark.req("ENF-I18N-003")


def test_sort_without_article_uses_edition_language() -> None:
    assert sort_key("Le Petit Prince", "fr") == "petit prince"
    assert sort_key("L'Étranger", "fr") == "étranger"
    assert sort_key("The Hobbit", "en") == "hobbit"
    # the same letters are not an article in another language: the UI locale never decides
    assert sort_key("The Hobbit", "fr") == "the hobbit"
    assert sort_key("Le Petit Prince", "en") == "le petit prince"
    assert sort_key("Der Process", "de") == "process"
    assert sort_key("El Quijote", "es-419") == "quijote"


def test_sort_keeps_the_title_when_the_article_is_the_whole_title() -> None:
    assert sort_key("The", "en") == "the"
    assert sort_key("Les", "fr") == "les"


def test_sort_with_unknown_or_placeholder_language_strips_nothing() -> None:
    assert sort_key("The Hobbit", "x-unknown") == "the hobbit"
    assert sort_key("The Hobbit", "zh-Hant") == "the hobbit"


@pytest.mark.req("ENF-I18N-003")
def test_numbers_compare_as_numbers_and_the_padding_is_stable() -> None:
    from shelfhold.catalog.domain.identity import natural_sort_title
    from shelfhold.catalog.domain.sort_key import pad_numbers

    titles = ["Contes, tome 10", "Contes, tome 2", "Contes, tome 1", "Contes, tome 100"]
    ordered = sorted(titles, key=natural_sort_title)
    assert ordered == ["Contes, tome 1", "Contes, tome 2", "Contes, tome 10", "Contes, tome 100"]
    once = pad_numbers("tome 2")
    assert pad_numbers(once) == once  # applying it twice is a no-op
    # accents, case and spaces are folded as before; no digit, no change
    assert natural_sort_title("  Été  ") == "été"
    # a run longer than the width is kept as it is
    assert pad_numbers("a 12345678901") == "a 12345678901"


@pytest.mark.req("ENF-I18N-003")
def test_unpadding_gives_back_the_readable_key() -> None:
    from shelfhold.catalog.domain.sort_key import pad_numbers, unpad_numbers

    assert unpad_numbers(pad_numbers("contes, tome 10 et 2")) == "contes, tome 10 et 2"
    assert unpad_numbers("tome 0000000000") == "tome 0"
