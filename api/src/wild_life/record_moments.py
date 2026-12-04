"""Recording each act's moment inline, as the act happens.

The inversion moved *reading* onto moments and left *writing* where it was: a
dose landed in `routine_instances` and became a moment only when the five-minute
tick ran. So the timeline and every record's Log lagged reality for most of what
you do in the app — you logged a dose, opened the medication, and it was not
there yet, with nothing on screen to say why.

This module is the other half. Each function records the moment for one act, in
the same transaction as the row the act wrote, so there is no window in which the
two disagree.

**Idempotent on `source_ref`, which is what makes the cut-over safe.** The
backfill names every derived moment after the row it came from
(`task:<id>:completion`), and `uq_moments_source_ref` enforces one row per name.
Writing inline under the same name means the tick upserts onto what is already
there instead of duplicating it — so the mirror and these calls can run at the
same time, and surfaces can move over one at a time rather than on a flag day.

The mapping rules are the backfill's, deliberately: two writers that disagree
about what a dose becomes would be worse than the lag this removes.
`tests/test_record_moments.py` pins them against it.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable

from sqlalchemy import delete, func, literal_column, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.days import day_span
from wild_life.authz import assert_deputy_may_end
from wild_life.db.audit import actor_of
from wild_life.models.history import ChangeLog
from wild_life.models.intentions import ENDING_ROLES, IntentionMoment
from wild_life.models.moments import Moment, MomentDose, MomentLink, MomentReading
from wild_life.models.pauses import Pause
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine
from wild_life.models.tasks import Task

Edge = tuple[str, str, uuid.UUID]


def instant(d: date | datetime | None) -> datetime | None:
    """A datetime as an instant; a bare date is not one, so it has none.

    A date used to become noon UTC here, so that readers west of Greenwich
    would not slide it to the day before. It was a workaround for storing a day
    as an instant at all, and it was one of four conventions for doing so. A
    date is now stored as a date — :func:`day_of` — see `wild_life/days.py`.
    """
    if d is None or not isinstance(d, datetime):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def day_of(d: date | datetime | None) -> date | None:
    """A bare date as the day it names; an instant is not a day, so none."""
    if d is None or isinstance(d, datetime):
        return None
    return d


async def _log_moment(
    session: AsyncSession,
    action: str,
    moment_id: uuid.UUID,
    label: str | None,
    changes: dict[str, Any] | None = None,
) -> None:
    """Write the `change_log` row the ORM listener cannot see.

    `db/audit.py` hooks `Session.before_flush`, so it observes the unit of work
    and nothing else — its own docstring says a Core statement "never reaches
    this listener at all". Every writer in this module is Core, by design: the
    upsert is what makes a derived moment idempotent against its source row. The
    consequence was that **every** dose, completion, measurement and visit was
    written silently: no `change_log` row, so no `pg_notify`, so no SSE, so a
    second screen never learned (S42) and the history feed never contained one
    (S40). ~80% of recent moment writes went this way.

    Written here rather than as a database trigger deliberately. A trigger cannot
    be forgotten, but it also fires on backfills and migrations — `LocationPing`
    is already exempted from auditing for exactly that volume reason — and it
    would put the mechanism somewhere no reader of this module would find it.
    What stops the *next* Core writer forgetting is the check in
    `tests/test_moment_invariants.py`, which enumerates the `source_ref` prefixes
    present in the database rather than a hand-written list of writers.
    """
    await session.execute(
        insert(ChangeLog).values(
            entity_type="moments",
            entity_id=moment_id,
            entity_label=label,
            action=action,
            changes=changes or {},
            actor_token_id=actor_of(session),
        )
    )


async def upsert_moment(
    session: AsyncSession,
    source_ref: str,
    *,
    kind: str,
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
    start_day: date | None = None,
    end_day: date | None = None,
    title: str | None = None,
    body: str = "",
    source: str = "authored",
) -> uuid.UUID:
    """Upsert the moment named by `source_ref`, returning its id.

    No `changed_at` guard here, unlike the backfill's. That guard exists because
    a *mirror* replaying old rows could revert an edit made since; a writer
    running inside the act's own transaction is never stale by construction.
    """
    values: dict[str, Any] = {
        "kind": kind,
        "started_at": started_at,
        "ended_at": ended_at,
        # The one stored form of a span, which the table's CHECK insists on.
        **dict(zip(("start_day", "end_day"), day_span(start_day, end_day))),
        "title": title,
        "body": body,
        "source": source,
        "source_ref": source_ref,
    }
    # Who wrote it is set once, by the insert: re-recording the same act does
    # not change whose act it was.
    ins = insert(Moment).values(**values, actor_token_id=actor_of(session))
    changed = [k for k in values if k != "source_ref"]
    stmt = (
        ins.on_conflict_do_update(
            index_elements=[Moment.source_ref],
            set_={k: v for k, v in values.items() if k != "source_ref"},
            # Only when something differs. A re-derivation that reproduces what
            # is there — the visit replay does, for every visit, every time — is
            # not a change, and writing it as one put a "moment updated" in the
            # history for each, which is how test runs and nightly rebuilds
            # filled `/history` (2026-10-02).
            where=or_(
                *[getattr(Moment, k).is_distinct_from(ins.excluded[k]) for k in changed]
            ),
        )
        # `xmax = 0` is true only for a row this statement inserted; on the
        # conflict path it carries the updating transaction's id. That is what
        # lets one statement say which of the two happened, so the history feed
        # can distinguish a dose being recorded from one being corrected.
        .returning(Moment.id, literal_column("xmax = 0").label("inserted"))
    )
    row = (await session.execute(stmt)).one_or_none()
    if row is None:
        # Unchanged: the conflict path declined to update, so nothing returned.
        return (
            await session.execute(
                select(Moment.id).where(Moment.source_ref == source_ref)
            )
        ).scalar_one()
    mid, inserted = row
    await _log_moment(
        session,
        "insert" if inserted else "update",
        mid,
        title,
        {"kind": kind, "source_ref": source_ref},
    )
    return mid


async def set_links(
    session: AsyncSession, moment_id: uuid.UUID, edges: Iterable[Edge]
) -> list[uuid.UUID]:
    """Replace a moment's links, returning the new link ids in order.

    Wholesale replacement rather than a merge, for the reason the backfill gives:
    a partial update leaves edges from a previous shape of the row behind, and an
    edge nobody can account for is worse than one rewritten needlessly.
    """
    await session.execute(delete(MomentLink).where(MomentLink.moment_id == moment_id))
    ids: list[uuid.UUID] = []
    for role, entity_type, entity_id in edges:
        if entity_id is None:
            continue
        got = await session.execute(
            insert(MomentLink)
            .values(
                moment_id=moment_id,
                role=role,
                entity_type=entity_type,
                entity_id=entity_id,
            )
            .on_conflict_do_update(
                constraint="uq_moment_links_edge", set_={"role": role}
            )
            .returning(MomentLink.id)
        )
        ids.append(got.scalar_one())
    return ids


async def forget(session: AsyncSession, *source_refs: str) -> None:
    """Drop the moments named by these refs.

    Deleting the row an act was derived from should take its moment with it;
    otherwise the timeline keeps asserting something that no longer happened.
    """
    if not source_refs:
        return
    doomed = (
        await session.execute(
            select(Moment.id, Moment.title, Moment.kind).where(
                Moment.source_ref.in_(source_refs)
            )
        )
    ).all()
    await session.execute(delete(Moment).where(Moment.source_ref.in_(source_refs)))
    # After the delete, so a failed delete cannot announce itself. Un-checking a
    # mis-tapped dose used to leave the other screen asserting it indefinitely.
    for mid, title, kind in doomed:
        await _log_moment(session, "delete", mid, title, {"kind": kind})


async def link_intention(
    session: AsyncSession,
    *,
    intention_type: str,
    intention_id: uuid.UUID,
    moment_id: uuid.UUID,
    role: str,
) -> None:
    """Record that a moment discharged or generated an intention (A4).

    Idempotent on the edge, so recording the same act twice corrects nothing and
    duplicates nothing — the same property `source_ref` gives the moment itself.
    """
    await session.execute(
        insert(IntentionMoment)
        .values(
            intention_type=intention_type,
            intention_id=intention_id,
            moment_id=moment_id,
            role=role,
        )
        .on_conflict_do_nothing(constraint="uq_intention_moment_edge")
    )


async def unlink_intention(
    session: AsyncSession, *, intention_type: str, intention_id: uuid.UUID, role: str
) -> None:
    """Drop the edges of one role for an intention.

    Reopening a task retracts its discharge as surely as it deletes the
    completion moment: an intention that is open again was not met by anything.
    """
    await session.execute(
        delete(IntentionMoment).where(
            IntentionMoment.intention_type == intention_type,
            IntentionMoment.intention_id == intention_id,
            IntentionMoment.role == role,
        )
    )


# --- one function per act ---------------------------------------------------


async def end_task(
    session: AsyncSession,
    task: Any,
    role: str,
    *,
    at: datetime | None = None,
    by: uuid.UUID | None = None,
    why: str | None = None,
) -> None:
    """End a task by an act (`end_intention`)."""
    await end_intention(session, "task", task, role, at=at, by=by, why=why)


async def reopen_task(
    session: AsyncSession, task: Any, *, announce: bool = True
) -> None:
    """Make a task open again (`reopen_intention`)."""
    await reopen_intention(session, "task", task, announce=announce)


# The intentions that end by an act: their table, for the announcement, and the
# attribute that names them. A task and a course end the same way — the domain
# says so, and one writer means they cannot drift (`api/docs/domain.md` →
# Endings are acts).
_ENDABLE: dict[str, tuple[Any, str]] = {
    "task": (Task, "title"),
    "protocol": (Protocol, "name"),
}


async def end_intention(
    session: AsyncSession,
    kind: str,
    row: Any,
    role: str,
    *,
    at: datetime | None = None,
    by: uuid.UUID | None = None,
    why: str | None = None,
) -> None:
    """End a commitment — a task or a course — by an act: the one writer of how
    it ended.

    `role` is what the act did to it: `discharges`, `abandons` or `voids`
    (`models.intentions.ENDING_ROLES`). With `by`, an act that already happened
    is the ending — the Saturday errand that met three commitments (S14) — and
    nothing new is written but the edge. Without it, ending is an act of its
    own: a `completion` when it was done, a `withdrawal` when it was let go,
    with `why` as the withdrawal's words.

    Any previous ending goes first. A task finished and then dropped has one
    answer to "how did this end" — the latest — and the unique index on the edge
    would refuse a second.
    """
    assert_deputy_may_end(session, kind, row, role)
    _, label = _ENDABLE[kind]
    was = getattr(row, "ending", None)
    await reopen_intention(session, kind, row, announce=False)
    if by is None:
        act = "completion" if role == "discharges" else "withdrawal"
        by = await upsert_moment(
            session,
            f"{kind}:{row.id}:{act}",
            kind=act,
            started_at=at or datetime.now(timezone.utc),
            title=getattr(row, label),
            body=why or "",
        )
        await set_links(session, by, [("subject", kind, row.id)])
    await link_intention(
        session, intention_type=kind, intention_id=row.id, moment_id=by, role=role
    )
    await _announce_ending(session, kind, row, was, ENDING_ROLES[role])


async def reopen_intention(
    session: AsyncSession, kind: str, row: Any, *, announce: bool = True
) -> None:
    """Make a task or a course open again: no act ended it.

    The edge goes, and so does the moment if it was the task's own — a
    completion asserting a finish that was undone would be a lie on the
    timeline. An act that ended it from outside, the errand, stays: it still
    happened, it just no longer finished this.
    """
    await session.execute(
        delete(IntentionMoment).where(
            IntentionMoment.intention_type == kind,
            IntentionMoment.intention_id == row.id,
            IntentionMoment.role.in_(ENDING_ROLES),
        )
    )
    await forget(session, f"{kind}:{row.id}:completion", f"{kind}:{row.id}:withdrawal")
    if announce and getattr(row, "ending", None) is not None:
        await _announce_ending(session, kind, row, row.ending, None)


async def _announce_ending(
    session: AsyncSession, kind: str, row: Any, was: str | None, now: str | None
) -> None:
    """Say on the task that it ended, or opened again.

    The ending is an edge and a moment, written in Core, so the task's own row
    never changes and nothing the ORM listener sees says so. Without this, a
    second screen would not learn the task ended (S42), the history would show
    a moment and not the task (S40), and an effort's last activity — which
    counts `tasks.updated_at` — would not count finishing work in it (S49).
    """
    model, label = _ENDABLE[kind]
    await session.execute(
        update(model.__table__).where(model.id == row.id).values(updated_at=func.now())
    )
    await session.execute(
        insert(ChangeLog).values(
            entity_type=model.__tablename__,
            entity_id=row.id,
            entity_label=(getattr(row, label) or "")[:140] or None,
            action="update",
            changes={"ending": {"old": was, "new": now}},
        )
    )


async def record_routine_instance(
    session: AsyncSession, inst: Any, routine: Any
) -> None:
    """A logged protocol step: a dose if it names a medication, else an activity.

    The medication may be on the instance or on the rule it fulfils, and only the
    first was counted once before — hence reading both.

    Only a *taken* step is a moment. A pending one is the rule's projection, which
    the calendar already computes and never stores; a skipped one is a decision,
    recorded on the instance as its status and its reason. Both were moments once,
    placed by a window that stood in for the occurrence they lacked — and a moment
    that never happened, sitting on the timeline of things that did, is the
    confusion the windows were removed to end.
    """
    if inst.status != "done" and inst.completed_at is None:
        await forget(session, f"routine_instance:{inst.id}")
        return
    med = inst.medication_id or (routine.medication_id if routine else None)
    kind = "dose" if med else "activity"
    mid = await upsert_moment(
        session,
        f"routine_instance:{inst.id}",
        kind=kind,
        # Taken at a time, or — checked off afterwards with none given — on its
        # day (`days.py`).
        started_at=inst.completed_at,
        start_day=inst.scheduled_date if inst.completed_at is None else None,
        title=routine.name if routine else None,
    )
    edges: list[Edge] = []
    if med:
        edges.append(("subject", "medication", med))
    elif inst.routine_id:
        edges.append(("subject", "routine", inst.routine_id))
    link_ids = await set_links(session, mid, edges)

    if med and link_ids:
        # The amount belongs to the *pairing*, not the moment: one act can take
        # two medications, and each has its own dose.
        await session.execute(
            insert(MomentDose)
            .values(link_id=link_ids[0], amount=inst.amount, unit=inst.unit)
            .on_conflict_do_update(
                index_elements=[MomentDose.link_id],
                set_={"amount": inst.amount, "unit": inst.unit},
            )
        )


async def record_reading(
    session: AsyncSession,
    *,
    reading_id: uuid.UUID,
    recorded_at: datetime,
    context: str | None,
    values: list[tuple[uuid.UUID, float]],
) -> uuid.UUID:
    """One act of measuring: one moment, N metrics, N values.

    A panel is a single occasion with five results, not five occasions, which is
    why the value keys on the link. `values` is `(metric_id, value)` in the order
    the form asked, and the links are rewritten wholesale — so correcting one
    number in a panel cannot silently drop the other four.
    """
    mid = await upsert_moment(
        session,
        f"group_reading:{reading_id}",
        kind="measurement",
        started_at=recorded_at,
        body=context or "",
    )
    edges: list[Edge] = [("subject", "metric", metric_id) for metric_id, _ in values]
    link_ids = await set_links(session, mid, edges)
    for link_id, (_, value) in zip(link_ids, values):
        await session.execute(
            insert(MomentReading)
            .values(link_id=link_id, value=value)
            .on_conflict_do_update(
                index_elements=[MomentReading.link_id], set_={"value": value}
            )
        )
    return mid


async def record_metric_entry(session: AsyncSession, entry: Any) -> None:
    """A standalone entry is its own act; one inside a panel belongs to it.

    An entry with a `group_reading_id` is recorded by :func:`record_reading` for
    the whole panel, so recording it again here would make a second moment for a
    value that already has one.
    """
    if getattr(entry, "group_reading_id", None) is not None:
        return
    mid = await upsert_moment(
        session,
        f"metric_entry:{entry.id}",
        kind="measurement",
        started_at=instant(entry.recorded_at),
        body=getattr(entry, "context", None) or "",
    )
    link_ids = await set_links(session, mid, [("subject", "metric", entry.metric_id)])
    if link_ids:
        await session.execute(
            insert(MomentReading)
            .values(link_id=link_ids[0], value=entry.value)
            .on_conflict_do_update(
                index_elements=[MomentReading.link_id], set_={"value": entry.value}
            )
        )


# The remaining names for "the moment this finished". Each is a
# date column on a standing thing; the act is what the column means, not what
# the table is called.
FINISHES: dict[str, tuple[str, str, str]] = {
    # entity_type: (date attribute, label attribute, kind)
    "outcome": ("satisfied_at", "statement", "completion"),
    "review": ("completed_at", "review_type", "completion"),
    "allergy": ("noted_on", "substance", "observation"),
}


async def record_finish(session: AsyncSession, entity_type: str, row: Any) -> None:
    """The completion/decision moment for a standing thing's date column."""
    spec = FINISHES.get(entity_type)
    if spec is None:
        return
    attr, label_attr, kind = spec
    when = getattr(row, attr, None)
    ref = f"{entity_type}:{row.id}:{kind}"
    if when is None:
        await forget(session, ref)
        if entity_type == "outcome":
            await unlink_intention(
                session,
                intention_type="outcome",
                intention_id=row.id,
                role="discharges",
            )
        return
    label = getattr(row, label_attr, None)
    mid = await upsert_moment(
        session,
        ref,
        kind=kind,
        started_at=instant(when),
        start_day=day_of(when),
        title=str(label)[:200] if label else None,
    )
    await set_links(session, mid, [("subject", entity_type, row.id)])
    # An outcome is the other species of intention, so its satisfaction is a
    # discharge like a task's. The remaining finish-bearing rows are not
    # intentions and get a moment without an edge.
    if entity_type == "outcome":
        await link_intention(
            session,
            intention_type="outcome",
            intention_id=row.id,
            moment_id=mid,
            role="discharges",
        )


