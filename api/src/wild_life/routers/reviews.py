"""Routes for reviews + the review dashboard (neglect/drift detection)."""

import uuid
from datetime import date, datetime, time, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life import regimen
from wild_life.attention import CADENCE_DAYS, Attention, scope_ref
from wild_life import docket
from wild_life.db.session import get_session
from wild_life.identity import Identity, current_identity
from wild_life.models.core import Effort
from wild_life.models.outcomes import Outcome, OutcomeEvaluation
from wild_life.models.health import Medication
from wild_life.models.protocols import Protocol
from wild_life.models.metrics import Metric, MetricEntry
from wild_life.models.routines import Routine, RoutineInstance
from wild_life.models.tasks import Task
from wild_life.routers.crud import crud_router
from wild_life.record_moments import record_finish
from wild_life.schemas.reviews import (
    ReviewCreate,
    ReviewDashboard,
    ReviewRead,
    ReviewUpdate,
)
from wild_life.models.reviews import Review

# Trailing window for medication-adherence review.
ADHERENCE_DAYS = 14


# How long a reading stays fresh, per MeasurementFrequency. An exact lookup, not
# a guess: the field is a closed enum, so an unknown value is a bug, not prose.
FREQUENCY_DAYS: dict[str, int] = {
    "daily": 1,
    "weekly": 7,
    "monthly": 30,
    "quarterly": 90,
    "yearly": 365,
}


router = APIRouter()

router.include_router(
    crud_router(
        prefix="/reviews",
        tag="reviews",
        model=Review,
        create_schema=ReviewCreate,
        read_schema=ReviewRead,
        update_schema=ReviewUpdate,
        on_write=lambda s, o: record_finish(s, "review", o),
        source_type="review",
        order_by=Review.created_at.desc(),
    )
)

STALE_DAYS = 14
# S17. Long enough that a task captured last week is not nagging, short enough
# that a fortnight of silence is still recent enough to act on.
UNTOUCHED_DAYS = 21

_TASK_OPEN = ("completed", "cancelled")
_DELEGATION_CLOSED = (
    "delivered",
    "accepted_as_complete",
    "declined",
    "reassigned",
    "cancelled",
)

# Distinct path (not /reviews/...) to avoid colliding with /reviews/{item_id}.
dashboard = APIRouter(tags=["reviews"])


async def _rows(session: AsyncSession, stmt: Any) -> list[Any]:
    return list((await session.execute(stmt)).scalars().all())


