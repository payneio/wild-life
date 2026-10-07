"""Task routes: personal/delegated queues + recurrence bookkeeping."""

import calendar as _cal
from datetime import date, datetime, timedelta, timezone
from typing import Literal, get_args
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.authz import (
    assert_can_write_task,
    assert_worker_task_fields,
    directly_owned_scopes,
    scope_task_create,
)
from wild_life import docket
from wild_life.db.session import get_session
from wild_life.record_moments import (
    end_task,
    forget_for,
    link_intention,
    reopen_task,
    set_links,
    upsert_moment,
)
from wild_life.hierarchy import tasks_rooted_at
from wild_life.identity import Identity, current_identity
from wild_life.models.moments import Moment
from wild_life.models.tasks import Dependency, Task
from wild_life.query import apply_query
from wild_life.ranking import position_between, start_position
from wild_life.schemas.common import Priority, TaskStatus
from sqlalchemy import delete as sa_delete
from sqlalchemy.dialects.postgresql import insert as pg_insert

from wild_life.models.intentions import ENDING_ROLES, IntentionMoment, TaskObjective
from wild_life.models.outcomes import Outcome
from wild_life.schemas.outcomes import OutcomeRead
from wild_life.schemas.tasks import (
    AssignmentEvent,
    AssignmentResult,
    TaskComplete,
    TaskCreate,
    TaskDrop,
    TaskMove,
    TaskRead,
    TaskUpdate,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])

_PRIORITY_ORDER = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
_TASK_STATUSES = frozenset(get_args(TaskStatus))
_ENDINGS = frozenset(ENDING_ROLES.values())
# Open is the absence of an ending act (`models.tasks.Task.ending`).
_OPEN = Task.ending.is_(None)


def _resolve_statuses(spec: str) -> ColumnElement[bool]:
    """Turn a `status_filter` spec into the condition a task must meet.

    A comma-separated list, any member matching: an open status (`planned`,
    `in_progress` — open tasks standing there), an ending (`discharged`,
    `abandoned`, `voided`), or the convenience tokens `open` / `closed`. An
    unrecognised token 422s rather than silently widening: `status_filter` was
    once ignored for a value it could not use, and fell through to the full
    history.
    """
    terms: list[ColumnElement[bool]] = []
    for raw in spec.split(","):
        tok = raw.strip().lower()
        if not tok:
            continue
        if tok == "open":
            terms.append(_OPEN)
        elif tok == "closed":
            terms.append(~_OPEN)
        elif tok in _TASK_STATUSES:
            terms.append(and_(_OPEN, Task.status == tok))
        elif tok in _ENDINGS:
            terms.append(Task.ending == tok)
        else:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"unknown status {tok!r}; use one of "
                    f"{sorted(_TASK_STATUSES | _ENDINGS)} or a convenience token "
                    "'open' / 'closed'"
                ),
            )
    # No terms (a spec of only commas) matches nothing, which is the honest
    # answer to "none of these".
    return or_(*terms) if terms else Task.id.is_(None)


def _add_months(d: date, months: int) -> date:
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    day = min(d.day, _cal.monthrange(year, month)[1])
    return date(year, month, day)


def _next_date(base: date, recurrence: str) -> date | None:
    r = recurrence.strip().lower()
    mapping = {
        "daily": timedelta(days=1),
        "weekly": timedelta(weeks=1),
        "biweekly": timedelta(weeks=2),
        "fortnightly": timedelta(weeks=2),
    }
    if r in mapping:
        return base + mapping[r]
    if r == "monthly":
        return _add_months(base, 1)
    if r == "quarterly":
        return _add_months(base, 3)
    if r in ("yearly", "annually"):
        return _add_months(base, 12)
    if r.startswith("every ") and r.endswith(" days"):
        try:
            return base + timedelta(days=int(r[6:-5]))
        except ValueError:
            return None
    return None


def _spawn_next_occurrence(task: Task) -> Task | None:
    """On completing a recurring task, build its next occurrence."""
    if not task.recurrence:
        return None
    anchor = task.scheduled_date or task.due_date
    if anchor is None:
        return None
    nxt = _next_date(anchor, task.recurrence)
    if nxt is None:
        return None
    shift = (nxt - anchor).days
    return Task(
        title=task.title,
        description=task.description,
        status="planned",
        scope_type=task.scope_type,
        scope_id=task.scope_id,
        priority=task.priority,
        accountable_owner_id=task.accountable_owner_id,
        responsible_id=task.responsible_id,
        scheduled_date=nxt if task.scheduled_date else None,
        # Both ends of the window move together. `not_before` was added after
        # this function and was not carried, so a recurring task with an
        # earliest-start bound lost it on every cycle — the next occurrence
        # became available immediately instead of when it should.
        not_before=(task.not_before + timedelta(days=shift))
        if task.not_before
        else None,
        due_date=(task.due_date + timedelta(days=shift)) if task.due_date else None,
        estimated_minutes=task.estimated_minutes,
        recurrence=task.recurrence,
        acceptance_required=task.acceptance_required,
    )