async def record_visit(session: AsyncSession, visit: Any) -> None:
    """A stretch of time inside a place, as the geofence saw it."""
    mid = await upsert_moment(
        session,
        f"location_visit:{visit.id}",
        kind="visit",
        started_at=visit.entered_at,
        ended_at=visit.exited_at,
        source="derived",
    )
    await set_links(session, mid, [("place", "location", visit.location_id)])


async def forget_for(
    session: AsyncSession, entity_type: str, row_id: uuid.UUID
) -> None:
    """Every moment derived from a row that is being deleted."""
    refs = [
        f"task:{row_id}:completion",
        f"task:{row_id}:work",
        f"routine_instance:{row_id}",
        f"metric_entry:{row_id}",
        f"group_reading:{row_id}",
        f"location_visit:{row_id}",
        f"pause:{row_id}",
    ]
    spec = FINISHES.get(entity_type)
    if spec is not None:
        refs.append(f"{entity_type}:{row_id}:{spec[2]}")
    await forget(session, *refs)


async def moment_for(session: AsyncSession, source_ref: str) -> Moment | None:
    """The moment a given row produced, if it has one. For tests and triage."""
    return (
        await session.execute(select(Moment).where(Moment.source_ref == source_ref))
    ).scalar_one_or_none()


_PAUSED = {"effort_id": "effort", "protocol_id": "protocol", "routine_id": "routine"}


