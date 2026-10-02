"""Schemas for Review."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from wild_life.schemas.common import Entity, ReviewType


class ReviewCreate(BaseModel):
    review_type: ReviewType
    period_start: date | None = None
    period_end: date | None = None
    entities_reviewed: list[str] = []
    observations: str | None = None
    decisions: str | None = None
    risks: str | None = None
    follow_up_actions: str | None = None
    completed_at: datetime | None = None


class ReviewUpdate(BaseModel):
    review_type: ReviewType | None = None
    period_start: date | None = None
    period_end: date | None = None
    entities_reviewed: list[str] | None = None
    observations: str | None = None
    decisions: str | None = None
    risks: str | None = None
    follow_up_actions: str | None = None
    completed_at: datetime | None = None


class ReviewRead(Entity):
    review_type: ReviewType
    period_start: date | None
    period_end: date | None
    entities_reviewed: list[str]
    observations: str | None
    decisions: str | None
    risks: str | None
    follow_up_actions: str | None
    completed_at: datetime | None


class DashRow(BaseModel):
    """One flagged row on the review dashboard.

    Every row carries an `id`; the rest varies by section (a task row has
    priority and due_date, an area row has review_frequency), so extras pass
    through rather than being enumerated twenty times over.
    """

    model_config = ConfigDict(extra="allow")

    id: str


class ReviewDashboard(BaseModel):
    """Everything a periodic review should catch, grouped by what's wrong."""

    generated_for: date
    overdue_tasks: list[DashRow]
    due_today: list[DashRow]
    # S17's third case: open, and nothing has happened to it since capture.
    untouched_tasks: list[DashRow]
    # Active efforts nothing has happened in, at or beneath them, for a fortnight.
    stale_efforts: list[DashRow]
    # Active efforts with nothing available at or beneath them (S45). One check
    # at every depth: what `inactive_programs` reported for a program with no
    # active project is the same finding one level up.
    stalled_efforts: list[DashRow]
    unclear_ownership: list[DashRow]
    # Attention failure, at every altitude. Not "areas with no work in them" —
    # that was inactivity, and it could not see the case that matters: a scope
    # busy with work nobody has looked at. `days_overdue` is against the
    # effective cadence, which inherits from the nearest ancestor declaring one.
    unexamined_scopes: list[DashRow]
    # Claims nothing can ever evaluate: no metric, and no cadence anywhere above
    # them to be judged at.
    inert_objectives: list[DashRow]
    # Standing claims whose last judgement is older than their scope's cadence.
    # A standard is never completed, so what it needs is a prompt rather than a
    # deadline — and a review is where the prompt belongs, because looking at a
    # scope *is* when its claims get a truth value.
    claims_awaiting_evaluation: list[DashRow]
    # What is owed between parties, read from docket rather than from three
    # tables that disagreed. `docket_reachable` is reported because an empty
    # inbox and an unanswerable question are different facts, and a review that
    # quietly omits what you owe is worse than one that says it could not ask.
    docket_reachable: bool
    #: Open entries where you are the delegate: what somebody wants from you.
    awaiting_me: list[DashRow]
    #: Open entries where you are the requester: what you are waiting on.
    awaiting_them: list[DashRow]
    #: Past the date they undertook.
    overdue_entries: list[DashRow]
    #: A week of nothing. S21's failure, and only a failure if something counts it.
    quiet_entries: list[DashRow]
    waiting_without_blocker: list[DashRow]
    delegated_without_owner: list[DashRow]
    completed_with_open_tasks: list[DashRow]
    conditions_without_protocol: list[DashRow]
    metrics_overdue: list[DashRow]
    outcomes_overdue: list[DashRow]
    low_adherence: list[DashRow]
