"""The scheduled-job ledger — S44.

Two questions, and the second is the one that was unanswerable before: *did it
fail*, and *has it run at all*. A job erroring every five minutes and a job that
has not fired since Tuesday are equally broken and look nothing alike, so a
failure-only alert cannot see the second no matter how loud it is.

Writes to the real castle Postgres like the rest of the suite; job names are
`ZZ-` prefixed and removed in a `finally`.
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life.config import settings

MARK = "ZZ-job"


@pytest.fixture
def cleanup(require_db: None):  # noqa: ANN201 - yields nothing, sweeps on exit
    yield
    eng = create_engine(settings.sync_database_url, future=True)
    with eng.begin() as conn:
        conn.execute(text("DELETE FROM wild_life.scheduled_jobs WHERE job LIKE 'ZZ-%'"))
    eng.dispose()


def _report(client: TestClient, h: dict, job: str, **body: object) -> dict:
    r = client.post(f"/ops/jobs/{job}", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _standing(client: TestClient, h: dict, job: str) -> dict:
    rows = client.get("/ops/jobs", headers=h).json()
    return next(row for row in rows if row["job"] == job)


def test_a_failing_job_says_what_went_wrong(
    client: TestClient, auth_headers: dict, cleanup: None
) -> None:
    """The detail is the point. `curl -f` discarded the response body, so the
    reminder tick's 500 read as "error 22" and the cause — a column that no
    longer existed — was only ever in the API log."""
    job = f"{MARK}-failing"
    _report(client, auth_headers, job, ok=True, expect_within_seconds=900)
    assert _standing(client, auth_headers, job)["state"] == "ok"

    got = _report(
        client,
        auth_headers,
        job,
        ok=False,
        detail="HTTP 500: column sent_reminders.moment_id does not exist",
    )
    assert got["state"] == "failing"
    assert "moment_id does not exist" in got["last_error"]

    # Consecutive failures accumulate without a row per run, so "failing since"
    # survives — and the last success is not overwritten by a failure.
    again = _report(client, auth_headers, job, ok=False, detail="HTTP 500: again")
    assert again["consecutive_failures"] == 2
    assert again["last_ok_at"] is not None

    recovered = _report(client, auth_headers, job, ok=True)
    assert recovered["state"] == "ok"
    assert recovered["consecutive_failures"] == 0
    assert recovered["last_error"] is None


def test_a_job_that_stopped_firing_reads_as_stale(
    client: TestClient, auth_headers: dict, cleanup: None
) -> None:
    """The half no failure-alert can see.

    Nothing fails when a timer is disabled or the box sleeps — there is simply
    no report, and silence is indistinguishable from health unless something
    asks how long it has been.
    """
    job = f"{MARK}-stale"
    _report(client, auth_headers, job, ok=True, expect_within_seconds=900)
    assert _standing(client, auth_headers, job)["state"] == "ok"

    # Age the last run past its declared cadence. Reaching past the API because
    # the alternative is a test that sleeps for fifteen minutes.
    eng = create_engine(settings.sync_database_url, future=True)
    with eng.begin() as conn:
        conn.execute(
            text("UPDATE wild_life.scheduled_jobs SET last_run_at = :t WHERE job = :j"),
            {"t": datetime.now(UTC) - timedelta(hours=6), "j": job},
        )
    eng.dispose()

    stale = _standing(client, auth_headers, job)
    assert stale["state"] == "stale"
    assert stale["silent_for_seconds"] > 900


def test_a_reporter_that_omits_its_cadence_does_not_erase_one(
    client: TestClient, auth_headers: dict, cleanup: None
) -> None:
    """Otherwise one caller that does not know the schedule silently turns off
    staleness detection for a job that had it."""
    job = f"{MARK}-cadence"
    _report(client, auth_headers, job, ok=True, expect_within_seconds=900)
    got = _report(client, auth_headers, job, ok=True)
    assert got["expect_within_seconds"] == 900


def test_the_worst_job_is_listed_first(
    client: TestClient, auth_headers: dict, cleanup: None
) -> None:
    """A banner reads from the top, so the order has to be the severity."""
    _report(client, auth_headers, f"{MARK}-a-ok", ok=True)
    _report(client, auth_headers, f"{MARK}-z-bad", ok=False, detail="HTTP 500")
    rows = [
        r
        for r in client.get("/ops/jobs", headers=auth_headers).json()
        if r["job"].startswith(MARK)
    ]
    assert rows[0]["job"] == f"{MARK}-z-bad"
