"""Protocols are courses; recipes run them; practices change by succession.

`api/docs/domain.md` → Protocol, Practice. S54: a course stopped early is told
apart from one run as planned, and from one that simply ran out. S16: what was
tried against an outcome is read from it. S29: a change goes forward without
re-judging the past. S53: a dose change restarts the course's clock. S55: a
recipe runs a course again, serving the outcomes already there.

Needs the castle Postgres; rows carry the ZZ- prefix.
"""

from datetime import date, datetime, time, timedelta

from fastapi.testclient import TestClient

MARK = "ZZ-courses"


def _post(client: TestClient, h: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=h, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json() if r.content else {}


def _regimen(client: TestClient, h: dict, day: date) -> set[str]:
    return {
        e["routine_id"] for e in client.get(f"/regimen?date={day}", headers=h).json()
    }


class _Place:
    """An area and an effort to file things in, swept afterwards."""

    def __init__(self, client: TestClient, h: dict, name: str) -> None:
        self.c, self.h = client, h
        self.area = _post(client, h, "/areas", name=f"{MARK} {name} area")
        self.effort = _post(
            client, h, "/efforts", name=f"{MARK} {name}", area_id=self.area["id"]
        )

    def sweep(self) -> None:
        c, h = self.c, self.h
        for p in c.get(f"/protocols?effort_id={self.effort['id']}", headers=h).json():
            c.delete(f"/protocols/{p['id']}", headers=h)
        for t in c.get(
            f"/tasks?effort_id={self.effort['id']}&limit=200", headers=h
        ).json():
            c.delete(f"/tasks/{t['id']}", headers=h)
        for o in c.get(f"/outcomes?entity_id={self.effort['id']}", headers=h).json():
            c.delete(f"/outcomes/{o['id']}", headers=h)
        for m in c.get(f"/metrics?entity_id={self.effort['id']}", headers=h).json():
            c.delete(f"/metrics/{m['id']}", headers=h)
        c.delete(f"/efforts/{self.effort['id']}", headers=h)
        c.delete(f"/areas/{self.area['id']}", headers=h)


def test_a_course_ends_by_an_act_and_says_how(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S54: run as planned, stopped, or simply run out — three different things."""
    h, today = auth_headers, date.today()
    place = _Place(client, h, "ending")
    try:
        course = _post(
            client,
            h,
            "/protocols",
            name=f"{MARK} antibiotic",
            effort_id=place.effort["id"],
            start_date=(today - timedelta(days=4)).isoformat(),
            end_date=(today + timedelta(days=9)).isoformat(),
        )
        step = _post(
            client, h, "/routines", protocol_id=course["id"], name=f"{MARK} pill"
        )
        assert course["ending"] is None
        assert step["id"] in _regimen(client, h, today)

        # Stopped today: today no longer expects the step.
        stopped = _post(
            client,
            h,
            f"/protocols/{course['id']}/drop",
            cause="abandoned",
            why="side effects",
        )
        assert stopped["ending"] == "abandoned"
        assert step["id"] not in _regimen(client, h, today)
        assert step["id"] in _regimen(client, h, today - timedelta(days=1))
        withdrawal = client.get(
            f"/moments?kind=withdrawal&linked_type=protocol&linked_id={course['id']}",
            headers=h,
        ).json()
        assert [m["body"] for m in withdrawal] == ["side effects"]

        # Reopened, it expects again; completed, its last day still counts.
        _post(client, h, f"/protocols/{course['id']}/reopen")
        assert step["id"] in _regimen(client, h, today)
        done = _post(client, h, f"/protocols/{course['id']}/complete")
        assert done["ending"] == "discharged"
        assert step["id"] in _regimen(client, h, today)
        assert step["id"] not in _regimen(client, h, today + timedelta(days=1))

        # A course past its end with nothing said is asked about; one ended is not.
        ran_out = _post(
            client,
            h,
            "/protocols",
            name=f"{MARK} ran out",
            effort_id=place.effort["id"],
            start_date=(today - timedelta(days=30)).isoformat(),
            end_date=(today - timedelta(days=16)).isoformat(),
        )
        unclosed = {
            r["id"]
            for r in client.get("/review-dashboard", headers=h).json()[
                "unclosed_courses"
            ]
        }
        assert ran_out["id"] in unclosed and course["id"] not in unclosed
    finally:
        place.sweep()


def test_what_was_tried_is_read_from_the_outcome(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S16: courses serve outcomes, and the outcome says which, and where."""
    h = auth_headers
    place = _Place(client, h, "tried")
    try:
        outcome = _post(
            client,
            h,
            "/outcomes",
            statement=f"{MARK} in check",
            kind="standard",
            entity_type="effort",
            entity_id=place.effort["id"],
        )
        course = _post(
            client, h, "/protocols", name=f"{MARK} statin", effort_id=place.effort["id"]
        )
        r = client.put(
            f"/protocols/{course['id']}/objectives/{outcome['id']}", headers=h
        )
        assert r.status_code == 204, r.text
        tried = client.get(f"/outcomes/{outcome['id']}/protocols", headers=h).json()
        assert [p["id"] for p in tried] == [course["id"]]
        served_by = client.get(f"/outcomes/{outcome['id']}", headers=h).json()[
            "served_by"
        ]
        assert served_by == [f"effort:{place.effort['id']}"]
        assert [
            o["id"]
            for o in client.get(
                f"/protocols/{course['id']}/objectives", headers=h
            ).json()
        ] == [outcome["id"]]

        # A task joining the course is attended to in the course's effort.
        task = _post(
            client, h, "/tasks", title=f"{MARK} book the test", protocol_id=course["id"]
        )
        assert (task["scope_type"], task["scope_id"]) == ("effort", place.effort["id"])
    finally:
        place.sweep()


def test_a_practice_changes_by_succession_and_a_dose_change_restarts_the_clock(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S29 and S53."""
    h, today = auth_headers, date.today()
    place = _Place(client, h, "revise")
    try:
        med = _post(client, h, "/medications", name=f"{MARK} statin")
        course = _post(
            client,
            h,
            "/protocols",
            name=f"{MARK} statin trial",
            effort_id=place.effort["id"],
            start_date=(today - timedelta(days=60)).isoformat(),
        )
        dose = _post(
            client,
            h,
            "/routines",
            protocol_id=course["id"],
            medication_id=med["id"],
            amount=10,
            unit="mg",
        )
        ldl = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} LDL",
            entity_type="effort",
            entity_id=place.effort["id"],
        )
        panel = _post(
            client,
            h,
            "/routines",
            protocol_id=course["id"],
            metric_id=ldl["id"],
            from_start_days=42,
            from_start_window_days=7,
        )
        # Day 60 of the course, nothing drawn: the week-6 window has closed.
        due = {
            e["routine_id"]: e
            for e in client.get(f"/regimen?date={today}", headers=h).json()
        }
        assert due[panel["id"]]["due_by"] == (today - timedelta(days=11)).isoformat()

        # The dose goes up from ten days ago.
        change = today - timedelta(days=10)
        successor = _post(
            client,
            h,
            f"/routines/{dose['id']}/revise",
            changes={"amount": 20},
            from_date=change.isoformat(),
        )
        assert successor["replaces_id"] == dose["id"] and successor["amount"] == 20
        assert successor["start_date"] == change.isoformat()
        old = client.get(f"/routines/{dose['id']}", headers=h).json()
        assert old["end_date"] == (change - timedelta(days=1)).isoformat()
        # Before the change the old dose was owed; from it, the new one.
        assert dose["id"] in _regimen(client, h, change - timedelta(days=1))
        assert {dose["id"], successor["id"]} & _regimen(client, h, today) == {
            successor["id"]
        }

        # The clock restarts: the follow-up is six weeks after the change.
        refreshed = client.get(f"/protocols/{course['id']}", headers=h).json()
        assert refreshed["clock_from"] == change.isoformat()
        assert panel["id"] not in _regimen(client, h, today)  # opens at week 6 - 1

        # One change at a time: the old one is not changed twice.
        r = client.post(
            f"/routines/{dose['id']}/revise",
            headers=h,
            json={"changes": {"amount": 40}},
        )
        assert r.status_code == 409, r.text
    finally:
        place.sweep()
        for m in client.get("/medications?limit=500", headers=h).json():
            if m["name"].startswith(MARK):
                client.delete(f"/medications/{m['id']}", headers=h)


def test_a_recipe_runs_a_course_again_serving_what_is_already_there(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S55: save a course as a recipe; apply it from a day; it matches the
    outcome that targets its metric rather than making a second one."""
    h, today = auth_headers, date.today()
    place = _Place(client, h, "recipe")
    recipe_id = None
    try:
        ch4 = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} methane",
            entity_type="effort",
            entity_id=place.effort["id"],
        )
        outcome = _post(
            client,
            h,
            "/outcomes",
            statement=f"{MARK} methane low",
            kind="standard",
            entity_type="effort",
            entity_id=place.effort["id"],
        )
        _post(
            client,
            h,
            f"/outcomes/{outcome['id']}/targets",
            metric_id=ch4["id"],
            target_max=10,
        )
        first = _post(
            client,
            h,
            "/protocols",
            name=f"{MARK} botanical",
            effort_id=place.effort["id"],
            start_date="2026-03-30",
            end_date="2026-05-01",
        )
        _post(
            client,
            h,
            "/routines",
            protocol_id=first["id"],
            name=f"{MARK} oregano",
            timing=["breakfast"],
        )
        _post(
            client,
            h,
            "/tasks",
            title=f"{MARK} reorder herbs",
            protocol_id=first["id"],
            due_date="2026-04-20",
        )
        client.put(f"/protocols/{first['id']}/objectives/{outcome['id']}", headers=h)

        recipe = _post(client, h, f"/protocols/{first['id']}/recipe")
        recipe_id = recipe["id"]
        assert recipe["length_days"] == 32
        tasks = client.get(f"/recipe-tasks?recipe_id={recipe_id}", headers=h).json()
        assert [(t["title"], t["due_day"]) for t in tasks] == [
            (f"{MARK} reorder herbs", 21)
        ]
        aims = client.get(f"/recipe-aims?recipe_id={recipe_id}", headers=h).json()
        assert [a["metric_id"] for a in aims] == [ch4["id"]]

        day1 = today - timedelta(days=2)
        applied = _post(
            client,
            h,
            f"/recipes/{recipe_id}/apply",
            effort_id=place.effort["id"],
            start_date=day1.isoformat(),
        )
        course = applied["protocol"]
        assert (
            course["recipe_id"] == recipe_id
            and course["start_date"] == day1.isoformat()
        )
        assert course["end_date"] == (day1 + timedelta(days=32)).isoformat()
        assert applied["serves"] == [outcome["id"]] and applied["created"] == []
        steps = client.get(f"/routines?protocol_id={course['id']}", headers=h).json()
        assert [s["name"] for s in steps] == [f"{MARK} oregano"]
        run_tasks = [
            t
            for t in client.get(
                f"/tasks?effort_id={place.effort['id']}&limit=200", headers=h
            ).json()
            if t["protocol_id"] == course["id"]
        ]
        assert [t["due_date"] for t in run_tasks] == [
            (day1 + timedelta(days=21)).isoformat()
        ]
        # The first run is untouched by the second.
        assert (
            client.get(f"/protocols/{first['id']}", headers=h).json()["start_date"]
            == "2026-03-30"
        )
    finally:
        if recipe_id:
            client.delete(f"/recipes/{recipe_id}", headers=h)
        place.sweep()


def test_a_lapsing_practice_reaches_the_review_whatever_its_kind(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S9: a walk you stopped doing lapses as surely as a dose."""
    h, today = auth_headers, date.today()
    place = _Place(client, h, "lapse")
    try:
        course = _post(
            client,
            h,
            "/protocols",
            name=f"{MARK} motility",
            effort_id=place.effort["id"],
            start_date=(today - timedelta(days=30)).isoformat(),
        )
        walk = _post(
            client, h, "/routines", protocol_id=course["id"], name=f"{MARK} walk"
        )
        when = datetime.combine(today - timedelta(days=3), time(12)).astimezone()
        _post(
            client,
            h,
            "/intakes",
            routine_id=walk["id"],
            scheduled_date=when.date().isoformat(),
        )
        lapsed = {
            r["id"]: r
            for r in client.get("/review-dashboard", headers=h).json()["lapsed_steps"]
        }
        assert walk["id"] in lapsed
        assert (
            lapsed[walk["id"]]["done"] == 1
            and lapsed[walk["id"]]["protocol"] == course["name"]
        )
    finally:
        place.sweep()


def test_a_task_says_what_how_and_how_it_went(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S56: the plan is its own field; how it went is the completion's words,
    on the timeline with the finishing, and gone again when it is reopened."""
    h = auth_headers
    place = _Place(client, h, "plan")
    try:
        task = _post(
            client,
            h,
            "/tasks",
            title=f"{MARK} fix the gate",
            description="The gate sticks",
            plan="Plane the bottom edge",
            effort_id=place.effort["id"],
        )
        assert (task["description"], task["plan"]) == (
            "The gate sticks",
            "Plane the bottom edge",
        )
        done = _post(
            client,
            h,
            f"/tasks/{task['id']}/complete",
            resolution="Hinge was loose; tightened it",
        )
        assert done["ending"] == "discharged"
        moment = client.get(f"/moments/{done['ended_by']}", headers=h).json()
        assert (moment["kind"], moment["body"]) == (
            "completion",
            "Hinge was loose; tightened it",
        )
        assert done["plan"] == "Plane the bottom edge"  # the plan stands beside it

        _post(client, h, f"/tasks/{task['id']}/reopen")
        r = client.get(f"/moments/{done['ended_by']}", headers=h)
        assert r.status_code == 404, (
            "a reopened task's resolution goes with its completion"
        )
    finally:
        place.sweep()
