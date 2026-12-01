"""`search_page`: the Works that hold every word of a query (EF-BIB-010, EF-BIB-022).

Each word is answered by the table that fits it, and the answers are intersected: a word of
letters by the FTS5 table (prefix, diacritics and case folded), a CJK word of three characters or
more by the trigram table, a shorter one by `LIKE` (a trigram needs three), and every word by
`LIKE` when the tables are not there (D7). The parental ceiling is a filter of this query, never
of the index. The order is the sort key of the title in the language of the Work's Edition:
the articles Le, La, Les, L', The (and their kin) are ignored.
"""

import json
import re
from dataclasses import dataclass, replace

import sqlalchemy as sa

from shelfhold.catalog.application.queries import (
    ReaderScope,
    list_visible_works,
    names_in,
    visible_editions_clause,
    visible_works_clause,
)
from shelfhold.catalog.application.search.capability import SearchCapability, search_capability
from shelfhold.catalog.application.search.query import (
    Term,
    like_pattern,
    match_expression,
    terms_of,
)
from shelfhold.catalog.application.search.tables import fts_tables
from shelfhold.catalog.domain.fold import fold_title
from shelfhold.catalog.domain.sort_key import pad_numbers, sort_key
from shelfhold.infrastructure.schema import catalog

__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "SearchHit",
    "SearchPage",
    "matching_clause",
    "matching_work_ids",
    "search_page",
]

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
FUZZY_MIN_LENGTH = 4  # a shorter word is exact: one slip would match half the dictionary
_WORDS = re.compile(r"\w+")


@dataclass(frozen=True)
class SearchHit:
    work_id: str
    title: str
    kind: str
    sort_key: str
    author: str | None = None  # the first author and the cover a card shows, for a reader's scope
    cover_ref: str | None = None


def _by_match(connection: sa.Connection, table: str, term: Term, *, trigram: bool) -> set[str]:
    rows = connection.execute(
        sa.text(f"SELECT entity_id FROM {table} WHERE {table} MATCH :m"),  # noqa: S608
        {"m": match_expression(term, trigram=trigram)},
    )
    return {r.entity_id for r in rows}


def _by_like(connection: sa.Connection, term: Term) -> set[str]:
    pattern = like_pattern(term)
    w, wt = catalog.work.c, catalog.work_title.c
    c, n = catalog.contribution.c, catalog.contributor_name.c
    escape = "\\"
    queries = (
        sa.select(w.id).where(w.title.like(pattern, escape=escape)),
        sa.select(wt.work_id).where(wt.title.like(pattern, escape=escape)),
        sa.select(c.entity_id)
        .select_from(
            catalog.contribution.join(
                catalog.contributor_name, n.contributor_id == c.contributor_id
            )
        )
        .where(c.entity_type == "work", n.name.like(pattern, escape=escape)),
    )
    found: set[str] = set()
    for query in queries:
        found.update(r[0] for r in connection.execute(query))
    return found


# r3: the kind of a Work is a word a reader types (« manga », « BD », « livre »): it finds the Works
# of that kind, grouped the way the screens name them (the badge of a card: the manga family, the
# webtoon, the comics, the books). A whole word, singular or plural, case and accents folded; the
# candidates go through the reader's filter like any other.
_KIND_WORDS: dict[str, tuple[str, ...]] = {
    "manga": ("manga", "manhwa", "manhua"),
    "manhwa": ("manhwa",),
    "manhua": ("manhua",),
    "webtoon": ("webtoon",),
    "bd": ("bd", "comic"),
    "comic": ("comic", "bd"),
    "bande": ("bd", "comic"),
    "dessinee": ("bd", "comic"),
    "livre": ("novel", "light_novel", "ebook"),
    "book": ("novel", "light_novel", "ebook"),
    "ebook": ("ebook",),
    "roman": ("novel", "light_novel"),
    "novel": ("novel", "light_novel"),
}


def kinds_named(word: str) -> tuple[str, ...]:
    """The kinds of Work a word of a query names (`mangas` -> the manga family), none for any other
    word."""
    folded = fold_title(word)
    found = _KIND_WORDS.get(folded)
    if found is None and folded.endswith(("s", "x")):
        found = _KIND_WORDS.get(folded[:-1])
    return found or ()


