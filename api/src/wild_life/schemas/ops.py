"""Schemas for the scheduled-job ledger."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

# What a job's standing amounts to. Derived on read, never stored: `stale` is a
# fact about the clock, so a stored copy would be wrong within a minute of being
# written — the same reason a lapse is derived from absence rather than recorded.
JobState = Literal["ok", "failing", "stale", "never_run"]


class JobReport(BaseModel):
    """What a tick reports about the run that just finished."""

    ok: bool
    # The failure, in the reporter's own words — an HTTP status and the response
    # body it carried. Ignored when `ok`.
    detail: str | None = None
    # How long a silence is allowed before this job reads as stale. Omit to leave
    # the previous value standing, so a caller that does not know its own cadence
    # cannot erase one that was set.
    expect_within_seconds: int | None = None


class JobStanding(BaseModel):
    """Where a job stands, as a reader needs it."""

    model_config = ConfigDict(from_attributes=True)

    job: str
    state: JobState
    last_run_at: datetime | None = None
    last_ok_at: datetime | None = None
    last_error: str | None = None
    consecutive_failures: int = 0
    expect_within_seconds: int | None = None
    # Seconds since the last run, so a reader can say "3 days" without doing
    # clock arithmetic against a server whose zone it does not know.
    silent_for_seconds: int | None = None
