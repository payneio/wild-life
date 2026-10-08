"""Where a scope stands — read, never stored.

Two readings a scope's own page needs and nothing exposed:

- **Attention** (S17, S20): how often this scope expects to be examined, when it
  last was, and whether that is overdue. `attention.Attention` computed all three
  for the review dashboard and kept them there, so a scope could not say of
  itself that nobody had looked at it, and starting its review could not cover
  "the period since the last one".
- **Outcomes around** (S16): the outcomes of what a scope is part of — the
  efforts above it and its area — and of the efforts inside it. An outcome
  has one home; this is that home seen from elsewhere in the tree.
- **Routine standing** (S9): for each routine the scope holds, whether it is live
  today, when it was last done, and how many expected days have passed in
  silence since. A declared pause reads as not live; a silence reads as missed —
  the distinction S9 asks to be visible from the effort a year later.
"""

import uuid
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life import rules
from wild_life.attention import Attention, scope_ref
from wild_life.db.session import get_session
from wild_life.schemas.outcomes import OutcomeRead
from wild_life.hierarchy import efforts_in_area, efforts_under
from wild_life.models.core import Area, Effort
from wild_life.models.outcomes import Outcome
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine, RoutineInstance

router = APIRouter(prefix="/standing", tags=["standing"])

# How far back silence is counted. Long enough to cover S9's two weeks of not
# noticing; short enough that a routine abandoned last year is not a number.
LOOKBACK_DAYS = 60


class ScopeAttention(BaseModel):
    #: The effective cadence — this scope's own, or the nearest ancestor's.
    cadence: str | None
    #: True when the cadence comes from an ancestor.
    inherited: bool
    last_examined: date | None
    #: Days past due, or null when not due (or no cadence).
    overdue_by: int | None


class RoutineStanding(BaseModel):
    routine_id: uuid.UUID
    #: What the routine is a step of, and of — so a protocol's or a medication's
    #: row can speak for its steps.
    protocol_id: uuid.UUID | None
    medication_id: uuid.UUID | None
    #: In force today: not paused itself, nor its protocol, nor its effort.
    live: bool
    last_done: date | None
    #: Expected days since the last one done (or the window's start) with
    #: nothing done and nothing decided. Skips leave the count: a decision is not
    #: a silence (S27).
    missed_in_a_row: int


@router.get(
    "/scope/{scope_type}/{scope_id}",
    response_model=ScopeAttention,
    operation_id="standing_scope",
)
async def scope_attention(
    scope_type: Literal["area", "effort"],
    scope_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> ScopeAttention:
    att = await Attention.load(session)
    ref = scope_ref(scope_type, scope_id)
    if not att.knows(ref):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    cadence = att.cadence(ref)
    return ScopeAttention(
        cadence=cadence,
        inherited=cadence is not None and not att.declares_cadence(ref),
        last_examined=att.last_examined(ref),
        overdue_by=att.overdue_by(ref, date.today()),
    )


@router.get(
    "/routines", response_model=list[RoutineStanding], operation_id="standing_routines"
)
async def routine_standing(
    effort_id: uuid.UUID | None = None,
    area_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_session),
) -> list[RoutineStanding]:
    """Every routine the scope holds directly, or through a protocol it holds."""
    if (effort_id is None) == (area_id is None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="name one of effort_id, area_id",
        )
    held = (
        or_(Routine.effort_id == effort_id, Protocol.effort_id == effort_id)
        if effort_id is not None
        else or_(Routine.area_id == area_id)
    )
    rows = (
        await session.execute(
            select(Routine, Protocol)
            .outerjoin(Protocol, Protocol.id == Routine.protocol_id)
            .where(held)
        )
    ).all()
    if not rows:
        return []
    dormant = await rules.dormant_efforts(session)
    today = date.today()
    since = today - timedelta(days=LOOKBACK_DAYS)
    ids = [r.id for r, _ in rows]
    marks = (
        await session.execute(
            select(
                RoutineInstance.routine_id,
                RoutineInstance.scheduled_date,
                RoutineInstance.status,
            ).where(
                RoutineInstance.routine_id.in_(ids),
                RoutineInstance.scheduled_date >= since,
            )
        )
    ).all()
    done: dict[uuid.UUID, set[date]] = {}
    decided: dict[uuid.UUID, set[date]] = {}
    for rid, day, st in marks:
        (done if st == "done" else decided).setdefault(rid, set()).add(day)
    last_ever = dict(
        (
            await session.execute(
                select(
                    RoutineInstance.routine_id, func.max(RoutineInstance.scheduled_date)
                )
                .where(
                    RoutineInstance.routine_id.in_(ids),
                    RoutineInstance.status == "done",
                )
                .group_by(RoutineInstance.routine_id)
            )
        ).all()
    )

    out: list[RoutineStanding] = []
    for routine, protocol in rows:
        live = rules.is_live(routine, protocol, today, dormant)
        missed = 0
        if live:
            # Walk back from yesterday — today is not over — counting expected
            # days with nothing done or decided, until one was done.
            day = today - timedelta(days=1)
            anchor = rules.anchor_for(routine, protocol)
            while day >= max(since, anchor):
                if day in done.get(routine.id, set()):
                    break
                if rules.is_live(routine, protocol, day, dormant) and rules.is_due(
                    routine, anchor, day
                ):
                    if day not in decided.get(routine.id, set()):
                        missed += 1
                day -= timedelta(days=1)
        out.append(
            RoutineStanding(
                routine_id=routine.id,
                protocol_id=routine.protocol_id,
                medication_id=routine.medication_id,
                live=live,
                last_done=last_ever.get(routine.id),
                missed_in_a_row=missed,
            )
        )
    return out


