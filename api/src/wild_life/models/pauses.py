"""Pause — a dated span in which an effort, a protocol or a routine expects nothing.

A pause used to be state: a boolean on a protocol, a status on a routine and on
an effort. State flipped today rewrites the past — pausing now cleared every
earlier week from adherence, and the silence a pause had covered read, once it
was lifted, as a lapse (S9). A span keeps both: what was expected before it,
and that nothing was expected during it (`api/docs/domain.md` → Effort, *A
pause is dated*).

One table for the three scopes, because pausing an effort, a protocol and a
single routine are one decision at three altitudes, and the evaluator asks the
same question of each (`rules.Dormancy`). Typed foreign keys rather than a soft
reference: a pause means nothing once what it paused is gone, so it goes too.
"""

import uuid
from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Text, func, or_, select
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column

from wild_life.db.base import Base
from wild_life.models.core import Effort
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine


class Pause(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "pauses"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(effort_id, protocol_id, routine_id) = 1",
            name="ck_pauses_one_scope",
        ),
        CheckConstraint(
            "ends_on IS NULL OR ends_on >= starts_on", name="ck_pauses_ordered"
        ),
    )

    effort_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("efforts.id", ondelete="CASCADE"), index=True
    )
    protocol_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("protocols.id", ondelete="CASCADE"), index=True
    )
    routine_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("routines.id", ondelete="CASCADE"), index=True
    )
    # The first day nothing is expected, and the last — null until you resume.
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date | None] = mapped_column(Date)
    # Why: travelling, a flare, waiting on a result. What tells a pause you
    # chose from one you would rather not have needed, a year later.
    reason: Mapped[str | None] = mapped_column(Text)


# `paused_since` on each scope — read-only, computed, never stored: the first day
# of the pause covering today, or null. Its own pause only; one inherited from
# an effort above is the evaluator's to apply (`rules.Dormancy`). Derived here
# rather than written beside the span, so the span stays the one writer of
# "paused" — the boolean and the two statuses it replaced were three.
def _paused_since(column: object):  # noqa: ANN202
    return (
        select(Pause.starts_on)
        .where(
            column,
            Pause.starts_on <= func.current_date(),
            or_(Pause.ends_on.is_(None), Pause.ends_on >= func.current_date()),
        )
        .order_by(Pause.starts_on.desc())
        .limit(1)
        .scalar_subquery()
    )


Effort.paused_since = column_property(_paused_since(Pause.effort_id == Effort.id))
Protocol.paused_since = column_property(_paused_since(Pause.protocol_id == Protocol.id))
Routine.paused_since = column_property(_paused_since(Pause.routine_id == Routine.id))
