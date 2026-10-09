"""Schemas for Recipe — a protocol not yet applied (`models.recipes`)."""

import uuid
from datetime import date

from pydantic import BaseModel, model_validator

from wild_life.schemas.common import Entity, MomentKind
from wild_life.schemas.health import Weekday
from wild_life.schemas.protocols import ProtocolRead


class RecipeCreate(BaseModel):
    name: str
    purpose: str | None = None
    length_days: int | None = None
    adjustments: str | None = None


class RecipeUpdate(BaseModel):
    name: str | None = None
    purpose: str | None = None
    length_days: int | None = None
    adjustments: str | None = None


class RecipeRead(Entity):
    name: str
    purpose: str | None
    length_days: int | None
    adjustments: str | None


class RecipePracticeCreate(BaseModel):
    recipe_id: uuid.UUID
    kind: MomentKind | None = None
    name: str | None = None
    medication_id: uuid.UUID | None = None
    metric_id: uuid.UUID | None = None
    metric_group_id: uuid.UUID | None = None
    amount: float | None = None
    unit: str | None = None
    timing: list[str] = []
    days_of_week: list[Weekday] = []
    interval_days: int = 1
    since_last_min_days: int | None = None
    since_last_max_days: int | None = None
    from_start_days: int | None = None
    from_start_window_days: int | None = None
    rationale: str | None = None
    sort_order: int = 0

    @model_validator(mode="after")
    def _kind_follows(self) -> "RecipePracticeCreate":
        """As a practice's does: what it is of decides what it is."""
        if self.kind is None:
            if self.medication_id is not None:
                self.kind = "dose"
            elif self.metric_id is not None or self.metric_group_id is not None:
                self.kind = "measurement"
            else:
                self.kind = "activity"
        return self


class RecipePracticeUpdate(BaseModel):
    kind: MomentKind | None = None
    name: str | None = None
    medication_id: uuid.UUID | None = None
    metric_id: uuid.UUID | None = None
    metric_group_id: uuid.UUID | None = None
    amount: float | None = None
    unit: str | None = None
    timing: list[str] | None = None
    days_of_week: list[Weekday] | None = None
    interval_days: int | None = None
    since_last_min_days: int | None = None
    since_last_max_days: int | None = None
    from_start_days: int | None = None
    from_start_window_days: int | None = None
    rationale: str | None = None
    sort_order: int | None = None


class RecipePracticeRead(Entity):
    recipe_id: uuid.UUID
    kind: MomentKind
    name: str | None
    medication_id: uuid.UUID | None
    metric_id: uuid.UUID | None
    metric_group_id: uuid.UUID | None
    amount: float | None
    unit: str | None
    timing: list[str]
    days_of_week: list[str]
    interval_days: int
    since_last_min_days: int | None
    since_last_max_days: int | None
    from_start_days: int | None
    from_start_window_days: int | None
    rationale: str | None
    sort_order: int


class RecipeTaskCreate(BaseModel):
    recipe_id: uuid.UUID
    title: str
    description: str | None = None
    not_before_day: int | None = None
    due_day: int | None = None
    position: float = 0


class RecipeTaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    not_before_day: int | None = None
    due_day: int | None = None
    position: float | None = None


class RecipeTaskRead(Entity):
    recipe_id: uuid.UUID
    title: str
    description: str | None
    not_before_day: int | None
    due_day: int | None
    position: float


class RecipeAimCreate(BaseModel):
    recipe_id: uuid.UUID
    metric_id: uuid.UUID
    target_min: float | None = None
    target_max: float | None = None


class RecipeAimUpdate(BaseModel):
    target_min: float | None = None
    target_max: float | None = None


class RecipeAimRead(Entity):
    recipe_id: uuid.UUID
    metric_id: uuid.UUID
    target_min: float | None
    target_max: float | None


class RecipeApply(BaseModel):
    """Run a recipe in an effort from a day."""

    effort_id: uuid.UUID
    #: Day 1. Today unless said otherwise.
    start_date: date | None = None
    #: The course's name, when this run should be told apart from the last.
    name: str | None = None
    #: Make an outcome for an aim nothing in the effort targets yet. Off, the
    #: aim is reported as unmet and nothing is created.
    create_missing_outcomes: bool = True


class RecipeApplied(BaseModel):
    protocol: ProtocolRead
    #: Outcomes the course now serves — matched, or made.
    serves: list[uuid.UUID]
    #: Of those, the ones made because nothing targeted the metric.
    created: list[uuid.UUID]
    #: Aims left without an outcome (only when not creating them).
    unmet_metric_ids: list[uuid.UUID]
