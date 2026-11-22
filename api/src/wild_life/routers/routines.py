"""Routes for routines + their completable instances."""

from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import get_session
from wild_life.record_moments import (
    forget_pauses_of,
    record_routine_instance,
)
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine, RoutineInstance, RuleLink
from wild_life.rules import dormancy, expected_on, is_live, timed_by_window
from wild_life.routers.crud import crud_router
from wild_life.schemas.routines import (
    DoseLogCreate,
    RoutineCreate,
    RoutineInstanceCreate,
    RoutineInstanceRead,
    RoutineInstanceUpdate,
    RoutineRead,
    RoutineUpdate,
)


async def _record_instance(session: AsyncSession, inst: RoutineInstance) -> None:
    """A logged step becomes a dose or an activity as it is written.

    The rule is fetched because the medication may live on it rather than on the
    instance — reading only the instance is what once counted 37 doses where
    there were 38.
    """
    routine = await session.get(Routine, inst.routine_id) if inst.routine_id else None
    _refuse_check_off(routine, inst.status)
    await record_routine_instance(session, inst, routine)


def _refuse_check_off(routine: Routine | None, status_: str) -> None:
    """A measurement step is met by its reading, so it cannot be ticked.

    A tick beside the reading would be a second writer of one fact — and the
    two would disagree the day a reading came in from an outcome instead
    (`fulfilment.py`). Skipping it is still a decision, and still allowed.
    """
    if routine is not None and routine.kind == "measurement" and status_ == "done":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="a measurement step is met by recording its reading",
        )


# The kinds a step's content decides. `occasion` and `work` are stated by the
# surface that makes them and have nothing to infer from.
_STEP_KINDS = frozenset({"dose", "activity", "measurement"})


async def _kind_follows_what_it_is_of(
    session: AsyncSession, routine: Routine, sent: dict
) -> None:
    """A step's kind is read off what it is *of*, on every write — not only the first.

    `RoutineCreate` derives it, but a step is added empty and filled in after,
    so a step that later named a medication stayed an `activity` and would
    have recorded its doses as activities. Stated outright, the kind wins.
    """
    if sent.get("kind") is not None or routine.kind not in _STEP_KINDS:
        return
    if routine.metric_id is not None and routine.metric_group_id is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="a measurement step reads one metric or one panel, not both",
        )
    if routine.medication_id is not None:
        routine.kind = "dose"
    elif routine.metric_id is not None or routine.metric_group_id is not None:
        routine.kind = "measurement"
    else:
        routine.kind = "activity"


def _timed_one_way(routine: Routine) -> None:
    """A rule is on the calendar, or owed in a window — never both.

    The database refuses the mix too (`ck_routines_*`); saying so here makes
    it a 422 with a reason rather than an integrity error.
    """
    since_last = (
        routine.since_last_min_days is not None
        or routine.since_last_max_days is not None
    )
    if since_last and routine.from_start_days is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="time a rule since the last time or from the start, not both",
        )
    if routine.from_start_window_days is not None and routine.from_start_days is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="a window needs the offset it is around",
        )
    calendar = (
        routine.timing
        or routine.days_of_week
        or routine.months
        or routine.day_of_month is not None
        or routine.week_of_month is not None
        or (routine.interval_days or 1) != 1
    )
    if timed_by_window(routine) and calendar:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="a rule owed in a window has no calendar cadence; clear one",
        )


async def _kind_holds_once_logged(session: AsyncSession, routine: Routine) -> None:
    """A practice with logged occurrences cannot change what it *is*.

    Its check-offs were doses of a medication, or times you did an activity;
    turning the practice into the other kind would leave seventeen logged
    doses under a practice that says it was never a dose — which is what one
    click on the editor's Dose/Activity switch did to the neomycin step
    (2026-10-09). A different practice from a day is a revision; a practice
    that should never have existed is deleted.
    """
    was = inspect(routine).attrs.kind.history.deleted
    if routine.id is None or not was or was[0] == routine.kind:
        return
    logged = await session.scalar(
        select(RoutineInstance.id)
        .where(RoutineInstance.routine_id == routine.id)
        .limit(1)
    )
    if logged is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail=(
                f"this practice has logged {was[0]}s; it cannot become "
                f"{'a' if routine.kind[0] not in 'aeiou' else 'an'} {routine.kind}. "
                "Change it from a day instead"
            ),
        )


async def _before_write(session: AsyncSession, routine: Routine, sent: dict) -> None:
    await _kind_follows_what_it_is_of(session, routine, sent)
    await _kind_holds_once_logged(session, routine)
    _timed_one_way(routine)


router = APIRouter()

