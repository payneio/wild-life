"""Routes for outcomes, and the evaluation that says where each one stands."""

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import get_session
from wild_life.derivations import series_for
from wild_life.fulfilment import reading_periods
from wild_life.models.intentions import TaskObjective
from wild_life.models.protocols import Protocol, ProtocolObjective
from wild_life.models.metric_groups import GroupMember, MetricGroup
from wild_life.models.routines import Routine
from wild_life.models.metrics import Metric, MetricEntry
from wild_life.models.outcomes import Outcome, OutcomeTarget
from wild_life.models.tasks import Task
from wild_life.routers.crud import crud_router
from wild_life.record_moments import record_finish
from wild_life.schemas.protocols import ProtocolRead
from wild_life.schemas.tasks import TaskRead
from wild_life.schemas.outcomes import (
    Evaluation,
    OutcomeCreate,
    OutcomeRead,
    OutcomeTargetRead,
    OutcomeTargetUpdate,
    OutcomeTargetWrite,
    OutcomeUpdate,
)

router = APIRouter()

router.include_router(
    crud_router(
        prefix="/outcomes",
        tag="outcomes",
        model=Outcome,
        create_schema=OutcomeCreate,
        read_schema=OutcomeRead,
        update_schema=OutcomeUpdate,
        on_write=lambda s, o: record_finish(s, "outcome", o),
        source_type="outcome",
        order_by=Outcome.created_at.desc(),
    )
)

extra = APIRouter(prefix="/outcomes", tags=["outcomes"])


