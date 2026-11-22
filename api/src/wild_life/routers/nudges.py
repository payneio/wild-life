"""Proactive nudges — a once-a-day morning digest pushed to subscribed devices.

Reuses the Web Push plumbing (VAPID, subscriptions) from the reminders module.
Deduped per day via SentNudge so re-ticks don't resend.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life import push
from wild_life.db.session import get_session
from wild_life.days import local_day, local_midnight
from wild_life.routers.occurrences import collect
from wild_life.models.people import Person
from wild_life.models.push import SentNudge
from wild_life.models.tasks import Task
from wild_life.notify import notify
from wild_life.regimen import compute_regimen

log = logging.getLogger("wild_life.nudges")

router = APIRouter(prefix="/nudges", tags=["nudges"])


async def _count(session: AsyncSession, stmt) -> int:
    return int((await session.scalar(stmt)) or 0)


async def _digest_lines(session: AsyncSession, today: date) -> list[str]:
    # The day as you live it, not as UTC has it: a UTC window opens at four
    # in the afternoon the day before, Pacific (`days.py`).
    start = local_midnight(today)
    end = local_midnight(today + timedelta(days=1)) - timedelta(microseconds=1)
    mmdd = today.strftime("%m-%d")

    # Counted from moments, and through the same expansion the calendar draws:
    # a recurring meeting today is a projection, not a row, so a plain count of
    # stored moments would say the day was empty.
    events_n = len(await collect(session, start, end, kind=["occasion"]))
    tasks_n = await _count(
        session,
        select(func.count())
        .select_from(Task)
        .where(
            or_(Task.due_date == today, Task.scheduled_date == today),
            Task.ending.is_(None),
        ),
    )
    followups_n = await _count(session, select(func.count())) + await _count(
        session, select(func.count())
    )
    regimen = await compute_regimen(session, today)
    meds_n = len(
        {d.medication_id for d in regimen if d.kind in ("medication", "supplement")}
    )
    bdays_n = await _count(
        session,
        select(func.count())
        .select_from(Person)
        .where(func.to_char(Person.birthday, "MM-DD") == mmdd),
    )

    lines = []
    if events_n:
        lines.append(f"{events_n} event{'s' if events_n != 1 else ''}")
    if tasks_n:
        lines.append(f"{tasks_n} task{'s' if tasks_n != 1 else ''} due")
    if followups_n:
        lines.append(f"{followups_n} follow-up{'s' if followups_n != 1 else ''}")
    if meds_n:
        lines.append(f"{meds_n} meds")
    if bdays_n:
        lines.append(f"🎂 {bdays_n} birthday{'s' if bdays_n != 1 else ''}")
    return lines


@router.post("/digest")
async def digest(session: AsyncSession = Depends(get_session)) -> dict:
    """Send today's one-line agenda digest as a push (once per day)."""
    today = local_day(datetime.now(UTC))
    already = await session.scalar(
        select(SentNudge).where(
            SentNudge.kind == "digest", SentNudge.nudge_date == today
        )
    )
    if already is not None:
        return {"sent": False, "reason": "already sent today"}

    lines = await _digest_lines(session, today)
    body = " · ".join(lines) if lines else "Nothing scheduled — a clear day."
    payload = {
        "kind": "digest",
        "title": "Good morning ☀️",
        "body": body,
        "url": "/today",
        "tag": f"digest-{today.isoformat()}",
    }

    if not push.is_enabled():
        return {"sent": False, "reason": "push disabled", "body": body}

    result = await notify(session, payload)
    session.add(SentNudge(kind="digest", nudge_date=today))
    return {"sent": True, "body": body, "pushes": result.sent, "pruned": result.pruned}
