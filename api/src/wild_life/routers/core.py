"""Routes for Area and Effort."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.models.core import Area, Effort
from wild_life.models.metric_groups import MetricGroup
from wild_life.models.metrics import Metric
from wild_life.models.outcomes import Outcome
from wild_life.models.tasks import Task
from wild_life.ranking import GAP
from wild_life.record_moments import forget_pauses_of
from wild_life.routers.crud import crud_router
from wild_life.schemas.core import (
    AreaCreate,
    AreaRead,
    AreaUpdate,
    EffortCreate,
    EffortRead,
    EffortUpdate,
)

router = APIRouter()


async def _file_effort(
    session: AsyncSession, effort: Effort, sent: dict[str, Any]
) -> None:
    """Give an effort exactly one parent, never a cycle, and a rank.

    A move names the new home and nothing else, so naming a parent clears the
    area and naming an area clears the parent — the alternative is a caller who
    must know to null the old one, and the one who forgets gets a 409 from the
    CHECK for doing the natural thing. Naming both is two homes, and naming
    neither is none; both are left for the same CHECK to refuse.
    """
    to_parent = sent.get("parent_id") is not None
    to_area = sent.get("area_id") is not None
    if to_parent and not to_area:
        effort.area_id = None
    elif to_area and not to_parent:
        effort.parent_id = None

    # The CHECK can say "one parent"; it cannot say "not your own descendant".
    # Walked upward from the new parent, which is a handful of rows: a tree a
    # person maintains is shallow, and the walk stops at the first root.
    if effort.parent_id is not None and "parent_id" in sent:
        seen: set[uuid.UUID] = set()
        cur: uuid.UUID | None = effort.parent_id
        while cur is not None and cur not in seen:
            if cur == effort.id:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="an effort cannot be filed under itself or one beneath it",
                )
            seen.add(cur)
            cur = await session.scalar(select(Effort.parent_id).where(Effort.id == cur))

    # Last among its new siblings unless placed deliberately: an effort's rank
    # decides which child's work its parent offers next, and a new one dropped
    # first would take that over before anything is in it. (Tasks differ: a new
    # task lands first, because it is the one you want to see.)
    if effort.position is None or ("position" not in sent and _moved(sent)):
        siblings = (
            Effort.parent_id == effort.parent_id
            if effort.parent_id is not None
            else Effort.area_id == effort.area_id
        )
        highest = await session.scalar(
            select(func.max(Effort.position)).where(siblings, Effort.id != effort.id)
        )
        effort.position = (highest or 0.0) + GAP


def _moved(sent: dict[str, Any]) -> bool:
    return sent.get("parent_id") is not None or sent.get("area_id") is not None


async def _refuse_if_holding(session: AsyncSession, effort_id: uuid.UUID) -> None:
    """Refuse to delete an effort that still holds work — and when it holds
    none, take the moments of its pauses with it.

    Child efforts are refused by the foreign key; tasks are not, because a task
    names its scope softly. Without this a delete succeeded and every task in
    the effort kept a `scope_id` that resolved to nothing — they stopped
    appearing in any scope view, without an error to say where they went.
    """
    # Outcomes, metrics and panels are filed the same soft way: deleting their
    # home would leave a claim nothing can show or review. Moments are not
    # here — what was written about an effort stays true after it is gone.
    rooted = [
        exists().where(m.entity_type == "effort", m.entity_id == effort_id)
        for m in (Outcome, Metric, MetricGroup)
    ]
    holding = await session.scalar(
        select(
            or_(
                exists().where(Task.scope_type == "effort", Task.scope_id == effort_id),
                exists().where(Effort.parent_id == effort_id),
                *rooted,
            )
        )
    )
    if holding:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=(
                "this effort still holds tasks, efforts, outcomes or metrics; "
                "move or delete them first"
            ),
        )
    await forget_pauses_of(session, "effort", effort_id)


router.include_router(
    crud_router(
        prefix="/areas",
        tag="areas",
        model=Area,
        create_schema=AreaCreate,
        read_schema=AreaRead,
        update_schema=AreaUpdate,
        order_by=Area.name,
    )
)
router.include_router(
    crud_router(
        prefix="/efforts",
        tag="efforts",
        model=Effort,
        create_schema=EffortCreate,
        read_schema=EffortRead,
        update_schema=EffortUpdate,
        order_by=Effort.position,
        before_write=_file_effort,
        on_delete=_refuse_if_holding,
    )
)
