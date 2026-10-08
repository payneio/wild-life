"""Schemas for Pause — a dated span in which a scope expects nothing."""

import uuid
from datetime import date

from pydantic import BaseModel, model_validator

from wild_life.schemas.common import Entity


class PauseCreate(BaseModel):
    # Exactly one: an effort, a protocol, or a single routine.
    effort_id: uuid.UUID | None = None
    protocol_id: uuid.UUID | None = None
    routine_id: uuid.UUID | None = None
    # Today unless said otherwise; open-ended until you resume.
    starts_on: date | None = None
    ends_on: date | None = None
    reason: str | None = None

    @model_validator(mode="after")
    def _one_scope(self) -> "PauseCreate":
        scopes = [self.effort_id, self.protocol_id, self.routine_id]
        if sum(s is not None for s in scopes) != 1:
            raise ValueError("pause one thing: an effort, a protocol or a routine")
        if self.starts_on is None:
            self.starts_on = date.today()
        if self.ends_on is not None and self.ends_on < self.starts_on:
            raise ValueError("a pause cannot end before it starts")
        return self


class PauseUpdate(BaseModel):
    starts_on: date | None = None
    ends_on: date | None = None
    reason: str | None = None


class PauseRead(Entity):
    effort_id: uuid.UUID | None
    protocol_id: uuid.UUID | None
    routine_id: uuid.UUID | None
    starts_on: date
    ends_on: date | None
    reason: str | None
