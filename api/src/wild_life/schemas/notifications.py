"""Schemas for the in-app notification list (S50)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    title: str
    body: str
    url: str | None
    tag: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    items: list[NotificationRead]
    unread: int


class NotificationsMarkRead(BaseModel):
    """Which notifications to mark read; omit ``ids`` to mark all of them."""

    ids: list[uuid.UUID] | None = None


class UnreadCount(BaseModel):
    unread: int
