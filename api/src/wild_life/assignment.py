"""Applying a move in the conversation about a task — the one writer.

Who is holding a task (`responsible_id`), whether it is waiting on somebody's
answer (a `person` dependency), and the record of the move itself (an
`exchange` moment carrying a :class:`MomentMove`) are core: they would still
mean something if docket disappeared (`api/docs/domain.md` -> *Core and
external*). So they are written here and only here, and there are two callers:

- `POST /tasks/{id}/assignment` and `POST /docket/entries/{id}/moves`, for a
  move made through wild-life;
- the docket follower (`docket_follow`), for a move made in docket by anyone
  else, when docket is configured.

Every reader — `/tasks/mine`, `unavailable_because`, `Task.last_move`, the
Agents page — reads the core and so reads the same with or without docket. This
is the relationship iTIP (RFC 5546) draws between an organizer's calendar and
the REPLYs it receives: the replies are applied to the organizer's own copy,
and the calendar does not depend on the transport that carried them.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life import docket
from wild_life.models.auth import ApiToken
from wild_life.models.moments import (
    ASSIGNMENT_MOVES,
    Moment,
    MomentLink,
    MomentMove,
)
from wild_life.models.owners import principal
from wild_life.models.tasks import Dependency, Task
from wild_life.record_moments import set_links, upsert_moment

#: How far apart in time a move recorded here and the same move in docket may
#: be, for a move recorded before the two were linked by id. Only moves written
#: before `moment_moves.docket_move_id` existed need this.
LEGACY_MATCH_WINDOW = timedelta(minutes=10)


@dataclass(frozen=True)
class Applied:
    moment_id: uuid.UUID
    link_id: uuid.UUID


async def wait_on_person(
    session: AsyncSession, task_id: uuid.UUID, person_id: uuid.UUID
) -> None:
    """Record that a task waits on a person's answer (one edge per person)."""
    await session.execute(
        insert(Dependency)
        .values(
            dependent_type="task",
            dependent_id=task_id,
            blocker_type="person",
            blocker_id=person_id,
        )
        .on_conflict_do_nothing(constraint="uq_dependencies_edge")
    )


async def stop_waiting_on_people(session: AsyncSession, task_id: uuid.UUID) -> None:
    """The question is answered or withdrawn: the task no longer waits on anyone."""
    await session.execute(
        delete(Dependency).where(
            Dependency.dependent_type == "task",
            Dependency.dependent_id == task_id,
            Dependency.blocker_type == "person",
        )
    )


async def lock_task(session: AsyncSession, task_id: uuid.UUID) -> None:
    """Serialise moves on one task until this transaction ends.

    A move made here is written before docket has an id for it, and docket's
    echo of it can arrive while this transaction is still open. Without the
    lock the follower would look for the id, not find it, and record the move a
    second time.
    """
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtext(f"assignment:{task_id}")))
    )


async def apply_move(
    session: AsyncSession,
    task: Task,
    move: str,
    *,
    delegate_id: uuid.UUID | None,
    participant_id: uuid.UUID | None,
    note: str | None = None,
    at: datetime | None = None,
    docket_move_id: uuid.UUID | None = None,
    redirect_to: uuid.UUID | None = None,
) -> Applied:
    """Apply one move to the core and record it.

    `delegate_id` is the person asked; `participant_id` is the other party to
    the conversation, named on the moment. They differ when the principal is
    the one asked, or when an agent asked on the principal's behalf.

    **An offer does not move responsibility** — the request does not transfer
    the obligation, the promise does (Winograd & Flores). Accepting does.
    Declining, withdrawing and redirecting hand it back to the principal, never
    to no one: responsibility is never empty, and "they said no" leaves the work
    yours (S21). A redirect is an ending plus an offer to someone new, which is
    how docket keeps it, so the new person holds nothing until they accept.
    `counter`, `deliver`, `settle` and `return` move the conversation without
    moving responsibility.
    """
    if move not in ASSIGNMENT_MOVES:
        raise ValueError(f"not an assignment move: {move!r}")
    at = at or datetime.now(timezone.utc)

    if move == "accept" and delegate_id is not None:
        task.responsible_id = delegate_id
    elif move in ("decline", "withdraw", "redirect"):
        task.responsible_id = principal()

    # Whether you are waiting on someone. An offer asks a person and the task
    # waits on their answer; any answer — or taking the question back — ends
    # the wait. This replaced the `waiting` status, which a person had to set
    # and nothing reliably cleared.
    if move == "offer" and delegate_id is not None:
        await wait_on_person(session, task.id, delegate_id)
    elif move in ("accept", "decline", "withdraw", "redirect", "settle"):
        await stop_waiting_on_people(session, task.id)
        if move == "redirect" and redirect_to is not None:
            await wait_on_person(session, task.id, redirect_to)

    source_ref = (
        f"docket:move:{docket_move_id}"
        if docket_move_id
        else f"task:{task.id}:assignment:{at.isoformat()}"
    )
    mid = await upsert_moment(
        session,
        source_ref,
        kind="exchange",
        started_at=at,
        title=f"{move.capitalize()} — {task.title}"[:200],
        body=note or "",
    )
    edges: list[tuple[str, str, uuid.UUID]] = [("subject", "task", task.id)]
    if participant_id is not None:
        edges.append(("participant", "person", participant_id))
    link_ids = await set_links(session, mid, edges)
    await session.execute(
        insert(MomentMove).values(
            link_id=link_ids[0], move=move, docket_move_id=docket_move_id
        )
    )
    await session.flush()
    return Applied(moment_id=mid, link_id=link_ids[0])


