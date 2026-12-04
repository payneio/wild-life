"""Scope-aware authorization for delegated workers.

Reads are global (handled by the middleware). *Writes* by a worker are limited to
work they own: a task they are assigned/responsible/accountable for, or any task in
an area or effort they lead or own (ownership cascades down the hierarchy).
The owner (``role='full'``) is never restricted here.
"""

import uuid
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.audit import ROLE_KEY
from wild_life.identity import Identity
from wild_life.hierarchy import efforts_in_area, efforts_under
from wild_life.models.core import Area, Effort
from wild_life.models.tasks import Task

# Fields a worker may change on a task they own — the "doing the work" surface.
# Notably excludes the RACI person fields and the scope (no reassigning
# or moving work out of scope) and owner-set fields like title/priority/due_date.
WORKER_TASK_FIELDS = frozenset(
    {
        "status",
        "description",
        "done_when",
        "estimated_minutes",
        "scheduled_date",
        "scheduled_time",
    }
)


@dataclass(frozen=True)
class OwnedScopes:
    area_ids: set[uuid.UUID]
    effort_ids: set[uuid.UUID]


async def directly_owned_scopes(
    session: AsyncSession, person_id: uuid.UUID
) -> OwnedScopes:
    """Areas and efforts the person leads or owns *directly* (no cascade).

    Used for the actionable-work queue (triage of unassigned work at its tightest
    scope), where a broader owner must not shadow a more-specific one.
    """
    area_ids = set(
        (
            await session.execute(
                select(Area.id).where(
                    (Area.accountable_owner_id == person_id)
                    | (Area.responsible_lead_id == person_id)
                )
            )
        ).scalars()
    )
    effort_ids = set(
        (
            await session.execute(
                select(Effort.id).where(
                    (Effort.accountable_owner_id == person_id)
                    | (Effort.responsible_lead_id == person_id)
                )
            )
        ).scalars()
    )
    return OwnedScopes(area_ids, effort_ids)


async def owned_scopes(session: AsyncSession, person_id: uuid.UUID) -> OwnedScopes:
    """Areas and efforts the person owns, cascaded downward (write authority).

    Down the whole tree, not two hops: owning an effort is owning what is
    beneath it at any depth, and owning an area is owning every effort in it.
    """
    direct = await directly_owned_scopes(session, person_id)
    effort_ids = set(direct.effort_ids)
    for area_id in direct.area_ids:
        effort_ids |= set((await session.execute(efforts_in_area(area_id))).scalars())
    for effort_id in direct.effort_ids:
        effort_ids |= set((await session.execute(efforts_under(effort_id))).scalars())
    return OwnedScopes(set(direct.area_ids), effort_ids)


def _task_in_scope(task: Task, person_id: uuid.UUID, scopes: OwnedScopes) -> bool:
    return (
        task.responsible_id == person_id
        or task.accountable_owner_id == person_id
        or _scope_owned(task.scope_type, task.scope_id, scopes)
    )


def _scope_owned(
    scope_type: str | None, scope_id: uuid.UUID | None, scopes: OwnedScopes
) -> bool:
    if scope_id is None:
        return False
    owned = {"area": scopes.area_ids, "effort": scopes.effort_ids}
    return scope_id in owned.get(scope_type or "", frozenset())


def _forbid(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, detail=detail)


async def assert_can_write_task(
    session: AsyncSession, task: Task, identity: Identity
) -> None:
    """Reject a worker mutating a task outside the scope they own."""
    if not identity.is_worker:
        return
    if identity.person_id is None:
        raise _forbid("Worker has no Person identity")
    scopes = await owned_scopes(session, identity.person_id)
    if not _task_in_scope(task, identity.person_id, scopes):
        raise _forbid("Task is outside your scope")


async def scope_task_create(
    session: AsyncSession, values: dict, identity: Identity
) -> dict:
    """For a worker: allow assigning within an owned scope, else force self-assign."""
    if not identity.is_worker:
        return values
    if identity.person_id is None:
        raise _forbid("Worker has no Person identity")
    scopes = await owned_scopes(session, identity.person_id)
    # Read off the folded scope pair — the caller has already turned `effort_id`
    # or `area_id` into it. This used to read the rung fields themselves, after
    # the fold had popped them, so no worker was ever inside an owned scope.
    in_owned_scope = _scope_owned(
        values.get("scope_type"), values.get("scope_id"), scopes
    )
    if not in_owned_scope or values.get("responsible_id") is None:
        # Outside an owned scope a worker may only create their own work; inside
        # one it may name someone, and naming no one means itself. Responsible is
        # never empty, and the work an agent writes down is the agent's to do —
        # left to the default it would land on the principal (`models.owners`).
        values["responsible_id"] = identity.person_id
    return values


def assert_worker_task_fields(values: dict, identity: Identity) -> None:
    """Reject a worker touching task fields outside the allowed 'doing-work' set."""
    if not identity.is_worker:
        return
    illegal = set(values) - WORKER_TASK_FIELDS
    if illegal:
        raise _forbid(f"Workers may not modify: {', '.join(sorted(illegal))}")


def assert_deputy_may_end(session: AsyncSession, kind: str, row: object, role: str) -> None:
    """A deputy finishes what can be checked, and nothing else.

    Ending a commitment as discharged is a judgement. A deputy may make it in
    the principal's name only when the commitment's *done when* was written for
    it to be checked against — then the judgement is the principal's own, made
    earlier (`domain.md` -> *Acting for the principal*). Letting a commitment go
    has no such criterion, so it stays the principal's. Checked here, at the one
    writer of endings, so no route — completing, dropping, a moment discharging
    a task, a course — can end something a deputy may not.
    """
    if session.info.get(ROLE_KEY) != "deputy":
        return
    if role != "discharges":
        raise _forbid(
            "Letting a commitment go is the principal's decision; deliver it to them"
        )
    if kind != "task" or not (getattr(row, "done_when", None) or "").strip():
        raise _forbid(
            "A deputy may finish only a task whose 'done when' says how to check "
            "it; deliver this one to the principal"
        )
