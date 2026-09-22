"""Schemas for Web Push subscriptions."""

from pydantic import BaseModel


class PushKeys(BaseModel):
    p256dh: str
    auth: str


class PushSubscriptionCreate(BaseModel):
    """The shape the browser's PushSubscription serializes to, plus a label."""

    endpoint: str
    keys: PushKeys
    label: str | None = None


class PushMessage(BaseModel):
    """A notification to broadcast to every subscribed device."""

    title: str
    body: str = ""
    url: str = "/"
    tag: str | None = None
    kind: str = "message"


class PushSendResult(BaseModel):
    subscriptions: int
    sent: int
    pruned: int


class VapidPublicKey(BaseModel):
    key: str


class ReminderTickResult(BaseModel):
    occurrences_notified: int
    pushes_sent: int
    subscriptions: int
    pruned: int
