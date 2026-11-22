"""The calendar's read path: one query for everything in a window.

**Expansion moved to the server, and that is the substance of it.** The browser
used to hold an RRULE library and expand 74 series itself, which meant the only
component that knew when a recurring meeting actually happened was the calendar
page — nothing else could ask, and a person's timeline or a program's history saw
one row where there were fifty-two.

Three sources reach one shape here, and a client should not have to know which
produced a given row:

1. **A plain moment.** One occurrence, itself.
2. **A moment carrying a wire rule we could not translate** — YEARLY,
   MONTHLY-by-weekday, COUNT. Expanded from the verbatim RRULE on its calendar
   record, which is decision 8's "materialised as the occurrences we were given".
3. **A rule of our own**, projected forward as wall times in its own zone
   (`rules.project`). Occurrences nothing has happened to are *not rows* — they
   are computed here and never stored (decision 10).

Where 3 has been touched, the stored moment wins: a moved occurrence carries
``rule_id`` and the ``occurrence_at`` slot it stands for, so it replaces the
projection at that slot rather than doubling it. A withdrawn one replaces it with
nothing. That pairing is what iCal needs ``RECURRENCE-ID`` and ``EXDATE`` for.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Literal
from sqlalchemy import ColumnElement, and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import get_session
from wild_life.days import last_day, local_day, local_midnight
from wild_life.models.moments import (
    CalendarRecord,
    Moment,
    MomentLink,
    begins_by,
    reaches,
)
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine, RuleLink
from wild_life.recurrence import expand
from wild_life.rules import dormancy, project
from wild_life.routers.moments import _reconcile_links as reconcile_links
from wild_life.routers.moments import one_precision
from wild_life.schemas.common import MomentKind
from wild_life.occasions import my_addresses, received, record_read
from wild_life.schemas.moments import MomentLinkRef, Occurrence

router = APIRouter(tags=["calendar"])

# A window has to be bounded or a YEARLY rule expands forever. Generous enough
# that no view asks for more, small enough that nothing runs away.
MAX_WINDOW = timedelta(days=800)


async def _links_for(
    session: AsyncSession, ids: list[UUID]
) -> dict[UUID, list[MomentLinkRef]]:
    out: dict[UUID, list[MomentLinkRef]] = defaultdict(list)
    if not ids:
        return out
    rows = await session.execute(
        select(MomentLink).where(MomentLink.moment_id.in_(ids))
    )
    for link in rows.scalars():
        out[link.moment_id].append(
            MomentLinkRef(
                role=link.role, entity_type=link.entity_type, entity_id=link.entity_id
            )
        )
    return out


def _from_moment(
    moment: Moment,
    record: CalendarRecord | None,
    links: list[MomentLinkRef],
    *,
    at: datetime | date | None = None,
    mine: frozenset[str] = frozenset(),
) -> Occurrence:
    """A stored moment as an occurrence — itself, or one slot of its wire rule.

    ``at`` is the slot an expanded wire rule produced: an instant for a timed
    series, a day for one with no time of day. The occurrence keeps the
    series' length, not the anchor's dates.
    """
    if moment.start_day is not None:
        expanded = isinstance(at, date) and not isinstance(at, datetime)
        start_day = at if expanded else moment.start_day
        end_day = (
            start_day + (moment.end_day - moment.start_day) if moment.end_day else None
        )
        return Occurrence(
            **_common(moment, record, links, mine),
            occurrence_day=start_day
            if expanded
            else moment.occurrence_day or start_day,
            start_day=start_day,
            end_day=end_day,
            rsvp_pending=_rsvp_pending(record, _closes(start_day, end_day), mine),
        )
    begins = at if isinstance(at, datetime) else moment.started_at
    ends = moment.ended_at
    if isinstance(at, datetime) and moment.started_at and moment.ended_at:
        # An expanded occurrence keeps the series' duration, not the master's end.
        ends = at + (moment.ended_at - moment.started_at)
    return Occurrence(
        **_common(moment, record, links, mine),
        occurrence_at=at if at is not None else moment.occurrence_at or begins,
        start_at=begins,
        end_at=ends,
        rsvp_pending=_rsvp_pending(record, ends or begins, mine),
    )


def _common(
    moment: Moment,
    record: CalendarRecord | None,
    links: list[MomentLinkRef],
    mine: frozenset[str],
) -> dict[str, Any]:
    return {
        "moment_id": moment.id,
        "rule_id": moment.rule_id,
        "title": moment.title,
        "body": moment.body or "",
        "kind": moment.kind,
        "withdrawn_at": moment.withdrawn_at,
        "links": links,
        "calendar": record_read(record, mine) if record else None,
    }


def _closes(start_day: date, end_day: date | None) -> datetime:
    """The instant a day span is over, in the box's zone."""
    return local_midnight(last_day(start_day, end_day) + timedelta(days=1))


