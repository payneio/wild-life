"""Evaluating an outcome — one rule per kind, and the honest states in between.

Needs the castle Postgres. Everything created here is prefixed with MARK and
deleted in a `finally`, since these run against the real database.
"""

from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient

MARK = "ZZ-outcome-test"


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


def _evaluate(client: TestClient, headers: dict, outcome_id: str) -> dict:
    r = client.get(f"/outcomes/{outcome_id}/evaluation", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _cleanup(client: TestClient, headers: dict, kind: str, ids: list[str]) -> None:
    for i in ids:
        client.delete(f"/{kind}/{i}", headers=headers)


def test_standard_is_in_band_or_breached(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A standard has no deadline and no progress — it holds or it doesn't."""
    owner = auth_headers
    areas: list[str] = []
    metrics: list[str] = []
    outcomes: list[str] = []
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} area")
        areas.append(area["id"])
        m = _post(
            client,
            owner,
            "/metrics",
            name=f"{MARK} systolic",
            entity_type="area",
            entity_id=area["id"],
            unit="mmHg",
            reference_min=90,
            reference_max=130,
        )
        metrics.append(m["id"])
        o = _post(
            client,
            owner,
            "/outcomes",
            statement=f"{MARK} blood pressure in range",
            kind="standard",
            entity_type="area",
            entity_id=area["id"],
            metric_id=m["id"],
            target_min=90,
            target_max=130,
        )
        outcomes.append(o["id"])

        # Bound to an instrument that has never been read — not the same thing as
        # having no instrument.
        assert _evaluate(client, owner, o["id"])["state"] == "no_readings"

        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=118,
            recorded_at=datetime.now(UTC).isoformat(),
        )
        got = _evaluate(client, owner, o["id"])
        assert got["state"] == "met"
        assert got["targets"][0]["latest_value"] == 118
        # The world's band rides along, so a surface can draw both.
        assert (
            got["targets"][0]["reference_min"],
            got["targets"][0]["reference_max"],
        ) == (90, 130)

        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=147,
            recorded_at=(datetime.now(UTC) + timedelta(minutes=1)).isoformat(),
        )
        assert _evaluate(client, owner, o["id"])["state"] == "breached"
    finally:
        _cleanup(client, owner, "outcomes", outcomes)
        _cleanup(client, owner, "metrics", metrics)
        _cleanup(client, owner, "areas", areas)


def test_one_sided_band_only_constrains_its_side(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """ "Under 100" is a ceiling alone — zero is not a breach."""
    owner = auth_headers
    areas: list[str] = []
    metrics: list[str] = []
    outcomes: list[str] = []
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} area2")
        areas.append(area["id"])
        m = _post(
            client,
            owner,
            "/metrics",
            name=f"{MARK} ldl",
            entity_type="area",
            entity_id=area["id"],
            unit="mg/dL",
        )
        metrics.append(m["id"])
        o = _post(
            client,
            owner,
            "/outcomes",
            statement=f"{MARK} LDL under 100",
            kind="standard",
            entity_type="area",
            entity_id=area["id"],
            metric_id=m["id"],
            target_max=100,
        )
        outcomes.append(o["id"])
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=4,
            recorded_at=datetime.now(UTC).isoformat(),
        )
        assert _evaluate(client, owner, o["id"])["state"] == "met"
    finally:
        _cleanup(client, owner, "outcomes", outcomes)
        _cleanup(client, owner, "metrics", metrics)
        _cleanup(client, owner, "areas", areas)


