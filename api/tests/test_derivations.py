"""Metrics that read themselves.

Needs the castle Postgres. Everything created here is prefixed with MARK and
deleted in a `finally`, since these run against the real database.
"""

from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient

MARK = "ZZ-derived-test"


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


def test_a_derived_metric_must_name_a_computation(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Derived with no derivation reads nothing, and has no entry to correct it."""
    areas: list[str] = []
    try:
        area = _post(client, auth_headers, "/areas", name=f"{MARK} area0")
        areas.append(area["id"])
        bad = client.post(
            "/metrics",
            headers=auth_headers,
            json={
                "name": f"{MARK} nameless",
                "entity_type": "area",
                "entity_id": area["id"],
                "source": "derived",
            },
        )
        assert bad.status_code == 422, bad.text

        # And the converse: a manual metric with a derivation is equally confused.
        also_bad = client.post(
            "/metrics",
            headers=auth_headers,
            json={
                "name": f"{MARK} confused",
                "entity_type": "area",
                "entity_id": area["id"],
                "source": "manual",
                "derivation": "task_throughput",
            },
        )
        assert also_bad.status_code == 422, also_bad.text
    finally:
        for a in areas:
            client.delete(f"/areas/{a}", headers=auth_headers)


def test_task_throughput_counts_completed_work_per_week(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The reading arrives without anyone typing it."""
    owner = auth_headers
    areas: list[str] = []
    tasks: list[str] = []
    metrics: list[str] = []
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} area1")
        areas.append(area["id"])
        m = _post(
            client,
            owner,
            "/metrics",
            name=f"{MARK} throughput",
            entity_type="area",
            entity_id=area["id"],
            source="derived",
            derivation="task_throughput",
            unit="tasks/week",
        )
        metrics.append(m["id"])

        # A brand-new area has shipped nothing — but the window still exists, so
        # the series is a run of honest zeroes rather than an absence.
        series = client.get(f"/metrics/{m['id']}/series", headers=owner).json()
        assert len(series) == 26
        assert {p["value"] for p in series} == {0.0}

        # Completed *yesterday*, which lands in last week's bucket one day in
        # seven — so assert on the window's total and on which bucket moved,
        # rather than on "the last one". A test that only passes six days a week
        # is worse than no test.
        now = datetime.now(UTC)
        for i in range(3):
            t = _post(
                client,
                owner,
                "/tasks",
                title=f"{MARK} shipped {i}",
                area_id=area["id"],
            )
            _post(
                client,
                owner,
                f"/tasks/{t['id']}/complete",
                at=(now - timedelta(days=1)).isoformat(),
            )
            tasks.append(t["id"])

        series = client.get(f"/metrics/{m['id']}/series", headers=owner).json()
        assert sum(p["value"] for p in series) == 3.0, series[-3:]
        # Yesterday is in this week or the one before it, never further back.
        assert {p["value"] for p in series[-2:]} != {0.0}, series[-3:]

        # Nothing was written to metric_entries — the number is computed, and the
        # entries list stays empty because a derived metric has none.
        entries = client.get(f"/metrics/{m['id']}/entries", headers=owner).json()
        assert entries == []
    finally:
        for t in tasks:
            client.delete(f"/tasks/{t}", headers=owner)
        for mid in metrics:
            client.delete(f"/metrics/{mid}", headers=owner)
        for a in areas:
            client.delete(f"/areas/{a}", headers=owner)