def _opens(o: Occurrence) -> datetime:
    """Where an occurrence sorts: its instant, or the opening of its first day."""
    if o.start_at is not None:
        return o.start_at
    assert o.start_day is not None
    return local_midnight(o.start_day)


def _overlaps(start_day: date, end_day: date | None, since: date, until: date) -> bool:
    """Whether a day span shares a day with [since, until] (inclusive days)."""
    return start_day <= until and last_day(start_day, end_day) >= since


def _rsvp_pending(
    record: CalendarRecord | None, ends: datetime | None, mine: frozenset[str]
) -> bool:
    """Someone else invited you, you have not answered, and it is still ahead.

    Whose it is is `occasions.received`'s to say. An organizer alone does not:
    sending invites stamps your own address there, and reading any organizer as
    someone else's put an RSVP on events you made (2026-11-22). `needs-action`
    (or nothing yet) is iTIP's "not answered". Past ones are not pending: there
    is nothing left to answer.
    """
    if record is None or not received(record.organizer, mine):
        return False
    if record.rsvp_status not in (None, "needs-action"):
        return False
    return ends is None or ends >= datetime.now(UTC)


@router.get(
    "/occurrences", response_model=list[Occurrence], operation_id="occurrences_list"
)
async def list_occurrences(
    session: AsyncSession = Depends(get_session),
    since: datetime = Query(..., description="Window start (inclusive)"),
    until: datetime = Query(..., description="Window end (inclusive)"),
    kind: list[MomentKind] | None = Query(None),
    linked_type: str | None = None,
    linked_id: UUID | None = None,
) -> list[Occurrence]:
    """Everything happening in a window, stored or computed."""
    return await collect(session, since, until, kind, linked_type, linked_id)