def test_target_progresses_downward_and_can_be_overdue(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Falling towards a ceiling counts as progress — 330 → 100 is 0% to 100%."""
    owner = auth_headers
    areas: list[str] = []
    metrics: list[str] = []
    outcomes: list[str] = []
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} area3")
        areas.append(area["id"])
        m = _post(
            client,
            owner,
            "/metrics",
            name=f"{MARK} trig",
            entity_type="area",
            entity_id=area["id"],
            unit="mg/dL",
        )
        metrics.append(m["id"])
        o = _post(
            client,
            owner,
            "/outcomes",
            statement=f"{MARK} triglycerides under 100",
            kind="target",
            entity_type="area",
            entity_id=area["id"],
            metric_id=m["id"],
            target_max=100,
            baseline=330,
            by_when=(date.today() + timedelta(days=60)).isoformat(),
        )
        outcomes.append(o["id"])
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=215,
            recorded_at=datetime.now(UTC).isoformat(),
        )
        got = _evaluate(client, owner, o["id"])
        assert got["targets"][0]["progress"] == 50.0
        assert got["state"] in ("on_pace", "behind")
        assert got["days_remaining"] == 60

        # Arriving inside the band is achieved, whatever the clock says.
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=92,
            recorded_at=(datetime.now(UTC) + timedelta(minutes=1)).isoformat(),
        )
        got = _evaluate(client, owner, o["id"])
        assert got["state"] == "achieved"
        assert got["targets"][0]["progress"] == 100.0

        # Past its date and not there yet.
        client.patch(
            f"/outcomes/{o['id']}",
            headers=owner,
            json={"by_when": (date.today() - timedelta(days=1)).isoformat()},
        )
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=300,
            recorded_at=(datetime.now(UTC) + timedelta(minutes=2)).isoformat(),
        )
        got = _evaluate(client, owner, o["id"])
        assert got["state"] == "overdue"
        assert got["days_remaining"] == -1
    finally:
        _cleanup(client, owner, "outcomes", outcomes)
        _cleanup(client, owner, "metrics", metrics)
        _cleanup(client, owner, "areas", areas)


def test_unmeasured_is_a_first_class_state(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """An outcome with no metric is a legitimate state, not an error.

    That's the whole gradient from aspiration to specific: you can say what must
    be true before you can say how you'd read it.
    """
    owner = auth_headers
    areas: list[str] = []
    outcomes: list[str] = []
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} area4")
        areas.append(area["id"])
        aspiration = _post(
            client,
            owner,
            "/outcomes",
            statement=f"{MARK} sleep better",
            kind="standard",
            entity_type="area",
            entity_id=area["id"],
        )
        outcomes.append(aspiration["id"])
        assert _evaluate(client, owner, aspiration["id"])["state"] == "unmeasured"
    finally:
        _cleanup(client, owner, "outcomes", outcomes)
        _cleanup(client, owner, "areas", areas)


def test_deliverable_is_no_longer_a_kind(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """It restated its root: every one was on a project, and the "Done when"
    panel defaulted the kind by rung, so the app manufactured the correlation.
    A project's completion is its tasks and its status."""
    r = client.post(
        "/outcomes",
        json={"statement": f"{MARK} rejected", "kind": "deliverable"},
        headers=auth_headers,
    )
    assert r.status_code == 422


def test_a_reading_past_its_steps_period_is_stale(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The lipid panel that sat 17 months should not read as a live verdict."""
    owner = auth_headers
    areas: list[str] = []
    metrics: list[str] = []
    outcomes: list[str] = []
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} area5")
        areas.append(area["id"])
        m = _post(
            client,
            owner,
            "/metrics",
            name=f"{MARK} panel",
            entity_type="area",
            entity_id=area["id"],
            unit="mg/dL",
        )
        metrics.append(m["id"])
        # The schedule is the step's: a panel drawn every 3 months at most.
        step = _post(
            client,
            owner,
            "/routines",
            metric_id=m["id"],
            area_id=area["id"],
            since_last_max_days=92,
        )
        o = _post(
            client,
            owner,
            "/outcomes",
            statement=f"{MARK} panel in range",
            kind="standard",
            entity_type="area",
            entity_id=area["id"],
            metric_id=m["id"],
            target_max=200,
        )
        outcomes.append(o["id"])
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=150,
            recorded_at=(datetime.now(UTC) - timedelta(days=500)).isoformat(),
        )
        got = _evaluate(client, owner, o["id"])
        # In band, but too old to trust: the outcome cannot claim met on it.
        assert got["state"] == "stale"
        assert got["targets"][0]["state"] == "met"
        assert got["targets"][0]["is_stale"] is True
        client.delete(f"/routines/{step['id']}", headers=owner)
    finally:
        _cleanup(client, owner, "outcomes", outcomes)
        _cleanup(client, owner, "metrics", metrics)
        _cleanup(client, owner, "areas", areas)


def test_pace_is_reckoned_from_the_window_opening_not_from_creation(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S16: a target that is the acceptance criterion of an intervention opens
    when the intervention does. Thirty days into a sixty-day window with no
    movement is behind — reckoned from creation (today) it read on pace."""
    owner = auth_headers
    areas: list[str] = []
    metrics: list[str] = []
    outcomes: list[str] = []
    try:
        area = _post(client, owner, "/areas", name=f"{MARK} area-pace")
        areas.append(area["id"])
        m = _post(
            client,
            owner,
            "/metrics",
            name=f"{MARK} ldl",
            entity_type="area",
            entity_id=area["id"],
            unit="mg/dL",
        )
        metrics.append(m["id"])
        o = _post(
            client,
            owner,
            "/outcomes",
            statement=f"{MARK} LDL under 100",
            kind="target",
            entity_type="area",
            entity_id=area["id"],
            metric_id=m["id"],
            target_max=100,
            baseline=160,
            not_before=(date.today() - timedelta(days=30)).isoformat(),
            by_when=(date.today() + timedelta(days=30)).isoformat(),
        )
        outcomes.append(o["id"])
        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=m["id"],
            value=160,
            recorded_at=datetime.now(UTC).isoformat(),
        )
        assert _evaluate(client, owner, o["id"])["state"] == "behind"
    finally:
        _cleanup(client, owner, "outcomes", outcomes)
        _cleanup(client, owner, "metrics", metrics)
        _cleanup(client, owner, "areas", areas)


def test_an_outcome_is_met_only_when_every_target_is(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """ "Cholesterol in check": met only when every measure is — and when it is
    not, the verdict names the one that fails. Nothing is averaged."""
    owner = auth_headers
    area = _post(client, owner, "/areas", name=f"{MARK} lipids area")
    ldl = _post(
        client,
        owner,
        "/metrics",
        name=f"{MARK} LDL",
        entity_type="area",
        entity_id=area["id"],
        meaningful_change=25,
        meaningful_change_pct=True,
    )
    tg = _post(
        client,
        owner,
        "/metrics",
        name=f"{MARK} TG",
        entity_type="area",
        entity_id=area["id"],
    )
    o = _post(
        client,
        owner,
        "/outcomes",
        statement=f"{MARK} cholesterol in check",
        kind="standard",
        entity_type="area",
        entity_id=area["id"],
    )
    try:
        for m, hi in ((ldl, 100), (tg, 150)):
            r = client.post(
                f"/outcomes/{o['id']}/targets",
                headers=owner,
                json={"metric_id": m["id"], "target_max": hi},
            )
            assert r.status_code == 201, r.text
        now = datetime.now(UTC)
        for m, v, ago in ((ldl, 160, 30), (ldl, 95, 1), (tg, 180, 1)):
            _post(
                client,
                owner,
                "/metric-entries",
                metric_id=m["id"],
                value=v,
                recorded_at=(now - timedelta(days=ago)).isoformat(),
            )
        got = _evaluate(client, owner, o["id"])
        assert got["state"] == "breached"
        assert got["failing"] == [f"{MARK} TG"]
        by_name = {t["metric_name"]: t for t in got["targets"]}
        assert by_name[f"{MARK} LDL"]["state"] == "met"
        # 160 → 95 crossed the 25% bar and closed the gap to the band.
        assert by_name[f"{MARK} LDL"]["direction"] == "improving"
        # No threshold set on TG: no direction claimed.
        assert by_name[f"{MARK} TG"]["direction"] is None

        _post(
            client,
            owner,
            "/metric-entries",
            metric_id=tg["id"],
            value=120,
            recorded_at=now.isoformat(),
        )
        assert _evaluate(client, owner, o["id"])["state"] == "met"
        assert (
            client.get(f"/metrics/{ldl['id']}/outcomes", headers=owner).json()[0]["id"]
            == o["id"]
        )
    finally:
        client.delete(f"/outcomes/{o['id']}", headers=owner)
        for m in (ldl, tg):
            client.delete(f"/metrics/{m['id']}", headers=owner)
        client.delete(f"/areas/{area['id']}", headers=owner)