# Tightest first — the scope a caller means when they supply more than one. Kept
# as an API convenience: a client may post `effort_id`, and it is folded into the
# single scope reference the model actually stores.
_PARENT_FIELDS = ("effort_id", "area_id")


async def wait_on_person(session: AsyncSession, task_id: UUID, person_id: UUID) -> None:
    """Record that a task waits on a person's answer (one edge per person)."""
    await session.execute(
        pg_insert(Dependency)
        .values(
            dependent_type="task",
            dependent_id=task_id,
            blocker_type="person",
            blocker_id=person_id,
        )
        .on_conflict_do_nothing(constraint="uq_dependencies_edge")
    )


async def stop_waiting_on_people(session: AsyncSession, task_id: UUID) -> None:
    """The question is answered or withdrawn: the task no longer waits on anyone."""
    await session.execute(
        sa_delete(Dependency).where(
            Dependency.dependent_type == "task",
            Dependency.dependent_id == task_id,
            Dependency.blocker_type == "person",
        )
    )


_ROOT_PARAMS = frozenset(_PARENT_FIELDS)


def _file_under_one_parent(values: dict) -> dict:
    """Fold a rung-shaped filing into the one scope reference the model stores.

    Filing a task somewhere *moves* it; it does not add a second home. A caller
    may say `effort_id` — that is the natural way to say it — so the tightest
    scope supplied wins and becomes `(scope_type, scope_id)`. Sending an effort
    alongside a copied-down area, which is how the two drifted apart in the
    first place, cannot produce two homes because there is only one place to
    put the answer.

    Only fires when a filing is actually being set. A patch that sends nothing
    leaves it alone; one that explicitly nulls a rung unfiles the task.
    """
    tightest = next((f for f in _PARENT_FIELDS if values.get(f) is not None), None)
    if tightest is not None:
        values["scope_type"] = tightest.removesuffix("_id")
        values["scope_id"] = values[tightest]
    elif any(f in values for f in _PARENT_FIELDS):
        # An explicit null on any rung is an unfiling.
        values["scope_type"] = None
        values["scope_id"] = None
    for field in _PARENT_FIELDS:
        values.pop(field, None)
    return values


