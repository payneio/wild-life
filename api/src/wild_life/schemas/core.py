"""Schemas for Area and Effort."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel

from wild_life.schemas.common import (
    AreaStatus,
    Entity,
    EntityType,
    EffortStatus,
    HealthCategory,
    Priority,
)


# --- Area -------------------------------------------------------------------
class AreaCreate(BaseModel):
    name: str
    purpose: str | None = None
    status: AreaStatus = "active"
    review_frequency: str | None = None
    accountable_owner_id: uuid.UUID | None = None
    responsible_lead_id: uuid.UUID | None = None


class AreaUpdate(BaseModel):
    name: str | None = None
    purpose: str | None = None
    status: AreaStatus | None = None
    review_frequency: str | None = None
    accountable_owner_id: uuid.UUID | None = None
    responsible_lead_id: uuid.UUID | None = None
    archived_at: datetime | None = None


class AreaRead(Entity):
    name: str
    purpose: str | None
    status: AreaStatus
    review_frequency: str | None
    accountable_owner_id: uuid.UUID
    responsible_lead_id: uuid.UUID
    archived_at: datetime | None


# --- Effort -----------------------------------------------------------------
# One parent, exactly: `area_id` for a root effort, `parent_id` for a child. Not
# defaulted, so an effort cannot be brought into being unparented and then
# quietly float; the database's CHECK holds the same line for every writer, and
# the router turns its violation into a 422 that says which.
class EffortCreate(BaseModel):
    name: str
    purpose: str | None = None
    area_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    # Ranked last among its siblings unless the caller places it.
    position: float | None = None
    # Born committed: you are making it because you decided to. Someday is a
    # choice you make about it, not a state it starts in.
    status: EffortStatus = "active"
    priority: Priority = "medium"
    start_date: date | None = None
    ended_date: date | None = None
    accountable_owner_id: uuid.UUID | None = None
    responsible_lead_id: uuid.UUID | None = None
    review_frequency: str | None = None
    category: HealthCategory | None = None
    involves: list[EntityType] = []


class EffortUpdate(BaseModel):
    name: str | None = None
    purpose: str | None = None
    # Re-filing is allowed, and moves the effort between the two parent kinds:
    # sending `parent_id` clears `area_id` and the reverse, because a move gives
    # a thing one new home rather than a second one. Unparenting is not allowed.
    area_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    position: float | None = None
    status: EffortStatus | None = None
    priority: Priority | None = None
    start_date: date | None = None
    ended_date: date | None = None
    accountable_owner_id: uuid.UUID | None = None
    responsible_lead_id: uuid.UUID | None = None
    review_frequency: str | None = None
    category: HealthCategory | None = None
    involves: list[EntityType] | None = None


class EffortRead(Entity):
    #: The first day of the pause covering today — its own, not one inherited
    #: from above — or null (`models.pauses`).
    paused_since: date | None
    name: str
    purpose: str | None
    area_id: uuid.UUID | None
    parent_id: uuid.UUID | None
    position: float
    status: EffortStatus
    priority: Priority
    start_date: date | None
    ended_date: date | None
    accountable_owner_id: uuid.UUID
    responsible_lead_id: uuid.UUID
    review_frequency: str | None
    category: HealthCategory | None
    involves: list[EntityType]
    # Read-only: the title of the first available task in this effort or beneath
    # it, computed per read by `models.core`. Absent from Create and Update on
    # purpose — the way to change it is to re-rank the tasks, or the efforts,
    # which is where the answer lives.
    next_action: str | None
    # Read-only, and absent from Create and Update for the same reason: the day
    # work last happened in this effort or beneath it, folded per read from its
    # moments and its tasks by `models.core`. The way to change it is to do some.
    last_activity_date: date | None
    # Read-only: the id of the task `next_action` names. Identity beside the
    # label, so a reader can link to the task and tell two equal titles apart.
    next_action_task_id: uuid.UUID | None
    # Read-only: the instant behind `last_activity_date`. The day is for
    # display; ordering by it ties every effort touched on the same day, and
    # a launcher ordering "by when work last happened" needs the time.
    last_activity_at: datetime | None
