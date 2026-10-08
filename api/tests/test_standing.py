"""Where a scope stands, read from the scope's own page.

S20: a review starts from the period since the last one, so the scope must be
able to say when that was. S9: a lapse is findable from the effort, and a pause
you declared reads differently from a silence. S18/S19: a claim says how you
last judged it, and whether anything could ever change its truth.

Needs the castle Postgres; rows carry the ZZ- prefix.
"""

from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient

MARK = "ZZ-standing"


def _post(client: TestClient, h: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=h, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def test_a_scope_knows_when_it_was_last_examined(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    area = _post(client, h, "/areas", name=f"{MARK} area", review_frequency="monthly")
    effort = _post(client, h, "/efforts", name=f"{MARK} effort", area_id=area["id"])
    review = None
    try:
        got = client.get(f"/standing/scope/effort/{effort['id']}", headers=h).json()
        assert got["cadence"] == "monthly" and got["inherited"] is True
        assert got["last_examined"] is None
        review = _post(
            client,
            h,
            "/reviews",
            review_type="effort",
            entities_reviewed=[f"effort:{effort['id']}"],
            completed_at=datetime.now(UTC).isoformat(),
        )
        got = client.get(f"/standing/scope/effort/{effort['id']}", headers=h).json()
        assert got["last_examined"] == date.today().isoformat()
        assert got["overdue_by"] is None
    finally:
        if review:
            client.delete(f"/reviews/{review['id']}", headers=h)
        client.delete(f"/efforts/{effort['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)


def test_a_silence_is_counted_and_a_pause_is_not(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    today = date.today()
    area = _post(client, h, "/areas", name=f"{MARK} area 2")
    effort = _post(client, h, "/efforts", name=f"{MARK} gut", area_id=area["id"])
    routine = _post(
        client,
        h,
        "/routines",
        name=f"{MARK} daily walk",
        kind="activity",
        effort_id=effort["id"],
        start_date=(today - timedelta(days=10)).isoformat(),
    )
    try:
        five_ago = today - timedelta(days=5)
        _post(
            client,
            h,
            "/intakes",
            routine_id=routine["id"],
            scheduled_date=five_ago.isoformat(),
        )
        [got] = client.get(
            f"/standing/routines?effort_id={effort['id']}", headers=h
        ).json()
        assert got["live"] is True
        assert got["last_done"] == five_ago.isoformat()
        assert got["missed_in_a_row"] == 4, "the four days since, before today"

        # Pausing the effort is a decision, not a lapse (S9).
        r = client.patch(
            f"/efforts/{effort['id']}", headers=h, json={"status": "paused"}
        )
        assert r.status_code == 200, r.text
        [got] = client.get(
            f"/standing/routines?effort_id={effort['id']}", headers=h
        ).json()
        assert got["live"] is False and got["missed_in_a_row"] == 0
    finally:
        client.delete(f"/routines/{routine['id']}", headers=h)
        client.delete(f"/efforts/{effort['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)


def test_a_claim_says_how_it_was_judged_and_whether_it_can_be(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    quiet = _post(client, h, "/areas", name=f"{MARK} no cadence")
    watched = _post(
        client, h, "/areas", name=f"{MARK} weekly", review_frequency="weekly"
    )
    inert = _post(
        client,
        h,
        "/outcomes",
        statement=f"{MARK} nothing asks",
        kind="standard",
        entity_type="area",
        entity_id=quiet["id"],
    )
    live = _post(
        client,
        h,
        "/outcomes",
        statement=f"{MARK} asked weekly",
        kind="standard",
        entity_type="area",
        entity_id=watched["id"],
    )
    try:
        assert client.get(f"/outcomes/{inert['id']}/evaluation", headers=h).json()[
            "inert"
        ]
        got = client.get(f"/outcomes/{live['id']}/evaluation", headers=h).json()
        assert got["inert"] is False and got["last_judged_at"] is None
        _post(client, h, f"/outcomes/{live['id']}/evaluations", holds=None)
        got = client.get(f"/outcomes/{live['id']}/evaluation", headers=h).json()
        assert got["last_judged_at"] is not None
        assert got["last_holds"] is None, "couldn't tell is an answer, not a no"
    finally:
        for o in (inert, live):
            client.delete(f"/outcomes/{o['id']}", headers=h)
        for a in (quiet, watched):
            client.delete(f"/areas/{a['id']}", headers=h)


def test_outcomes_around_read_the_tree_both_ways(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S16: from any rung, the outcomes the work around it answers to."""
    h = auth_headers
    area = _post(client, h, "/areas", name=f"{MARK} tree area")
    parent = _post(client, h, "/efforts", name=f"{MARK} parent", area_id=area["id"])
    child = _post(client, h, "/efforts", name=f"{MARK} child", parent_id=parent["id"])
    made = [
        _post(
            client,
            h,
            "/outcomes",
            statement=f"{MARK} of {name}",
            kind=kind,
            entity_type=typ,
            entity_id=row["id"],
        )
        for name, typ, row, kind in (
            ("area", "area", area, "standard"),
            ("parent", "effort", parent, "target"),
            ("child", "effort", child, "target"),
        )
    ]
    try:
        up = client.get(
            f"/standing/outcomes-around/effort/{child['id']}", headers=h
        ).json()
        assert [(r["relation"], r["home_name"]) for r in up] == [
            ("part_of", f"{MARK} parent"),
            ("part_of", f"{MARK} tree area"),
        ]
        down = client.get(
            f"/standing/outcomes-around/effort/{parent['id']}", headers=h
        ).json()
        assert [(r["relation"], r["outcome"]["statement"]) for r in down] == [
            ("part_of", f"{MARK} of area"),
            ("inside", f"{MARK} of child"),
        ]
        whole = client.get(
            f"/standing/outcomes-around/area/{area['id']}", headers=h
        ).json()
        assert {r["outcome"]["statement"] for r in whole} == {
            f"{MARK} of parent",
            f"{MARK} of child",
        }
    finally:
        for o in made:
            client.delete(f"/outcomes/{o['id']}", headers=h)
        client.delete(f"/efforts/{child['id']}", headers=h)
        client.delete(f"/efforts/{parent['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)