async def collect(
    session: AsyncSession,
    since: datetime,
    until: datetime,
    kind: list[MomentKind] | None = None,
    linked_type: str | None = None,
    linked_id: UUID | None = None,
) -> list[Occurrence]:
    """The endpoint's body, callable.

    Anything that needs to know when something happens asks *here*. Reminders
    kept a fourth recurrence expander of its own — after `Routine`'s cadence,
    `Event`'s RRULE and FullCalendar's — which is precisely the duplication this
    migration exists to remove: four answers to one question, and no way to tell
    which was right.
    """
    if until < since:
        since, until = until, since
    until = min(until, since + MAX_WINDOW)
    kinds = list(kind) if kind else ["occasion"]
    # The window's days, in the box's zone, for everything that is on days.
    first, last = local_day(since), local_day(until)
    # Your addresses, so every occurrence can say whose it is.
    mine = await my_addresses(session)

    def here(moment: Moment) -> bool:
        if moment.start_day is not None:
            return _overlaps(moment.start_day, moment.end_day, first, last)
        return moment.started_at is not None and since <= moment.started_at <= until

    scoped: set[UUID] | None = None
    if linked_type and linked_id:
        scoped = {
            r
            for (r,) in await session.execute(
                select(MomentLink.moment_id).where(
                    MomentLink.entity_type == linked_type,
                    MomentLink.entity_id == linked_id,
                )
            )
        }

    # --- 1 & 2: stored moments -------------------------------------------- #
    stmt = (
        select(Moment, CalendarRecord)
        .outerjoin(CalendarRecord, CalendarRecord.moment_id == Moment.id)
        .where(Moment.kind.in_(kinds))
        .where(
            or_(
                # In the window on its own account...
                and_(reaches(since), begins_by(until)),
                # ...or a series that may reach into it from before.
                CalendarRecord.recurrence.isnot(None),
                # ...or a materialised occurrence, placed by its slot.
                Moment.occurrence_at.between(since, until),
                Moment.occurrence_day.between(first, last),
            )
        )
    )
    rows = list((await session.execute(stmt)).all())
    if scoped is not None:
        rows = [(m, c) for m, c in rows if m.id in scoped]
    links = await _links_for(session, [m.id for m, _ in rows])

    out: list[Occurrence] = []
    # Each series' invitation, so its projected occurrences can say whether it
    # still wants an answer — the RSVP is to the series, not to one Thursday.
    anchors: dict[UUID, CalendarRecord] = {}
    # Slots a stored row already speaks for, so a projection cannot double them.
    claimed: set[tuple[UUID, datetime | date]] = set()
    for moment, record in rows:
        slot = moment.occurrence_at or moment.occurrence_day
        if moment.rule_id is not None and slot is not None:
            claimed.add((moment.rule_id, slot))
            # In the window by where it now is — or by its slot, when it was
            # moved out of one. A stored occurrence can arrive here by its
            # series' recurrence alone, and was returned for every window
            # asked: the 8 October meeting on every day's Today (2026-10-09).
            by_slot = (
                first <= slot <= last
                if not isinstance(slot, datetime)
                else since <= slot <= until
            )
            if moment.withdrawn_at is None and (here(moment) or by_slot):
                out.append(_from_moment(moment, record, links[moment.id], mine=mine))
            continue
        if moment.rule_id is not None:
            if record is not None:
                anchors[moment.rule_id] = record
            # The series anchor. Its wire rule is kept verbatim for replay, but
            # *our* rule is what gets expanded — expanding both is what put the
            # same therapy appointment on the calendar twice every week.
            continue
        if record is not None and record.recurrence:
            # The wire rule we could not translate: expand it as we were given it.
            out.extend(
                _expand_wire(moment, record, links[moment.id], since, until, mine)
            )
            continue
        if here(moment):
            out.append(_from_moment(moment, record, links[moment.id], mine=mine))

    # --- 3: rules of our own, projected ------------------------------------ #
    rule_rows = (
        await session.execute(
            select(Routine, Protocol)
            .outerjoin(Protocol, Protocol.id == Routine.protocol_id)
            .where(Routine.kind.in_(kinds))
        )
    ).all()
    rule_ids = [r.id for r, _ in rule_rows]
    rule_links: dict[UUID, list[MomentLinkRef]] = defaultdict(list)
    if rule_ids:
        from wild_life.models.routines import RuleLink

        for link in (
            (
                await session.execute(
                    select(RuleLink).where(RuleLink.rule_id.in_(rule_ids))
                )
            )
            .scalars()
            .all()
        ):
            rule_links[link.rule_id].append(
                MomentLinkRef(
                    role=link.role,
                    entity_type=link.entity_type,
                    entity_id=link.entity_id,
                )
            )

    dormant = await dormancy(session)
    for rule, protocol in rule_rows:
        if scoped is not None and not any(
            link.entity_id == linked_id for link in rule_links[rule.id]
        ):
            continue
        for occ in project(rule, protocol, first, last, dormant):
            if (rule.id, occ.slot_key) in claimed:
                continue  # a stored row already speaks for this slot
            if occ.start is not None and not (since <= occ.start <= until):
                continue
            anchor = anchors.get(rule.id)
            out.append(
                Occurrence(
                    moment_id=None,
                    rule_id=rule.id,
                    occurrence_at=occ.start,
                    occurrence_day=occ.day,
                    start_at=occ.start,
                    end_at=occ.end,
                    start_day=occ.day,
                    title=rule.name,
                    kind=rule.kind,
                    links=rule_links[rule.id],
                    calendar=(record_read(anchor, mine) if anchor else None),
                    rsvp_pending=_rsvp_pending(
                        anchor,
                        _closes(occ.day, None)
                        if occ.day is not None
                        else occ.end or occ.start,
                        mine,
                    ),
                )
            )

    out.sort(key=_opens)
    return out