def stale_after(period: int) -> int:
    """Days a reading is trusted when the step asking for it recurs every
    `period` days: the period and half again, so a weekly check-in done a few
    days late is late, not stale — and a daily one missed once is neither."""
    return period + max(1, period // 2)


async def _get_outcome(session: AsyncSession, outcome_id: UUID) -> Outcome:
    outcome = await session.get(Outcome, outcome_id)
    if outcome is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Outcome not found")
    return outcome


def _in_band(value: float, lo: float | None, hi: float | None) -> bool:
    """Inside the claim. Either bound may be absent — "under 100" is a hi alone."""
    if lo is not None and value < lo:
        return False
    if hi is not None and value > hi:
        return False
    return True


def _target_edge(t: OutcomeTarget) -> float | None:
    """The number a target is travelling towards — whichever bound it must reach."""
    if t.baseline is None:
        return t.target_max if t.target_max is not None else t.target_min
    # Aiming down means the ceiling is the finish line; aiming up, the floor.
    if t.target_max is not None and t.target_max < t.baseline:
        return t.target_max
    if t.target_min is not None and t.target_min > t.baseline:
        return t.target_min
    return t.target_max if t.target_max is not None else t.target_min


def _distance(value: float, lo: float | None, hi: float | None) -> float:
    """How far a value is from the band; zero inside it."""
    if lo is not None and value < lo:
        return lo - value
    if hi is not None and value > hi:
        return value - hi
    return 0.0


def _direction(
    metric: Metric, t: OutcomeTarget, latest: float, previous: float | None
) -> str | None:
    """Improving, worsening or no change — only past the metric's meaningful change.

    Distance to the band, not the raw value, so it reads right for a floor and
    a ceiling alike. With no threshold set nothing is claimed: lab medicine's
    reference change value is the honest bar, and a year-on-year cholesterol
    wiggle is usually noise (`api/docs/domain.md` → Outcome).
    """
    if previous is None or metric.meaningful_change is None:
        return None
    before = _distance(previous, t.target_min, t.target_max)
    after = _distance(latest, t.target_min, t.target_max)
    if before == 0 and after == 0:
        return None  # in band both times: nothing to improve
    bar = (
        abs(previous) * metric.meaningful_change / 100.0
        if metric.meaningful_change_pct
        else metric.meaningful_change
    )
    if before - after > bar:
        return "improving"
    if after - before > bar:
        return "worsening"
    return "no_change"


async def _evaluate_target(
    session: AsyncSession,
    outcome: Outcome,
    t: OutcomeTarget,
    today: date,
    periods: dict[UUID, int],
) -> dict:
    """One target, judged as an outcome with a single metric always was."""
    metric = await session.get(Metric, t.metric_id)
    # Where its reading comes from: a panel some measurement step reads it
    # through, so recording it opens the sitting — the draw or the check-in —
    # rather than a lone value cut from it.
    panel = (
        await session.execute(
            select(MetricGroup.id, MetricGroup.name)
            .join(GroupMember, GroupMember.group_id == MetricGroup.id)
            .join(Routine, Routine.metric_group_id == MetricGroup.id)
            .where(GroupMember.metric_id == t.metric_id)
            .order_by(MetricGroup.name)
            .limit(1)
        )
    ).first()
    result: dict = {
        "target_id": t.id,
        "metric_id": t.metric_id,
        "metric_name": metric.name if metric else "?",
        "panel_id": panel.id if panel else None,
        "panel_name": panel.name if panel else None,
        "unit": metric.unit if metric else None,
        "state": "no_readings",
        "latest_value": None,
        "latest_at": None,
        "previous_value": None,
        "is_stale": False,
        "direction": None,
        "target_min": t.target_min,
        "target_max": t.target_max,
        "reference_min": metric.reference_min if metric else None,
        "reference_max": metric.reference_max if metric else None,
        "baseline": t.baseline,
        "progress": None,
        "pace_required": None,
        "pace_actual": None,
    }
    if metric is None:
        return result
    # A derived metric has no entries — its readings are the computed series.
    if metric.source == "derived":
        points = await series_for(session, metric)
        last_two = [(p.value, p.recorded_at) for p in points[-2:]][::-1]
    else:
        last_two = (
            await session.execute(
                select(MetricEntry.value, MetricEntry.recorded_at)
                .where(MetricEntry.metric_id == t.metric_id)
                .order_by(MetricEntry.recorded_at.desc())
                .limit(2)
            )
        ).all()
    if not last_two:
        return result
    value, recorded_at = last_two[0]
    previous = last_two[1][0] if len(last_two) > 1 else None
    result["latest_value"] = value
    result["latest_at"] = recorded_at
    result["previous_value"] = previous
    result["direction"] = _direction(metric, t, value, previous)

    # Stale against the step that asks for it: a metric no step reads has no
    # schedule to fall behind (`fulfilment.reading_periods`).
    period = periods.get(t.metric_id)
    if period is not None:
        age = (today - recorded_at.astimezone().date()).days
        result["is_stale"] = age > stale_after(period)

    if outcome.kind == "standard":
        result["state"] = (
            "met" if _in_band(value, t.target_min, t.target_max) else "breached"
        )
        return result

    edge = _target_edge(t)
    if _in_band(value, t.target_min, t.target_max):
        result["state"] = "achieved"
        result["progress"] = 100.0
        return result
    if t.baseline is not None and edge is not None and t.baseline != edge:
        span = edge - t.baseline
        result["progress"] = round(
            min(100.0, max(0.0, (value - t.baseline) / span * 100.0)), 1
        )
    if outcome.by_when is None:
        result["state"] = "in_progress"
        return result
    if (outcome.by_when - today).days < 0:
        result["state"] = "overdue"
        return result
    # On pace = far enough along for how much of the window has elapsed. The
    # window opens at `not_before` when the outcome has one — the start of the
    # intervention it is the acceptance criterion of — else at its creation (S16).
    if t.baseline is not None and edge is not None and t.baseline != edge:
        opened = outcome.not_before or outcome.created_at.date()
        elapsed = max(0, (today - opened).days)
        window = (outcome.by_when - opened).days
        result["pace_required"] = round(abs(edge - t.baseline) / max(window, 1), 4)
        result["pace_actual"] = round(abs(value - t.baseline) / max(elapsed, 1), 4)
        expected = 100.0 * elapsed / window if window > 0 else 100.0
        result["state"] = (
            "on_pace" if (result["progress"] or 0) >= expected else "behind"
        )
    else:
        result["state"] = "in_progress"
    return result


# Worst first. The outcome's state is its worst target's — a conjunction, never
# an average (`api/docs/domain.md` → Outcome).
_SEVERITY = [
    "breached",
    "overdue",
    "behind",
    "stale",
    "no_readings",
    "in_progress",
    "on_pace",
    "achieved",
    "met",
]


@extra.get("/{outcome_id}/evaluation", response_model=Evaluation)
async def evaluate_outcome(
    outcome_id: UUID, session: AsyncSession = Depends(get_session)
) -> dict:
    """Where an outcome stands right now, computed — never stored.

    Each target is judged on its own: a standard's in its band or breached; a
    target-kind's achieved, on pace, behind or overdue. The outcome is met only
    when every target is, and otherwise takes its worst target's state and
    names the targets behind it. A target with no readings, or a stale one,
    makes the outcome stale rather than letting it claim met.
    """
    outcome = await _get_outcome(session, outcome_id)
    today = date.today()

    # How many tasks serve this outcome. Contribution is not satisfaction — this
    # counts effort aimed at the claim, and never moves `state`.
    advanced_by = await session.scalar(
        select(func.count())
        .select_from(TaskObjective)
        .where(TaskObjective.outcome_id == outcome_id)
    )
    result: dict = {
        "state": "unmeasured",
        "failing": [],
        "inert": False,
        "targets": [],
        "days_remaining": (outcome.by_when - today).days if outcome.by_when else None,
        "advanced_by": advanced_by or 0,
    }

    if not outcome.targets:
        # S19: a *standard* with no target can never change its truth. A
        # target-kind with none is a milestone: true when marked achieved.
        result["inert"] = outcome.kind == "standard"
        if outcome.satisfied_at is not None:
            result["state"] = "achieved"
        return result

    periods = await reading_periods(session, today)
    judged = [
        await _evaluate_target(session, outcome, t, today, periods)
        for t in outcome.targets
    ]
    result["targets"] = judged

    def standing(e: dict) -> str:
        # Never measured and measured too long ago are different: the second
        # is a lapse, the first is a start not yet made.
        if e["is_stale"] and e["state"] in ("met", "achieved", "on_pace"):
            return "stale"
        return e["state"]

    states = [standing(e) for e in judged]
    worst = min(states, key=lambda s: _SEVERITY.index(s) if s in _SEVERITY else 0)
    result["state"] = worst
    if worst not in ("met", "achieved"):
        result["failing"] = [
            e["metric_name"] for e, s in zip(judged, states) if s == worst
        ]
    return result


# --- targets ------------------------------------------------------------------


@extra.post(
    "/{outcome_id}/targets",
    response_model=OutcomeTargetRead,
    status_code=status.HTTP_201_CREATED,
    operation_id="outcomes_target_add",
)
async def add_target(
    outcome_id: UUID,
    payload: OutcomeTargetWrite,
    session: AsyncSession = Depends(get_session),
) -> OutcomeTarget:
    """Add a measure the outcome is judged by. Last in order."""
    outcome = await _get_outcome(session, outcome_id)
    if await session.get(Metric, payload.metric_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Metric not found")
    last = max((t.position for t in outcome.targets), default=0.0)
    target = OutcomeTarget(
        outcome_id=outcome_id, position=last + 1024, **payload.model_dump()
    )
    session.add(target)
    await session.flush()
    await session.refresh(target)
    return target


async def _get_target(
    session: AsyncSession, outcome_id: UUID, target_id: UUID
) -> OutcomeTarget:
    target = await session.get(OutcomeTarget, target_id)
    if target is None or target.outcome_id != outcome_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Target not found")
    return target


@extra.patch(
    "/{outcome_id}/targets/{target_id}",
    response_model=OutcomeTargetRead,
    operation_id="outcomes_target_update",
)
async def update_target(
    outcome_id: UUID,
    target_id: UUID,
    payload: OutcomeTargetUpdate,
    session: AsyncSession = Depends(get_session),
) -> OutcomeTarget:
    target = await _get_target(session, outcome_id, target_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(target, field, value)
    await session.flush()
    await session.refresh(target)
    return target


@extra.delete(
    "/{outcome_id}/targets/{target_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="outcomes_target_remove",
)
async def remove_target(
    outcome_id: UUID, target_id: UUID, session: AsyncSession = Depends(get_session)
) -> Response:
    target = await _get_target(session, outcome_id, target_id)
    await session.delete(target)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


router.include_router(extra)


served = APIRouter(prefix="/outcomes", tags=["outcomes"])


@served.get(
    "/{outcome_id}/tasks", response_model=list[TaskRead], operation_id="outcomes_tasks"
)
async def outcome_tasks(
    outcome_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[Task]:
    """The tasks that serve this objective — "what is left before it".

    S15's second direction. The first (a task naming what it is for) has existed
    since the means-end edge was written; from the objective there was no way
    back, so the question the edge was added to answer could only be asked from
    the end that already knew the answer.

    Open ones first, because the open ones are the question. This says nothing
    about satisfaction: finishing all of them does not make the claim true, which
    is why this returns tasks and not a percentage.
    """
    rows = await session.execute(
        select(Task)
        .join(TaskObjective, TaskObjective.task_id == Task.id)
        .where(TaskObjective.outcome_id == outcome_id)
        .order_by(Task.ending.is_(None).desc(), Task.due_date, Task.created_at)
    )
    return list(rows.scalars().all())


@served.get(
    "/{outcome_id}/protocols",
    response_model=list[ProtocolRead],
    operation_id="outcomes_protocols",
)
async def outcome_protocols(
    outcome_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[Protocol]:
    """The courses run against this objective — what was tried, and when (S16).

    Newest Day 1 first, each with its window and how it ended, so the readings
    can be read against them. Like the tasks above, this says nothing about
    satisfaction: a course finished is not a claim made true.
    """
    rows = await session.execute(
        select(Protocol)
        .join(ProtocolObjective, ProtocolObjective.protocol_id == Protocol.id)
        .where(ProtocolObjective.outcome_id == outcome_id)
        .order_by(Protocol.start_date.desc().nullslast(), Protocol.created_at.desc())
    )
    return list(rows.scalars().all())


router.include_router(served)