async def link_docket_move(
    session: AsyncSession, applied: Applied, entry: dict | None, move: str
) -> None:
    """Note which docket move a move recorded here became, so its echo on
    docket's stream is recognised rather than recorded twice."""
    found = _move_in(entry, move)
    if found is None:
        return
    await session.execute(
        update(MomentMove)
        .where(MomentMove.link_id == applied.link_id)
        .values(docket_move_id=uuid.UUID(found["id"]))
    )


def _move_in(entry: dict | None, move: str) -> dict | None:
    """The latest move of this kind in an entry's log, or None."""
    moves = [m for m in (entry or {}).get("moves") or [] if m.get("move") == move]
    return max(moves, key=lambda m: m.get("seq", 0)) if moves else None


def event_from_entry(entry: dict, move: str) -> dict | None:
    """Shape an entry returned by a move like the stream's event for that move,
    so both reach :func:`apply_docket_event` the same way."""
    found = _move_in(entry, move)
    if found is None:
        return None
    return {
        "move_id": found["id"],
        "move": found["move"],
        "at": found["at"],
        "by": found.get("by"),
        "note": found.get("note"),
        "subject": entry.get("subject"),
        "requester": entry.get("requester"),
        "delegate": entry.get("delegate"),
        "accountable": entry.get("accountable"),
    }


def _person(ref: str | None) -> uuid.UUID | None:
    prefix = "wild-life:person:"
    if not ref or not ref.startswith(prefix):
        return None
    try:
        return uuid.UUID(ref.removeprefix(prefix))
    except ValueError:
        return None


def _task_id(subject: str | None) -> uuid.UUID | None:
    prefix = "wild-life:task:"
    if not subject or not subject.startswith(prefix):
        return None
    try:
        return uuid.UUID(subject.removeprefix(prefix))
    except ValueError:
        return None


async def apply_docket_event(session: AsyncSession, ev: dict[str, Any]) -> bool:
    """Apply a move docket recorded, if it is one wild-life keeps. True if it
    changed anything.

    Kept: a move in a conversation about one of your tasks that you are in, as
    requester or delegate, or that your deputy started on your behalf. Who is
    a deputy is read off the credentials you granted, not off the entry:
    docket's `accountable` is written by whoever opens the entry, so reading
    authority from it would let any agent speak for you (S60).

    Not kept: a delegate handing on part of what it holds (S48), the deputy
    included. That conversation is the delegate's own and it is in docket;
    applying it here would move responsibility to someone who does not answer
    to you (`domain.md` -> *Acting for the principal*).
    """
    task_id = _task_id(ev.get("subject"))
    move = ev.get("move")
    me = docket.owner_party()
    requester, delegate = ev.get("requester"), ev.get("delegate")
    if task_id is None or move not in ASSIGNMENT_MOVES or not me:
        return False
    if me not in (requester, delegate) and requester not in await deputies(session):
        return False
    move_id = uuid.UUID(str(ev["move_id"]))

    await lock_task(session, task_id)
    if await session.scalar(
        select(MomentMove.link_id).where(MomentMove.docket_move_id == move_id)
    ):
        return False
    task = await session.get(Task, task_id)
    if task is None:
        return False
    holder = docket.person_ref(task.responsible_id) if task.responsible_id else None
    if requester != me and delegate != me and requester == holder:
        return False

    at = datetime.fromisoformat(str(ev["at"]))
    if await _adopt_legacy(session, task_id, move, at, move_id):
        return True
    await apply_move(
        session,
        task,
        move,
        delegate_id=_person(delegate),
        participant_id=_person(delegate if delegate != me else requester),
        note=ev.get("note"),
        at=at,
        docket_move_id=move_id,
    )
    return True


async def deputies(session: AsyncSession) -> set[str]:
    """Docket references of everyone holding an unrevoked deputy credential —
    the actors the principal has granted authority to act on their behalf."""
    rows = await session.scalars(
        select(ApiToken.person_id).where(
            ApiToken.role == "deputy",
            ApiToken.revoked_at.is_(None),
            ApiToken.person_id.is_not(None),
        )
    )
    return {docket.person_ref(p) for p in rows if p is not None}


async def _adopt_legacy(
    session: AsyncSession,
    task_id: uuid.UUID,
    move: str,
    at: datetime,
    move_id: uuid.UUID,
) -> bool:
    """A move recorded here before the two were linked by id: link it now,
    rather than record it again. Its effects were applied when it was made."""
    link_id = await session.scalar(
        select(MomentMove.link_id)
        .join(MomentLink, MomentLink.id == MomentMove.link_id)
        .join(Moment, Moment.id == MomentLink.moment_id)
        .where(
            MomentLink.entity_type == "task",
            MomentLink.entity_id == task_id,
            MomentMove.move == move,
            MomentMove.docket_move_id.is_(None),
            Moment.started_at.between(
                at - LEGACY_MATCH_WINDOW, at + LEGACY_MATCH_WINDOW
            ),
        )
        .order_by(func.abs(func.extract("epoch", Moment.started_at - at)))
        .limit(1)
    )
    if link_id is None:
        return False
    await session.execute(
        update(MomentMove)
        .where(MomentMove.link_id == link_id)
        .values(docket_move_id=move_id)
    )
    return True
