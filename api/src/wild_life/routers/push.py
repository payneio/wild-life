"""Web Push subscription management."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life import push
from wild_life.db.session import get_session
from wild_life.models.push import PushSubscription
from wild_life.notify import broadcast, notify
from wild_life.schemas.push import (
    PushMessage,
    PushSendResult,
    PushSubscriptionCreate,
    VapidPublicKey,
)

router = APIRouter(prefix="/push", tags=["push"])


@router.get("/vapid-public-key", response_model=VapidPublicKey)
async def vapid_public_key() -> VapidPublicKey:
    if not push.is_enabled():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, detail="Push not configured"
        )
    return VapidPublicKey(key=push.application_server_key())


@router.post("/subscriptions", status_code=status.HTTP_204_NO_CONTENT)
async def subscribe(
    payload: PushSubscriptionCreate,
    session: AsyncSession = Depends(get_session),
) -> None:
    """Register (or refresh) a browser push subscription, keyed by endpoint."""
    stmt = (
        pg_insert(PushSubscription)
        .values(
            endpoint=payload.endpoint,
            p256dh=payload.keys.p256dh,
            auth=payload.keys.auth,
            label=payload.label,
        )
        .on_conflict_do_update(
            index_elements=[PushSubscription.endpoint],
            set_={
                "p256dh": payload.keys.p256dh,
                "auth": payload.keys.auth,
                "label": payload.label,
            },
        )
    )
    await session.execute(stmt)


@router.delete("/subscriptions", status_code=status.HTTP_204_NO_CONTENT)
async def unsubscribe(
    endpoint: str,
    session: AsyncSession = Depends(get_session),
) -> None:
    await session.execute(
        sql_delete(PushSubscription).where(PushSubscription.endpoint == endpoint)
    )


def _require_push() -> None:
    if not push.is_enabled():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, detail="Push not configured"
        )


@router.post("/test", response_model=PushSendResult)
async def test_push(session: AsyncSession = Depends(get_session)) -> PushSendResult:
    """Send a simple test notification to every subscription (self-diagnosis)."""
    _require_push()
    payload = {
        "kind": "test",
        "title": "Test ✅",
        "body": "Push notifications are working.",
        "url": "/",
        "tag": "push-test",
    }
    # Diagnostic only: pushed, not recorded as a notification.
    return await broadcast(session, payload)


@router.post("/send", response_model=PushSendResult)
async def send_message(
    message: PushMessage, session: AsyncSession = Depends(get_session)
) -> PushSendResult:
    """Notify with a caller-supplied message (for other services, e.g. alerts).

    Recorded for the in-app list even when push is not configured.
    """
    return await notify(session, message.model_dump(exclude_none=True))


@router.get("/subscriptions/count")
async def subscription_count(
    session: AsyncSession = Depends(get_session),
) -> dict[str, int]:
    """Small helper so the UI can show whether any device is subscribed."""
    rows = await session.execute(select(PushSubscription.id))
    return {"count": len(rows.all())}