async def record_pause(session: AsyncSession, pause: Any) -> None:
    """A pause is a decision that happened, so it is on the timeline — of the
    thing paused, spanning the days it covered, with its reason as its words.

    S9 asks that a year later a stop you declared can be told from a lapse, from
    the effort. The span on `pauses` already says so to the evaluator; this says
    it where you read the effort's history. Derived, never authored: rewritten
    from the row on every write, so resuming moves its end, and forgotten when
    the row goes (`forget_for`).
    """
    scope, entity_type = next(
        (col, t) for col, t in _PAUSED.items() if getattr(pause, col) is not None
    )
    mid = await upsert_moment(
        session,
        f"pause:{pause.id}",
        kind="pause",
        # The days it covers; `ends_on` is inclusive, a moment's end is not.
        start_day=pause.starts_on,
        end_day=pause.ends_on + timedelta(days=1) if pause.ends_on else None,
        # Untitled: the subject is what was paused, and the reason is its words
        # — a title would restate the kind (`describeMoment` says "Paused X").
        body=pause.reason or "",
    )
    await set_links(session, mid, [("subject", entity_type, getattr(pause, scope))])


async def forget_pauses_of(
    session: AsyncSession, scope: str, row_id: uuid.UUID
) -> None:
    """The pause moments of a scope being deleted — and, for a protocol, of its
    steps. The database cascades the spans away without any Python running, so
    their moments would outlive what they were about. Delete is for a record
    that should never have existed; a pause of one did not happen either."""
    column = {"effort": Pause.effort_id, "protocol": Pause.protocol_id}.get(
        scope, Pause.routine_id
    )
    clause = column == row_id
    if scope == "protocol":
        clause = clause | Pause.routine_id.in_(
            select(Routine.id).where(Routine.protocol_id == row_id)
        )
    ids = (await session.execute(select(Pause.id).where(clause))).scalars().all()
    await forget(session, *(f"pause:{i}" for i in ids))