def _expand_wire(
    moment: Moment,
    record: CalendarRecord,
    links: list[MomentLinkRef],
    since: datetime,
    until: datetime,
    mine: frozenset[str],
) -> list[Occurrence]:
    """A wire rule we could not translate, expanded as we were given it.

    A series on days expands over days: its anchor's day stands at UTC midnight
    only for the expander's arithmetic, and each result is read back as the
    date it names — never through a zone, which is what moved it before.
    """
    assert record.recurrence is not None
    exdates = list(record.recurrence_exdates or [])
    if moment.start_day is not None:
        first, last = local_day(since), local_day(until)
        span = (moment.end_day - moment.start_day) if moment.end_day else None
        anchor = datetime.combine(moment.start_day, time.min, tzinfo=UTC)
        horizon = datetime.combine(last, time.max, tzinfo=UTC)
        return [
            _from_moment(moment, record, links, at=day, mine=mine)
            for day in (
                occ.date()
                for occ in expand(
                    record.recurrence, anchor, until=horizon, exdates=exdates
                )
            )
            if _overlaps(day, day + span if span else None, first, last)
        ]
    if moment.started_at is None:
        return []
    return [
        _from_moment(moment, record, links, at=occ, mine=mine)
        for occ in expand(
            record.recurrence, moment.started_at, until=until, exdates=exdates
        )
        if since <= occ <= until
    ]


# --- writing ---------------------------------------------------------------- #
#
# The scoped edit, re-expressed. `routers/calendar.py` needed ~200 lines for this
# because iCal's model made it bookkeeping: exclude the date from the master,
# create a paired override row, seed its content, re-parent later overrides on a
# split. None of that is here, because an occurrence that changed is simply a
# moment — the exception is a record rather than an absence plus a restatement.


# The edit vocabulary is the calendar's (`start_at`, `end_at`); the columns are
# the moment's (`started_at`, `ended_at`). Mapped in one place because `setattr`
# on a mapped class accepts an unknown name in silence — it sets a plain instance
# attribute, the flush writes nothing, and the response looks right because it is
# rendered from the object that just took the value.
_FIELD = {
    "start_at": "started_at",
    "end_at": "ended_at",
    "start_day": "start_day",
    "end_day": "end_day",
    "title": "title",
    "body": "body",
}


def _apply(moment: Moment, changes: "OccurrenceChanges") -> None:
    data = {
        _FIELD[field]: value
        for field, value in changes.model_dump(
            exclude_unset=True, exclude={"links"}
        ).items()
        if field in _FIELD
    }
    for column, value in one_precision(data).items():
        setattr(moment, column, value)


class OccurrenceChanges(BaseModel):
    """What an edit may set. Absent fields are left alone."""

    # One precision or the other, as a moment has (`days.py`): a start of one
    # kind makes the occurrence timed or all-day.
    start_at: datetime | None = None
    end_at: datetime | None = None
    start_day: date | None = None
    end_day: date | None = None
    title: str | None = None
    body: str | None = None
    links: list[MomentLinkRef] | None = None


class OccurrenceEdit(BaseModel):
    scope: Literal["this", "following", "all"]
    # Which series, and which of its slots. A moment id alone means a one-off,
    # where scope is meaningless and ignored.
    rule_id: UUID | None = None
    moment_id: UUID | None = None
    # The slot: an instant, or a day for a series with no time of day.
    occurrence_at: datetime | None = None
    occurrence_day: date | None = None
    changes: OccurrenceChanges = OccurrenceChanges()

    @property
    def slot(self) -> datetime | date | None:
        return self.occurrence_at or self.occurrence_day


def _at_slot(rule: Routine, slot: datetime | date) -> ColumnElement[bool]:
    if isinstance(slot, datetime):
        return and_(Moment.rule_id == rule.id, Moment.occurrence_at == slot)
    return and_(Moment.rule_id == rule.id, Moment.occurrence_day == slot)


def _from_slot(rule: Routine, slot: datetime | date) -> ColumnElement[bool]:
    """The rule's exceptions at or after a slot, whichever kind its slots are."""
    day = slot.astimezone().date() if isinstance(slot, datetime) else slot
    return and_(
        Moment.rule_id == rule.id,
        or_(
            Moment.occurrence_day >= day,
            Moment.occurrence_at
            >= (slot if isinstance(slot, datetime) else local_midnight(slot)),
        ),
    )