router.include_router(
    crud_router(
        prefix="/routines",
        tag="routines",
        model=Routine,
        create_schema=RoutineCreate,
        read_schema=RoutineRead,
        update_schema=RoutineUpdate,
        order_by=Routine.name,
        before_write=_before_write,
        on_delete=lambda s, rid: forget_pauses_of(s, "routine", rid),
    )
)
router.include_router(
    crud_router(
        prefix="/routine-instances",
        tag="routines",
        model=RoutineInstance,
        create_schema=RoutineInstanceCreate,
        read_schema=RoutineInstanceRead,
        update_schema=RoutineInstanceUpdate,
        order_by=RoutineInstance.scheduled_date.desc(),
        on_write=_record_instance,
        source_type="routine_instance",
    )
)

extra = APIRouter(prefix="/routines", tags=["routines"])


@extra.get("/{routine_id}/instances", response_model=list[RoutineInstanceRead])
async def list_routine_instances(
    routine_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[RoutineInstance]:
    if await session.get(Routine, routine_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Routine not found")
    result = await session.execute(
        select(RoutineInstance)
        .where(RoutineInstance.routine_id == routine_id)
        .order_by(RoutineInstance.scheduled_date.desc())
    )
    return list(result.scalars().all())


async def _instance_for(
    session: AsyncSession, routine_id: UUID, day: date, slot: str
) -> RoutineInstance | None:
    """The scheduled check-off row for (routine, day, slot).

    Restricted to ``ad_hoc == False`` so the idempotent checkbox upsert/delete never
    touches a separately-logged ad-hoc/PRN dose.
    """
    return await session.scalar(
        select(RoutineInstance).where(
            RoutineInstance.routine_id == routine_id,
            RoutineInstance.scheduled_date == day,
            RoutineInstance.slot == slot,
            RoutineInstance.ad_hoc.is_(False),
        )
    )


@extra.post(
    "/{routine_id}/skip",
    response_model=RoutineInstanceRead,
    status_code=status.HTTP_201_CREATED,
)
async def skip_routine(
    routine_id: UUID,
    on: date | None = None,
    slot: str = "",
    reason: str | None = None,
    session: AsyncSession = Depends(get_session),
) -> RoutineInstance:
    """Record that a step was deliberately not taken, and why.

    S27. A skip is a *decision*; not recording anything is a silence. Stored
    identically, the adherence detector counts them the same and reports a
    disciplined week off as a compliance failure — which is the number that had
    been on the review dashboard for as long as it has existed.

    No occurrence is written, deliberately. `record_routine_instance` forgets any
    moment for an instance with no `completed_at`, so a skip leaves the timeline
    of what happened alone. The decision lives on the instance, where its reason
    can sit beside it.
    """
    routine = await session.get(Routine, routine_id)
    if routine is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Routine not found")
    day = on or date.today()
    instance = await _instance_for(session, routine_id, day, slot)
    if instance is None:
        instance = RoutineInstance(
            routine_id=routine_id,
            medication_id=routine.medication_id,
            scheduled_date=day,
            slot=slot,
        )
        session.add(instance)
    instance.status = "skipped"
    # A skip undoes a completion if there was one: you can correct a mis-tap.
    instance.completed_at = None
    if reason:
        instance.context = reason
    await session.flush()
    await session.refresh(instance)
    await record_routine_instance(session, instance, routine)
    return instance


class RoutineRevise(BaseModel):
    """Change what a practice asks, from a day (`models.routines.replaces_id`).

    `changes` are the fields to differ; everything else carries over. `from_date`
    is the successor's first day, today unless said otherwise."""

    changes: RoutineUpdate
    from_date: date | None = None


@extra.post(
    "/{routine_id}/revise",
    response_model=RoutineRead,
    status_code=status.HTTP_201_CREATED,
    operation_id="routines_revise",
)
async def revise_routine(
    routine_id: UUID,
    payload: RoutineRevise,
    session: AsyncSession = Depends(get_session),
) -> Routine:
    """Change a practice going forward, without rewriting what it asked before.

    The practice ends the day before `from_date`; its successor starts that day
    with the changes and names what it replaces. Adherence and lapses before
    the change are judged against what was asked then (S29), and a dose change
    inside a course restarts the course's clock (S53). Correcting a mistake is a
    different act and is an ordinary edit.
    """
    old = await session.get(Routine, routine_id)
    if old is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Routine not found")
    start = payload.from_date or date.today()
    if old.start_date is not None and start <= old.start_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="a change starts after the practice it changes did; edit it instead",
        )
    if await session.scalar(select(Routine.id).where(Routine.replaces_id == old.id)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="this practice has already been changed; change its successor",
        )
    carried = {
        c.key: getattr(old, c.key)
        for c in Routine.__table__.columns
        if c.key not in ("id", "created_at", "updated_at", "source_ref")
    }
    sent = payload.changes.model_dump(exclude_unset=True)
    successor = Routine(**{**carried, **sent})
    successor.start_date = start
    successor.end_date = sent.get("end_date", old.end_date)
    successor.replaces_id = old.id
    old.end_date = start - timedelta(days=1)
    await _before_write(session, successor, sent)
    session.add(successor)
    await session.flush()
    for link in (
        await session.execute(select(RuleLink).where(RuleLink.rule_id == old.id))
    ).scalars():
        session.add(
            RuleLink(
                rule_id=successor.id,
                role=link.role,
                entity_type=link.entity_type,
                entity_id=link.entity_id,
            )
        )
    await session.flush()
    await session.refresh(successor)
    return successor


router.include_router(extra)

# --- Intakes: log a taking event (may be un-prescribed, i.e. no routine) ---------
intakes = APIRouter(prefix="/intakes", tags=["routines"])


async def _open_slot(
    session: AsyncSession, routine: Routine, day: date, wanted: str
) -> str | None:
    """The slot this routine expects on ``day`` that has no check-off yet.

    ``wanted`` first, when it is one of them; otherwise the first open one in
    the routine's own order. None when the day expects nothing or is done.
    """
    protocol = (
        await session.get(Protocol, routine.protocol_id)
        if routine.protocol_id
        else None
    )
    dormant = await dormancy(session)
    # A step timed by a window expects one occurrence whenever it is live —
    # the window decides when it is owed, not which days it may be done on.
    expected = (
        [""]
        if timed_by_window(routine) and is_live(routine, protocol, day, dormant)
        else expected_on(routine, protocol, day, dormant)
    )
    if not expected:
        return None
    # A skipped slot is open: taking it after all overwrites the decision.
    taken = set(
        (
            await session.execute(
                select(RoutineInstance.slot).where(
                    RoutineInstance.routine_id == routine.id,
                    RoutineInstance.scheduled_date == day,
                    RoutineInstance.ad_hoc.is_(False),
                    RoutineInstance.status == "done",
                )
            )
        ).scalars()
    )
    open_ = [s for s in expected if s not in taken]
    if wanted in open_:
        return wanted
    return open_[0] if open_ else None


@intakes.post(
    "", response_model=RoutineInstanceRead, status_code=status.HTTP_201_CREATED
)
async def log_intake(
    payload: DoseLogCreate,
    session: AsyncSession = Depends(get_session),
) -> RoutineInstance:
    """Log that a routine step was done, or a medication taken — the one way to.

    Against a routine, it fills that day's open scheduled slot (the one asked
    for, else the first open one, a skipped one included — taking it after all
    overrides the decision), and is an *extra* only once the day's slots are
    done. Whether it is an extra is decided here, from what is already logged;
    no caller says so. Without a routine it is an un-prescribed intake and must
    name its medication. Undo is `DELETE /routine-instances/{id}`.

    Replaced `POST/DELETE /routines/{id}/complete` (2026-10-04): the two paths
    disagreed about backdating and about what a second log meant, and the
    checkbox and the dialog are one act at two speeds.
    """
    routine = None
    if payload.routine_id is not None:
        routine = await session.get(Routine, payload.routine_id)
        if routine is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Routine not found")
        _refuse_check_off(routine, "done")
    medication_id = payload.medication_id or (
        routine.medication_id if routine else None
    )
    if routine is None and medication_id is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="name a routine, or the medication taken",
        )
    day = payload.scheduled_date or date.today()
    fills = await _open_slot(session, routine, day, payload.slot) if routine else None
    # Now, for today. For a day already gone and no time given, no time at all:
    # it was taken that day, which `scheduled_date` already says, and the dose
    # is a moment on that day rather than at an hour nobody named (`days.py`).
    # Stamped at that day's noon UTC, last night's walk read as 4am.
    taken_at = payload.completed_at or (
        datetime.now(timezone.utc) if day >= date.today() else None
    )
    instance = (
        await _instance_for(session, routine.id, day, fills)
        if routine is not None and fills is not None
        else None
    )
    if instance is None:
        instance = RoutineInstance(
            routine_id=payload.routine_id, scheduled_date=day, ad_hoc=fills is None
        )
        session.add(instance)
    instance.medication_id = medication_id
    instance.slot = fills if fills is not None else payload.slot
    instance.status = "done"
    instance.completed_at = taken_at
    instance.amount = (
        payload.amount
        if payload.amount is not None
        else (routine.amount if routine else None)
    )
    instance.unit = (
        payload.unit
        if payload.unit is not None
        else (routine.unit if routine else None)
    )
    instance.context = payload.context
    await session.flush()
    await session.refresh(instance)
    await record_routine_instance(session, instance, routine)
    return instance


router.include_router(intakes)
