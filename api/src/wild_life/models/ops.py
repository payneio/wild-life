"""Operations — the standing health of the jobs that run on a schedule.

**External**, in the `docs/domain.md` sense: nothing in the domain references
this, and none of it would mean anything if the schedule went away. It exists
because `S44` does — a job that fails, or that quietly stops firing, has to be
findable from the app rather than from `journalctl`.
"""

from datetime import datetime

from sqlalchemy import DateTime, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from wild_life.db.base import Base
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey


class ScheduledJob(UUIDPrimaryKey, TimestampMixin, Base):
    """One row per job, holding where it stands — not one row per run.

    A run-per-row ledger answers the same two questions and costs a row every
    five minutes; `change_log` is 48 MB of a 71 MB database on exactly that
    bargain, and the ledger would need a retention policy nobody would write.
    What is actually asked is "is anything broken *now*", and that is state.

    **The reporter is the only writer.** The tick script reports, and the
    endpoint it calls never records its own run — a request that 500s cannot
    write the row saying it 500'd, so the one vantage that can see a failure is
    the one outside it. Two writers here would be the defect this repo has
    corrected most often.

    Staleness is the half no failure-alert can see, so the reporter declares its
    own cadence in `expect_within_seconds` and a reader compares that against
    `last_run_at`. A job erroring every five minutes and a job that has not run
    since Tuesday are equally broken and look nothing alike.
    """

    __tablename__ = "scheduled_jobs"
    __table_args__ = (UniqueConstraint("job", name="uq_scheduled_job"),)

    # The job's name as the schedule knows it, e.g. "calendar-reminders".
    job: Mapped[str] = mapped_column(Text, nullable=False)
    last_run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # Null until it has ever succeeded — which is itself worth being able to see.
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What the failure said. The tick scripts used `curl -f`, which discards the
    # response body, so a 500 arrived as "error 500" and the cause lived only in
    # the API log. The detail is the difference between knowing and looking.
    last_error: Mapped[str | None] = mapped_column(Text)
    # Zero on success. Distinguishes a flake from a thing that has been dead for
    # a day, without keeping a row per run to count them from.
    consecutive_failures: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    # How long a silence is allowed to last before this job reads as stale. The
    # reporter knows its own cadence; hard-coding a schedule in the reader would
    # be a second copy of the crontab.
    expect_within_seconds: Mapped[int | None] = mapped_column(Integer)