@dashboard.get(
    "/review-dashboard",
    operation_id="review_dashboard",
    response_model=ReviewDashboard,
)
async def review_dashboard(
    session: AsyncSession = Depends(get_session),
    identity: Identity = Depends(current_identity),
) -> dict:
    """Surface everything a periodic review should catch."""
    today = date.today()
    stale_before = today - timedelta(days=STALE_DAYS)

    def task_row(t: Task) -> dict:
        return {
            "id": str(t.id),
            "title": t.title,
            "status": t.status,
            "priority": t.priority,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            # The one scope it names, at whatever altitude — the reader wants
            # "where does this sit", and the rung is part of the answer.
            "scope_type": t.scope_type,
            "scope_id": str(t.scope_id) if t.scope_id else None,
        }

    def effort_row(p: Effort) -> dict:
        return {
            "id": str(p.id),
            "name": p.name,
            "status": p.status,
            "next_action": p.next_action,
            "last_activity_date": p.last_activity_date.isoformat()
            if p.last_activity_date
            else None,
            "accountable_owner_id": str(p.accountable_owner_id)
            if p.accountable_owner_id
            else None,
            # Where it sits, by name. Efforts nest, and a list of stalled ones
            # read "Gut motility", "OpenClaw" with nothing to say what each was
            # inside (S45). Resolved at return, once the tree is loaded.
            "within": within.get(p.parent_id or p.area_id),
        }

    # Overdue / due-today tasks (personal, open).
    overdue_tasks = await _rows(
        session,
        select(Task).where(
            Task.due_date < today,
            Task.status.notin_(_TASK_OPEN),
        ),
    )
    due_today = await _rows(
        session,
        select(Task).where(Task.due_date == today, Task.status.notin_(_TASK_OPEN)),
    )

    # S17's third case. Overdue is a commitment failing; an unexamined scope is
    # attention failing at the top; this is attention failing at the bottom — a
    # task captured and never returned to. `updated_at = created_at` is the test
    # because every edit bumps it, so equality means literally nothing has
    # happened to the row since the moment it was written.
    untouched_tasks = await _rows(
        session,
        select(Task)
        .where(
            Task.status.notin_(_TASK_OPEN),
            Task.updated_at == Task.created_at,
            Task.created_at < func.now() - timedelta(days=UNTOUCHED_DAYS),
        )
        .order_by(Task.created_at),
    )

    # Stale efforts: expected to be worked, and nothing has happened in them or
    # beneath them for a fortnight. `monitoring` is excluded by the status test —
    # an effort you hold without expecting work is not stale for being quiet.
    # Compared as an instant, at the start of the local day: the date is taken in
    # this process's zone (`models.core`), and the database's is UTC.
    stale_from = datetime.combine(stale_before, time.min).astimezone()
    stale_efforts = await _rows(
        session,
        select(Effort).where(
            Effort.status == "active",
            (Effort.last_activity_at.is_(None))
            | (Effort.last_activity_at < stale_from),
        ),
    )
    # GTD's Weekly Review check: an active effort with no next action is
    # stalled. `Effort.next_action` is derived over the subtree (see
    # `models.core`), so null here means nothing at or beneath it is *available*
    # — not that a text field was left blank. Under the column this reported 12
    # of 25 open projects while 14 had no task at all: it caught the wrong ones
    # in both directions, because prose could assert an action that did not
    # exist and its absence could deny one that did.
    #
    # This also absorbs what `inactive_programs` reported — an active program
    # with no active project — because the two were one finding at two depths:
    # nothing you could pick up. Reading the subtree asks it once.
    stalled_efforts = await _rows(
        session,
        select(Effort).where(
            Effort.status == "active",
            Effort.next_action.is_(None),
        ),
    )
    unclear_ownership = await _rows(
        session,
        select(Effort).where(
            Effort.status.in_(("active", "waiting")),
            Effort.accountable_owner_id.is_(None),
        ),
    )

    # Attention failure, not inactivity. This block used to list areas with no
    # open projects or tasks — which is a report about *work*, and the case it
    # could never surface is the one that matters: an area busy with work you
    # have not looked at in three months. A1 says a scope unexamined past its
    # cadence has failed, at every altitude, so every scope is asked the same
    # question and the answer says how many days late.
    att = await Attention.load(session)
    unexamined_scopes = [
        {
            "id": str(obj.id),
            "name": obj.name,
            "type": kind,
            "review_frequency": att.cadence(scope_ref(kind, obj.id)),
            "days_overdue": late,
        }
        for kind, rows in (
            ("area", att.areas),
            ("effort", att.efforts),
        )
        for obj in rows
        if (late := att.overdue_by(scope_ref(kind, obj.id), today)) is not None
    ]
    unexamined_scopes.sort(key=lambda r: -r["days_overdue"])
    within = {e.id: e.name for e in att.efforts} | {a.id: a.name for a in att.areas}

    # A3 and A1 are the same act: looking at a scope is when its standing claims
    # get a truth value. A *standard* is never completed, so what it needs is not
    # a deadline but a prompt — these are the claims whose last judgement is older
    # than the cadence of the scope they hang on, which is exactly the set a
    # review should walk. A metric-bound claim is excluded: the instrument
    # answers for it, and asking a person to re-judge what a number already says
    # is how a review becomes a chore nobody does.
    latest_eval = {
        oid: when
        for oid, when in (
            await session.execute(
                select(
                    OutcomeEvaluation.outcome_id,
                    func.max(OutcomeEvaluation.evaluated_at),
                ).group_by(OutcomeEvaluation.outcome_id)
            )
        ).all()
    }
    all_outcomes = list((await session.execute(select(Outcome))).scalars().all())
    claims_awaiting_evaluation = []
    for o in all_outcomes:
        if o.kind != "standard" or o.metric_id is not None:
            continue
        cadence = att.cadence(scope_ref(o.entity_type, o.entity_id))
        days = CADENCE_DAYS.get(cadence or "")
        if not days:
            continue  # inert — reported separately, not asked about
        last = latest_eval.get(o.id)
        stale = last is None or (today - last.date()).days > days
        if stale:
            claims_awaiting_evaluation.append(
                {
                    "id": str(o.id),
                    "name": o.statement,
                    "type": o.entity_type,
                    "last_evaluated": last.date().isoformat() if last else None,
                    "review_frequency": cadence,
                }
            )

    # A11: a claim with neither a metric nor a review cadence on its scope is
    # inert — nothing in the system can ever change its truth value. Permitted,
    # because a claim you cannot yet measure is still worth capturing, but
    # reported rather than carried silently among claims that mean something.
    inert_objectives = [
        {"id": str(o.id), "name": o.statement, "type": o.entity_type}
        for o in (await session.execute(select(Outcome))).scalars().all()
        if o.metric_id is None
        and att.cadence(scope_ref(o.entity_type, o.entity_id)) is None
    ]

    # What is owed between people. One query now, because there is one loop:
    # a delegated outcome, an assigned task and a question all sit in the same
    # register (`docket/docs/assignment.md`). Three tables said this before and
    # disagreed with each other.
    #
    # Docket is external, so a failure here must not take the review down with
    # it -- but it must be *visible*, because a review that quietly omits what
    # you owe is worse than one that says it could not ask.
    party = docket.owner_party()
    mine: list[dict] = []
    docket_reachable = True
    if docket.enabled() and party:
        try:
            mine = await docket.entries_for(party)
        except Exception:
            docket_reachable = False

    def _entry_row(e: dict) -> dict:
        return {
            "id": e["id"],
            "subject": e.get("subject"),
            "subject_label": e.get("subject_label"),
            "state": e.get("state"),
            "terms": e.get("terms"),
            "requester": e.get("requester"),
            "delegate": e.get("delegate"),
            "expected_by": e.get("expected_by"),
            "quiet_for_seconds": e.get("quiet_for_seconds"),
        }

    awaiting_me = [_entry_row(e) for e in mine if e.get("delegate") == party]
    awaiting_them = [_entry_row(e) for e in mine if e.get("requester") == party]
    overdue_entries = [
        r
        for r in awaiting_them
        if r["expected_by"] and r["expected_by"] < today.isoformat()
    ]
    # A week of nothing is the failure S21 names, and it is only a failure if
    # something counts it.
    quiet_entries = [
        r for r in awaiting_them if (r["quiet_for_seconds"] or 0) > 7 * 86_400
    ]

    # --- cross-status drift (inconsistency reconciliation queue) -----------
    # Tasks somebody is blocked on. Read off the register rather than a
    # separate table: an open entry naming a task *is* the blockage.
    blocked_task_ids = {
        e["subject"].removeprefix("wild-life:task:")
        for e in mine
        if (e.get("subject") or "").startswith("wild-life:task:")
    }
    # Tasks marked 'waiting' with nothing in the register explaining the block.
    waiting_no_blocker = [
        t
        for t in await _rows(session, select(Task).where(Task.status == "waiting"))
        if t.id not in blocked_task_ids
    ]
    # Work somebody is holding with nobody on the hook for it. There is no
    # `delegated` status any more -- being held is a fact about the conversation
    # -- so this reads off the register: an open entry whose subject names a task
    # that has neither a responsible nor an accountable person.
    held_task_ids = {
        e["subject"].removeprefix("wild-life:task:")
        for e in mine
        if (e.get("subject") or "").startswith("wild-life:task:")
    }
    delegated_no_owner = (
        await _rows(
            session,
            select(Task).where(
                Task.id.in_([uuid.UUID(t) for t in held_task_ids]),
                Task.responsible_id.is_(None),
                Task.accountable_owner_id.is_(None),
            ),
        )
        if held_task_ids
        else []
    )
    # Finished efforts that still have open tasks directly in them. Directly,
    # not beneath: a completed parent may hold a child that is rightly still
    # going, and that child answers for its own tasks.
    open_task_effort_ids = {
        eid
        for (eid,) in (
            await session.execute(
                select(Task.scope_id).where(
                    Task.status.notin_(_TASK_OPEN), Task.scope_type == "effort"
                )
            )
        ).all()
    }
    completed_with_open_tasks = [
        p
        for p in await _rows(
            session, select(Effort).where(Effort.status == "completed")
        )
        if p.id in open_task_effort_ids
    ]

    # --- health / outcomes / metrics neglect + drift ------------------------
    # A live clinical effort with nothing running for it. Conditions are efforts
    # now, so this reads "a diagnosis you are carrying with no protocol in flight" —
    # the same signal, expressed against the merged object, at any depth.
    active_protocol_effort_ids = {
        pid
        for (pid,) in (
            await session.execute(
                select(Protocol.effort_id).where(
                    Protocol.paused.is_(False),
                    Protocol.effort_id.isnot(None),
                    or_(Protocol.start_date.is_(None), Protocol.start_date <= today),
                    or_(Protocol.end_date.is_(None), Protocol.end_date >= today),
                )
            )
        ).all()
    }
    conditions_without_protocol = [
        {"id": str(p.id), "name": p.name, "status": p.status}
        for p in await _rows(
            session,
            select(Effort).where(
                Effort.category.isnot(None),
                Effort.status.in_(("active", "monitoring")),
            ),
        )
        if p.id not in active_protocol_effort_ids
    ]

    # Metrics overdue for a reading (measurement_frequency vs latest entry).
    metrics_overdue = []
    for m in await _rows(
        session,
        select(Metric).where(
            Metric.measurement_frequency.isnot(None),
            # A derived metric reads itself; there is nobody to nag.
            Metric.source == "manual",
        ),
    ):
        interval = FREQUENCY_DAYS.get(m.measurement_frequency or "")
        if interval is None:
            continue
        latest = await session.scalar(
            select(func.max(MetricEntry.recorded_at)).where(
                MetricEntry.metric_id == m.id
            )
        )
        # `recorded_at` comes back in UTC; `today` is local. Compare like for
        # like, or an evening reading reads as next-day and stays "fresh" a day
        # too long.
        latest_day = latest.astimezone().date() if latest else None
        if latest_day is None or latest_day < today - timedelta(days=interval):
            metrics_overdue.append(
                {
                    "id": str(m.id),
                    "name": m.name,
                    "measurement_frequency": m.measurement_frequency,
                    "latest_entry": latest.isoformat() if latest else None,
                }
            )

    # Targets past their date without having been achieved. Standards have no
    # date to be past, and a deliverable's date lives on the work, not the claim.
    outcomes_overdue = [
        {
            "id": str(o.id),
            "name": o.statement,
            "status": o.status,
            "target_date": o.by_when.isoformat() if o.by_when else None,
        }
        for o in await _rows(
            session,
            select(Outcome).where(
                Outcome.kind == "target",
                Outcome.by_when < today,
                Outcome.status != "achieved",
            ),
        )
    ]

    # Low medication adherence over the trailing window (done vs expected doses).
    adh_start = today - timedelta(days=ADHERENCE_DAYS)
    low_adherence = []
    for r in await _rows(
        session,
        select(Routine).where(Routine.medication_id.isnot(None)),
    ):
        med = await session.get(Medication, r.medication_id)
        proto = await session.get(Protocol, r.protocol_id)
        # Only judge adherence for a med whose protocol is currently live.
        if med is None or proto is None or proto.paused:
            continue
        if not (
            (proto.start_date is None or proto.start_date <= today)
            and (proto.end_date is None or proto.end_date >= today)
        ):
            continue
        anchor = proto.start_date or r.created_at.date()
        expected = regimen.expected_days(r, anchor, max(adh_start, anchor), today)
        # S27: a day you decided to skip is not a day you failed to take. It
        # leaves the denominator rather than counting against you — the whole
        # reason a skip is recorded at all. Silence still counts, which is the
        # distinction being drawn.
        skipped = (
            await session.scalar(
                select(func.count(func.distinct(RoutineInstance.scheduled_date))).where(
                    RoutineInstance.routine_id == r.id,
                    RoutineInstance.status == "skipped",
                    RoutineInstance.scheduled_date >= adh_start,
                    RoutineInstance.scheduled_date <= today,
                )
            )
        ) or 0
        expected = max(0, expected - int(skipped))
        if expected < 4:
            continue
        done = (
            await session.scalar(
                select(func.count(func.distinct(RoutineInstance.scheduled_date))).where(
                    RoutineInstance.routine_id == r.id,
                    RoutineInstance.status == "done",
                    RoutineInstance.scheduled_date >= adh_start,
                    RoutineInstance.scheduled_date <= today,
                )
            )
        ) or 0
        if done < expected * 0.6:
            low_adherence.append(
                {
                    "id": str(r.id),
                    "medication_id": str(r.medication_id),
                    "label": med.name,
                    "done": int(done),
                    "expected": expected,
                }
            )

    # No inbox counts. An occasion nobody has filed owes you nothing — it is on
    # the calendar and on the timeline already, and saying what it concerns is
    # enrichment rather than a debt. Counting it made a 1,278-item queue out of
    # optional work, which is the kind of number you learn to ignore.
    return {
        "generated_for": today.isoformat(),
        "conditions_without_protocol": conditions_without_protocol,
        "metrics_overdue": metrics_overdue,
        "outcomes_overdue": outcomes_overdue,
        "low_adherence": low_adherence,
        "overdue_tasks": [task_row(t) for t in overdue_tasks],
        "due_today": [task_row(t) for t in due_today],
        "untouched_tasks": [task_row(t) for t in untouched_tasks],
        "stale_efforts": [effort_row(p) for p in stale_efforts],
        "stalled_efforts": [effort_row(p) for p in stalled_efforts],
        "unclear_ownership": [effort_row(p) for p in unclear_ownership],
        "unexamined_scopes": unexamined_scopes,
        "inert_objectives": inert_objectives,
        "claims_awaiting_evaluation": claims_awaiting_evaluation,
        "docket_reachable": docket_reachable,
        "awaiting_me": awaiting_me,
        "awaiting_them": awaiting_them,
        "overdue_entries": overdue_entries,
        "quiet_entries": quiet_entries,
        "waiting_without_blocker": [task_row(t) for t in waiting_no_blocker],
        "delegated_without_owner": [task_row(t) for t in delegated_no_owner],
        "completed_with_open_tasks": [effort_row(p) for p in completed_with_open_tasks],
    }


router.include_router(dashboard)