@router.post(
    "",
    response_model=TaskRead,
    status_code=status.HTTP_201_CREATED,
    operation_id="tasks_create",
)
async def create_task(
    payload: TaskCreate,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> Task:
    raw = payload.model_dump()
    # Not a column: the relation is M:N and lives in `intention_moments`.
    generated_by = raw.pop("generated_by_moment_id", None)
    values = await scope_task_create(session, _file_under_one_parent(raw), identity)
    task = Task(**values)
    # Ranked first among its siblings unless the caller placed it deliberately:
    # a freshly captured task lands at the top of its list (Paul's preference).
    if values.get("position") is None:
        task.position = await start_position(session, task)
    session.add(task)
    await session.flush()
    await session.refresh(task)
    # Where this commitment came from, when it came from somewhere. Half of the
    # audit A4 exists for: discharges are the numerator, generates the
    # denominator, and neither is derivable from the other.
    if generated_by is not None:
        await link_intention(
            session,
            intention_type="task",
            intention_id=task.id,
            moment_id=generated_by,
            role="generates",
        )
    return task


@router.get("", response_model=list[TaskRead], operation_id="tasks_list")
async def list_tasks(
    request: Request,
    session: AsyncSession = Depends(get_session),
    queue: Literal["personal", "delegated", "all"] = "all",
    status_filter: str | None = None,
    priority: Priority | None = None,
    area_id: UUID | None = None,
    effort_id: UUID | None = None,
    include_closed: bool = True,
    available: bool | None = None,
) -> list[Task]:
    """List tasks.

    `status_filter` accepts a comma-separated set of open statuses
    (`planned`, `in_progress`), endings (`discharged`, `abandoned`, `voided`)
    and/or the convenience tokens `open` (not ended) and `closed`.
    `status_filter=open` is the intended way to list live work; an
    unrecognised token is rejected rather than silently ignored.
    """
    stmt = select(Task)
    if available is not None:
        # S12. `not_before` was storable and nothing read it, which makes a
        # column a comment. A task whose earliest bound has not arrived is not
        # actionable today — and the moment it arrives the task appears, which
        # is the difference from parking it on a `scheduled_date` you invented.
        # The same reading the next action uses: not yet, blocked by an open
        # task or an unanswered question, or held by someone else.
        unavailable = Task.unavailable_because.isnot(None)
        stmt = stmt.where(~unavailable if available else unavailable)
    if status_filter is not None:
        stmt = stmt.where(_resolve_statuses(status_filter))
    if priority is not None:
        stmt = stmt.where(Task.priority == priority)
    # Rooted, not exact: a task hangs off one scope, so "tasks in this area" has
    # to reach through every effort beneath it. Matching the column alone would
    # answer with the handful filed directly at that level.
    if area_id is not None:
        stmt = stmt.where(tasks_rooted_at("area", area_id))
    if effort_id is not None:
        stmt = stmt.where(tasks_rooted_at("effort", effort_id))
    if queue == "personal":
        stmt = stmt.where(_OPEN)
    elif queue == "delegated":
        # Who is holding a task is a fact about the conversation, and the
        # conversation is in docket. There is no status here that means it.
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail="queue=delegated is gone; ask docket (GET /docket/outbox)",
        )
    if not include_closed:
        stmt = stmt.where(_OPEN)

    # The three rung params are answered above, rooted rather than exact.
    stmt, limit, offset = apply_query(stmt, Task, request.query_params, _ROOT_PARAMS)
    if offset is not None:
        stmt = stmt.offset(offset)
    if limit is not None:
        stmt = stmt.limit(limit)
    result = await session.execute(stmt)
    items = list(result.scalars().all())
    if "sort" not in request.query_params:
        # default: priority, then due date, then newest-first within a band so a
        # just-added task surfaces at the top of its group rather than sinking to
        # the bottom behind every older peer (Paul's stated preference).
        items.sort(
            key=lambda t: (
                _PRIORITY_ORDER.get(t.priority, 99),
                t.due_date or date.max,
                -t.created_at.timestamp(),
            )
        )
    return items


@router.get("/mine", response_model=list[TaskRead], operation_id="tasks_mine")
async def my_tasks(
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
    include_closed: bool = False,
) -> list[Task]:
    """The caller's *actionable* queue: tasks assigned to them, plus unassigned tasks
    they should triage (unassigned work at its tightest scope they directly own).

    Deliberately NOT the full authority scope — a task assigned to another agent is
    that agent's to work, so it never appears here (that would re-surface delegated
    work and let a scope owner starve a sub-agent's claims). Write authority stays
    broad via ``owned_scopes`` / ``assert_can_write_task``.
    """
    if identity.person_id is None:
        return []
    pid = identity.person_id
    direct = await directly_owned_scopes(session, pid)
    # Unassigned tasks match the direct owner of the scope they name. A task
    # names exactly one, so a broader owner cannot shadow a specific one — the
    # tightest-scope rule is a property of the representation now rather than a
    # convention the reader has to uphold.
    triage = []
    for kind, ids in (
        ("effort", direct.effort_ids),
        ("area", direct.area_ids),
    ):
        if ids:
            triage.append(and_(Task.scope_type == kind, Task.scope_id.in_(ids)))
    # One person column now. `assignee_id` named the same person on every row
    # and never moved independently; who is holding a task at this moment is a
    # fact about the conversation, and that lives in docket.
    assigned_to_me = Task.responsible_id == pid
    unassigned = Task.responsible_id.is_(None)
    actionable = [assigned_to_me]
    if triage:
        actionable.append(and_(unassigned, or_(*triage)))
    stmt = select(Task).where(or_(*actionable))
    # Not yet, or blocked on a task or an answer, is not actionable. "Held" is
    # not excluded: it is read from the owner's side, and here the holder may be
    # the worker asking — its own work is exactly what this queue is for.
    stmt = stmt.where(
        or_(
            Task.unavailable_because.is_(None),
            Task.unavailable_because == "held",
        )
    )
    if not include_closed:
        stmt = stmt.where(_OPEN)
    # Due first, then newest-first as the tie-break so a freshly added task
    # lands at the top of its group rather than the bottom (Paul's preference).
    stmt = stmt.order_by(Task.due_date.asc().nulls_last(), Task.created_at.desc())
    result = await session.execute(stmt)
    return list(result.scalars().all())