def _by_kind(connection: sa.Connection, term: Term) -> set[str]:
    kinds = kinds_named(term)
    if not kinds:
        return set()
    w = catalog.work.c
    return {str(r.id) for r in connection.execute(sa.select(w.id).where(w.kind.in_(kinds)))}


def _credited_names(connection: sa.Connection, scope: ReaderScope | None) -> dict[str, str]:
    """For each Work, the authors its `contributors` metadata names — on the Work, and on those of
    its Editions this reader may see (`visible_editions_clause`: an Edition on a shelf reserved to
    another profile, or not yet classified, lends nothing) — as one folded text. The value is
    decoded (a list of names, or of `{"name": ...}`), never read as JSON text, and folded like a
    title: case and accents."""
    field, edition = catalog.metadata_field.c, catalog.edition.c
    rows = list(
        connection.execute(
            sa.select(field.value, field.entity_id.label("work_id")).where(
                field.field == "contributors", field.entity_type == "work"
            )
        )
    )
    rows += connection.execute(
        sa.select(field.value, edition.work_id)
        .select_from(catalog.metadata_field.join(catalog.edition, edition.id == field.entity_id))
        .where(
            field.field == "contributors",
            field.entity_type == "edition",
            sa.true() if scope is None else visible_editions_clause(scope),
        )
    ).all()
    named: dict[str, list[str]] = {}
    for row in rows:
        named.setdefault(str(row.work_id), []).extend(fold_title(n) for n in names_in(row.value))
    return {work_id: "\n".join(names) for work_id, names in named.items()}


def _matching(
    connection: sa.Connection,
    terms: list[Term],
    caps: SearchCapability,
    *,
    credited: dict[str, str] | None = None,
) -> set[str]:
    result: set[str] | None = None
    for term in terms:
        if not caps.fts5 or (term.cjk and (len(term) < 3 or not caps.trigram)):
            ids = _by_like(connection, term)
        elif term.cjk:
            ids = _by_match(connection, fts_tables.TRIGRAM_TABLE, term, trigram=True)
        else:
            ids = _by_match(connection, fts_tables.FTS_TABLE, term, trigram=False)
        if credited is not None:
            wanted = fold_title(term)
            ids = ids | {w for w, names in credited.items() if wanted and wanted in names}
        ids = ids | _by_kind(connection, term)
        result = ids if result is None else result & ids
        if not result:
            return set()
    return result or set()


def _one_slip(a: str, b: str) -> bool:
    """`a` and `b` differ by one letter changed, added, dropped or swapped with its neighbour."""
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    a, b = a[i:], b[i:]
    return (
        a[1:] == b[1:]  # changed (or, with a one-letter tail, both ends)
        or a[1:] == b  # dropped from `a`
        or a == b[1:]  # dropped from `b`
        or (len(a) > 1 and len(b) > 1 and a[0] == b[1] and a[1] == b[0] and a[2:] == b[2:])
    )


def _within_one(typed: str, word: str) -> bool:
    """`typed` is `word`, or the start of it, give or take one slip."""
    n = len(typed)
    return word.startswith(typed) or any(_one_slip(typed, word[:m]) for m in (n - 1, n, n + 1))


def _fuzzy_ids(
    connection: sa.Connection,
    terms: list[Term],
    scope: ReaderScope | None,
    credited: dict[str, str],
) -> set[str]:
    """The visible Works in which every word of the query is, within one slip, a word of the title
    or of an author (a small typo, an accent that is missing is already folded). Only run when the
    exact search found nothing for this reader, and only over what she may see: a hidden Work and
    an absent one give the same answer at the same cost."""
    w = catalog.work.c
    wanted = [] if scope is None else [visible_works_clause(scope)]
    wanted_terms = [fold_title(t) for t in terms]
    if any(len(t) < FUZZY_MIN_LENGTH for t in wanted_terms):
        return set()
    found: set[str] = set()
    for row in connection.execute(sa.select(w.id, w.title).where(*wanted)):
        words = _WORDS.findall(fold_title(row.title) + " " + credited.get(str(row.id), ""))
        if all(any(_within_one(t, word) for word in words) for t in wanted_terms):
            found.add(str(row.id))
    return found


