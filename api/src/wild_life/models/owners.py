"""Who answers for a thing: never nobody.

RACI's Accountable and Responsible (`api/docs/domain.md` -> *Attention*) name a
person on every area, effort, task and routine, and that person is the principal
— the one whose system this is (`WILD_LIFE_SELF_PERSON_ID`) — unless someone else
has taken it on. An empty value used to stand for "unassigned", which in a system
with one principal is never true: work nobody has taken on is still yours. It
also had to be read as "yours" by every reader that asked, and the ones that
forgot reported it as a gap — a review check for efforts with no accountable
owner, a queue for agents to triage unowned work.

So the columns cannot be empty (NOT NULL), omitting one names the principal (the
column default), and saying "nobody" names the principal too (`never_empty`), the
same way a declined assignment hands responsibility back rather than to no one.
"""

import uuid

from sqlalchemy import ForeignKey, event
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from wild_life.config import settings


def principal() -> uuid.UUID:
    """The person this system belongs to. Required: without it, "yours" names no one."""
    if settings.self_person_id is None:
        raise RuntimeError(
            "WILD_LIFE_SELF_PERSON_ID is not set; accountability and responsibility "
            "default to the principal and cannot be empty"
        )
    return settings.self_person_id


def owner_fk(*, index: bool = False) -> Mapped[uuid.UUID]:
    """A person who answers for this row — the principal unless someone else.

    `RESTRICT`, not `SET NULL`: deleting a person hands what they held back to
    the principal (`routers.people`), and a delete that skipped that step fails
    here rather than leaving the row answering to nobody.
    """
    return mapped_column(
        UUID(as_uuid=True),
        ForeignKey("people.id", ondelete="RESTRICT"),
        nullable=False,
        default=principal,
        index=index,
    )


def never_empty(*attrs: object) -> None:
    """Make setting any of these attributes to None name the principal instead."""

    def _to_principal(target: object, value: object, *_: object) -> object:
        return principal() if value is None else value

    for attr in attrs:
        event.listen(attr, "set", _to_principal, retval=True)
