"""Routes for pauses — dated spans in which an effort, a protocol or a routine
expects nothing (`models.pauses`)."""

from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import get_session
from wild_life.models.pauses import Pause
from wild_life.record_moments import forget, record_pause
from wild_life.routers.crud import crud_router
from wild_life.schemas.pauses import PauseCreate, PauseRead, PauseUpdate


async def _no_overlap(session: AsyncSession, pause: Pause, sent: dict) -> None:
    """One scope is paused or it is not: two spans covering one day would make
    resuming one of them a resumption of nothing."""
    if pause.ends_on is not None and pause.ends_on < pause.starts_on:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="a pause cannot end before it starts",
        )
    same_scope = (
        Pause.effort_id == pause.effort_id
        if pause.effort_id
        else Pause.protocol_id == pause.protocol_id
        if pause.protocol_id
        else Pause.routine_id == pause.routine_id
    )
    clash = await session.scalar(
        select(Pause.id).where(
            same_scope,
            Pause.id != pause.id if pause.id is not None else true(),
            or_(Pause.ends_on.is_(None), Pause.ends_on >= pause.starts_on),
            Pause.starts_on <= pause.ends_on if pause.ends_on is not None else true(),
        )
    )
    if clash is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail="already paused across those days"
        )


router = APIRouter()
router.include_router(
    crud_router(
        prefix="/pauses",
        tag="pauses",
        model=Pause,
        create_schema=PauseCreate,
        read_schema=PauseRead,
        update_schema=PauseUpdate,
        order_by=Pause.starts_on.desc(),
        before_write=_no_overlap,
        on_write=record_pause,
        source_type="pause",
    )
)

extra = APIRouter(prefix="/pauses", tags=["pauses"])


@extra.post(
    "/{pause_id}/resume",
    response_model=PauseRead | None,
    operation_id="pauses_resume",
)
async def resume(
    pause_id: UUID,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> Pause | None:
    """Resume today: the pause ends yesterday, so today expects what it would have.

    A pause begun today and lifted today paused nothing, so it is removed rather
    than kept as a span that ends before it starts.
    """
    pause = await session.get(Pause, pause_id)
    if pause is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Pause not found")
    today = date.today()
    if pause.starts_on >= today:
        await forget(session, f"pause:{pause.id}")
        await session.delete(pause)
        response.status_code = status.HTTP_204_NO_CONTENT
        return None
    pause.ends_on = today - timedelta(days=1)
    await session.flush()
    await session.refresh(pause)
    await record_pause(session, pause)
    return pause


router.include_router(extra)
