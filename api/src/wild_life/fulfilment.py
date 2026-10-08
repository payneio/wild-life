"""Whether a step was done, skipped, or neither, on each day — one reading.

A step is met differently by kind, and every reader of "was it done" must agree:

- a **dose** or **activity** step is met by its check-off — a `RoutineInstance`
  marked done, which is the act of taking or doing it;
- a **measurement** step is met by the *reading* — an entry of its metric, or a
  sitting of its panel, that day. Nothing else records it: a check-off beside
  the reading would be a second writer of one fact, and the two would disagree
  the first time a reading was entered from an outcome rather than from Today
  (`api/docs/domain.md` → Rule).

A **skip** is a decision with a reason and lives on the instance for every kind
(S27). Silence is neither, and is what adherence and standing count as missed.

Days are local, as everywhere a day is read off an instant (`derivations.py`,
`attention.py`): a reading taken on a Sunday evening met Sunday's step.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life import rules
from wild_life.models.metric_groups import GroupMember, GroupReading
from wild_life.models.metrics import MetricEntry
from wild_life.models.protocols import Protocol
from wild_life.models.routines import Routine, RoutineInstance


# For a reader that needs every mark there has been — a window-timed step counts
# from its last fulfilment however long ago. `date.min` will not survive being
# made a local instant.
EVER = date(1970, 1, 1)


@dataclass
class Marks:
    #: Days each step was met, from `since`.
    done: dict[uuid.UUID, set[date]] = field(default_factory=dict)
    #: Days each step was deliberately not done, from `since`.
    skipped: dict[uuid.UUID, set[date]] = field(default_factory=dict)
    #: The last day each step was ever met — not bounded by `since`.
    last_done: dict[uuid.UUID, date] = field(default_factory=dict)
    #: For a measurement step, the instant of the reading that met it, per day.
    measured_at: dict[tuple[uuid.UUID, date], datetime] = field(default_factory=dict)

    def is_done(self, routine_id: uuid.UUID, day: date) -> bool:
        return day in self.done.get(routine_id, set())

    def is_skipped(self, routine_id: uuid.UUID, day: date) -> bool:
        return day in self.skipped.get(routine_id, set())

    def last_resolved(self, routine_id: uuid.UUID, on_or_before: date) -> date | None:
        """The last day it was met or deliberately skipped, up to a day.

        What a window-timed step counts from (`rules.window`): a skip is a
        decision about this time, so the next window opens after it as after
        a fulfilment. Only as far back as these marks were read from.
        """
        days = [
            d
            for d in self.done.get(routine_id, set())
            | self.skipped.get(routine_id, set())
            if d <= on_or_before
        ]
        return max(days, default=None)


def _start(day: date) -> datetime:
    """The first instant of a local day."""
    return datetime.combine(day, time.min).astimezone()


async def marks(
    session: AsyncSession, routines: Iterable[Routine], since: date
) -> Marks:
    """Done and skipped days for each of ``routines``, from ``since`` to now."""
    routines = list(routines)
    out = Marks()
    if not routines:
        return out
    ids = [r.id for r in routines]

    for rid, day in (
        await session.execute(
            select(RoutineInstance.routine_id, RoutineInstance.scheduled_date).where(
                RoutineInstance.routine_id.in_(ids),
                RoutineInstance.scheduled_date >= since,
                RoutineInstance.status == "skipped",
            )
        )
    ).all():
        out.skipped.setdefault(rid, set()).add(day)
    # A measurement step's "done" is the reading's to say, never a row's.
    checked = [r.id for r in routines if r.kind != "measurement"]
    if checked:
        for rid, day in (
            await session.execute(
                select(
                    RoutineInstance.routine_id, RoutineInstance.scheduled_date
                ).where(
                    RoutineInstance.routine_id.in_(checked),
                    RoutineInstance.scheduled_date >= since,
                    RoutineInstance.status == "done",
                )
            )
        ).all():
            out.done.setdefault(rid, set()).add(day)
        out.last_done.update(
            (
                await session.execute(
                    select(
                        RoutineInstance.routine_id,
                        func.max(RoutineInstance.scheduled_date),
                    )
                    .where(
                        RoutineInstance.routine_id.in_(checked),
                        RoutineInstance.status == "done",
                    )
                    .group_by(RoutineInstance.routine_id)
                )
            ).all()
        )

    # Measurement steps: what each reads, then the readings of it.
    by_metric: dict[uuid.UUID, list[uuid.UUID]] = {}
    by_panel: dict[uuid.UUID, list[uuid.UUID]] = {}
    for r in routines:
        if r.kind != "measurement":
            continue
        if r.metric_id is not None:
            by_metric.setdefault(r.metric_id, []).append(r.id)
        elif r.metric_group_id is not None:
            by_panel.setdefault(r.metric_group_id, []).append(r.id)
    readings: list[tuple[list[uuid.UUID], datetime]] = []
    if by_metric:
        readings += [
            (by_metric[mid], at)
            for mid, at in (
                await session.execute(
                    select(MetricEntry.metric_id, MetricEntry.recorded_at).where(
                        MetricEntry.metric_id.in_(by_metric)
                    )
                )
            ).all()
        ]
    if by_panel:
        readings += [
            (by_panel[gid], at)
            for gid, at in (
                await session.execute(
                    select(GroupReading.group_id, GroupReading.recorded_at).where(
                        GroupReading.group_id.in_(by_panel)
                    )
                )
            ).all()
        ]
    floor = _start(since)
    for steps, at in readings:
        day = at.astimezone().date()
        for rid in steps:
            if day > out.last_done.get(rid, date.min):
                out.last_done[rid] = day
            if at < floor:
                continue
            out.done.setdefault(rid, set()).add(day)
            prior = out.measured_at.get((rid, day))
            if prior is None or at > prior:
                out.measured_at[(rid, day)] = at
    return out


async def live_measurement_steps(
    session: AsyncSession, today: date
) -> list[tuple[Routine, Protocol | None]]:
    """Every measurement step in force today, with its protocol."""
    rows = (
        await session.execute(
            select(Routine, Protocol)
            .outerjoin(Protocol, Protocol.id == Routine.protocol_id)
            .where(Routine.kind == "measurement")
        )
    ).all()
    dormant = await rules.dormant_efforts(session)
    return [(r, p) for r, p in rows if rules.is_live(r, p, today, dormant)]


async def reading_periods(session: AsyncSession, today: date) -> dict[uuid.UUID, int]:
    """For each metric a live step asks for, how long a reading of it is current.

    Read directly, or through a panel it belongs to; when several steps ask,
    the most frequent sets it. A metric no step asks for has no entry — its
    readings never go stale, because nothing said how often to take them.
    """
    steps = await live_measurement_steps(session, today)
    members: dict[uuid.UUID, list[uuid.UUID]] = {}
    panels = {r.metric_group_id for r, _ in steps if r.metric_group_id}
    if panels:
        for gid, mid in (
            await session.execute(
                select(GroupMember.group_id, GroupMember.metric_id).where(
                    GroupMember.group_id.in_(panels)
                )
            )
        ).all():
            members.setdefault(gid, []).append(mid)
    out: dict[uuid.UUID, int] = {}
    for r, _ in steps:
        period = rules.period_days(r)
        if period is None:
            continue
        reads = [r.metric_id] if r.metric_id else members.get(r.metric_group_id, [])
        for mid in reads:
            out[mid] = min(period, out.get(mid, period))
    return out
