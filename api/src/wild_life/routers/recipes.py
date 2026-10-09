"""Routes for recipes — protocols not yet applied (`models.recipes`).

Their parts are ordinary records; the act is `apply`, which runs a recipe in
an effort from a day and makes a course (S55).
"""

from datetime import date, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import get_session
from wild_life.models.core import Effort
from wild_life.models.metrics import Metric
from wild_life.models.outcomes import Outcome, OutcomeTarget
from wild_life.models.protocols import Protocol, ProtocolObjective
from wild_life.models.recipes import Recipe, RecipeAim, RecipePractice, RecipeTask
from wild_life.models.routines import Routine
from wild_life.models.tasks import Task
from wild_life.ranking import start_position
from wild_life.routers.crud import crud_router
from wild_life.routers.routines import _kind_follows_what_it_is_of
from wild_life.schemas.recipes import (
    RecipeAimCreate,
    RecipeAimRead,
    RecipeAimUpdate,
    RecipeApplied,
    RecipeApply,
    RecipeCreate,
    RecipePracticeCreate,
    RecipePracticeRead,
    RecipePracticeUpdate,
    RecipeRead,
    RecipeTaskCreate,
    RecipeTaskRead,
    RecipeTaskUpdate,
    RecipeUpdate,
)

router = APIRouter()
for prefix, model, create, read, update, order, finish in (
    ("/recipes", Recipe, RecipeCreate, RecipeRead, RecipeUpdate, Recipe.name, None),
    (
        "/recipe-practices",
        RecipePractice,
        RecipePracticeCreate,
        RecipePracticeRead,
        RecipePracticeUpdate,
        RecipePractice.sort_order,
        # A recipe's practice is filled in after it is added, as a course's
        # is: its kind follows what it is of on every write.
        _kind_follows_what_it_is_of,
    ),
    (
        "/recipe-tasks",
        RecipeTask,
        RecipeTaskCreate,
        RecipeTaskRead,
        RecipeTaskUpdate,
        RecipeTask.position,
        None,
    ),
    (
        "/recipe-aims",
        RecipeAim,
        RecipeAimCreate,
        RecipeAimRead,
        RecipeAimUpdate,
        RecipeAim.created_at,
        None,
    ),
):
    router.include_router(
        crud_router(
            prefix=prefix,
            tag="recipes",
            model=model,
            create_schema=create,
            read_schema=read,
            update_schema=update,
            order_by=order,
            before_write=finish,
        )
    )

extra = APIRouter(prefix="/recipes", tags=["recipes"])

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


async def _effort_and_above(session: AsyncSession, effort: Effort) -> list:
    """The effort and every effort above it, nearest first — where an outcome
    the course could serve may be homed."""
    chain, cursor, seen = [], effort, set()
    while cursor is not None and cursor.id not in seen:
        seen.add(cursor.id)
        chain.append(cursor.id)
        cursor = (
            await session.get(Effort, cursor.parent_id) if cursor.parent_id else None
        )
    return chain


@extra.post(
    "/{recipe_id}/apply",
    response_model=RecipeApplied,
    status_code=status.HTTP_201_CREATED,
    operation_id="recipes_apply",
)
async def apply_recipe(
    recipe_id: UUID, payload: RecipeApply, session: AsyncSession = Depends(get_session)
) -> dict:
    """Run a recipe in an effort from a day: a course, with real dates.

    Practices and tasks are created; what they act on is matched — a
    medication or metric by the record the recipe names, an outcome by the
    metric it targets, in the effort or above it — so a statin recipe on
    Hyperlipidemia serves the "Cholesterol in check" that is already there and
    the claim keeps one history (S16, S55). The course remembers the recipe and
    is not linked to it.
    """
    recipe = await session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Recipe not found")
    effort = await session.get(Effort, payload.effort_id)
    if effort is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Effort not found")
    day1: date = payload.start_date or date.today()

    def on(offset: int | None) -> date | None:
        return day1 + timedelta(days=offset) if offset is not None else None

    course = Protocol(
        name=payload.name or recipe.name,
        purpose=recipe.purpose,
        adjustments=recipe.adjustments,
        effort_id=effort.id,
        start_date=day1,
        end_date=on(recipe.length_days),
        recipe_id=recipe.id,
    )
    session.add(course)
    await session.flush()

    practices = (
        (
            await session.execute(
                select(RecipePractice)
                .where(RecipePractice.recipe_id == recipe.id)
                .order_by(RecipePractice.sort_order)
            )
        )
        .scalars()
        .all()
    )
    for p in practices:
        session.add(
            Routine(
                protocol_id=course.id, **{f: getattr(p, f) for f in _PRACTICE_FIELDS}
            )
        )

    tasks = (
        (
            await session.execute(
                select(RecipeTask)
                .where(RecipeTask.recipe_id == recipe.id)
                .order_by(RecipeTask.position)
            )
        )
        .scalars()
        .all()
    )
    for t in tasks:
        task = Task(
            title=t.title,
            description=t.description,
            scope_type="effort",
            scope_id=effort.id,
            protocol_id=course.id,
            not_before=on(t.not_before_day),
            due_date=on(t.due_day),
        )
        task.position = await start_position(session, task)
        session.add(task)
        await session.flush()

    homes = await _effort_and_above(session, effort)
    serves: list = []
    created: list = []
    unmet: list = []
    aims = (
        (
            await session.execute(
                select(RecipeAim).where(RecipeAim.recipe_id == recipe.id)
            )
        )
        .scalars()
        .all()
    )
    for aim in aims:
        matched = (
            (
                await session.execute(
                    select(Outcome.id)
                    .join(OutcomeTarget, OutcomeTarget.outcome_id == Outcome.id)
                    .where(
                        OutcomeTarget.metric_id == aim.metric_id,
                        Outcome.entity_type == "effort",
                        Outcome.entity_id.in_(homes),
                    )
                )
            )
            .scalars()
            .all()
        )
        if not matched and payload.create_missing_outcomes:
            metric = await session.get(Metric, aim.metric_id)
            outcome = Outcome(
                statement=f"{metric.name if metric else 'Measure'} in range",
                kind="standard",
                entity_type="effort",
                entity_id=effort.id,
            )
            session.add(outcome)
            await session.flush()
            session.add(
                OutcomeTarget(
                    outcome_id=outcome.id,
                    metric_id=aim.metric_id,
                    target_min=aim.target_min,
                    target_max=aim.target_max,
                )
            )
            matched, created = [outcome.id], [*created, outcome.id]
        if not matched:
            unmet.append(aim.metric_id)
        for oid in matched:
            if oid not in serves:
                serves.append(oid)
                session.add(ProtocolObjective(protocol_id=course.id, outcome_id=oid))
    await session.flush()
    await session.refresh(course)
    return {
        "protocol": course,
        "serves": serves,
        "created": created,
        "unmet_metric_ids": unmet,
    }


router.include_router(extra)
