"""Schemas for Resource."""

import uuid

from pydantic import BaseModel

from wild_life.schemas.common import Entity, EntityType


class ResourceCreate(BaseModel):
    title: str
    resource_type: str | None = None
    url: str | None = None
    description: str | None = None
    entity_type: EntityType | None = None
    entity_id: uuid.UUID | None = None


class ResourceUpdate(BaseModel):
    title: str | None = None
    resource_type: str | None = None
    url: str | None = None
    description: str | None = None
    entity_type: EntityType | None = None
    entity_id: uuid.UUID | None = None


class ResourceRead(Entity):
    title: str
    resource_type: str | None
    url: str | None
    description: str | None
    entity_type: EntityType | None
    entity_id: uuid.UUID | None
