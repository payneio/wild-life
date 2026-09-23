"""The in-app notification list — what the app told you, and which is new (S50).

Rows are written by :func:`wild_life.notify.notify` only; this router reads them
and records that you have seen them.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import get_session
from wild_life.models.push import Notification
from wild_life.schemas.notifications import (
    NotificationList,
    NotificationRead,
    NotificationsMarkRead,
    UnreadCount,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


async def _unread(session: AsyncSession) -> int:
    return (
        await session.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.read_at.is_(None))
        )
        or 0
    )


@router.get("", response_model=NotificationList, operation_id="notifications_list")
async def list_notifications(
    limit: int = Query(30, ge=1, le=200),
    session: AsyncSession = Depends(get_session),
) -> NotificationList:
    """The most recent notifications, newest first, with the unread count."""
    rows = (
        await session.execute(
            select(Notification).order_by(Notification.created_at.desc()).limit(limit)
        )
    ).scalars()
    return NotificationList(
        items=[NotificationRead.model_validate(n) for n in rows],
        unread=await _unread(session),
    )


@router.post(
    "/read", response_model=UnreadCount, operation_id="notifications_mark_read"
)
async def mark_read(
    body: NotificationsMarkRead, session: AsyncSession = Depends(get_session)
) -> UnreadCount:
    """Mark the given notifications read (all unread ones when ``ids`` is omitted)."""
    query = select(Notification).where(Notification.read_at.is_(None))
    if body.ids is not None:
        query = query.where(Notification.id.in_(body.ids))
    now = datetime.now(UTC)
    # Through the ORM, so other open tabs see the change on the live stream.
    for note in (await session.execute(query)).scalars():
        note.read_at = now
    await session.flush()
    return UnreadCount(unread=await _unread(session))
