"""The scheduled-job ledger — S44.

A job reports its own outcome here after each run, and the app reads back where
everything stands. Two endpoints, because there are two questions and the second
is the one that was unanswerable: *did it fail*, and *has it run at all*.

**The reporter is the only writer.** No tick endpoint records its own run — a
request that 500s cannot write the row saying it did, which is exactly the case
this exists for. The observation has to come from outside the thing observed.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from wild_life.db.session import get_session
from wild_life.models.ops import ScheduledJob
from wild_life.schemas.ops import JobReport, JobStanding, JobState

router = APIRouter(prefix="/ops", tags=["ops"])

# A job with no declared cadence that has been silent this long is stale anyway.
# Every job here runs at least daily; a fortnight is well past any of them and
# well short of asserting something about a box that was simply switched off.
_DEFAULT_SILENCE_SECONDS = 14 * 24 * 60 * 60


def _standing(row: ScheduledJob, now: datetime) -> JobStanding:
    """Where one job stands. `state` is derived, never stored — see JobState."""
    silent = int((now - row.last_run_at).total_seconds())
    allowed = row.expect_within_seconds or _DEFAULT_SILENCE_SECONDS
    if row.consecutive_failures > 0:
        # Failing beats stale: a job erroring every five minutes is also, after
        # a while, one that has not succeeded in a long time, and the error is
        # the more useful of the two things to say.
        state: JobState = "failing"
    elif silent > allowed:
        state = "stale"
    elif row.last_ok_at is None:
        state = "never_run"
    else:
        state = "ok"
    return JobStanding(
        job=row.job,
        state=state,
        last_run_at=row.last_run_at,
        last_ok_at=row.last_ok_at,
        last_error=row.last_error,
        consecutive_failures=row.consecutive_failures,
        expect_within_seconds=row.expect_within_seconds,
        silent_for_seconds=silent,
    )


async def record_job(
    session: AsyncSession, job: str, payload: JobReport
) -> ScheduledJob:
    """Upsert one job's standing. The reporter calls this — `POST /ops/jobs`
    for an external tick, directly for a loop running inside the API."""
    now = datetime.now(UTC)
    values = {
        "job": job,
        "last_run_at": now,
        "last_ok_at": now if payload.ok else None,
        "last_error": None if payload.ok else payload.detail,
        "consecutive_failures": 0 if payload.ok else 1,
        "expect_within_seconds": payload.expect_within_seconds,
    }
    # On conflict the counter accumulates and `last_ok_at` is only advanced by a
    # success — so "failing since" survives across runs without a row per run.
    # `expect_within_seconds` falls back to what is already there, so a reporter
    # that omits it cannot erase a cadence someone else declared.
    updates = {
        "last_run_at": now,
        "last_ok_at": now if payload.ok else ScheduledJob.last_ok_at,
        "last_error": None if payload.ok else payload.detail,
        "consecutive_failures": 0
        if payload.ok
        else ScheduledJob.consecutive_failures + 1,
        "expect_within_seconds": (
            payload.expect_within_seconds
            if payload.expect_within_seconds is not None
            else ScheduledJob.expect_within_seconds
        ),
    }
    row = (
        await session.execute(
            insert(ScheduledJob)
            .values(**values)
            .on_conflict_do_update(constraint="uq_scheduled_job", set_=updates)
            .returning(ScheduledJob)
        )
    ).scalar_one()
    await session.flush()
    return row


@router.post("/jobs/{job}", response_model=JobStanding, operation_id="ops_report_job")
async def report_job(
    job: str, payload: JobReport, session: AsyncSession = Depends(get_session)
) -> JobStanding:
    """Record how a scheduled job's latest run went.

    Upserted on the job name: one row per job, not one per run. `change_log` is
    48 MB of a 71 MB database on the other bargain, and a five-minute tick would
    outgrow it inside a year to answer a question that is about *now*.
    """
    row = await record_job(session, job, payload)
    return _standing(row, row.last_run_at)


@router.get("/jobs", response_model=list[JobStanding], operation_id="ops_list_jobs")
async def list_jobs(session: AsyncSession = Depends(get_session)) -> list[JobStanding]:
    """Every job's standing, worst first — the order a banner reads them in."""
    now = datetime.now(UTC)
    rows = (
        await session.execute(select(ScheduledJob).order_by(ScheduledJob.job))
    ).scalars()
    standings = [_standing(r, now) for r in rows]
    rank = {"failing": 0, "stale": 1, "never_run": 2, "ok": 3}
    return sorted(standings, key=lambda s: (rank[s.state], s.job))
