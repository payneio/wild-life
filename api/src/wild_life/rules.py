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

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from wild_life.models.core import Effort
from wild_life.models.pauses import Pause
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine

_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# Statuses that stop a rule expecting anything. A pause is not one of them: it
# is a dated span (`models.pauses`), read by `Dormancy`.
_DORMANT = frozenset({"archived", "completed", "cancelled"})


# Effort statuses under which nothing it holds is expected: not committed to,
# or over. `monitoring` is not here — a condition you carry still takes its
# doses — and neither is `waiting`, which is about work, not regimen.
EFFORT_DORMANT = frozenset({"someday", "completed", "cancelled"})

Span = tuple[date, date | None]


@dataclass(frozen=True)
class Dormancy:
    """What expects nothing, and on which days.

    Two sources, and they differ in kind. An effort someday, completed or
    cancelled is dormant by *status* — undated, because it says what the effort
    is. A pause is dated: a span on an effort, a protocol or a routine, so a
    question about last month gets last month's answer, and pausing now leaves
    the weeks before it as they were (S9).

    Both nest the way efforts do. Pausing an effort, a protocol or a single
    routine are three scopes of one decision, and a pause declared at the top
    must not read, a week later, as silence at the bottom.
    """

    #: Efforts dormant by status, and everything inside them.
    efforts: frozenset = frozenset()
    #: Pause spans by (scope, id).
    spans: Mapping[tuple[str, object], tuple[Span, ...]] = field(default_factory=dict)
    #: Each effort's parent, for walking a pause down from an ancestor.
    parents: Mapping[object, object] = field(default_factory=dict)

    def paused(self, scope: str, id_: object, day: date) -> bool:
        return any(
            start <= day and (end is None or day <= end)
            for start, end in self.spans.get((scope, id_), ())
        )

    def effort_holds(self, effort_id: object, day: date) -> bool:
        """Whether nothing filed under this effort is expected on ``day``."""
        if effort_id is None:
            return False
        if effort_id in self.efforts:
            return True
        seen: set = set()
        e = effort_id
        while e is not None and e not in seen:
            seen.add(e)
            if self.paused("effort", e, day):
                return True
            e = self.parents.get(e)
        return False

    def holds(self, rule: Routine, protocol: Protocol | None, day: date) -> bool:
        """Whether something above the rule — or the rule itself — is dormant."""
        return (
            self.paused("routine", rule.id, day)
            or self.effort_holds(rule.effort_id, day)
            or (
                protocol is not None
                and (
                    self.paused("protocol", protocol.id, day)
                    or self.effort_holds(protocol.effort_id, day)
                )
            )
        )


AWAKE = Dormancy()


async def dormancy(session: AsyncSession) -> Dormancy:
    """Every pause, and the efforts dormant by status — read once per request."""
    base = (
        select(Effort.id).where(Effort.status.in_(EFFORT_DORMANT)).cte(recursive=True)
    )
    child = aliased(Effort)
    tree = base.union(select(child.id).join(base, child.parent_id == base.c.id))
    efforts = frozenset((await session.execute(select(tree.c.id))).scalars().all())
    spans: dict[tuple[str, object], list[Span]] = {}
    for p in (await session.execute(select(Pause))).scalars():
        scope, id_ = (
            ("effort", p.effort_id)
            if p.effort_id
            else ("protocol", p.protocol_id)
            if p.protocol_id
            else ("routine", p.routine_id)
        )
        spans.setdefault((scope, id_), []).append((p.starts_on, p.ends_on))
    parents = dict((await session.execute(select(Effort.id, Effort.parent_id))).all())
    return Dormancy(
        efforts=efforts,
        spans={k: tuple(v) for k, v in spans.items()},
        parents=parents,
    )


def in_window(start: date | None, end: date | None, day: date) -> bool:
    return (start is None or start <= day) and (end is None or end >= day)


def is_live(
    rule: Routine,
    protocol: Protocol | None,
    day: date,
    dormant: Dormancy = AWAKE,
) -> bool:
    """Whether the rule is in force on ``day``, before asking about cadence.

    ``dormant`` is `dormancy`: a rule paused that day, in a protocol that is,
    or filed under an effort that is — or one dormant by status — expects
    nothing however live it is itself.
    """
    if rule.status in _DORMANT:
        return False
    if dormant.holds(rule, protocol, day):
        return False
    if not in_window(rule.start_date, rule.end_date, day):
        return False
    if protocol is not None:
        return in_window(protocol.start_date, protocol.end_date, day) and not ended_by(
            protocol, day
        )
    return True


def ended_by(protocol: Protocol, day: date) -> bool:
    """Whether the course had ended by ``day`` (`models.protocols`).

    A course ended by an act expects nothing after it. Run as planned
    (*discharged*), its last day still counted — you finished the course on it;
    stopped (*abandoned*, *voided*), the day it stopped did not — the evening
    dose after you gave up on day five was not missed (S54).
    """
    ended_at = getattr(protocol, "ended_at", None)
    if ended_at is None:
        return False
    last = ended_at.astimezone().date()
    if getattr(protocol, "ending", None) == "discharged":
        return day > last
    return day >= last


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
        # From the course's clock: its Day 1, or the latest dose change in it.
        clock = getattr(protocol, "clock_from", None) if protocol is not None else None
        due = (clock or anchor_for(rule, protocol)) + timedelta(
            days=rule.from_start_days
        )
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
    dormant: Dormancy = AWAKE,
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

    start: datetime | None
    end: datetime | None
    slot: str
    # A rule with no time of day expects its occurrence on the day, not at an
    # hour: a birthday, an anniversary. A day, not the instant one opens —
    # which, in a series with no zone, was midnight UTC and drew every birthday
    # a day early west of Greenwich (`days.py`).
    day: date | None = None

    @property
    def slot_key(self) -> datetime | date:
        """The occurrence's identity: its day, or its instant."""
        key = self.day if self.day is not None else self.start
        assert key is not None
        return key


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
    dormant: Dormancy = AWAKE,
) -> list[Occurrence]:
    """Every occurrence this rule expects in [start, end]: instants, or days.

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
                out.append(Occurrence(start=None, end=None, slot=slot, day=day))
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
