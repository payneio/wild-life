"""What you are being asked, and what you are waiting on.

A thin proxy. The browser never talks to docket directly — one bearer token, no
CORS, one contract for the SPA — and wild-life holds no assignment state of its
own, so there is nothing here but forwarding and the owner's party identity.

Every route reports `reachable` separately from its contents, because an empty
inbox and an unanswerable question are different facts and rendering them the
same way is how a service outage comes to look like a quiet week.
"""

import uuid

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life import docket
from wild_life.db.session import get_session
from wild_life.routers.tasks import stop_waiting_on_people

router = APIRouter(prefix="/docket", tags=["docket"])


async def _reachable() -> bool:
    try:
        await docket._call("GET", "/health")
        return True
    except Exception:
        return False


async def _listing(as_delegate: bool) -> dict:
    party = docket.owner_party()
    if not docket.enabled() or not party:
        return {"configured": False, "reachable": False, "entries": []}
    try:
        return {
            "configured": True,
            "reachable": True,
            "entries": await docket.entries_for(party, as_delegate=as_delegate),
        }
    except Exception:
        return {"configured": True, "reachable": await _reachable(), "entries": []}


@router.get("/inbox", operation_id="docket_inbox")
async def inbox() -> dict:
    """Open entries where you are the delegate — what somebody is waiting on you
    for. An agent that needs a decision opens one of these (S22)."""
    return await _listing(as_delegate=True)


@router.get("/outbox", operation_id="docket_outbox")
async def outbox() -> dict:
    """Open entries where you are the requester — what you are waiting on, and
    how long it has been quiet."""
    return await _listing(as_delegate=False)


class MoveIn(BaseModel):
    """One move. Typed, not a bare dict: the MCP tool is generated from this
    schema, and an object with no properties gave agents nothing to fill in --
    every move reached docket as ``move: ''``."""

    move: Literal[
        "offer",
        "counter",
        "accept",
        "decline",
        "withdraw",
        "deliver",
        "settle",
        "return",
        "redirect",
        "update",
    ]
    note: str | None = None
    to: str | None = Field(None, description="only for `redirect`: who it goes to")
    on_behalf_of: str | None = Field(
        None,
        description="record this as another party's move (they have no account here)",
    )


@router.post("/entries/{entry_id}/moves", operation_id="docket_move")
async def make_move(
    entry_id: str, payload: MoveIn, session: AsyncSession = Depends(get_session)
) -> dict:
    """Answer. Refusals come back as-is: docket decides what may be moved from
    where, and restating that rule here would let the two disagree.

    One thing happens on this side, because it is about a task and tasks are
    ours: **answering releases the work that was waiting for it** (S22). A task
    waiting on somebody's answer (a `person` dependency, written by the offer)
    is not waiting any more once they have given it.
    """
    if not docket.enabled():
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, detail="docket is not configured"
        )
    try:
        entry = await docket.move(
            entry_id,
            payload.move,
            note=payload.note,
            to=payload.to,
            # You answer for people who have no account here. Docket keeps whose
            # move it was apart from who typed it, and marks it unattested.
            on_behalf_of=payload.on_behalf_of,
        )
    except docket.DocketError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(exc)) from None
    except Exception as exc:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from None

    if entry.get("state") == "settled":
        await _unblock(session, entry.get("subject") or "")
    return entry


async def _unblock(session: AsyncSession, subject: str) -> None:
    """A task waiting on an answer it has now had goes back to work."""
    if not subject.startswith("wild-life:task:"):
        return
    try:
        task_id = uuid.UUID(subject.removeprefix("wild-life:task:"))
    except ValueError:
        return
    await stop_waiting_on_people(session, task_id)
    await session.flush()
