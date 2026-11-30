"""What a parent who is not the administrator may read of the household: who settles what the
children see, and what each child sees now (EF-USR-005, EF-USR-006).

Read only, and nothing a profile list does not already tell the family: the names of the
administrators, the names of the children, the age ceiling of each and how many Works it shows
(`count_visible_works`, the very count of the library list). No password, no session, no device,
no reading, no request. It gives no right: changing a ceiling stays the administrator's.
"""

from dataclasses import dataclass

import sqlalchemy as sa

from shelfhold.catalog.public import count_visible_works
from shelfhold.identity.public import scope_of
from shelfhold.infrastructure.schema import identity

__all__ = ["Household", "HouseholdChild", "household"]


@dataclass(frozen=True)
class HouseholdChild:
    username: str
    max_age_rating: int | None
    works: int  # the Works this child sees now


@dataclass(frozen=True)
class Household:
    admins: list[str]
    children: list[HouseholdChild]


def household(connection: sa.Connection) -> Household:
    user = identity.user
    rows = connection.execute(
        sa.select(user.c.id, user.c.username, user.c.role, user.c.max_age_rating)
        .where(user.c.role.in_(("admin", "child")))
        .order_by(user.c.username, user.c.id)
    ).all()
    return Household(
        admins=[str(r.username) for r in rows if r.role == "admin"],
        children=[
            HouseholdChild(
                username=str(r.username),
                max_age_rating=r.max_age_rating,
                works=count_visible_works(connection, scope_of("child", r.max_age_rating, r.id)),
            )
            for r in rows
            if r.role == "child"
        ],
    )