def matching_work_ids(
    connection: sa.Connection, query: str, scope: ReaderScope | None
) -> set[str] | None:
    """The Works whose title or author holds every word of `query` — a candidate set, never a
    permission: the caller ANDs it with the reader's own filter (`visible_works_clause`). `None`
    when the query has no word at all (it is then no condition), an empty set when nothing holds
    them all."""
    terms = terms_of(query)
    if not terms:
        return None
    credited = _credited_names(connection, scope)
    return _matching(connection, terms, search_capability(connection), credited=credited)


def matching_clause(
    connection: sa.Connection, query: str | None, scope: ReaderScope | None
) -> list[sa.ColumnElement[bool]]:
    """`matching_work_ids` as the conditions to add (`extra=`) to the one filter of a list and of
    its total. A blank query is no condition; words with nothing to match on (punctuation) find
    nothing. The candidates go through `json_each`, so their number is not bound by SQLite's."""
    if query is None or not query.strip():
        return []
    found = matching_work_ids(connection, query, scope)
    if found is None:
        return [sa.false()]
    each = sa.func.json_each(json.dumps(sorted(found))).table_valued("value")
    return [catalog.work.c.id.in_(sa.select(each.c.value))]


@dataclass(frozen=True)
class SearchPage:
    hits: list[SearchHit]  # the page asked for
    total: int  # the Works the reader may see that match, all pages together


def search_page(
    connection: sa.Connection,
    query: str,
    *,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
    scope: ReaderScope | None = None,
) -> SearchPage:
    """The Works whose titles or contributor names hold every word of `query`, in title order,
    and how many there are.

    `scope` is the reader's (`queries.visible_works_clause`, the one filter of L09): it is a
    condition of this query, applied before the page is cut and before the total is made, so a
    Work the reader may not see is neither returned nor counted. No scope means the whole
    catalogue (the indexer, the CLI)."""
    terms = terms_of(query)
    if not terms:
        return SearchPage([], 0)
    credited = _credited_names(connection, scope)
    ids = _matching(connection, terms, search_capability(connection), credited=credited)
    # no early return on "nothing matched": a hidden title and an absent one cost the same
    # statements, so the time of an answer tells nothing about which of the two it is
    w = catalog.work.c
    wanted: list[sa.ColumnElement[bool]] = [] if scope is None else [visible_works_clause(scope)]
    langs = {
        r.work_id: r.lang
        for r in connection.execute(
            sa.select(
                catalog.edition.c.work_id, sa.func.min(catalog.edition.c.lang).label("lang")
            ).group_by(catalog.edition.c.work_id)
        )
    }
    hits: list[SearchHit] = []
    ordered = sorted(ids)
    for start in range(0, max(len(ordered), 1), 500):
        rows = connection.execute(
            sa.select(w.id, w.title, w.kind).where(w.id.in_(ordered[start : start + 500]), *wanted)
        )
        hits += [SearchHit(r.id, r.title, r.kind, sort_key(r.title, langs.get(r.id))) for r in rows]
    if not hits:  # nothing the reader may see held the words as typed: allow one small slip
        again = sorted(_fuzzy_ids(connection, terms, scope, credited))
        for start in range(0, len(again), 500):
            rows = connection.execute(
                sa.select(w.id, w.title, w.kind).where(w.id.in_(again[start : start + 500]))
            )
            hits += [
                SearchHit(r.id, r.title, r.kind, sort_key(r.title, langs.get(r.id))) for r in rows
            ]
    hits.sort(key=lambda hit: (pad_numbers(hit.sort_key), hit.work_id))
    start = max(0, offset)
    page = hits[start : start + max(0, min(limit, MAX_LIMIT))]
    if scope is not None and page:  # what a card shows, read through the same filter
        shown = {
            v.work_id: v
            for v in list_visible_works(
                connection,
                scope,
                limit=len(page),
                offset=0,
                extra=[w.id.in_([h.work_id for h in page])],
            )
        }
        page = [
            replace(h, author=shown[h.work_id].author, cover_ref=shown[h.work_id].cover_ref)
            for h in page
            if h.work_id in shown
        ]
    return SearchPage(page, len(hits))
