"""Metric entries as instants, and the cadence that drives the overdue check.

Needs the castle Postgres. Everything created here is prefixed with MARK and
deleted in a `finally`, since these run against the real database.
"""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

MARK = "ZZ-metric-test"


_TARGET_FIELDS = ("metric_id", "target_min", "target_max", "baseline")


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    """POST and return the row. An outcome posted with `metric_id` (and a band)
    is created as the outcome plus its first target — the shape the migration
    gave every existing outcome — so these tests read as "an outcome measured
    by m" without spelling out the two writes each time."""
    target = (
        {k: body.pop(k) for k in _TARGET_FIELDS if k in body}
        if path == "/outcomes"
        else {}
    )
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    row = r.json()
    if target.get("metric_id"):
        t = client.post(f"/outcomes/{row['id']}/targets", headers=headers, json=target)
        assert t.status_code == 201, t.text
        row = client.get(f"/outcomes/{row['id']}", headers=headers).json()
    return row


def _rooted_metric(client: TestClient, headers: dict, areas: list[str], **body) -> dict:
    """A metric measures something, so it needs a root. These tests don't care
    which — they're about readings and cadence — so each gets a scratch area."""
    area = _post(client, headers, "/areas", name=f"{MARK} root {len(areas)}")
    areas.append(area["id"])
    return _post(
        client, headers, "/metrics", entity_type="area", entity_id=area["id"], **body
    )


def test_two_readings_the_same_day_stay_distinct(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The reason `recorded_at` is an instant: a metric read several times a day.

    Under the old `entry_date` these two rows were indistinguishable — same day,
    and nothing else to tell them apart or order them by.
    """
    owner = auth_headers
    metrics: list[str] = []
    areas: list[str] = []
    try:
        m = _rooted_metric(
            client, owner, areas, name=f"{MARK} blood pressure", unit="mmHg"
        )
        metrics.append(m["id"])

        morning = "2026-03-04T15:12:00Z"  # 07:12 local
        evening = "2026-03-04T22:03:00Z"  # 14:03 local
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=128,
            recorded_at=evening,
        )
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=141,
            recorded_at=morning,
        )

        got = client.get(f"/metrics/{m['id']}/entries", headers=owner).json()
        assert len(got) == 2, got
        # Nested listing is chronological, so the sparkline reads left-to-right.
        assert [e["value"] for e in got] == [141.0, 128.0], got
        stamps = [datetime.fromisoformat(e["recorded_at"]) for e in got]
        assert stamps[0] < stamps[1]
        # Tz-aware round-trip: the moment survives, not just the day.
        assert all(s.tzinfo is not None for s in stamps)
        assert stamps[0] == datetime.fromisoformat(morning)
    finally:
        for mid in metrics:
            client.delete(f"/metrics/{mid}", headers=owner)  # cascades to entries
        for aid in areas:
            client.delete(f"/areas/{aid}", headers=owner)


def test_review_dashboard_flags_readings_a_step_is_owed(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """How often a metric is read is said by the step that asks for it. Three
    cases that must differ: never read, read long ago, read just now."""
    owner = auth_headers
    metrics: list[str] = []
    areas: list[str] = []
    steps: list[str] = []
    try:
        made = {
            k: _rooted_metric(client, owner, areas, name=f"{MARK} {k}")
            for k in ("never", "stale", "fresh")
        }
        metrics += [m["id"] for m in made.values()]
        started = (datetime.now(UTC) - timedelta(days=30)).date().isoformat()
        step = {
            k: _post(
                client,
                owner,
                "/routines",
                metric_id=m["id"],
                area_id=m["entity_id"],
                interval_days=7,
                start_date=started,
            )
            for k, m in made.items()
        }
        steps += [r["id"] for r in step.values()]

        now = datetime.now(UTC)
        for k, when in (("stale", now - timedelta(days=30)), ("fresh", now)):
            _post(
                client,
                owner,
                "/metric-entries",
                metric_id=made[k]["id"],
                value=1,
                recorded_at=when.isoformat(),
            )

        dash = client.get("/review-dashboard", headers=owner).json()
        overdue = {row["id"] for row in dash["readings_overdue"]}
        assert step["never"]["id"] in overdue, "a weekly step never met is overdue"
        assert step["stale"]["id"] in overdue, "30 days since a weekly reading"
        assert step["fresh"]["id"] not in overdue, "read today — nothing owed"
    finally:
        for rid in steps:
            client.delete(f"/routines/{rid}", headers=owner)
        for mid in metrics:
            client.delete(f"/metrics/{mid}", headers=owner)
        for aid in areas:
            client.delete(f"/areas/{aid}", headers=owner)


def test_a_metric_no_step_asks_for_is_never_nagged_about(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Most metrics are read when there is something to read. With no step
    asking, an old reading is just an old reading."""
    owner = auth_headers
    metrics: list[str] = []
    areas: list[str] = []
    try:
        m = _rooted_metric(client, owner, areas, name=f"{MARK} quiet")
        metrics.append(m["id"])
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=1,
            recorded_at=(datetime.now(UTC) - timedelta(days=400)).isoformat(),
        )
        dash = client.get("/review-dashboard", headers=owner).json()
        assert m["name"] not in {row["name"] for row in dash["readings_overdue"]}
    finally:
        for mid in metrics:
            client.delete(f"/metrics/{mid}", headers=owner)
        for aid in areas:
            client.delete(f"/areas/{aid}", headers=owner)