@router.post("/{item_id}/move", response_model=TaskRead, operation_id="tasks_move")
async def move_task(
    item_id: UUID,
    payload: TaskMove,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> Task:
    """Re-rank a task, and restatus it if the same drag crossed a section."""
    task = await session.get(Task, item_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    await assert_can_write_task(session, task, identity)
    if payload.status is not None:
        assert_worker_task_fields({"status": payload.status}, identity)
        task.status = payload.status
    task.position = await position_between(
        session, task, payload.after_id, payload.before_id
    )
    await session.flush()
    await session.refresh(task)
    return task


@router.get("/{item_id}", response_model=TaskRead, operation_id="tasks_get")
async def get_task(item_id: UUID, session: AsyncSession = Depends(get_session)) -> Task:
    task = await session.get(Task, item_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    return task


@router.patch("/{item_id}", response_model=TaskRead, operation_id="tasks_update")
async def update_task(
    item_id: UUID,
    payload: TaskUpdate,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> Task:
    task = await session.get(Task, item_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    await assert_can_write_task(session, task, identity)
    changes = _file_under_one_parent(payload.model_dump(exclude_unset=True))
    assert_worker_task_fields(changes, identity)
    for field, value in changes.items():
        setattr(task, field, value)
    await session.flush()
    await session.refresh(task)
    return task


# --- how a task ends ---------------------------------------------------------
#
# Three acts and nothing else. A task is open until one of them, or a moment
# that discharges it (`routers.moments`), writes the ending edge; a status
# cannot say it, and no field on the task holds it (`api/docs/domain.md` ->
# *Endings are acts*). Each is permitted to a worker on a task it may write,
# since finishing and letting go are the doing of the work.


async def _task_to_end(
    session: AsyncSession, item_id: UUID, identity: Identity
) -> Task:
    task = await session.get(Task, item_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    await assert_can_write_task(session, task, identity)
    return task


@router.post(
    "/{item_id}/complete", response_model=TaskRead, operation_id="tasks_complete"
)
async def complete_task(
    item_id: UUID,
    payload: TaskComplete,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> Task:
    """Finish a task. A recurring one reveals its next occurrence."""
    task = await _task_to_end(session, item_id, identity)
    if task.ending == "discharged" and payload.by in (None, task.ended_by):
        return task
    at = payload.at
    if payload.by is not None:
        act = await session.get(Moment, payload.by)
        if act is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Moment not found")
        at = act.started_at
    # Only the first finish spawns: re-finishing a task already ended some other
    # way would otherwise reveal a second next occurrence.
    nxt = _spawn_next_occurrence(task) if task.ending is None else None
    await end_task(session, task, "discharges", at=at, by=payload.by)
    if nxt is not None:
        nxt.position = await start_position(session, nxt)
        session.add(nxt)
    await session.flush()
    await session.refresh(task)
    return task


@router.post("/{item_id}/drop", response_model=TaskRead, operation_id="tasks_drop")
async def drop_task(
    item_id: UUID,
    payload: TaskDrop,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> Task:
    """Let a commitment go: you decided not to, or it no longer applies.

    Not a delete. A dropped task stays, so a year later "I let this go" can be
    told apart from "I never had it" (S11); delete is for a task that should
    never have existed.
    """
    task = await _task_to_end(session, item_id, identity)
    role = "abandons" if payload.cause == "abandoned" else "voids"
    await end_task(session, task, role, at=payload.at, why=payload.why)
    await session.flush()
    await session.refresh(task)
    return task


@router.post("/{item_id}/reopen", response_model=TaskRead, operation_id="tasks_reopen")
async def reopen(
    item_id: UUID,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> Task:
    """Make an ended task open again. Idempotent on an open one."""
    task = await _task_to_end(session, item_id, identity)
    await reopen_task(session, task)
    await session.flush()
    await session.refresh(task)
    return task


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="tasks_delete",
)
async def delete_task(
    item_id: UUID, session: AsyncSession = Depends(get_session)
) -> None:
    task = await session.get(Task, item_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    await forget_for(session, "task", item_id)
    # What any act did to it goes too — an errand that finished it, a meeting it
    # came out of. The acts stay; they just no longer name a commitment that is
    # gone. Without this the edges outlived the task, pointing at nothing.
    await session.execute(
        sa_delete(IntentionMoment).where(
            IntentionMoment.intention_type == "task",
            IntentionMoment.intention_id == item_id,
        )
    )
    # Its edges go with it, at both ends: a task waiting on a deleted one is
    # not waiting on anything, and one this waited on owes it nothing.
    await session.execute(
        sa_delete(Dependency).where(
            or_(
                and_(
                    Dependency.dependent_type == "task",
                    Dependency.dependent_id == item_id,
                ),
                and_(
                    Dependency.blocker_type == "task", Dependency.blocker_id == item_id
                ),
            )
        )
    )
    await session.delete(task)


# --- what a task waits on --------------------------------------------------


@router.get(
    "/{item_id}/blockers",
    response_model=list[TaskRead],
    operation_id="tasks_blockers",
)
async def list_blockers(
    item_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[Task]:
    """The tasks this one waits on, finished ones included — a blocker you have
    done is still worth seeing as the reason it was once waiting."""
    rows = await session.execute(
        select(Task)
        .join(Dependency, Dependency.blocker_id == Task.id)
        .where(
            Dependency.dependent_type == "task",
            Dependency.dependent_id == item_id,
            Dependency.blocker_type == "task",
        )
        .order_by(Task.created_at)
    )
    return list(rows.scalars().all())


@router.put(
    "/{item_id}/blockers/{blocker_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="tasks_add_blocker",
)
async def add_blocker(
    item_id: UUID,
    blocker_id: UUID,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> None:
    """Say this task cannot start until that one is done.

    Refuses a task waiting on itself, or on anything already waiting on it: a
    cycle makes every task in it unavailable for ever, and nothing would say why.
    """
    task = await session.get(Task, item_id)
    blocker = await session.get(Task, blocker_id)
    if task is None or blocker is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    await assert_can_write_task(session, task, identity)
    frontier, seen = {item_id}, set()
    while frontier:
        if blocker_id in frontier:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="that task already waits on this one",
            )
        seen |= frontier
        frontier = {
            d
            for (d,) in (
                await session.execute(
                    select(Dependency.dependent_id).where(
                        Dependency.blocker_type == "task",
                        Dependency.blocker_id.in_(frontier),
                        Dependency.dependent_type == "task",
                    )
                )
            ).all()
        } - seen
    await session.execute(
        pg_insert(Dependency)
        .values(
            dependent_type="task",
            dependent_id=item_id,
            blocker_type="task",
            blocker_id=blocker_id,
        )
        .on_conflict_do_nothing(constraint="uq_dependencies_edge")
    )


@router.delete(
    "/{item_id}/blockers/{blocker_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="tasks_remove_blocker",
)
async def remove_blocker(
    item_id: UUID,
    blocker_id: UUID,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> None:
    task = await session.get(Task, item_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    await assert_can_write_task(session, task, identity)
    await session.execute(
        sa_delete(Dependency).where(
            Dependency.dependent_type == "task",
            Dependency.dependent_id == item_id,
            Dependency.blocker_type == "task",
            Dependency.blocker_id == blocker_id,
        )
    )


# --- assignment: its own lifecycle (A7) ------------------------------------


@router.post(
    "/{item_id}/assignment",
    response_model=AssignmentResult,
    operation_id="tasks_assignment",
)
async def record_assignment(
    item_id: UUID,
    payload: AssignmentEvent,
    session: AsyncSession = Depends(get_session),
) -> AssignmentResult:
    """Make one move in the conversation about who is discharging this.

    **Delegation moves Responsible and never Accountable.** That is the whole of
    A7, and it is why this is not a status: a decline ends the *assignment* and
    returns responsibility to whoever is accountable — it does not end the
    commitment. Sharing one state machine with the task would make "they said
    no" read as "it is over", which is the case the axiom exists to prevent.

    The event itself is written as a moment about the task, the same way an
    appraisal is (A6). Assignment has a history for the same reason intention
    does: an audit of how work actually moved needs to see the offer that was
    declined, not only where it came to rest.
    """
    task = await session.get(Task, item_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")

    # Who is holding it. **An offer does not move responsibility** — you have
    # asked, they have not agreed, and Winograd & Flores put it exactly there:
    # the request does not transfer the obligation, the promise does.
    #
    # This was wrong on 2026-08-20 and the cost was immediate. Offering a brief
    # to the Planner set `responsible_id`, which put the task in the agent's
    # `/tasks/mine` queue, so it claimed the work and began it without ever
    # having accepted — while docket still read `offered`. Two mechanisms
    # disagreeing about one task, because asking was recorded as agreeing.
    #
    # `counter`, `deliver`, `settle` and `return` move the conversation without
    # moving responsibility, so they leave this alone.
    if payload.event in ("accept", "redirect"):
        task.responsible_id = payload.person_id
    elif payload.event in ("decline", "withdraw"):
        task.responsible_id = None

    # Whether you are waiting on someone. An offer asks a person and the task
    # waits on their answer; any answer — or taking the question back — ends
    # the wait. Accepting turns it into the task being *held* (above), which
    # `Task.unavailable_because` reads off `responsible_id`. This replaced the
    # `waiting` status, which a person had to set and nothing reliably cleared.
    if payload.event == "offer" and payload.person_id:
        await wait_on_person(session, task.id, payload.person_id)
    elif payload.event in ("accept", "decline", "withdraw", "redirect", "settle"):
        await stop_waiting_on_people(session, task.id)

    # The moment is written first and unconditionally. It is *your* record of
    # something you did and it is the half that survives docket being deleted.
    mid = await upsert_moment(
        session,
        f"task:{task.id}:assignment:{datetime.now(timezone.utc).isoformat()}",
        kind="exchange",
        started_at=datetime.now(timezone.utc),
        title=f"{payload.event.capitalize()} — {task.title}"[:200],
        body=payload.note or "",
    )
    edges: list[tuple[str, str, UUID]] = [("subject", "task", task.id)]
    if payload.person_id:
        edges.append(("participant", "person", payload.person_id))
    await set_links(session, mid, edges)

    await session.flush()
    await session.refresh(task)

    # Then the shared half, which another party can also read. Soft by design:
    # docket being down must not cost you the moment above.
    entry, err = await docket.record(
        task.id,
        payload.event,
        person_id=payload.person_id,
        label=task.title,
        terms=payload.terms,
        note=payload.note,
    )
    return AssignmentResult(
        task=TaskRead.model_validate(task), entry=entry, docket_error=err
    )


@router.get(
    "/{item_id}/assignment",
    operation_id="tasks_assignment_read",
)
async def read_assignment(
    item_id: UUID,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """The open conversation about this task, proxied from docket.

    The browser never calls docket directly: one bearer token, no CORS, one
    contract for the SPA. The cost is that wild-life's API has a runtime
    dependency on docket here, which is why `reachable` is reported separately
    from `entry` — **docket being unreachable must never render as unassigned.**
    Silence is not a fact.
    """
    task = await session.get(Task, item_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Not found")
    if not docket.enabled():
        return {"configured": False, "reachable": False, "entry": None}
    entry = await docket.entry_for(item_id)
    reachable = entry is not None or await _docket_reachable()
    return {"configured": True, "reachable": reachable, "entry": entry}


async def _docket_reachable() -> bool:
    """Tell "no open conversation" apart from "cannot ask"."""
    try:
        await docket._call("GET", "/health")
        return True
    except Exception:
        return False


# --- means and ends (A9) ----------------------------------------------------


@router.get(
    "/{item_id}/objectives",
    response_model=list[OutcomeRead],
    operation_id="tasks_objectives",
)
async def task_objectives(
    item_id: UUID, session: AsyncSession = Depends(get_session)
) -> list[Outcome]:
    """The objectives this task is done in service of."""
    rows = await session.execute(
        select(Outcome)
        .join(TaskObjective, TaskObjective.outcome_id == Outcome.id)
        .where(TaskObjective.task_id == item_id)
        .order_by(Outcome.statement)
    )
    return list(rows.scalars().all())


@router.put(
    "/{item_id}/objectives/{outcome_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="tasks_serve_objective",
)
async def serve_objective(
    item_id: UUID, outcome_id: UUID, session: AsyncSession = Depends(get_session)
) -> None:
    """Say this task is *for* that objective.

    Contribution is not satisfaction (A9): this answers "what is left before X"
    and nothing about whether X is true. Completing every contributing task does
    not publish the paper; publishing does.
    """
    await session.execute(
        pg_insert(TaskObjective)
        .values(task_id=item_id, outcome_id=outcome_id)
        .on_conflict_do_nothing(constraint="uq_task_objective")
    )


@router.delete(
    "/{item_id}/objectives/{outcome_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="tasks_unserve_objective",
)
async def unserve_objective(
    item_id: UUID, outcome_id: UUID, session: AsyncSession = Depends(get_session)
) -> None:
    await session.execute(
        sa_delete(TaskObjective).where(
            TaskObjective.task_id == item_id, TaskObjective.outcome_id == outcome_id
        )
    )
