"""Notify — the one writer of "the app told you something".

Every sender (the reminder tick, the morning digest, ``POST /push/send``) calls
:func:`notify`, which records the notification, pushes it to every subscribed
device, and announces it on the live stream. Recording comes first and does not
depend on push: a device with push off, or no device at all, still finds it in
the app (S50).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life import push
from wild_life.models.push import Notification, PushSubscription
from wild_life.routers.stream import publish_event
from wild_life.schemas.push import PushSendResult

log = logging.getLogger("wild_life.notify")

RETENTION = timedelta(days=90)


async def broadcast(session: AsyncSession, payload: dict[str, Any]) -> PushSendResult:
    """Send one payload to every subscription, pruning the ones that are gone."""
    subs = (await session.execute(select(PushSubscription))).scalars().all()
    sent = pruned = 0
    gone: list = []
    for sub in subs:
        try:
            push.send_push(
                endpoint=sub.endpoint, p256dh=sub.p256dh, auth=sub.auth, payload=payload
            )
            sent += 1
        except push.SubscriptionGone:
            gone.append(sub.id)
            pruned += 1
        except Exception:  # noqa: BLE001 — one bad sub shouldn't stop the rest
            log.exception("push failed for %s", sub.endpoint)
    if gone:
        await session.execute(
            sql_delete(PushSubscription).where(PushSubscription.id.in_(gone))
        )
    return PushSendResult(subscriptions=len(subs), sent=sent, pruned=pruned)


async def notify(session: AsyncSession, payload: dict[str, Any]) -> PushSendResult:
    """Record a notification, push it to devices, and announce it live.

    ``payload`` is the push payload: ``title`` plus optional ``kind``, ``body``,
    ``url``, ``tag`` and any extra fields the service worker forwards.
    """
    kind = payload.get("kind") or "message"
    note = Notification(
        kind=kind,
        title=payload["title"],
        body=payload.get("body") or "",
        url=payload.get("url"),
        tag=payload.get("tag"),
    )
    # Through the ORM so it reaches change_log, and so the live stream, on commit.
    session.add(note)
    await session.flush()
    # Core delete: pruning is bookkeeping, not a change anyone needs to watch.
    await session.execute(
        sql_delete(Notification).where(
            Notification.created_at < datetime.now(UTC) - RETENTION
        )
    )

    payload = {**payload, "kind": kind, "notification_id": str(note.id)}
    if push.is_enabled():
        result = await broadcast(session, payload)
    else:
        result = PushSendResult(subscriptions=0, sent=0, pruned=0)
    await publish_event(kind, payload)
    return result
