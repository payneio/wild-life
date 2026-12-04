"""Task routes: personal/delegated queues and the acts that end a task."""

from datetime import date
from typing import Literal, get_args
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.authz import (
    assert_can_write_task,
    assert_worker_task_fields,
    scope_task_create,
)
from wild_life import assignment, docket
from wild_life.days import local_midnight
from wild_life.db.session import get_session
from wild_life.record_moments import (
    end_task,
    forget_for,
    link_intention,
    reopen_task,
)
from wild_life.hierarchy import tasks_rooted_at
from wild_life.identity import Identity, current_identity
from wild_life.models.moments import Moment
from wild_life.models.protocols import Protocol
from wild_life.models.owners import principal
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


# Tightest first — the scope a caller means when they supply more than one. Kept
# as an API convenience: a client may post `effort_id`, and it is folded into the
# single scope reference the model actually stores.
_PARENT_FIELDS = ("effort_id", "area_id")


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


async def _course_files(session: AsyncSession, values: dict) -> dict:
    """A task joining a course is attended to where the course is — its
    effort — unless the caller files it somewhere itself. Membership is not a
    second home: the scope stays one reference (`models.tasks`)."""
    pid = values.get("protocol_id")
    if pid is None or values.get("scope_id") is not None:
        return values
    course = await session.get(Protocol, pid)
    if course is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Protocol not found")
    if course.effort_id is not None:
        values["scope_type"] = "effort"
        values["scope_id"] = course.effort_id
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
    # A null rung on a patch unfiles the task; on a create there is nothing to
    # unfile, and passing it on would let the fold null a `scope_type`/`scope_id`
    # the caller sent instead — which is how those two were silently dropped.
    raw = payload.model_dump(
        exclude={f for f in _PARENT_FIELDS if getattr(payload, f) is None}
    )
    # Not a column: the relation is M:N and lives in `intention_moments`.
    generated_by = raw.pop("generated_by_moment_id", None)
    values = await scope_task_create(
        session, await _course_files(session, _file_under_one_parent(raw)), identity
    )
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
    ended_by_person_id: UUID | None = None,
) -> list[Task]:
    """List tasks.

    `ended_by_person_id` keeps the tasks whose ending act that person's
    credential made — what an agent closed on your behalf (S59).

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
    if ended_by_person_id is not None:
        stmt = stmt.where(Task.ended_by_person_id == ended_by_person_id)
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
    """The caller's *actionable* queue: the open tasks they are responsible for.

    There is no unassigned work to triage: responsibility is never empty — work
    nobody has taken on is the principal's (`models.owners`) — and an agent is
    offered work and accepts it rather than picking it out of a scope.

    Deliberately NOT the full authority scope — a task assigned to another agent is
    that agent's to work, so it never appears here (that would re-surface delegated
    work and let a scope owner starve a sub-agent's claims). Write authority stays
    broad via ``owned_scopes`` / ``assert_can_write_task``.
    """
    if identity.person_id is None:
        return []
    # One person column now. `assignee_id` named the same person on every row
    # and never moved independently; who is holding a task at this moment is a
    # fact about the conversation, and that lives in docket.
    stmt = select(Task).where(Task.responsible_id == identity.person_id)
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
    changes = await _course_files(
        session, _file_under_one_parent(payload.model_dump(exclude_unset=True))
    )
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
    """Finish a task — with, if there is something to say, how it actually
    went: the completion's own words (S56)."""
    task = await _task_to_end(session, item_id, identity)
    if task.ending == "discharged" and payload.by in (None, task.ended_by):
        return task
    at = payload.at
    if payload.by is not None:
        act = await session.get(Moment, payload.by)
        if act is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Moment not found")
        # Its instant, or the opening of its day (`models.moments.AT`).
        at = act.started_at or (
            local_midnight(act.start_day) if act.start_day else None
        )
    if payload.by is not None and payload.resolution:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="a moment that finished this has words of its own; write there",
        )
    await end_task(
        session, task, "discharges", at=at, by=payload.by, why=payload.resolution
    )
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


#: Moves the person asked makes. `deliver` and `redirect` are made by whoever
#: holds the work; the rest are the requester's, which a worker never is here.
_ANSWERS = frozenset({"accept", "decline", "counter"})
_HOLDER_MOVES = frozenset({"deliver", "redirect"})


async def _assert_worker_may_move(
    session: AsyncSession, task: Task, payload: AssignmentEvent, identity: Identity
) -> None:
    """A worker answers what it was asked and reports on what it holds.

    Without this a worker could be offered work and have no way to say yes:
    docket was the only place to answer, which made docket a requirement of
    delegating to an agent at all.
    """
    me = identity.person_id
    if me is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Worker has no Person")
    if payload.event in _ANSWERS:
        asked = await session.scalar(
            select(Dependency.id).where(
                Dependency.dependent_type == "task",
                Dependency.dependent_id == task.id,
                Dependency.blocker_type == "person",
                Dependency.blocker_id == me,
            )
        )
        if asked is None:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail="This task was not offered to you"
            )
    elif payload.event in _HOLDER_MOVES:
        if task.responsible_id != me:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, detail="You are not holding this task"
            )
    else:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail=f"`{payload.event}` is the requester's move; ask the principal",
        )


@router.post(
    "/{item_id}/assignment",
    response_model=AssignmentResult,
    operation_id="tasks_assignment",
)
async def record_assignment(
    item_id: UUID,
    payload: AssignmentEvent,
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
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
    if identity.is_worker:
        await _assert_worker_may_move(session, task, payload, identity)
        payload.person_id = (
            payload.person_id if payload.event == "redirect" else identity.person_id
        )
    elif payload.person_id is None and payload.event != "redirect":
        # The other party is already known to the task: the person asked, or
        # the person holding it. Saying it again is a chance to say it wrong.
        payload.person_id = task.asked_of or (
            task.responsible_id if task.responsible_id != principal() else None
        )
    if payload.event in ("offer", "accept", "redirect") and payload.person_id is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"`{payload.event}` needs person_id: who is being asked",
        )

    # Held until this transaction ends, so docket's echo of the move below waits
    # for the id that marks it as already recorded (`assignment.lock_task`).
    await assignment.lock_task(session, task.id)
    # The moment is written first and unconditionally. It is *your* record of
    # something you did and it is the half that survives docket being deleted.
    applied = await assignment.apply_move(
        session,
        task,
        payload.event,
        delegate_id=payload.person_id if payload.event != "redirect" else None,
        participant_id=payload.person_id,
        note=payload.note,
        redirect_to=payload.person_id if payload.event == "redirect" else None,
    )
    await session.refresh(task)

    # Then the shared half, which another party can also read. Soft by design:
    # docket being down must not cost you the moment above.
    #
    # Only your own moves are mirrored. Wild-life speaks to docket as you, so
    # mirroring a deputy's or a worker's move would record it there as yours —
    # impersonation, which is the one thing delegation must not be. An agent
    # that works through docket makes its move there, with its own credential,
    # and the follower brings it here.
    entry, err = None, None
    if identity.role == "full":
        entry, err = await docket.record(
            task.id,
            payload.event,
            person_id=payload.person_id,
            label=task.title,
            terms=payload.terms,
            note=payload.note,
        )
        await assignment.link_docket_move(session, applied, entry, payload.event)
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
