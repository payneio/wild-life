"""Protocol — a course: a commitment to follow a set of practices, and the tasks
that go with them, for a while, toward outcomes (`api/docs/domain.md` → Protocol).

An intention, not a folder and not an effort: it has a window (a Day 1 and, when
bounded, an end), someone who set it, the outcomes it serves
(`ProtocolObjective`), and an ending with a cause — written as an act, exactly as
a task's is (`models.intentions`), so a course stopped on day five and one run to
its end are told apart a year later (S54). Not a health object, though health is
where they started: a review ritual or a training block is one too.
"""

import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, Index, Text, UniqueConstraint, case, select
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, aliased, column_property, mapped_column

from wild_life.db.base import Base
from wild_life.models.intentions import ENDING_ROLES, IntentionMoment
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey
from wild_life.models.moments import AT, Moment


class Protocol(UUIDPrimaryKey, TimestampMixin, Base):
    """A course: practices and tasks run together from a Day 1, toward outcomes.

    Where it stands is read, never set: ``planned`` (Day 1 ahead), ``active``,
    ``paused`` (a dated `Pause` covers today), and once an act has ended it,
    how — ``discharged``, ``abandoned``, ``voided`` (`Protocol.ending`). A
    course past its planned end with no act said is neither; the review asks
    for one.
    """

    __tablename__ = "protocols"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[str | None] = mapped_column(Text)
    # The effort it serves. There is no `area_id` beside it: every protocol had
    # one and none had an area without one, so it only ever restated what the
    # effort already says.
    effort_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("efforts.id", ondelete="SET NULL"), index=True
    )
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    # Unindexed, as it has always been — protocols are few and never looked up
    # by provider.
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="SET NULL")
    )
    # The recipe this course was made from, if any. Provenance, not a link:
    # editing the recipe changes no course already run (`models.recipes`).
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("recipes.id", ondelete="SET NULL"), index=True
    )
    # Standing rules for adapting the protocol ("if plateaued, add oregano oil
    # for 2-4 wk") — part of the plan, not a record of what happened.
    adjustments: Mapped[str | None] = mapped_column(Text)


class ProtocolObjective(UUIDPrimaryKey, TimestampMixin, Base):
    """A means-end edge: this course is run in service of that objective.

    The course's counterpart of `TaskObjective`, and with the same meaning:
    contribution, never satisfaction — finishing the statin course does not put
    the lipid panel in range; the readings do. Read with the task edges as one
    answer to "what serves this" (`Outcome.served_by`), and on its own as "what
    was tried against it" (S16).
    """

    __tablename__ = "protocol_objectives"
    __table_args__ = (
        UniqueConstraint("protocol_id", "outcome_id", name="uq_protocol_objective"),
        Index("ix_protocol_objectives_outcome", "outcome_id"),
    )

    protocol_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("protocols.id", ondelete="CASCADE"),
        nullable=False,
    )
    outcome_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("outcomes.id", ondelete="CASCADE"),
        nullable=False,
    )


# `Protocol.ending`, `.ended_at`, `.ended_by` — read-only, computed, never
# stored, read exactly as a task's are (`models.tasks`). A course is open until
# an act ends it: `discharged` when it ran as planned, `abandoned` when you
# stopped it, `voided` when it should never have been. Its planned end
# (`end_date`) is the window; how and when it actually ended is this.
_end = aliased(IntentionMoment)
_ending_edge = (
    _end.intention_type == "protocol",
    _end.intention_id == Protocol.id,
    _end.role.in_(ENDING_ROLES),
)
Protocol.ending = column_property(
    select(case(*((_end.role == role, cause) for role, cause in ENDING_ROLES.items())))
    .where(*_ending_edge)
    .limit(1)
    .scalar_subquery()
)
Protocol.ended_by = column_property(
    select(_end.moment_id).where(*_ending_edge).limit(1).scalar_subquery()
)
Protocol.ended_at = column_property(
    # An ending act's time — its instant, or the opening of its day.
    select(AT)
    .select_from(Moment)
    .join(_end, _end.moment_id == Moment.id)
    .where(*_ending_edge)
    .limit(1)
    .scalar_subquery()
)
