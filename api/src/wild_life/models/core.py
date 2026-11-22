"""Attention — the scopes you allocate finite regard to.

Area -> Effort -> Effort -> ..., nesting one parent each. See `docs/domain.md`;
the definitions that decide where a thing belongs are:

- **Area** — *a standard you maintain indefinitely, not a goal you complete*
  (GTD's Areas of Focus & Responsibility). If it can be finished it is not an
  area. Areas never end, which is why they attract standing claims rather than
  objectives that get satisfied.
- **Effort** — a body of work you have decided to give attention to, inside an
  area or inside another effort, to any depth. Whether it can finish is its
  *status*, not its kind: `active` expects work, `monitoring` holds it without
  expecting any.

Effort replaced a Program/Project ladder on 2026-10-01. Every difference between
the two rungs was finishability, a facet one side happened to carry (health), an
asymmetry nobody chose (only programs had outcomes, only projects had tasks on
the page), or the fixed depth itself — and the ladder made you decide
finishability at the moment of filing. CSTF Networking and Fundraising were made
as projects only because a program's page could not hold a task.

Every scope carries `review_frequency`, because the failure this cluster exists
to make visible is *a scope unexamined past its cadence* — which is a different
failure from anything being overdue, and is why attention is modelled separately
from intention at all.

`accountable_owner_id` and `responsible_lead_id` are RACI's A and R. Delegation
moves Responsible; Accountable does not move.

`Effort.next_action` and `Effort.last_activity_date` are both **derived, not
stored**, and both read the whole subtree. They are defined below the class
rather than in it, because they are queries — over `wild_life.effort_subtree`,
the one place the tree is walked (migration `effort_replaces_program_project`).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Text,
    and_,
    cast,
    func,
    literal,
    or_,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column

from wild_life.db.base import Base
from wild_life.lifecycle import statuses_in
from wild_life.models.health import Medication
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey
from wild_life.models.owners import never_empty, owner_fk
from wild_life.models.moments import AT, Moment, MomentLink
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine
from wild_life.models.tasks import Task


class Area(UUIDPrimaryKey, TimestampMixin, Base):
    """An ongoing sphere of responsibility with no natural completion date."""

    __tablename__ = "areas"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="active", nullable=False)
    review_frequency: Mapped[str | None] = mapped_column(Text)  # weekly/monthly/...
    # RACI, never empty: the principal unless someone else (`models.owners`).
    accountable_owner_id: Mapped[uuid.UUID] = owner_fk(index=True)
    responsible_lead_id: Mapped[uuid.UUID] = owner_fk(index=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


never_empty(Area.accountable_owner_id, Area.responsible_lead_id)


class Effort(UUIDPrimaryKey, TimestampMixin, Base):
    """A body of work you give attention to, nested under an area or an effort."""

    __tablename__ = "efforts"
    __table_args__ = (
        # One parent, never two and never none. Two real foreign keys rather than
        # one soft pair, because both ends are known tables and the refusal is
        # worth having: a scope holding work should refuse to vanish rather than
        # strand it. NO ACTION rather than RESTRICT, so the check runs at the end
        # of the statement and a whole subtree can go in one delete. The CHECK
        # is what keeps the pair from meaning two homes — the arrangement that
        # let tasks carry a project *and* a stale area.
        CheckConstraint(
            "(area_id IS NULL) <> (parent_id IS NULL)", name="ck_efforts_one_parent"
        ),
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[str | None] = mapped_column(Text)
    # A root effort names its area; a child names its parent and reaches its area
    # by asking upward. Never both — a copy of the area on a child is the copy
    # that drifted on every re-file the last time it existed.
    area_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("areas.id"),
        index=True,
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("efforts.id"),
        index=True,
    )
    # Where this sits among its siblings, exactly as `Task.position` does: once
    # efforts nest, a parent's next action reads its children in the order you
    # ranked them (domain.md → *A next action is a reading*), and rank is the
    # only ordering you author.
    position: Mapped[float] = mapped_column(
        Float, server_default="0", nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        Text, server_default="active", nullable=False
    )  # EffortStatus
    priority: Mapped[str] = mapped_column(
        Text, server_default="medium", nullable=False
    )  # low/medium/high/urgent
    start_date: Mapped[date | None] = mapped_column(Date)
    # No target date. A date an effort must be done by is a commitment, and a
    # commitment's window belongs to the intention (domain.md → Intention): a
    # target outcome's `by_when`. Kept here as well, it was the same deadline
    # twice, and only one effort of 58 ever carried one.
    # When it stopped being a thing — for a condition, when it resolved.
    ended_date: Mapped[date | None] = mapped_column(Date)
    # RACI, never empty: the principal unless someone else (`models.owners`).
    accountable_owner_id: Mapped[uuid.UUID] = owner_fk(index=True)
    responsible_lead_id: Mapped[uuid.UUID] = owner_fk(index=True)
    # How often this expects to be *examined*. Usually null: cadence inherits
    # from the nearest ancestor that declares one (A10).
    review_frequency: Mapped[str | None] = mapped_column(Text)
    # The health facet, at any depth: a twelve-week intervention runs a protocol
    # as surely as a chronic condition does. Null for efforts that aren't
    # clinical.
    category: Mapped[str | None] = mapped_column(Text)  # HealthCategory
    # What kinds of thing this effort concerns itself with. A fact about the
    # effort ("IMO involves medications"), which the detail reads to decide
    # whether to offer an *empty* panel. A panel with rows always shows.
    involves: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default="{}", nullable=False
    )


never_empty(Effort.accountable_owner_id, Effort.responsible_lead_id)


def subtree(root: object, prune: frozenset[str] = frozenset()):  # noqa: ANN201
    """`wild_life.effort_subtree(root, prune)` as a FROM-able table: `id`, `path`.

    `path` is the positions of the efforts between the root and the row, so
    ordering by it reads the tree depth-first in the order you ranked it — the
    root first (`{}`), then each child and everything beneath it before the
    next. `prune` names statuses whose subtrees are not descended into; the root
    itself is always included.
    """
    return func.wild_life.effort_subtree(
        root, cast(literal(sorted(prune)), ARRAY(Text))
    ).table_valued("id", "path")


# `Effort.next_action` — read-only, computed, never stored.
#
# GTD's Weekly Review turns on one question: does every project have a next
# action? That question is real; a column holding the answer is not. It was one
# for a year and nothing could make it true — no completion cleared it, no rank
# ordered it, and ten of its sixteen non-empty rows were written by a single
# import on 2026-07-17 and never touched again (one still read "(DONE)"). Their
# text is preserved as an `observation` on each project's timeline;
# `scripts/preserve_next_actions.py` is the record of that.
#
# Nobody who has modelled this stores it either. Allen's projects list is an
# *index* — the action lives on the list you work from, not on the project.
# OmniFocus, the most GTD-faithful implementation, makes "next action" a derived
# designation of a task: the first **available** one, where availability excludes
# deferred and sequence-blocked items. Things 3 and Kanban both read it off list
# order. So does this, and every input already existed:
#
#   available = in the effort or beneath it, not finished, and with no reason
#               to be unavailable (`Task.unavailable_because`: not yet, blocked
#               by an open task, or held by someone else)
#   next      = the first of those by rank: the effort's own tasks by
#               `position` (S13's drag rank), then each child's reading in the
#               order the children are ranked — depth-first, which is what
#               ordering by the subtree's `path` gives
#
# A child that is someday, waiting, paused or over is not somewhere you could
# pick work up, so its subtree is pruned from its parent's reading. The effort being read
# is always included: its own next action is a fact whatever its status.
#
# Work someone else is holding is excluded, which is the line GTD draws:
# "waiting for" is off the next-action lists because you cannot act on it — and
# an effort whose every task is held by others has nothing you could pick up,
# which S45 counts as stalled.
#
# `func.current_date()` rather than `date.today()`: the latter would be evaluated
# once, at import, and the API process runs for weeks.
# Someday efforts (`backlog`) are pruned too: not committed to, so nothing in
# them is something you could pick up now.
_NOT_LIVE = frozenset(statuses_in("effort", "backlog", "blocked", "done", "cancelled"))
_live = subtree(Effort.id, _NOT_LIVE)


def _first_available(column: object):  # noqa: ANN202
    """One column of the first available task at or beneath the effort."""
    return (
        select(column)
        .select_from(_live)
        .join(Task, Task.scope_id == _live.c.id)
        .where(
            Task.scope_type == "effort",
            # Ended — done or let go — is not available (`Task.ending`).
            Task.ending.is_(None),
            # Not yet, blocked, or held by someone else — one reading, shared
            # with every other surface that asks (`models.tasks`).
            Task.unavailable_because.is_(None),
        )
        .order_by(_live.c.path, Task.position, Task.created_at)
        .limit(1)
        .scalar_subquery()
    )


Effort.next_action = column_property(_first_available(Task.title))
# The same reading, as the task it names. The title is the label; this is the
# identity — two efforts offering "Weekly update" are not offering the same
# task, and a surface that compared titles (the launcher's de-duplication)
# would hide one of them. It is also what lets "Next:" be a link to the task.
Effort.next_action_task_id = column_property(_first_available(Task.id))


# `Effort.last_activity_date` — read-only, computed, never stored.
#
# The same defect as `next_action` above, one column over, and it outlived the
# fix: a `Date` nothing wrote. Eleven of its twelve non-null values read
# `2026-07-17` — the import that wrote them — eight projects were null, and
# `reviews.py` reads it to decide staleness, so on 2026-08-25 `stale_projects`
# named all twelve active projects, including four whose tasks had moved that
# morning. A band that fires on its whole population carries no information.
#
# Activity is not a claim anyone should have to make. It is a fact about what
# happened, and the record of what happened already exists in two places:
#
#   - a moment whose `subject` is this effort or one beneath it — writing
#     *about* the effort is work in it. `mention` is excluded: naming an effort
#     in writing about something else is not work in it, which is the line
#     `moment_links` already draws (`routers/moments.TIMELINE_ROLES`).
#     `participant` and `place` are excluded because an effort can be neither.
#   - a task in this effort, or beneath it, changing. Work in a child is work
#     in the parent; a parent whose children are busy is not idle. `updated_at`
#     subsumes creating, completing and re-ranking, which are all work; S45's
#     own act — ranking the tasks — is the last of them and would otherwise not
#     count.
#
# A moment's time is capped at now because a moment's may be in the future when the
# time is settled (`docs/domain.md` → Occurrence): a meeting booked for next week
# is not activity that has happened.
#
# The day is taken in the API process's zone, not the database's. It used to be
# a `Date` cast in SQL, which reads in the session's zone — UTC — so anything
# done after five in the evening, Pacific, was dated tomorrow (S7, found
# 2026-10-01 by a test run at 7pm). `reviews.py`'s `latest.astimezone().date()`
# is the convention this now follows: one box, one person, its zone is his.
#   - a dose or a protocol step taken, for a medication or routine the effort
#     holds. A dose's subject is the medication, not the effort, so without
#     this a condition being treated every morning read as untouched since
#     July (S9, 2026-10-01: IMO, holding all five gut protocols).
_all = subtree(Effort.id)
_in_effort = select(_all.c.id)
_held = or_(
    and_(MomentLink.entity_type == "effort", MomentLink.entity_id.in_(_in_effort)),
    and_(
        MomentLink.entity_type == "medication",
        MomentLink.entity_id.in_(
            select(Medication.id).where(Medication.effort_id.in_(_in_effort))
        ),
    ),
    and_(
        MomentLink.entity_type == "routine",
        MomentLink.entity_id.in_(
            select(Routine.id).where(
                or_(
                    Routine.effort_id.in_(_in_effort),
                    Routine.protocol_id.in_(
                        select(Protocol.id).where(Protocol.effort_id.in_(_in_effort))
                    ),
                )
            )
        ),
    ),
)
_activity_moment = (
    # Its instant, or the opening of its day (`models.moments.AT`).
    select(func.max(AT))
    .select_from(Moment)
    .join(MomentLink, MomentLink.moment_id == Moment.id)
    .where(_held, MomentLink.role == "subject", AT <= func.now())
    .scalar_subquery()
)
_activity_task = (
    select(func.max(Task.updated_at))
    .where(Task.scope_type == "effort", Task.scope_id.in_(select(_all.c.id)))
    .scalar_subquery()
)
# GREATEST ignores nulls in Postgres and returns null only when every argument
# is — which is exactly the wanted reading: an effort nothing has happened in
# has no last activity, rather than a zero date that sorts oldest.
Effort.last_activity_at = column_property(
    func.greatest(_activity_moment, _activity_task)
)


def _last_activity_date(self: Effort) -> date | None:
    at = self.last_activity_at
    return at.astimezone().date() if at is not None else None


Effort.last_activity_date = property(_last_activity_date)
