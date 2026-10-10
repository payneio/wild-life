"""A protocol step that reads a metric or a panel, met by the reading itself.

S52: the weekly check-in is a step, on Today when due, and a check-in you stop
doing is a lapse on its effort. S53: the follow-up draw is a step of the trial.
The reading is the only writer of "done" — recorded from anywhere, the step is
met the same way — and a skip is still a decision with a reason (S27).

Needs the castle Postgres; rows carry the ZZ- prefix.
"""

from datetime import date, datetime, time, timedelta

from fastapi.testclient import TestClient

MARK = "ZZ-measure-step"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def _noon(day: date) -> str:
    return datetime.combine(day, time(12)).astimezone().isoformat()


def _entry(regimen: list[dict], routine_id: str) -> dict:
    return next(e for e in regimen if e["routine_id"] == routine_id)


def test_a_measurement_step_is_met_by_its_reading(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    today = date.today()
    area = _post(client, h, "/areas", name=f"{MARK} area")
    effort = _post(client, h, "/efforts", name=f"{MARK} effort", area_id=area["id"])
    try:
        proto = _post(
            client,
            h,
            "/protocols",
            name=f"{MARK} protocol",
            effort_id=effort["id"],
            start_date=(today - timedelta(days=5)).isoformat(),
        )
        metric = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} energy",
            entity_type="effort",
            entity_id=effort["id"],
        )
        # The kind follows from what it reads, as a dose's follows its drug.
        step = _post(
            client, h, "/routines", protocol_id=proto["id"], metric_id=metric["id"]
        )
        assert step["kind"] == "measurement"

        reg = client.get(f"/regimen?date={today}", headers=h).json()
        row = _entry(reg, step["id"])
        assert row["kind"] == "measurement"
        assert row["label"] == f"{MARK} energy"  # named by what it reads
        assert row["metric_id"] == metric["id"] and row["measured_at"] is None

        # It cannot be ticked: a tick beside the reading would be a second writer.
        r = client.post("/intakes", headers=h, json={"routine_id": step["id"]})
        assert r.status_code == 422, r.text

        # Recorded from anywhere — here, straight onto the metric — it is met.
        _post(
            client,
            h,
            "/metric-entries",
            metric_id=metric["id"],
            value=7,
            recorded_at=_noon(today),
        )
        row = _entry(client.get(f"/regimen?date={today}", headers=h).json(), step["id"])
        assert row["measured_at"] is not None

        standing = client.get(f"/standing/routines?effort_id={effort['id']}", headers=h)
        mine = next(s for s in standing.json() if s["routine_id"] == step["id"])
        assert mine["last_done"] == today.isoformat()

        # A step nothing has met, skipped yesterday: the days before are silence.
        unread = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} unread",
            entity_type="effort",
            entity_id=effort["id"],
        )
        quiet = _post(
            client, h, "/routines", protocol_id=proto["id"], metric_id=unread["id"]
        )
        _post(
            client,
            h,
            f"/routines/{quiet['id']}/skip?on={today - timedelta(days=1)}&reason=away",
        )
        standing = client.get(f"/standing/routines?effort_id={effort['id']}", headers=h)
        mine = next(s for s in standing.json() if s["routine_id"] == quiet["id"])
        # Started five days ago; yesterday was a decision, the four before it
        # were not.
        assert mine["last_done"] is None and mine["missed_in_a_row"] == 4
    finally:
        # Steps go with their protocol; then nothing reads the metrics.
        for p in client.get("/protocols", headers=h).json():
            if p["name"].startswith(MARK):
                client.delete(f"/protocols/{p['id']}", headers=h)
        for m in client.get(f"/metrics?entity_id={effort['id']}", headers=h).json():
            client.delete(f"/metrics/{m['id']}", headers=h)
        client.delete(f"/efforts/{effort['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)


def test_a_panel_step_is_met_by_a_sitting(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    today = date.today()
    area = _post(client, h, "/areas", name=f"{MARK} panel area")
    panel = metric = step = None
    try:
        metric = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} mood",
            entity_type="area",
            entity_id=area["id"],
        )
        panel = _post(
            client,
            h,
            "/metric-groups",
            name=f"{MARK} check-in",
            entity_type="area",
            entity_id=area["id"],
        )
        step = _post(
            client, h, "/routines", area_id=area["id"], metric_group_id=panel["id"]
        )
        assert step["kind"] == "measurement"
        row = _entry(client.get(f"/regimen?date={today}", headers=h).json(), step["id"])
        assert row["label"] == f"{MARK} check-in" and row["measured_at"] is None
        assert row["panel_size"] == 0

        # An outcome measured by a member records through the sitting.
        client.put(
            f"/metric-groups/{panel['id']}/members",
            headers=h,
            json={"metric_ids": [metric["id"]]},
        )
        outcome = _post(
            client,
            h,
            "/outcomes",
            statement=f"{MARK} rested",
            entity_type="area",
            entity_id=area["id"],
            kind="standard",
        )
        _post(
            client,
            h,
            f"/outcomes/{outcome['id']}/targets",
            metric_id=metric["id"],
            target_min=5,
        )
        ev = client.get(f"/outcomes/{outcome['id']}/evaluation", headers=h).json()
        assert ev["targets"][0]["panel_id"] == panel["id"]
        client.delete(f"/outcomes/{outcome['id']}", headers=h)

        _post(
            client,
            h,
            f"/metric-groups/{panel['id']}/readings",
            recorded_at=_noon(today),
            values=[{"metric_id": metric["id"], "value": 6}],
        )
        row = _entry(client.get(f"/regimen?date={today}", headers=h).json(), step["id"])
        assert row["measured_at"] is not None
    finally:
        if step:
            client.delete(f"/routines/{step['id']}", headers=h)
        if panel:
            client.delete(f"/metric-groups/{panel['id']}", headers=h)
        if metric:
            client.delete(f"/metrics/{metric['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)


def test_a_measurement_step_reads_exactly_one_thing(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    area = _post(client, h, "/areas", name=f"{MARK} shape area")
    try:
        metric = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} m",
            entity_type="area",
            entity_id=area["id"],
        )
        panel = _post(
            client,
            h,
            "/metric-groups",
            name=f"{MARK} p",
            entity_type="area",
            entity_id=area["id"],
        )
        for body in (
            {"kind": "measurement"},  # reads nothing
            {"kind": "activity", "metric_id": metric["id"]},  # reads, but isn't one
            {"metric_id": metric["id"], "metric_group_id": panel["id"]},  # two
        ):
            r = client.post(
                "/routines", headers=h, json={"area_id": area["id"], **body}
            )
            assert r.status_code == 422, (body, r.text)
        client.delete(f"/metric-groups/{panel['id']}", headers=h)
        client.delete(f"/metrics/{metric['id']}", headers=h)
    finally:
        client.delete(f"/areas/{area['id']}", headers=h)


