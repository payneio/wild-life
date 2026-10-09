"""Outcome — a claim about what must be true.

The counterpart to Metric: an outcome says what should hold, a metric is only the
instrument that reads it. That split is why the target band lives here and the
metric carries a *reference* band instead — "under 100" is my claim, "90–130 is
normal" is the world's.

Rooted the way events and notes are (`entity_type`/`entity_id`), so the same object
serves an area's standing standards and an effort's targets or acceptance
criteria, at any depth, without a nullable FK per kind of home.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Text,
    cast,
    distinct,
    func,
    literal_column,
    select,
    union,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from wild_life.db.base import Base
from wild_life.models.intentions import TaskObjective
from wild_life.models.protocols import Protocol, ProtocolObjective
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey
from wild_life.models.tasks import Task


class Outcome(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "outcomes"
    __table_args__ = (Index("ix_outcomes_root", "entity_type", "entity_id"),)

    # The claim itself, in words — "Triglycerides under 100 mg/dL". This was
    # previously split across `name` and `target_state`, which always restated
    # each other.
    statement: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(
        Text, nullable=False
    )  # OutcomeKind: standard/target
    description: Mapped[str | None] = mapped_column(Text)

    # What this outcome belongs to — soft-polymorphic, no FK, like notes/events.
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    # Lifecycle only — whether the claim is live. Whether it is *met* is computed
    # from readings on every read and never stored.
    status: Mapped[str] = mapped_column(
        Text, server_default="active", nullable=False
    )  # OutcomeStatus: active/achieved/paused/dropped

    # What decides it: its targets (`OutcomeTarget`), met only when all are.
    # None is meaningful — a standard with none is inert, a target-kind with
    # none is a milestone, achieved when marked.
    targets: Mapped[list["OutcomeTarget"]] = relationship(
        back_populates="outcome",
        lazy="selectin",
        order_by="OutcomeTarget.position",
        cascade="all, delete-orphan",
    )

    # `target` kind: when it has to be true by.
    #: The earliest end of the window; `by_when` is the latest. See
    #: `Task.not_before`.
    not_before: Mapped[date | None] = mapped_column(Date)
    by_when: Mapped[date | None] = mapped_column(Date)

    # When the claim became true — and *stayed* true, which is why this belongs
    # to a `target` and not to a `standard`. A standing claim can become false
    # again, so a completion timestamp is a category error for one; its history
    # is its metric's readings instead. Set on none of the twenty-one
    # outcomes in the corpus, which is what that category error looks like from
    # the outside.
    satisfied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    #: Why this claim stopped being live — the causes `EndingCause` names. A5.
    ending_cause: Mapped[str | None] = mapped_column(Text)
    ending_note: Mapped[str | None] = mapped_column(Text)


class OutcomeTarget(UUIDPrimaryKey, TimestampMixin, Base):
    """One measure an outcome holds, and the band it must be in.

    An outcome is met only when every target is — FHIR Goal's rule ("all targets
    must be met"), and the Boolean one rheumatology adopted after a weighted
    score hid residual disease (`api/docs/domain.md` → Outcome). Nothing averages
    targets; the verdict names the one that fails.
    """

    __tablename__ = "outcome_targets"
    __table_args__ = (
        Index("ix_outcome_targets_outcome_id", "outcome_id"),
        Index("ix_outcome_targets_metric", "metric_id"),
    )

    outcome_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("outcomes.id", ondelete="CASCADE"),
        nullable=False,
    )
    # RESTRICT: a metric an outcome is judged by cannot vanish from under it.
    metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("metrics.id", ondelete="RESTRICT"),
        nullable=False,
    )
    # The acceptable band. Either bound may be null for a one-sided claim —
    # "under 100" is target_max alone.
    target_min: Mapped[float | None] = mapped_column(Float)
    target_max: Mapped[float | None] = mapped_column(Float)
    # Target-kind outcomes: where this measure started, for progress and pace.
    baseline: Mapped[float | None] = mapped_column(Float)
    position: Mapped[float] = mapped_column(Float, server_default="0", nullable=False)

    outcome: Mapped["Outcome"] = relationship(back_populates="targets")


# `Outcome.served_by` — read-only, computed, never stored.
#
# domain.md → *An outcome has one home and many contributors*. The home is
# `entity_type`/`entity_id`: the scope that holds the claim to account. Which
# scopes *serve* it is read off what contributes — tasks (`task_objectives`) and
# courses (`protocol_objectives`) — as `type:id` refs, the convention
# `reviews.entities_reviewed` already uses. A link table beside it would be a
# second writer of the same fact, and the first time someone filed a
# contributing task elsewhere and forgot the link, the two would disagree about
# what the work was for.
_by_task = (
    select(
        (Task.scope_type + literal_column("':'") + cast(Task.scope_id, Text)).label(
            "ref"
        )
    )
    .select_from(TaskObjective)
    .join(Task, Task.id == TaskObjective.task_id)
    .where(TaskObjective.outcome_id == Outcome.id, Task.scope_id.isnot(None))
    .correlate(Outcome)
)
_by_course = (
    select((literal_column("'effort:'") + cast(Protocol.effort_id, Text)).label("ref"))
    .select_from(ProtocolObjective)
    .join(Protocol, Protocol.id == ProtocolObjective.protocol_id)
    .where(ProtocolObjective.outcome_id == Outcome.id, Protocol.effort_id.isnot(None))
    .correlate(Outcome)
)
_refs = union(_by_task, _by_course).subquery()
Outcome.served_by = column_property(
    func.coalesce(
        select(func.array_agg(distinct(_refs.c.ref))).scalar_subquery(),
        literal_column("'{}'::text[]"),
        type_=ARRAY(Text),
    )
)
