"""Schemas for Outcome."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel

from wild_life.schemas.common import (
    EndingCause,
    Entity,
    EntityType,
    OutcomeKind,
    OutcomeStatus,
)


class OutcomeTargetWrite(BaseModel):
    """One measure of an outcome: a metric and the band it must be in."""

    metric_id: uuid.UUID
    target_min: float | None = None
    target_max: float | None = None
    #: Target-kind outcomes: where the measure started, for progress and pace.
    baseline: float | None = None


class OutcomeTargetUpdate(BaseModel):
    metric_id: uuid.UUID | None = None
    target_min: float | None = None
    target_max: float | None = None
    baseline: float | None = None
    position: float | None = None


class OutcomeTargetRead(Entity):
    outcome_id: uuid.UUID
    metric_id: uuid.UUID
    target_min: float | None
    target_max: float | None
    baseline: float | None
    position: float


class OutcomeCreate(BaseModel):
    statement: str
    kind: OutcomeKind
    entity_type: EntityType
    entity_id: uuid.UUID
    description: str | None = None
    status: OutcomeStatus = "active"
    not_before: date | None = None
    by_when: date | None = None
    satisfied_at: datetime | None = None
    ending_cause: EndingCause | None = None
    ending_note: str | None = None


class OutcomeUpdate(BaseModel):
    statement: str | None = None
    kind: OutcomeKind | None = None
    entity_type: EntityType | None = None
    entity_id: uuid.UUID | None = None
    description: str | None = None
    status: OutcomeStatus | None = None
    not_before: date | None = None
    by_when: date | None = None
    satisfied_at: datetime | None = None
    ending_cause: EndingCause | None = None
    ending_note: str | None = None


class OutcomeRead(Entity):
    statement: str
    kind: OutcomeKind
    entity_type: EntityType
    entity_id: uuid.UUID
    description: str | None
    status: OutcomeStatus
    not_before: date | None
    by_when: date | None
    satisfied_at: datetime | None
    ending_cause: EndingCause | None
    ending_note: str | None
    # Read-only: the scopes whose tasks contribute to this claim, as `type:id`
    # refs. Derived from `task_objectives`, so the way to change it is to file
    # or link the work — the home above says who answers for the claim, this
    # says where the work for it is happening.
    served_by: list[str]
    #: What decides it, in order — met only when every one is.
    targets: list["OutcomeTargetRead"]


class TargetEvaluation(BaseModel):
    """Where one target stands — the parts that say why, never stored."""

    target_id: uuid.UUID
    metric_id: uuid.UUID
    metric_name: str
    unit: str | None
    #: The panel a measurement step reads this metric through, when there is
    #: one — where its reading is recorded.
    panel_id: uuid.UUID | None
    panel_name: str | None
    #: met / breached (standards); achieved / on_pace / behind / overdue /
    #: in_progress (target-kind); no_readings.
    state: str
    latest_value: float | None
    latest_at: datetime | None
    previous_value: float | None
    is_stale: bool
    #: improving / worsening / no_change — the distance to the band, judged
    #: against the metric's meaningful change. Null when it cannot be said:
    #: fewer than two readings, no threshold set, or in band both times.
    direction: str | None
    target_min: float | None
    target_max: float | None
    reference_min: float | None
    reference_max: float | None
    baseline: float | None
    progress: float | None
    pace_required: float | None
    pace_actual: float | None


class Evaluation(BaseModel):
    """Where an outcome actually stands, and the parts that say why.

    `state` is the headline — the worst of its targets, never an average;
    `failing` names the targets that make it so. Nothing here is stored — an
    outcome's `status` says whether the claim is live, never whether it is met.
    """

    #: met / achieved / on_pace / in_progress / no_readings / stale / behind /
    #: overdue / breached / unmeasured.
    state: str
    #: Names of the targets behind a state short of met.
    failing: list[str]
    #: A standard with no target: nothing can ever change its truth (S19). A
    #: target-kind with none is a milestone, achieved when marked — not inert.
    inert: bool = False
    targets: list[TargetEvaluation]
    days_remaining: int | None
    # How much work claims to be moving this.
    advanced_by: int