def _day_of_slot(slot: datetime | date) -> date:
    return local_day(slot) if isinstance(slot, datetime) else slot


async def _materialise(
    session: AsyncSession,
    rule: Routine,
    slot: datetime | date,
    changes: OccurrenceChanges,
    *,
    withdrawn: bool = False,
) -> Moment:
    """Give one projected slot a row, because something happened to it.

    Idempotent on (rule, slot): editing the same occurrence twice corrects the
    row rather than growing a second one, which the unique index also enforces.
    """
    existing = (
        await session.execute(select(Moment).where(_at_slot(rule, slot)))
    ).scalar_one_or_none()
    if existing is not None:
        moment = existing
    elif isinstance(slot, datetime):
        moment = Moment(
            kind=rule.kind,
            rule_id=rule.id,
            occurrence_at=slot,
            started_at=slot,
            ended_at=(
                slot + timedelta(minutes=rule.expected_minutes)
                if rule.expected_minutes
                else None
            ),
            title=rule.name,
            body="",
            source="authored",
        )
    else:
        # A series with no time of day has days for occurrences (`rules.project`).
        moment = Moment(
            kind=rule.kind,
            rule_id=rule.id,
            occurrence_day=slot,
            start_day=slot,
            title=rule.name,
            body="",
            source="authored",
        )
    if existing is None:
        session.add(moment)
    _apply(moment, changes)
    if withdrawn:
        moment.withdrawn_at = datetime.now(UTC)
    await session.flush()
    if changes.links is not None:
        await reconcile_links(session, moment.id, changes.links)
    return moment


