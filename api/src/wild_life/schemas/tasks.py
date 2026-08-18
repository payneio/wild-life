"""Schemas for Task."""

import uuid
from datetime import date, datetime, time

from typing import Literal

from pydantic import BaseModel

from wild_life.schemas.common import (
    EndingCause,
    EntityType,
    Entity,
    Priority,
    TaskStatus,
)


class TaskCreate(BaseModel):
    # The act this commitment came out of, if it came out of one — a meeting
    # that produced two follow-ups, a conversation that left you owing
    # something. Writes the `generates` edge (A4). Not stored on the task: the
    # relation is M:N and lives in `intention_moments`.
    generated_by_moment_id: uuid.UUID | None = None
    title: str
    description: str | None = None
    status: TaskStatus = "inbox"
    # Stored as one scope reference; accepted either way. A client saying
    # `project_id` is saying the natural thing, and `_file_under_one_parent`
    # folds it into the pair below.
    area_id: uuid.UUID | None = None
    program_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    scope_type: EntityType | None = None
    scope_id: uuid.UUID | None = None
    priority: Priority = "medium"
    accountable_owner_id: uuid.UUID | None = None
    responsible_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    not_before: date | None = None
    due_date: date | None = None
    scheduled_date: date | None = None
    scheduled_time: time | None = None
    estimated_minutes: int | None = None
    recurrence: str | None = None
    blocked_by_task_id: uuid.UUID | None = None
    waiting_on: str | None = None
    acceptance_required: bool = False
    # Absent means "rank me last"; the router fills it in.
    position: float | None = None
    # Allow backdating on create/import; _sync_completion leaves a provided value untouched.
    completed_at: datetime | None = None
    ending_cause: EndingCause | None = None
    ending_note: str | None = None


class TaskMove(BaseModel):
    """Drop a task between two of its siblings, and optionally restatus it.

    Anchors rather than a number: the client knows what it dropped the row
    between, not what float that implies, and computing the float here keeps two
    writers from picking the same one. Both absent means "put it last".

    `status` rides along because dragging a row from To do into In progress is
    one gesture and should be one write — two requests would render an
    intermediate state that the user never asked for.
    """

    after_id: uuid.UUID | None = None
    before_id: uuid.UUID | None = None
    status: TaskStatus | None = None


class TaskUpdate(BaseModel):
    ending_cause: EndingCause | None = None
    ending_note: str | None = None
    title: str | None = None
    description: str | None = None
    status: TaskStatus | None = None
    # Stored as one scope reference; accepted either way. A client saying
    # `project_id` is saying the natural thing, and `_file_under_one_parent`
    # folds it into the pair below.
    area_id: uuid.UUID | None = None
    program_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    scope_type: EntityType | None = None
    scope_id: uuid.UUID | None = None
    priority: Priority | None = None
    accountable_owner_id: uuid.UUID | None = None
    responsible_id: uuid.UUID | None = None
    assignee_id: uuid.UUID | None = None
    not_before: date | None = None
    due_date: date | None = None
    scheduled_date: date | None = None
    scheduled_time: time | None = None
    estimated_minutes: int | None = None
    recurrence: str | None = None
    blocked_by_task_id: uuid.UUID | None = None
    waiting_on: str | None = None
    acceptance_required: bool | None = None
    # Reordering normally goes through /move, which computes this from the
    # neighbours. Exposed here for an importer that already knows the number.
    position: float | None = None


class TaskRead(Entity):
    title: str
    description: str | None
    status: TaskStatus
    scope_type: EntityType | None
    scope_id: uuid.UUID | None
    priority: Priority
    accountable_owner_id: uuid.UUID | None
    responsible_id: uuid.UUID | None
    assignee_id: uuid.UUID | None
    not_before: date | None
    due_date: date | None
    scheduled_date: date | None
    scheduled_time: time | None
    estimated_minutes: int | None
    recurrence: str | None
    blocked_by_task_id: uuid.UUID | None
    waiting_on: str | None
    acceptance_required: bool
    position: float
    completed_at: datetime | None
    ending_cause: EndingCause | None
    ending_note: str | None
    claimed_by_id: uuid.UUID | None = None
    claimed_at: datetime | None = None


AssignmentMove = Literal[
    "offer", "counter", "accept", "decline", "withdraw", "deliver", "settle", "return", "redirect"
]


class AssignmentEvent(BaseModel):
    """One move in the conversation for action — `docket/docs/assignment.md`.

    A change in who is *responsible*, never in who is accountable. The commitment
    is untouched by any of them: a decline ends the assignment and returns
    responsibility, it does not end what is owed.

    These were past-tense names — `offered`, `accepted` — which were *states*.
    They are moves now, because a move is what a person makes and because
    `return` is the one that does not name its own state: returning a delivery
    puts the work back at `accepted`, and calling it "returned" invented a state
    nobody ever sits in.
    """

    event: AssignmentMove
    person_id: uuid.UUID | None = None
    note: str | None = None
    #: What specifically is asked. Set on an offer, revised by a counter.
    terms: str | None = None


class AssignmentResult(BaseModel):
    """The task after the move, and what docket made of it.

    `docket_error` is populated rather than raised: the moment is written
    unconditionally because it is your record of something you did, and losing
    it because another service was restarting would be the wrong trade. But a
    failure nobody is told about is the defect S44 exists for, so it is returned.
    """

    task: TaskRead
    entry: dict | None = None
    docket_error: str | None = None