class OutcomeAround(BaseModel):
    #: `part_of`: homed on something this scope sits inside. `inside`: homed on
    #: an effort inside this scope.
    relation: Literal["part_of", "inside"]
    home_type: Literal["area", "effort"]
    home_id: uuid.UUID
    home_name: str
    outcome: OutcomeRead


@router.get(
    "/outcomes-around/{scope_type}/{scope_id}",
    response_model=list[OutcomeAround],
    operation_id="standing_outcomes_around",
)
async def outcomes_around(
    scope_type: Literal["area", "effort"],
    scope_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> list[OutcomeAround]:
    """Outcomes bearing on a scope that are not homed on it, nearest first."""
    homes: list[tuple[str, str, uuid.UUID, str]] = []  # relation, type, id, name
    if scope_type == "effort":
        cur = await session.get(Effort, scope_id)
        if cur is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
        seen = {cur.id}
        # Up the tree to the area: a handful of rows, and the walk stops at it.
        while cur.parent_id is not None and cur.parent_id not in seen:
            cur = await session.get(Effort, cur.parent_id)
            if cur is None:
                break
            seen.add(cur.id)
            homes.append(("part_of", "effort", cur.id, cur.name))
        if cur is not None and cur.area_id is not None:
            area = await session.get(Area, cur.area_id)
            if area is not None:
                homes.append(("part_of", "area", area.id, area.name))
        inside = efforts_under(scope_id)
    else:
        if await session.get(Area, scope_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
        inside = efforts_in_area(scope_id)
    for e in (
        await session.execute(
            select(Effort)
            .where(Effort.id.in_(inside), Effort.id != scope_id)
            .order_by(Effort.position, Effort.name)
        )
    ).scalars():
        homes.append(("inside", "effort", e.id, e.name))

    if not homes:
        return []
    found = (
        await session.execute(
            select(Outcome).where(
                or_(
                    *(
                        and_(Outcome.entity_type == t, Outcome.entity_id == i)
                        for _, t, i, _ in homes
                    )
                )
            )
        )
    ).scalars()
    by_home: dict[uuid.UUID, list[Outcome]] = {}
    for o in found:
        by_home.setdefault(o.entity_id, []).append(o)
    return [
        OutcomeAround(
            relation=rel,
            home_type=t,
            home_id=i,
            home_name=name,
            outcome=OutcomeRead.model_validate(o),
        )
        for rel, t, i, name in homes
        for o in by_home.get(i, [])
    ]
