"""Schemas for Protocol — grouped routines aimed at an outcome."""

import uuid
from datetime import date

from pydantic import BaseModel

from wild_life.schemas.common import Entity


class ProtocolCreate(BaseModel):
    name: str
    category: str | None = None
    purpose: str | None = None
    effort_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    duration: str | None = None
    provider_id: uuid.UUID | None = None
    adjustments: str | None = None


class ProtocolUpdate(BaseModel):
    name: str | None = None
    category: str | None = None
    purpose: str | None = None
    effort_id: uuid.UUID | None = None
    start_date: date | None = None
    end_date: date | None = None
    duration: str | None = None
    provider_id: uuid.UUID | None = None
    adjustments: str | None = None


class ProtocolRead(Entity):
    #: The first day of the pause covering today — its own, not one inherited
    #: from above — or null (`models.pauses`).
    paused_since: date | None
    name: str
    category: str | None
    purpose: str | None
    effort_id: uuid.UUID | None
    start_date: date | None
    end_date: date | None
    duration: str | None
    provider_id: uuid.UUID | None
    adjustments: str | None
