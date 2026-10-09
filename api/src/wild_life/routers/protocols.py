"""Routes for protocols — courses: practices and tasks run together from a Day 1,
toward outcomes (`models.protocols`).

Besides the record: the acts that end a course (complete, stop, reopen), the
outcomes it serves, and saving it as a recipe to run again (`models.recipes`).
"""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete as sa_delete
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import get_session
from wild_life.models.outcomes import Outcome
from wild_life.models.protocols import Protocol, ProtocolObjective
from wild_life.models.recipes import Recipe, RecipeAim, RecipePractice, RecipeTask
from wild_life.models.routines import Routine
from wild_life.models.tasks import Task
from wild_life.record_moments import end_intention, forget_pauses_of, reopen_intention
from wild_life.routers.crud import crud_router
from wild_life.schemas.outcomes import OutcomeRead
from wild_life.schemas.protocols import ProtocolCreate, ProtocolRead, ProtocolUpdate
from wild_life.schemas.recipes import RecipeRead
from wild_life.schemas.tasks import TaskComplete, TaskDrop

router = APIRouter()

# Liveness is derived — in its window, not paused that day, not ended by an act —
# so a course ending needs no ripple onto its practices: the regimen simply
# stops surfacing them (`rules.is_live`).
router.include_router(
    crud_router(
        prefix="/protocols",
        tag="protocols",
        model=Protocol,
        create_schema=ProtocolCreate,
        read_schema=ProtocolRead,
        update_schema=ProtocolUpdate,
        order_by=Protocol.name,
        on_delete=lambda s, pid: forget_pauses_of(s, "protocol", pid),
    )
)

extra = APIRouter(prefix="/protocols", tags=["protocols"])


async def _course(session: AsyncSession, protocol_id: UUID) -> Protocol:
    course = await session.get(Protocol, protocol_id)
    if course is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Protocol not found")
    return course


async def _refreshed(session: AsyncSession, course: Protocol) -> Protocol:
    await session.flush()
    await session.refresh(course)
    return course


# --- how a course ends ---------------------------------------------------------
#
# The same three acts as a task's (`api/docs/domain.md` → Endings are acts):
# run as planned, stopped, or never should have been. A course ended by editing
# its end date was "finished" and "gave up" in one row (S54).


@extra.post(
    "/{item_id}/complete",
    response_model=ProtocolRead,
    operation_id="protocols_complete",
)
async def complete_protocol(
    item_id: UUID, payload: TaskComplete, session: AsyncSession = Depends(get_session)
) -> Protocol:
    """The course ran as planned. Its last day still counted."""
    course = await _course(session, item_id)
    await end_intention(
        session, "protocol", course, "discharges", at=payload.at, by=payload.by
    )
    return await _refreshed(session, course)


@extra.post(
    "/{item_id}/drop", response_model=ProtocolRead, operation_id="protocols_drop"
)
async def drop_protocol(
    item_id: UUID, payload: TaskDrop, session: AsyncSession = Depends(get_session)
) -> Protocol:
    """Stop the course, and say why — every practice in it stops expecting
    anything from that day (S54). Not a delete: a stopped course stays."""
    course = await _course(session, item_id)
    role = "abandons" if payload.cause == "abandoned" else "voids"
    await end_intention(
        session, "protocol", course, role, at=payload.at, why=payload.why
    )
    return await _refreshed(session, course)


@extra.post(
    "/{item_id}/reopen", response_model=ProtocolRead, operation_id="protocols_reopen"
)
async def reopen_protocol(
    item_id: UUID, session: AsyncSession = Depends(get_session)
) -> Protocol:
    course = await _course(session, item_id)
    await reopen_intention(session, "protocol", course)
    return await _refreshed(session, course)


# --- what it serves ------------------------------------------------------------


