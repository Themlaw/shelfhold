"""The stored sort title compares numbers as numbers ("tome 2" before "tome 10").

`work.sort_title` and `series.sort_title` are ordered by the database, page by page, so the key
itself must sort naturally: each run of digits is left-padded with zeros to a fixed width. The
rows already stored are rewritten here, in Python and by batches of ids; applying it twice changes
nothing. The downgrade strips the padding again (a run that was written with leading zeros loses
them: the key only orders, it is never shown).

Number: 0119 follows 0118 (the head of this branch).
"""

from collections.abc import Callable

import sqlalchemy as sa
from alembic import op

from shelfhold.catalog.domain.sort_key import pad_numbers, unpad_numbers

revision = "0119"
down_revision = "0118"
branch_labels = None
depends_on = None

_TABLES = ("work", "series")
_BATCH = 500


def _rewrite(convert: Callable[[str], str]) -> None:
    connection = op.get_bind()
    for name in _TABLES:
        table = sa.table(name, sa.column("id", sa.String()), sa.column("sort_title", sa.String()))
        last = ""
        while True:
            rows = connection.execute(
                sa.select(table.c.id, table.c.sort_title)
                .where(table.c.id > last)
                .order_by(table.c.id)
                .limit(_BATCH)
            ).all()
            if not rows:
                break
            for row in rows:
                new = convert(row.sort_title)
                if new != row.sort_title:
                    connection.execute(
                        sa.update(table).where(table.c.id == row.id).values(sort_title=new)
                    )
            last = rows[-1].id


def upgrade() -> None:
    _rewrite(pad_numbers)


def downgrade() -> None:
    _rewrite(unpad_numbers)