@router.patch(
    "/occurrences", response_model=Occurrence, operation_id="occurrences_edit"
)
async def edit_occurrence(
    payload: OccurrenceEdit, session: AsyncSession = Depends(get_session)
) -> Occurrence:
    """Edit one occurrence, the following ones, or the whole series."""
    changes = payload.changes

    # A one-off: there is no series, so there is nothing to scope.
    if payload.rule_id is None:
        if payload.moment_id is None:
            raise HTTPException(400, detail="rule_id or moment_id is required")
        moment = await session.get(Moment, payload.moment_id)
        if moment is None:
            raise HTTPException(404, detail="Not found")
        _apply(moment, changes)
        if changes.links is not None:
            await reconcile_links(session, moment.id, changes.links)
        await session.flush()
        await session.refresh(moment)
        links = await _links_for(session, [moment.id])
        return _from_moment(moment, None, links[moment.id])

    rule = await session.get(Routine, payload.rule_id)
    if rule is None:
        raise HTTPException(404, detail="Not found")
    protocol = (
        await session.get(Protocol, rule.protocol_id) if rule.protocol_id else None
    )
    at = payload.slot

    if payload.scope == "this":
        if at is None:
            raise HTTPException(
                400, detail="occurrence_at or occurrence_day is required for scope=this"
            )
        moment = await _materialise(session, rule, at, changes)
        await session.refresh(moment)
        links = await _links_for(session, [moment.id])
        return _from_moment(moment, None, links[moment.id])

    if payload.scope == "all":
        # The rule *is* the series, so editing it is the whole edit — no walking
        # of override rows, because there are none to walk.
        if changes.title is not None:
            rule.name = changes.title
        if changes.start_day is not None:
            # All day is the absence of a time of day, not a 24-hour meeting.
            rule.timing = []
            rule.expected_minutes = None
        elif changes.start_at is not None:
            rule.timing = [
                changes.start_at.astimezone(_zone_of(rule)).strftime("%H:%M")
            ]
            if changes.end_at is not None:
                rule.expected_minutes = int(
                    (changes.end_at - changes.start_at).total_seconds() // 60
                )
        await session.flush()
        return _first_projection(rule, protocol, at)

    # scope == "following": the series splits into two rules, and the second one
    # carries the change. iCal expresses this by rewriting UNTIL on the master and
    # cloning it; the clone here is a rule, not a row per occurrence.
    if at is None:
        raise HTTPException(
            400,
            detail="occurrence_at or occurrence_day is required for scope=following",
        )
    split = _day_of_slot(at)
    tail = Routine(
        kind=rule.kind,
        name=changes.title if changes.title is not None else rule.name,
        timing=(
            []
            if changes.start_day is not None
            else [changes.start_at.astimezone(_zone_of(rule)).strftime("%H:%M")]
            if changes.start_at is not None
            else list(rule.timing or [])
        ),
        days_of_week=list(rule.days_of_week or []),
        interval_days=rule.interval_days,
        timezone=rule.timezone,
        expected_minutes=(
            None
            if changes.start_day is not None
            else int((changes.end_at - changes.start_at).total_seconds() // 60)
            if changes.start_at is not None and changes.end_at is not None
            else rule.expected_minutes
        ),
        start_date=split,
        end_date=rule.end_date,
        status=rule.status,
        protocol_id=rule.protocol_id,
        area_id=rule.area_id,
        effort_id=rule.effort_id,
    )
    session.add(tail)
    await session.flush()
    for link in (
        (await session.execute(select(RuleLink).where(RuleLink.rule_id == rule.id)))
        .scalars()
        .all()
    ):
        session.add(
            RuleLink(
                rule_id=tail.id,
                role=link.role,
                entity_type=link.entity_type,
                entity_id=link.entity_id,
            )
        )
    # The head stops the day before the split.
    rule.end_date = split - timedelta(days=1)
    # Exceptions at or after the split belong to the tail now.
    await session.execute(
        update(Moment).where(_from_slot(rule, at)).values(rule_id=tail.id)
    )
    await session.flush()
    return _first_projection(tail, protocol, at)


def _zone_of(rule: Routine):  # noqa: ANN202 - a tzinfo, via the evaluator's rule
    from wild_life.rules import _zone

    return _zone(rule)


def _first_projection(
    rule: Routine, protocol: Protocol | None, at: datetime | date | None
) -> Occurrence:
    """The series as it now stands, at or after the edited slot."""
    day = _day_of_slot(at) if at is not None else local_day(datetime.now(UTC))
    found = project(rule, protocol, day, day + timedelta(days=370))
    if found:
        one = found[0]
        return Occurrence(
            rule_id=rule.id,
            occurrence_at=one.start,
            occurrence_day=one.day,
            start_at=one.start,
            end_at=one.end,
            start_day=one.day,
            title=rule.name,
            kind=rule.kind,
        )
    if isinstance(at, date) and not isinstance(at, datetime):
        return Occurrence(
            rule_id=rule.id,
            occurrence_day=at,
            start_day=at,
            title=rule.name,
            kind=rule.kind,
        )
    now = at or datetime.now(UTC)
    return Occurrence(
        rule_id=rule.id,
        occurrence_at=now,
        start_at=now,
        title=rule.name,
        kind=rule.kind,
    )


@router.delete("/occurrences", status_code=204, operation_id="occurrences_delete")
async def delete_occurrence(
    scope: Literal["this", "following", "all"],
    rule_id: UUID | None = None,
    moment_id: UUID | None = None,
    occurrence_at: datetime | None = None,
    occurrence_day: date | None = None,
    session: AsyncSession = Depends(get_session),
) -> None:
    """Remove one occurrence, the following ones, or the whole series."""
    if rule_id is None:
        if moment_id is None:
            raise HTTPException(400, detail="rule_id or moment_id is required")
        moment = await session.get(Moment, moment_id)
        if moment is None:
            raise HTTPException(404, detail="Not found")
        await session.delete(moment)
        return

    rule = await session.get(Routine, rule_id)
    if rule is None:
        raise HTTPException(404, detail="Not found")

    if scope == "all":
        # Materialised exceptions cascade with it: they exist only as amendments
        # to a series that no longer does.
        await session.delete(rule)
        return

    slot = occurrence_at or occurrence_day
    if slot is None:
        raise HTTPException(400, detail="occurrence_at or occurrence_day is required")

    if scope == "this":
        # Not a deletion — a withdrawal. Abandoning by choice is an act, and
        # worth telling apart from a date quietly passing (decision 14).
        await _materialise(session, rule, slot, OccurrenceChanges(), withdrawn=True)
        return

    # "following": stop the rule the day before, and drop exceptions after it.
    rule.end_date = _day_of_slot(slot) - timedelta(days=1)
    await session.execute(delete(Moment).where(_from_slot(rule, slot)))
