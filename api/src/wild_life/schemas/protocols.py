"""Schemas for Protocol — a course: practices and tasks run together, toward
outcomes, from a Day 1 (`models.protocols`)."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel

from wild_life.schemas.common import EndingCause, Entity


class ProtocolCreate(BaseModel):
    name: str
    purpose: str | None = None
    effort_id: uuid.UUID | None = None
    # The window: Day 1 and, when the course is bounded, its planned end.
    start_date: date | None = None
    end_date: date | None = None
    provider_id: uuid.UUID | None = None
    adjustments: str | None = None


class ProtocolUpdate(BaseModel):
    name: str | None = None
    purpose: str | None = None
    effort_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    provider_id: uuid.UUID | None = None
    adjustments: str | None = None


class ProtocolRead(Entity):
    #: The first day of the pause covering today — its own, not one inherited
    #: from above — or null (`models.pauses`).
    paused_since: date | None
    name: str
    purpose: str | None
    effort_id: uuid.UUID | None
    start_date: date | None
    end_date: date | None
    provider_id: uuid.UUID | None
    adjustments: str | None
    #: How it ended, by an act — null while it is open (`models.protocols`).
    ending: EndingCause | None
    ended_at: datetime | None
    ended_by: uuid.UUID | None
    #: The day its offsets count from: Day 1, or the latest dose change.
    clock_from: date | None
    #: The recipe it was made from, if any.
    recipe_id: uuid.UUID | None
