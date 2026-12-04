"""Schemas for Task."""

import uuid
from datetime import date, datetime, time

from typing import Literal

from pydantic import BaseModel

from wild_life.schemas.common import (
    DropCause,
    EndingCause,
    Entity,
    Priority,
    ScopeType,
    Unavailable,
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
    #: How you mean to do it (`models.tasks`).
    plan: str | None = None
    #: When it is done (`models.tasks`).
    done_when: str | None = None
    status: TaskStatus = "planned"
    # Stored as one scope reference; accepted either way. A client saying
    # `effort_id` is saying the natural thing, and `_file_under_one_parent`
    # folds it into the pair below.
    area_id: uuid.UUID | None = None
    effort_id: uuid.UUID | None = None
    scope_type: ScopeType | None = None
    scope_id: uuid.UUID | None = None
    #: The course it belongs to (`models.tasks`).
    protocol_id: uuid.UUID | None = None
    priority: Priority = "medium"
    accountable_owner_id: uuid.UUID | None = None
    responsible_id: uuid.UUID | None = None
    not_before: date | None = None
    due_date: date | None = None
    scheduled_date: date | None = None
    scheduled_time: time | None = None
    estimated_minutes: int | None = None
    # Absent means "rank me last"; the router fills it in.
    position: float | None = None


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
    title: str | None = None
    description: str | None = None
    #: How you mean to do it (`models.tasks`).
    plan: str | None = None
    #: When it is done (`models.tasks`).
    done_when: str | None = None
    status: TaskStatus | None = None
    # Stored as one scope reference; accepted either way. A client saying
    # `effort_id` is saying the natural thing, and `_file_under_one_parent`
    # folds it into the pair below.
    area_id: uuid.UUID | None = None
    effort_id: uuid.UUID | None = None
    scope_type: ScopeType | None = None
    scope_id: uuid.UUID | None = None
    #: The course it belongs to (`models.tasks`).
    protocol_id: uuid.UUID | None = None
    priority: Priority | None = None
    accountable_owner_id: uuid.UUID | None = None
    responsible_id: uuid.UUID | None = None
    not_before: date | None = None
    due_date: date | None = None
    scheduled_date: date | None = None
    scheduled_time: time | None = None
    estimated_minutes: int | None = None
    # Reordering normally goes through /move, which computes this from the
    # neighbours. Exposed here for an importer that already knows the number.
    position: float | None = None


#: Kept equal to `models.moments.ASSIGNMENT_MOVES`, the CHECK on `moment_moves`
#: (tests/test_assignment_core.py).
AssignmentMove = Literal[
    "offer",
    "counter",
    "accept",
    "decline",
    "withdraw",
    "deliver",
    "settle",
    "return",
    "redirect",
]


class TaskRead(Entity):
    title: str
    description: str | None
    plan: str | None
    done_when: str | None
    status: TaskStatus
    scope_type: ScopeType | None
    scope_id: uuid.UUID | None
    #: The course it belongs to (`models.tasks`).
    protocol_id: uuid.UUID | None
    priority: Priority
    accountable_owner_id: uuid.UUID
    responsible_id: uuid.UUID
    not_before: date | None
    due_date: date | None
    scheduled_date: date | None
    scheduled_time: time | None
    estimated_minutes: int | None
    # Read-only: why an open task is not something you could pick up now —
    # `not_yet`, `blocked` or `held` — or null if it is. Derived per read
    # (`models.tasks`); change it by changing what it reads.
    unavailable_because: Unavailable | None
    position: float
    # Read-only, and null on all three while the task is open. How it ended,
    # when — the ending act's own time — and which moment ended it. Written only
    # by the acts: `/complete`, `/drop`, `/reopen`, and a moment that discharges
    # it (`models.tasks`).
    ending: EndingCause | None
    ended_at: datetime | None
    ended_by: uuid.UUID | None
    # Read-only: who made that ending act, when an agent's credential made it —
    # what a deputy closed on your behalf, apart from what you closed (S59).
    ended_by_person_id: uuid.UUID | None = None
    # Read-only: where the conversation about who is doing it stands — the
    # latest move recorded on it and when, and who an open question waits on.
    # `last_move == 'deliver'` on an open task is "delivered, awaiting your
    # check" (S57). Written only by the moves (`wild_life.assignment`).
    last_move: AssignmentMove | None
    last_move_at: datetime | None
    asked_of: uuid.UUID | None


class TaskComplete(BaseModel):
    """Finish a task. Absent `by`, completing is its own act and writes a
    completion moment; with `by`, an act that already happened finished it —
    the Saturday errand that met three commitments (S14) — and no second moment
    claims the same discharge."""

    at: datetime | None = None
    by: uuid.UUID | None = None
    #: How it actually went — the completion's own words, on the timeline
    #: where the ending is (S56). Only for a completion that is its own act:
    #: one moment that finished three tasks has words of its own.
    resolution: str | None = None


class TaskDrop(BaseModel):
    """Let a commitment go, and say why: you decided not to (`abandoned`), or
    its object ceased to exist (`voided`). `why` is the withdrawal's body."""

    cause: DropCause
    why: str | None = None
    at: datetime | None = None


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