def test_a_step_filled_in_after_it_is_added_takes_its_kind(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The protocol page adds a step empty and fills it in after. The kind has
    to follow, or a dose step records its doses as activities."""
    h = auth_headers
    area = _post(client, h, "/areas", name=f"{MARK} fill area")
    med = _post(client, h, "/medications", name=f"{MARK} med")
    proto = _post(client, h, "/protocols", name=f"{MARK} fill")
    try:
        metric = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} fill metric",
            entity_type="area",
            entity_id=area["id"],
        )
        step = _post(client, h, "/routines", protocol_id=proto["id"])
        assert step["kind"] == "activity"

        def patch(**body: object) -> dict:
            r = client.patch(f"/routines/{step['id']}", headers=h, json=body)
            assert r.status_code == 200, r.text
            return r.json()

        assert patch(medication_id=med["id"])["kind"] == "dose"
        assert (
            patch(medication_id=None, metric_id=metric["id"])["kind"] == "measurement"
        )
        assert patch(metric_id=None, name="walk")["kind"] == "activity"
        client.delete(f"/routines/{step['id']}", headers=h)
        client.delete(f"/metrics/{metric['id']}", headers=h)
    finally:
        client.delete(f"/protocols/{proto['id']}", headers=h)
        client.delete(f"/medications/{med['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)


def test_a_window_step_is_owed_until_met_and_overdue_after(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S53: a follow-up at week six ± a week, then every 3–12 months."""
    h = auth_headers
    today = date.today()
    area = _post(client, h, "/areas", name=f"{MARK} window area")
    effort = _post(
        client, h, "/efforts", name=f"{MARK} window effort", area_id=area["id"]
    )
    try:
        trial = _post(
            client,
            h,
            "/protocols",
            name=f"{MARK} trial",
            effort_id=effort["id"],
            start_date=(today - timedelta(days=40)).isoformat(),
        )
        ldl = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} LDL",
            entity_type="effort",
            entity_id=effort["id"],
        )
        week6 = _post(
            client,
            h,
            "/routines",
            protocol_id=trial["id"],
            metric_id=ldl["id"],
            from_start_days=42,
            from_start_window_days=7,
        )
        every = _post(
            client,
            h,
            "/routines",
            protocol_id=trial["id"],
            metric_id=ldl["id"],
            since_last_min_days=90,
            since_last_max_days=365,
        )
        # A drawn-once panel 400 days before the trial counts as the last one.
        _post(
            client,
            h,
            "/metric-entries",
            metric_id=ldl["id"],
            value=140,
            recorded_at=_noon(today - timedelta(days=400)),
        )
        reg = client.get(f"/regimen?date={today}", headers=h).json()
        six = _entry(reg, week6["id"])
        assert six["due_by"] == (today + timedelta(days=9)).isoformat()
        overdue = _entry(reg, every["id"])
        assert overdue["due_by"] == (today - timedelta(days=35)).isoformat()
        standing = client.get(
            f"/standing/routines?effort_id={effort['id']}", headers=h
        ).json()
        by_id = {s["routine_id"]: s for s in standing}
        assert by_id[every["id"]]["overdue_since"] == overdue["due_by"]
        assert by_id[week6["id"]]["overdue_since"] is None

        # One draw today meets both: shown done today, owed by neither after.
        _post(
            client,
            h,
            "/metric-entries",
            metric_id=ldl["id"],
            value=98,
            recorded_at=_noon(today),
        )
        reg = client.get(f"/regimen?date={today}", headers=h).json()
        assert _entry(reg, week6["id"])["measured_at"] is not None
        assert _entry(reg, every["id"])["measured_at"] is not None
        tomorrow = client.get(
            f"/regimen?date={today + timedelta(days=1)}", headers=h
        ).json()
        assert not {week6["id"], every["id"]} & {e["routine_id"] for e in tomorrow}

        # Timed one way: a window with a calendar cadence is refused.
        r = client.patch(
            f"/routines/{every['id']}", headers=h, json={"days_of_week": ["sun"]}
        )
        assert r.status_code == 422, r.text
        r = client.patch(
            f"/routines/{every['id']}", headers=h, json={"from_start_days": 10}
        )
        assert r.status_code == 422, r.text
    finally:
        for p in client.get("/protocols", headers=h).json():
            if p["name"].startswith(MARK):
                client.delete(f"/protocols/{p['id']}", headers=h)
        for m in client.get(f"/metrics?entity_id={effort['id']}", headers=h).json():
            client.delete(f"/metrics/{m['id']}", headers=h)
        client.delete(f"/efforts/{effort['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)


def test_a_logged_practice_cannot_change_what_it_is(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """2026-10-09: one click on the editor's Dose/Activity switch cleared the
    neomycin step's medication, leaving 17 logged doses under an "activity".
    Once logged, a practice keeps its kind; a change goes forward by revision."""
    h = auth_headers
    med = _post(client, h, "/medications", name=f"{MARK} neomycin")
    proto = _post(client, h, "/protocols", name=f"{MARK} logged")
    try:
        step = _post(
            client,
            h,
            "/routines",
            protocol_id=proto["id"],
            medication_id=med["id"],
            amount=1,
        )
        assert step["kind"] == "dose"
        # Unlogged, it may still change: it is still being written.
        r = client.patch(f"/routines/{step['id']}", headers=h, json={"amount": 2})
        assert r.status_code == 200, r.text
        _post(client, h, "/intakes", routine_id=step["id"])
        r = client.patch(
            f"/routines/{step['id']}",
            headers=h,
            json={"medication_id": None, "amount": None, "unit": None, "name": "x"},
        )
        assert r.status_code == 409, r.text
        assert (
            client.get(f"/routines/{step['id']}", headers=h).json()["medication_id"]
            == med["id"]
        )
        # The amount, a correction, still edits in place.
        r = client.patch(f"/routines/{step['id']}", headers=h, json={"amount": 1})
        assert r.status_code == 200, r.text
    finally:
        client.delete(f"/protocols/{proto['id']}", headers=h)
        client.delete(f"/medications/{med['id']}", headers=h)
