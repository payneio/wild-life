"""Task — a discrete action that can be completed."""

import uuid
from datetime import date, time

from sqlalchemy import (
    ForeignKey,
    Date,
    Float,
    Index,
    Integer,
    Text,
    Time,
    UniqueConstraint,
    and_,
    bindparam,
    case,
    exists,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, aliased, column_property, mapped_column

from wild_life.config import settings
from wild_life.db.base import Base
from wild_life.models.auth import ApiToken
from wild_life.models.intentions import ENDING_ROLES, IntentionMoment
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey
from wild_life.models.moments import AT, Moment, MomentLink, MomentMove
from wild_life.models.owners import never_empty, owner_fk


# A task hangs off exactly one scope — an area or an effort at any depth — or off
# none at all while it is still unfiled. Not "exactly one": capture takes a title
# and nothing else, so unfiled is a designed state, not a defect.
class Task(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "tasks"

    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # How you mean to do it — optional, rewritten as the work teaches you; the
    # description says what. How it actually went is the words of the act
    # that ended it, not a column (`api/docs/domain.md` → Task; S56).
    plan: Mapped[str | None] = mapped_column(Text)
    # When it is done: what the result is checked against before the task
    # ends, written before the work — a request's conditions of satisfaction
    # (Winograd & Flores). Apart from the description, which says what and
    # why, and from the plan, which says how (`api/docs/domain.md` → Task; S57).
    done_when: Mapped[str | None] = mapped_column(Text)
    # Where an *open* task stands: `planned` or `in_progress`. An attention
    # claim, not an ending — a task ends by an act (`Task.ending`), and keeps
    # the status it had when it did.
    status: Mapped[str] = mapped_column(Text, server_default="planned", nullable=False)
    # The one scope this task sits in, at whatever altitude — `area` or
    # `effort`. One reference, not a nullable one per rung: with three, a task
    # carrying a project *and* a cached area let the copies rot (17 disagreed
    # with their project's area, 14 with its program, always after a re-file),
    # which needed a CHECK constraint to forbid what the representation should
    # never have allowed. A single pair cannot disagree with itself, so the
    # constraint is gone rather than enforced.
    #
    # Soft, like `outcomes.entity_type`/`entity_id`, because the altitude varies
    # and a foreign key cannot. The three it replaces were `SET NULL`, which
    # silently orphaned a task when its project was deleted; the efforts router
    # refuses the delete instead (`routers/core._refuse_if_holding`).
    scope_type: Mapped[str | None] = mapped_column(Text)
    scope_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # The course this task is part of — "book the follow-up breath test" in
    # an antibiotic course. Membership, not filing: the scope says where it is
    # attended to (the course's effort), this says which commitment it belongs
    # to, as a practice's `protocol_id` does. SET NULL: a deleted course leaves
    # its tasks in their effort.
    protocol_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("protocols.id", ondelete="SET NULL"), index=True
    )
    priority: Mapped[str] = mapped_column(
        Text, server_default="medium", nullable=False
    )  # low/medium/high/urgent
    # Where this sits among its siblings — the tasks under the same parent.
    #
    # An ordinal judgment, and the only one the app asks for. Inside an effort
    # nothing is urgent (urgency arrives from outside, as a due date), so the
    # order you drag things into *is* your importance ranking, expressed without
    # having to name an axis or keep two attributes current.
    #
    # A float rather than a contiguous integer so a reorder writes one row: the
    # new position is the midpoint of its neighbours. `_rebalance` respaces a
    # sibling set when the midpoints get too close to split.
    position: Mapped[float] = mapped_column(
        Float, server_default="0", nullable=False, index=True
    )
    # RACI's A, and with R below never empty: the principal unless someone else
    # has taken it on (`models.owners`). Accountable does not move.
    accountable_owner_id: Mapped[uuid.UUID] = owner_fk()
    # RACI's R, and the only person column left. `assignee_id` sat beside it
    # naming the same person on all 446 rows; the two were never written apart,
    # and *who is holding this right now* is a fact about the conversation, which
    # lives in docket. Responsibility moves when somebody accepts.
    responsible_id: Mapped[uuid.UUID] = owner_fk()
    # The earliest end of the commitment's window. `due_date` is the latest;
    # narrowing is the two closing on each other. Distinct from
    # `scheduled_date`, which is when you plan to give it attention — if the
    # thing you were waiting for arrives early, the task becomes available
    # rather than staying hidden until a day you happened to pick.
    not_before: Mapped[date | None] = mapped_column(Date)
    due_date: Mapped[date | None] = mapped_column(Date)
    scheduled_date: Mapped[date | None] = mapped_column(Date)
    # Optional time-of-day for calendar time-blocking; with estimated_minutes it
    # renders as a timed block, else the task is an all-day chip on scheduled_date.
    scheduled_time: Mapped[time | None] = mapped_column(Time)
    estimated_minutes: Mapped[int | None] = mapped_column(Integer)
    # No `blocked_by_task_id`, no `waiting_on`, no `waiting` status: "waiting on
    # something" was said five ways and the next action read two of them. It is
    # now read, never set — see `Task.unavailable_because` below.
    # No `acceptance_required`: a flag nothing read and no row ever set. What
    # the result is checked against is `done_when`; who declares it met, when
    # someone else did the work, is the assignment's settle, in docket.
    # No `completed_at`, `ending_cause` or `ending_note`, and no `completed` or
    # `cancelled` status. Whether and how a commitment ended is the act that
    # ended it — see `Task.ending` below.
    # Claiming is gone. It was a lock for agents racing a shared queue, and an
    # agent no longer reads a queue -- it is offered work and accepts it, which
    # is the same exclusion expressed as agreement rather than as a lock.


never_empty(Task.accountable_owner_id, Task.responsible_id)


class Dependency(UUIDPrimaryKey, TimestampMixin, Base):
    """ "This cannot start until that is done" — an edge, because it is one.

    The one way a task waits on something. It replaced ``Task.blocked_by_task_id``
    (exactly one blocker) and ``waiting_on`` (free text no reader could act on)
    on 2026-10-02, after a walk of S45 found "waiting" said five ways with two
    of them read. Real work is blocked by several things at once, and a
    dependency is the one planning constraint that is inherently relational —
    which is why the bounds (``due``, ``not_before``) stay typed columns while
    this is a table. Waiting on something in the world — the K-1 arriving — is a
    task too ("K-1 arrives"), which you complete when it does.

    Both ends are soft-polymorphic in shape. The API writes two kinds: task →
    task ("after that is done"), and task → person while an offer to that person
    is open ("until they answer") — the edge is removed when they do, which is
    what S22 means by an answer releasing the work.
    """

    __tablename__ = "dependencies"
    __table_args__ = (
        UniqueConstraint(
            "dependent_type",
            "dependent_id",
            "blocker_type",
            "blocker_id",
            name="uq_dependencies_edge",
        ),
        Index("ix_dependencies_blocker", "blocker_type", "blocker_id"),
    )

    dependent_type: Mapped[str] = mapped_column(Text, nullable=False)
    dependent_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    blocker_type: Mapped[str] = mapped_column(Text, nullable=False)
    blocker_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


# `Task.ending`, `Task.ended_at`, `Task.ended_by` — read-only, computed, never
# stored.
#
# A task is open until a moment ends it (`models.intentions`). These read that
# act: how it ended (`discharged`, `abandoned`, `voided`), when — the act's own
# time, so Saturday's errand recorded on Sunday is dated Saturday — and which
# moment it was, which is where a later judgement of the ending attaches.
# Null on all three means open. The unique index on the edge is what makes
# `.limit(1)` a formality rather than a choice.
_end = aliased(IntentionMoment)
_ending_edge = (
    _end.intention_type == "task",
    _end.intention_id == Task.id,
    _end.role.in_(ENDING_ROLES),
)
Task.ending = column_property(
    select(
        case(
            *((_end.role == role, cause) for role, cause in ENDING_ROLES.items()),
        )
    )
    .where(*_ending_edge)
    .limit(1)
    .scalar_subquery()
)
Task.ended_by = column_property(
    select(_end.moment_id).where(*_ending_edge).limit(1).scalar_subquery()
)
Task.ended_at = column_property(
    # An ending act's time — its instant, or the opening of its day.
    select(AT)
    .select_from(Moment)
    .join(_end, _end.moment_id == Moment.id)
    .where(*_ending_edge)
    .limit(1)
    .scalar_subquery()
)
# Whose credential made the ending act: the person an agent's credential names,
# so what a deputy closed on your behalf reads apart from what you closed
# yourself (S59). Null when nothing ended it, or when it was ended with no
# credential row behind it — the principal's configured token.
Task.ended_by_person_id = column_property(
    select(ApiToken.person_id)
    .select_from(Moment)
    .join(_end, _end.moment_id == Moment.id)
    .join(ApiToken, ApiToken.id == Moment.actor_token_id)
    .where(*_ending_edge)
    .limit(1)
    .scalar_subquery()
)


# `Task.unavailable_because` — read-only, computed, never stored.
#
# Why an open task is not something you could pick up now, or null if it is.
# One reading, used by the next action, the `available` filter and the board,
# so no two surfaces can disagree about it (S45). In the order a person would
# give the reason:
#
#   not_yet  `not_before` has not arrived (S12)
#   blocked  a task it depends on is still open, or a person has been asked
#            and has not answered
#   held     someone else is holding it — `responsible_id` names a person who
#            is not the owner. GTD keeps "waiting for" off the next-action list
#            for this reason: you cannot act on work another person has.
#
# A status could not say these: each is a fact about something else (a date,
# another task, another person), and a status set by hand goes stale the moment
# that thing changes. `func.current_date()` rather than `date.today()`, which
# would be evaluated once at import.
_blocking = aliased(Task)
# Its own alias of the edge table, never the bare one: a query that itself joins
# `dependencies` (the blockers list) would otherwise have these subqueries
# correlate to its table and select from nothing.
_edge = aliased(Dependency)
_open_blocker = exists(
    select(_edge.id)
    .join(_blocking, _blocking.id == _edge.blocker_id)
    .where(
        _edge.dependent_type == "task",
        _edge.dependent_id == Task.id,
        _edge.blocker_type == "task",
        _blocking.ending.is_(None),
    )
) | exists(
    # Waiting on a person's answer: the edge exists only while the question is
    # open — written by an offer, removed by the answer (`routers.tasks`).
    select(_edge.id).where(
        _edge.dependent_type == "task",
        _edge.dependent_id == Task.id,
        _edge.blocker_type == "person",
    )
)
# Held: someone other than the principal is responsible. Read per query, not
# captured at import — the principal is configuration, and a value frozen when
# the module loaded could not follow it. Responsible is never empty
# (`models.owners`); with no principal configured, nothing reads as held.
_held = Task.responsible_id != bindparam(
    "principal", callable_=lambda: settings.self_person_id, type_=UUID(as_uuid=True)
)
Task.unavailable_because = column_property(
    case(
        (
            and_(Task.not_before.isnot(None), Task.not_before > func.current_date()),
            "not_yet",
        ),
        (_open_blocker, "blocked"),
        (_held, "held"),
        else_=None,
    )
)


# `Task.last_move`, `Task.last_move_at`, `Task.asked_of` — read-only, computed,
# never stored.
#
# Where the conversation about this task stands, read off the moves recorded on
# it (`wild_life.assignment`). "Delivered, awaiting your check" (S57) is
# `last_move == 'deliver'` on an open task: the delegate says it is done, and
# completing the task — the declaration of satisfaction — is still to come.
# `last_move_at` is how long the conversation has been quiet (S21). Neither is a
# status, because assignment and intention must not share a state machine.
#
# `asked_of` is the person an open question waits on — the edge an offer writes
# and an answer removes — so "offered to whom" is read, not set.
_mv_link = aliased(MomentLink)
_mv_moment = aliased(Moment)
_latest_move = (
    select(MomentMove.move, _mv_moment.started_at)
    .join(_mv_link, _mv_link.id == MomentMove.link_id)
    .join(_mv_moment, _mv_moment.id == _mv_link.moment_id)
    .where(
        _mv_link.entity_type == "task",
        _mv_link.entity_id == Task.id,
        _mv_moment.withdrawn_at.is_(None),
    )
    .order_by(_mv_moment.started_at.desc())
    .limit(1)
)
Task.last_move = column_property(
    _latest_move.with_only_columns(MomentMove.move).scalar_subquery()
)
Task.last_move_at = column_property(
    _latest_move.with_only_columns(_mv_moment.started_at).scalar_subquery()
)
_asked = aliased(Dependency)
Task.asked_of = column_property(
    select(_asked.blocker_id)
    .where(
        _asked.dependent_type == "task",
        _asked.dependent_id == Task.id,
        _asked.blocker_type == "person",
    )
    .limit(1)
    .scalar_subquery()
)
