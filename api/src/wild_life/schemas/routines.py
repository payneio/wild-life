"""Schemas for Routine — **the rule** — and its completable instances."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, model_validator

from wild_life.schemas.common import (
    Entity,
    MomentKind,
    RoutineInstanceStatus,
    RoutineStatus,
)
from wild_life.schemas.health import Weekday


class RoutineCreate(BaseModel):
    name: str | None = (
        None  # the label; null for a dose, which is named by its medication
    )
    medication_id: uuid.UUID | None = None
    # What a measurement step reads — one metric or one panel, never both.
    metric_id: uuid.UUID | None = None
    metric_group_id: uuid.UUID | None = None
    # A container a rule may belong to, not what makes it a rule. Optional since
    # the generalisation: a weekly habit used to have to invent a protocol.
    protocol_id: uuid.UUID | None = None
    # What the rule generates. *Derived*, not asked — the same law the moment
    # vocabulary runs on: a rule with a medication generates doses, and any
    # surface creating another kind (the calendar, a task) states it outright.
    # Defaulting to "activity" instead would have quietly made every dose rule
    # created through the API generate the wrong act.
    kind: MomentKind | None = None
    amount: float | None = None
    unit: str | None = None
    timing: list[str] = []
    days_of_week: list[Weekday] = []
    interval_days: int = 1
    months: list[int] = []
    day_of_month: int | None = None
    week_of_month: int | None = None
    # Timed by a window instead of the calendar (`models/routines.py`).
    since_last_min_days: int | None = None
    since_last_max_days: int | None = None
    from_start_days: int | None = None
    from_start_window_days: int | None = None
    # The zone a rule's slots are wall times in; null = expand in UTC.
    timezone: str | None = None
    # How long a generated occurrence runs (occasion rules; a dose takes none).
    expected_minutes: int | None = None
    sort_order: int = 0
    area_id: uuid.UUID | None = None
    effort_id: uuid.UUID | None = None
    responsible_id: uuid.UUID | None = None
    status: RoutineStatus = "active"
    start_date: date | None = None
    end_date: date | None = None
    rationale: str | None = None
    # legacy free-text cadence (accepted during transition)
    frequency: str | None = None
    preferred_days: list[str] = []
    preferred_time: str | None = None
    tracking_method: str | None = None

    @model_validator(mode="after")
    def _kind_follows_the_medication(self) -> "RoutineCreate":
        """Fill the kind from what the rule is *of*, unless it was stated.

        One place, so a dose rule cannot be created generating activities. An
        explicit kind always wins — that is how an `occasion` or `work` rule,
        which has no medication and nothing else to infer from, gets written.
        """
        if self.kind is None:
            if self.medication_id is not None:
                self.kind = "dose"
            elif self.metric_id is not None or self.metric_group_id is not None:
                self.kind = "measurement"
            else:
                self.kind = "activity"
        reads = (self.metric_id is not None) + (self.metric_group_id is not None)
        if (self.kind == "measurement") != (reads == 1) or reads > 1:
            raise ValueError(
                "a measurement step reads exactly one metric or panel, and only it does"
            )
        return self


class RoutineUpdate(BaseModel):
    name: str | None = None
    medication_id: uuid.UUID | None = None
    metric_id: uuid.UUID | None = None
    metric_group_id: uuid.UUID | None = None
    protocol_id: uuid.UUID | None = None
    kind: MomentKind | None = None
    amount: float | None = None
    unit: str | None = None
    timing: list[str] | None = None
    days_of_week: list[Weekday] | None = None
    interval_days: int | None = None
    months: list[int] | None = None
    day_of_month: int | None = None
    week_of_month: int | None = None
    since_last_min_days: int | None = None
    since_last_max_days: int | None = None
    from_start_days: int | None = None
    from_start_window_days: int | None = None
    timezone: str | None = None
    expected_minutes: int | None = None
    sort_order: int | None = None
    area_id: uuid.UUID | None = None
    effort_id: uuid.UUID | None = None
    responsible_id: uuid.UUID | None = None
    status: RoutineStatus | None = None
    start_date: date | None = None
    end_date: date | None = None
    rationale: str | None = None
    frequency: str | None = None
    preferred_days: list[str] | None = None
    preferred_time: str | None = None
    tracking_method: str | None = None


class RoutineRead(Entity):
    #: The first day of the pause covering today — its own, not one inherited
    #: from above — or null (`models.pauses`).
    paused_since: date | None
    name: str | None
    medication_id: uuid.UUID | None
    metric_id: uuid.UUID | None
    metric_group_id: uuid.UUID | None
    protocol_id: uuid.UUID | None
    kind: MomentKind
    amount: float | None
    unit: str | None
    timing: list[str]
    days_of_week: list[str]
    interval_days: int
    months: list[int]
    day_of_month: int | None
    week_of_month: int | None
    since_last_min_days: int | None
    since_last_max_days: int | None
    from_start_days: int | None
    from_start_window_days: int | None
    timezone: str | None
    expected_minutes: int | None
    sort_order: int
    area_id: uuid.UUID | None
    effort_id: uuid.UUID | None
    responsible_id: uuid.UUID
    status: RoutineStatus
    start_date: date | None
    end_date: date | None
    rationale: str | None
    frequency: str | None
    preferred_days: list[str]
    preferred_time: str | None
    tracking_method: str | None


class RoutineInstanceCreate(BaseModel):
    medication_id: uuid.UUID | None = None
    routine_id: uuid.UUID | None = None
    scheduled_date: date
    slot: str = ""
    status: RoutineInstanceStatus = "pending"
    completed_at: datetime | None = None
    amount: float | None = None
    unit: str | None = None
    ad_hoc: bool = False
    context: str | None = None


class RoutineInstanceUpdate(BaseModel):
    medication_id: uuid.UUID | None = None
    routine_id: uuid.UUID | None = None
    scheduled_date: date | None = None
    slot: str | None = None
    status: RoutineInstanceStatus | None = None
    completed_at: datetime | None = None
    amount: float | None = None
    unit: str | None = None
    ad_hoc: bool | None = None
    context: str | None = None


class RoutineInstanceRead(Entity):
    medication_id: uuid.UUID | None
    routine_id: uuid.UUID | None
    scheduled_date: date
    slot: str
    status: RoutineInstanceStatus
    completed_at: datetime | None
    amount: float | None
    unit: str | None
    ad_hoc: bool
    context: str | None


class DoseLogCreate(BaseModel):
    """Log a routine step done or a medication taken (`POST /intakes`).

    Name a ``routine_id``, a ``medication_id``, or both. A routine pre-fills any
    omitted amount/unit/medication; the API decides whether the log fills the
    day's slot or is an extra.
    """

    medication_id: uuid.UUID | None = None  # required when no routine_id
    routine_id: uuid.UUID | None = None
    amount: float | None = None  # defaults to the routine's amount when omitted
    unit: str | None = None  # defaults to the routine's unit when omitted
    slot: str = ""
    scheduled_date: date | None = None  # LOCAL day of the intake (client sends dayOf)
    completed_at: datetime | None = None  # when; defaults to now, or the day's noon
    context: str | None = None
