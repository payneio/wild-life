"""One-time backfill: reattach dose/reading payloads to moments that lost them.

`moment_doses` and `moment_readings` hold the *content* of a dose or a
measurement — the medication and its amount, the metric and its value. A dose
moment is untitled, so that payload is the whole of what it says; without it the
timeline renders the bare word "Dose".

For a window before the inline-recording write path settled, dose and
measurement moments were written while their payload row was not, and the two
tables emptied out while the moments kept accruing (see the invariants in
`tests/test_moment_invariants.py::TestPayloadBelongsToThePairing`). The source
rows — `routine_instances`, `metric_entries`, `group_readings` — kept the amount
and the value all along, so the payload is reconstructable.

This does not hand-write the reattachment. It replays each source row through the
same `record_*` functions the live write path uses, which upsert on
`source_ref`/`link_id` and are pinned by `tests/test_record_moments.py`. Running
it twice is a no-op; running it is the safe way to make the invariant true,
because the mapping it uses is the one the app already trusts.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import AsyncSessionLocal
from wild_life.models.metric_groups import GroupReading
from wild_life.models.metrics import MetricEntry
from wild_life.models.moments import Moment
from wild_life.models.routines import Routine, RoutineInstance
from wild_life.record_moments import (
    record_metric_entry,
    record_reading,
    record_routine_instance,
)


async def _backfill_doses(session: AsyncSession) -> int:
    """Every `dose` moment, replayed from the routine instance it names.

    Scoped to moments that actually lack a dose payload would be tidier, but the
    replay is idempotent, so re-recording one that already has its amount costs a
    no-op upsert and keeps this a straight walk over the source rows.
    """
    result = await session.execute(
        select(Moment.source_ref).where(Moment.kind == "dose")
    )
    count = 0
    for (source_ref,) in result:
        if not source_ref or not source_ref.startswith("routine_instance:"):
            continue
        inst_id = source_ref.split(":", 1)[1]
        inst = await session.get(RoutineInstance, inst_id)
        if inst is None:
            continue
        routine = (
            await session.get(Routine, inst.routine_id) if inst.routine_id else None
        )
        await record_routine_instance(session, inst, routine)
        count += 1
    return count


async def _backfill_readings(session: AsyncSession) -> int:
    """Every `measurement` moment, replayed from its metric entry or group reading.

    A standalone entry replays through `record_metric_entry`; a panel replays
    through `record_reading` with all of its entries at once, because the reading
    keys on the link and a partial replay would drop the rest of the panel.
    """
    count = 0

    entries = await session.execute(
        select(MetricEntry).where(MetricEntry.group_reading_id.is_(None))
    )
    for entry in entries.scalars():
        await record_metric_entry(session, entry)
        count += 1

    readings = await session.execute(select(GroupReading))
    for reading in readings.scalars():
        members = await session.execute(
            select(MetricEntry.metric_id, MetricEntry.value).where(
                MetricEntry.group_reading_id == reading.id
            )
        )
        values = [(metric_id, value) for metric_id, value in members]
        if not values:
            continue
        await record_reading(
            session,
            reading_id=reading.id,
            recorded_at=reading.recorded_at,
            context=reading.context,
            values=values,
        )
        count += 1
    return count


async def run() -> tuple[int, int]:
    """Backfill both payload kinds in one transaction. Returns (doses, readings)."""
    async with AsyncSessionLocal() as session:
        doses = await _backfill_doses(session)
        readings = await _backfill_readings(session)
        await session.commit()
        return doses, readings


def main() -> None:
    doses, readings = asyncio.run(run())
    print(f"backfilled {doses} dose moments and {readings} measurement moments")


if __name__ == "__main__":
    main()