@extra.get(
    "/{item_id}/objectives",
    response_model=list[OutcomeRead],
    operation_id="protocols_objectives",
)
async def protocol_objectives(
    item_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[Outcome]:
    """The outcomes this course is run in service of."""
    rows = await session.execute(
        select(Outcome)
        .join(ProtocolObjective, ProtocolObjective.outcome_id == Outcome.id)
        .where(ProtocolObjective.protocol_id == item_id)
        .order_by(Outcome.statement)
    )
    return list(rows.scalars().all())


@extra.put(
    "/{item_id}/objectives/{outcome_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="protocols_serve_objective",
)
async def serve_objective(
    item_id: UUID, outcome_id: UUID, session: AsyncSession = Depends(get_session)
) -> None:
    """Say this course is *for* that outcome. Contribution, not satisfaction:
    finishing the course does not make the claim true; the readings do."""
    await _course(session, item_id)
    await session.execute(
        pg_insert(ProtocolObjective)
        .values(protocol_id=item_id, outcome_id=outcome_id)
        .on_conflict_do_nothing(constraint="uq_protocol_objective")
    )


@extra.delete(
    "/{item_id}/objectives/{outcome_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="protocols_unserve_objective",
)
async def unserve_objective(
    item_id: UUID, outcome_id: UUID, session: AsyncSession = Depends(get_session)
) -> None:
    await session.execute(
        sa_delete(ProtocolObjective).where(
            ProtocolObjective.protocol_id == item_id,
            ProtocolObjective.outcome_id == outcome_id,
        )
    )


# --- run it again ---------------------------------------------------------------

_PRACTICE_FIELDS = (
    "kind",
    "name",
    "medication_id",
    "metric_id",
    "metric_group_id",
    "amount",
    "unit",
    "timing",
    "days_of_week",
    "interval_days",
    "since_last_min_days",
    "since_last_max_days",
    "from_start_days",
    "from_start_window_days",
    "rationale",
    "sort_order",
)


def _offset(day: date | None, start: date | None) -> int | None:
    return (day - start).days if day is not None and start is not None else None


@extra.post(
    "/{item_id}/recipe",
    response_model=RecipeRead,
    status_code=status.HTTP_201_CREATED,
    operation_id="protocols_save_recipe",
)
async def save_as_recipe(
    item_id: UUID, session: AsyncSession = Depends(get_session)
) -> Recipe:
    """Keep this course's shape to run again (S55): its practices as they stand
    now — the latest of each succession — its tasks timed from its Day 1, and
    what it aims at, by the metrics that measure the outcomes it serves."""
    course = await _course(session, item_id)
    start = course.start_date
    recipe = Recipe(
        name=course.name,
        purpose=course.purpose,
        adjustments=course.adjustments,
        length_days=_offset(course.end_date, start),
    )
    session.add(recipe)
    await session.flush()

    steps = (
        (await session.execute(select(Routine).where(Routine.protocol_id == item_id)))
        .scalars()
        .all()
    )
    succeeded = {s.replaces_id for s in steps if s.replaces_id}
    for s in steps:
        if s.id in succeeded:
            continue  # superseded by a later version, which is the one kept
        session.add(
            RecipePractice(
                recipe_id=recipe.id, **{f: getattr(s, f) for f in _PRACTICE_FIELDS}
            )
        )

    tasks = (
        (await session.execute(select(Task).where(Task.protocol_id == item_id)))
        .scalars()
        .all()
    )
    for t in tasks:
        session.add(
            RecipeTask(
                recipe_id=recipe.id,
                title=t.title,
                description=t.description,
                not_before_day=_offset(t.not_before, start),
                due_day=_offset(t.due_date, start),
                position=t.position,
            )
        )

    served = (
        (
            await session.execute(
                select(Outcome)
                .join(ProtocolObjective, ProtocolObjective.outcome_id == Outcome.id)
                .where(ProtocolObjective.protocol_id == item_id)
            )
        )
        .scalars()
        .all()
    )
    seen: set = set()
    for o in served:
        for t in o.targets:
            if t.metric_id in seen:
                continue
            seen.add(t.metric_id)
            session.add(
                RecipeAim(
                    recipe_id=recipe.id,
                    metric_id=t.metric_id,
                    target_min=t.target_min,
                    target_max=t.target_max,
                )
            )
    await session.flush()
    await session.refresh(recipe)
    return recipe


router.include_router(extra)