def test_an_outcome_reads_a_derived_metric_like_any_other(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The point of deriving: downstream can't tell, and shouldn't."""
    owner = auth_headers
    areas: list[str] = []
    tasks: list[str] = []
    metrics: list[str] = []
    outcomes: list[str] = []
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} area2")
        areas.append(area["id"])
        m = _post(
            client,
            owner,
            "/metrics",
            name=f"{MARK} weekly ship rate",
            entity_type="area",
            entity_id=area["id"],
            source="derived",
            derivation="task_throughput",
            unit="tasks/week",
        )
        metrics.append(m["id"])
        o = _post(
            client,
            owner,
            "/outcomes",
            statement=f"{MARK} ship at least 2 things a week",
            kind="standard",
            entity_type="area",
            entity_id=area["id"],
            metric_id=m["id"],
            target_min=2,
        )
        outcomes.append(o["id"])

        # Nothing shipped this week: the claim is breached, not unmeasured.
        got = client.get(f"/outcomes/{o['id']}/evaluation", headers=owner).json()
        assert got["state"] == "breached"
        assert got["targets"][0]["latest_value"] == 0.0

        # Stamped now, so the reading is in the current week whatever day it is —
        # the verdict reads the *latest* bucket, so this one can't drift across a
        # week boundary the way a back-dated completion would.
        for i in range(2):
            t = _post(
                client,
                owner,
                "/tasks",
                title=f"{MARK} done {i}",
                area_id=area["id"],
            )
            _post(client, owner, f"/tasks/{t['id']}/complete")
            tasks.append(t["id"])

        got = client.get(f"/outcomes/{o['id']}/evaluation", headers=owner).json()
        assert got["state"] == "met"
        assert got["targets"][0]["latest_value"] == 2.0
    finally:
        for t in tasks:
            client.delete(f"/tasks/{t}", headers=owner)
        for oid in outcomes:
            client.delete(f"/outcomes/{oid}", headers=owner)
        for mid in metrics:
            client.delete(f"/metrics/{mid}", headers=owner)
        for a in areas:
            client.delete(f"/areas/{a}", headers=owner)


def test_routine_adherence_counts_each_routine_each_day(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Two daily routines, both done every day last week: 100%, not 50%.

    "Done" counted distinct dates across every routine, so it could never pass
    seven a week while "expected" summed all of them — the Health area's
    adherence read 2% (2026-10-07). And a paused protocol expects nothing.
    """
    owner = auth_headers
    made: dict[str, list[str]] = {
        "areas": [],
        "efforts": [],
        "protocols": [],
        "routines": [],
    }
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} adherence area")
        made["areas"].append(area["id"])
        effort = _post(
            client, owner, "/efforts", name=f"{MARK} regimen", area_id=area["id"]
        )
        made["efforts"].append(effort["id"])
        start = (date.today() - timedelta(days=21)).isoformat()
        live = _post(
            client,
            owner,
            "/protocols",
            name=f"{MARK} kept",
            effort_id=effort["id"],
            start_date=start,
        )
        paused = _post(
            client,
            owner,
            "/protocols",
            name=f"{MARK} paused",
            effort_id=effort["id"],
            start_date=start,
        )
        made["protocols"] += [live["id"], paused["id"]]
        steps = [
            _post(
                client,
                owner,
                "/routines",
                name=f"{MARK} step {n}",
                kind="activity",
                protocol_id=live["id"],
            )
            for n in range(2)
        ]
        idle = _post(
            client,
            owner,
            "/routines",
            name=f"{MARK} idle",
            kind="activity",
            protocol_id=paused["id"],
        )
        made["routines"] += [s["id"] for s in steps] + [idle["id"]]
        r = client.patch(
            f"/protocols/{paused['id']}", headers=owner, json={"paused": True}
        )
        assert r.status_code == 200, r.text
        monday = date.today() - timedelta(days=date.today().weekday() + 7)
        for n in range(7):
            for s in steps:
                _post(
                    client,
                    owner,
                    "/intakes",
                    routine_id=s["id"],
                    scheduled_date=(monday + timedelta(days=n)).isoformat(),
                )
        m = _post(
            client,
            owner,
            "/metrics",
            name=f"{MARK} adherence",
            entity_type="area",
            entity_id=area["id"],
            source="derived",
            derivation="routine_adherence",
        )
        series = client.get(f"/metrics/{m['id']}/series", headers=owner).json()
        # A week's point is stamped at its end.
        sunday = (monday + timedelta(days=6)).isoformat()
        last_week = [p for p in series if p["recorded_at"][:10] == sunday]
        assert last_week and last_week[0]["value"] == 100.0, series[-3:]
        client.delete(f"/metrics/{m['id']}", headers=owner)
    finally:
        for rid in made["routines"]:
            client.delete(f"/routines/{rid}", headers=owner)
        for pid in made["protocols"]:
            client.delete(f"/protocols/{pid}", headers=owner)
        for eid in made["efforts"]:
            client.delete(f"/efforts/{eid}", headers=owner)
        for aid in made["areas"]:
            client.delete(f"/areas/{aid}", headers=owner)
