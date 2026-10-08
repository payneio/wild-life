"""The rule evaluator: what is expected on day D, for everything that recurs.

One question, one answer. Before this there were three cadence expressions —
``Routine``'s FHIR Timing subset, ``Event.recurrence`` as an RRULE string and
``Task.recurrence`` as free text — and nothing that could ask across them. Two of
the three had no evaluator at all: the calendar's recurrence was expanded in the
browser by FullCalendar, and a task's was a label nothing read.

Two properties are load-bearing:

- **Rules are computed, never materialised** (decision 10). This module returns
  what a rule *expects* on a day; it writes nothing. A projected occurrence
  becomes a row only when something happens to it — you did it, moved it, or
  withdrew it — which is what makes the override row unnecessary. iCal needs
  ``RECURRENCE-ID`` + ``EXDATE`` because a VEVENT series has no other way to say
  "this one is different"; we have one, so those live on the projection
  (``calendar_records``) for the wire and nowhere else.
- **Liveness is the rule's, narrowed by its container.** It used to be the
  protocol's alone, which is why every routine had to have a protocol. A rule is
  in force when its own status is live and the day is inside its own window; a
  rule that belongs to a protocol must additionally be inside the protocol's.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from wild_life.models.core import Effort
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine

_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# Statuses that stop a rule expecting anything. `status` already carries this —
# adding the `paused` boolean the target shape sketched would have been a second
# source of truth beside a column that already says `paused`, which is the exact
# duplication this migration keeps deleting elsewhere.
_DORMANT = frozenset({"paused", "archived", "completed", "cancelled"})


# Effort statuses under which nothing it holds is expected: paused, not
# committed to, or over. `monitoring` is not here — a condition you carry still
# takes its doses — and neither is `waiting`, which is about work, not regimen.
EFFORT_DORMANT = frozenset({"paused", "someday", "completed", "cancelled"})


async def dormant_efforts(session: AsyncSession) -> frozenset:
    """Efforts that expect nothing: dormant themselves, or inside one that is.

    Pause nests the way efforts do. Pausing an effort, a protocol or a single
    routine are three scopes of one decision, and a pause declared at the top
    must not read, a week later, as silence at the bottom (S9).
    """
    base = (
        select(Effort.id).where(Effort.status.in_(EFFORT_DORMANT)).cte(recursive=True)
    )
    child = aliased(Effort)
    tree = base.union(select(child.id).join(base, child.parent_id == base.c.id))
    return frozenset((await session.execute(select(tree.c.id))).scalars().all())


def in_window(start: date | None, end: date | None, day: date) -> bool:
    return (start is None or start <= day) and (end is None or end >= day)


def is_live(
    rule: Routine,
    protocol: Protocol | None,
    day: date,
    dormant: frozenset = frozenset(),
) -> bool:
    """Whether the rule is in force on ``day``, before asking about cadence.

    ``dormant`` is `dormant_efforts`: a rule filed under a paused effort, or in a
    protocol that is, expects nothing however live it is itself.
    """
    if rule.status in _DORMANT:
        return False
    if rule.effort_id in dormant or (
        protocol is not None and protocol.effort_id in dormant
    ):
        return False
    if not in_window(rule.start_date, rule.end_date, day):
        return False
    if protocol is not None:
        return not protocol.paused and in_window(
            protocol.start_date, protocol.end_date, day
        )
    return True


def anchor_for(rule: Routine, protocol: Protocol | None) -> date:
    """The day an every-N-days cadence counts from.

    The container's start when there is one — a protocol that begins on a Tuesday
    puts its every-other-day step on Tuesdays — then the rule's own, then the day
    it was written down, which is the only remaining honest answer.
    """
    if protocol is not None and protocol.start_date is not None:
        return protocol.start_date
    if rule.start_date is not None:
        return rule.start_date
    return rule.created_at.date()


def nth_weekday_of_month(day: date) -> int:
    """Which occurrence of its own weekday within the month ``day`` is."""
    return (day.day - 1) // 7 + 1


def is_last_weekday_of_month(day: date) -> bool:
    return (day + timedelta(days=7)).month != day.month


def is_due(rule: Routine, anchor: date | None, day: date) -> bool:
    """Whether the rule's cadence lands on ``day``.

    Two families, and a rule is in one or the other. The **day/week** family
    strides — every day, every 3 days, these weekdays — and is what the FHIR
    Timing subset says. The **calendar** family selects — these months, this
    date, the nth such weekday — which is what a birthday and a first-Saturday
    film night are, and what our cadence could not say until now.

    The stride is deliberately ignored once a calendar selector is present:
    "every 3 days, on the first Saturday" is two cadences arguing, and honouring
    both would silently produce a series that lands almost nowhere.

    A rule timed by a window lands on no day: it is open across a span, read
    from its last fulfilment or its start (`window`), so the calendar family
    says nothing about it and every per-day reader — the calendar, adherence —
    passes it by.
    """
    if timed_by_window(rule):
        return False
    if rule.months and day.month not in rule.months:
        return False
    if rule.day_of_month is not None and day.day != rule.day_of_month:
        return False
    if rule.days_of_week and _WEEKDAYS[day.weekday()] not in rule.days_of_week:
        return False
    if rule.week_of_month is not None:
        if rule.week_of_month == -1:
            if not is_last_weekday_of_month(day):
                return False
        elif nth_weekday_of_month(day) != rule.week_of_month:
            return False

    selects = (
        bool(rule.months)
        or rule.day_of_month is not None
        or rule.week_of_month is not None
    )
    interval = rule.interval_days or 1
    if interval > 1 and not selects:
        base = anchor or day
        if (day - base).days % interval != 0:
            return False
    return True


def timed_by_window(rule: Routine) -> bool:
    """Whether the rule is timed since the last time or from the start."""
    return (
        rule.since_last_min_days is not None
        or rule.since_last_max_days is not None
        or rule.from_start_days is not None
    )


@dataclass(frozen=True)
class Window:
    """When a window-timed rule is owed: from `opens`, by `closes` (open-ended
    when None). Computed from the last fulfilment, never stored."""

    opens: date
    closes: date | None


def window(
    rule: Routine, protocol: Protocol | None, last: date | None
) -> Window | None:
    """The window a window-timed rule is owed in, given when it was last met.

    ``last`` is the last day it was resolved — done, or skipped as a decision —
    on or before the day being asked about. None means nothing is owed: a
    from-start one-off already met, or a rule not timed by a window.

    *Since the last time* counts from ``last``: not before `min` days after it,
    due within `max`. Never met, it has nothing to space from, so it is open
    from the start and due within `max` of it — a draw last taken eighteen
    months ago, before the rule existed, still counts as the last one.
    *From the start* is a one-off at `offset` days ± `window` after the
    protocol's start (`anchor_for`), met by anything on or after it opens.
    """
    if rule.from_start_days is not None:
        due = anchor_for(rule, protocol) + timedelta(days=rule.from_start_days)
        spread = timedelta(days=rule.from_start_window_days or 0)
        opens = due - spread
        if last is not None and last >= opens:
            return None
        return Window(opens=opens, closes=due + spread)
    if rule.since_last_min_days is None and rule.since_last_max_days is None:
        return None
    base = last or anchor_for(rule, protocol)
    # Met on `last`, so the next one is owed no sooner than the day after.
    gap = rule.since_last_min_days or 0
    opens = base + timedelta(days=max(gap, 1) if last else 0)
    closes = (
        base + timedelta(days=rule.since_last_max_days)
        if rule.since_last_max_days is not None
        else None
    )
    return Window(opens=opens, closes=closes)


def period_days(rule: Routine) -> int | None:
    """How many days one occurrence of the rule stands for — how long what it
    asks for is current before the next is owed.

    A reading taken for a weekly step is a week's answer; one for "every 3–12
    months" is good for twelve. This is what a measure's freshness is read
    from now that a metric carries no frequency of its own: the step that asks
    for the reading is the one place its schedule is said. None when the rule
    names no period — a from-start one-off, or a since-last with no maximum.
    """
    if rule.from_start_days is not None:
        return None
    if rule.since_last_min_days is not None or rule.since_last_max_days is not None:
        return rule.since_last_max_days
    if rule.months or rule.day_of_month is not None or rule.week_of_month is not None:
        per_month = (
            len(rule.days_of_week)
            if rule.week_of_month is not None and rule.days_of_week
            else 1
        )
        return -(-365 // ((len(rule.months) or 12) * per_month))
    if rule.days_of_week:
        return -(-7 // len(rule.days_of_week))
    return rule.interval_days or 1


def expected_on(
    rule: Routine,
    protocol: Protocol | None,
    day: date,
    dormant: frozenset = frozenset(),
) -> list[str]:
    """The slots this rule expects on ``day`` — empty when it expects nothing.

    Slots are first-class: a twice-daily medication expects two occurrences, and
    each is separately completable. A rule with no slots still expects one
    occurrence, because a habit you either did or didn't is not a rule that
    expects nothing.
    """
    if not is_live(rule, protocol, day, dormant):
        return []
    if not is_due(rule, anchor_for(rule, protocol), day):
        return []
    return list(rule.timing or [""])


def expected_days(rule: Routine, anchor: date | None, start: date, end: date) -> int:
    """How many days in [start, end] the cadence is due (for adherence).

    Cadence only — deliberately not liveness. Adherence divides what you did by
    what was expected *of the schedule*, and a protocol paused after the fact
    would otherwise retroactively improve every past week.
    """
    total = 0
    d = start
    while d <= end:
        if is_due(rule, anchor, d):
            total += 1
        d += timedelta(days=1)
    return total


@dataclass(frozen=True)
class Occurrence:
    """One projected occurrence of a rule: when it is expected, and for how long.

    Never stored. A projected occurrence becomes a row only when something
    happens to it (decision 10), which is what makes the override row that iCal
    needs unnecessary here.
    """

    start: datetime
    end: datetime | None
    slot: str
    # A rule with no time of day expects its occurrence on the day, not at an
    # hour: a birthday, an anniversary. Midnight in the rule's zone to the next.
    all_day: bool = False


def _zone(rule: Routine) -> tzinfo:
    """The zone a rule's slots are wall times in.

    Null means what the app has always done — treat the stored instant as
    authoritative and expand in UTC. That is all an already-synced series can
    honestly claim, because its TZID was discarded at import.
    """
    if not rule.timezone:
        return UTC
    try:
        return ZoneInfo(rule.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        # A zone the host does not know is a data problem, not a reason to
        # produce no calendar. Fall back to the historical behaviour.
        return UTC


def _slot_time(slot: str) -> time | None:
    """A clock slot ("14:30") as a time. Named slots ("breakfast") have none."""
    try:
        hh, _, mm = slot.partition(":")
        return time(int(hh), int(mm))
    except (TypeError, ValueError):
        return None


def project(
    rule: Routine,
    protocol: Protocol | None,
    start: date,
    end: date,
    dormant: frozenset = frozenset(),
) -> list[Occurrence]:
    """Every occurrence this rule expects in [start, end], as instants.

    **This is where the zone earns its column.** Each occurrence is built as a
    wall time in the rule's zone and only then becomes an instant, so a weekly
    9am meeting is 9am on both sides of a daylight-saving boundary. Building it
    from a stored UTC instant instead — which is what the calendar does today —
    moves the meeting by an hour for half the year.
    """
    zone = _zone(rule)
    out: list[Occurrence] = []
    day = start
    while day <= end:
        for slot in expected_on(rule, protocol, day, dormant):
            if slot == "":
                begins = datetime.combine(day, time(0, 0), tzinfo=zone)
                out.append(
                    Occurrence(
                        start=begins,
                        end=begins + timedelta(days=1),
                        slot=slot,
                        all_day=True,
                    )
                )
                continue
            at = _slot_time(slot)
            if at is None:
                continue
            begins = datetime.combine(day, at, tzinfo=zone)
            out.append(
                Occurrence(
                    start=begins,
                    end=(
                        begins + timedelta(minutes=rule.expected_minutes)
                        if rule.expected_minutes
                        else None
                    ),
                    slot=slot,
                )
            )
        day += timedelta(days=1)
    return out
