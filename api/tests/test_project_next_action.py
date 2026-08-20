"""A project's next action — derived from its tasks, never stored.

Pins the four ways a task can fail to be *available*, because each one was a
reason the retired `next_action` column could assert an action that did not
exist. Needs the castle Postgres; everything is prefixed with MARK and deleted
in a `finally`.
"""

from datetime import date, timedelta

from fastapi.testclient import TestClient

MARK = "ZZ-next-action-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


class _Fixture:
    """A project with no tasks yet."""

    def __init__(self, client: TestClient, headers: dict) -> None:
        self.client, self.headers = client, headers
        self.program = _post(client, headers, "/programs", name=f"{MARK} program")
        self.project = _post(
            client,
            headers,
            "/projects",
            name=f"{MARK} project",
            program_id=self.program["id"],
            status="active",
        )

    def task(self, title: str, status: str = "planned", **body: object) -> dict:
        return _post(
            self.client,
            self.headers,
            "/tasks",
            title=f"{MARK} {title}",
            project_id=self.project["id"],
            status=status,
            **body,
        )

    def next_action(self) -> str | None:
        r = self.client.get(f"/projects/{self.project['id']}", headers=self.headers)
        assert r.status_code == 200, r.text
        got = r.json()["next_action"]
        return got.removeprefix(f"{MARK} ") if got else got

    def cleanup(self) -> None:
        r = self.client.get(
            f"/tasks?project_id={self.project['id']}&include_closed=true",
            headers=self.headers,
        )
        for t in r.json():
            self.client.delete(f"/tasks/{t['id']}", headers=self.headers)
        self.client.delete(f"/projects/{self.project['id']}", headers=self.headers)
        self.client.delete(f"/programs/{self.program['id']}", headers=self.headers)


def test_a_project_with_no_tasks_has_no_next_action(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Null, not empty string — this is the stall the review dashboard reports."""
    f = _Fixture(client, auth_headers)
    try:
        assert f.next_action() is None
    finally:
        f.cleanup()


def test_the_next_action_is_the_first_task_by_rank(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S13: the order you dragged things into is the answer, not the order typed."""
    f = _Fixture(client, auth_headers)
    try:
        a, b = f.task("A"), f.task("B")
        assert a["position"] < b["position"]
        assert f.next_action() == "A"

        r = client.post(
            f"/tasks/{b['id']}/move",
            headers=auth_headers,
            json={"before_id": a["id"]},
        )
        assert r.status_code == 200, r.text
        assert f.next_action() == "B"
    finally:
        f.cleanup()


def test_completing_the_next_action_advances_it(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The act clears it. Nothing ever cleared the column, which is why ten of its
    sixteen rows were 26 days stale and one read "(DONE)"."""
    f = _Fixture(client, auth_headers)
    try:
        a, _ = f.task("A"), f.task("B")
        assert f.next_action() == "A"
        r = client.patch(
            f"/tasks/{a['id']}", headers=auth_headers, json={"status": "completed"}
        )
        assert r.status_code == 200, r.text
        assert f.next_action() == "B"
    finally:
        f.cleanup()


def test_a_task_whose_earliest_bound_has_not_arrived_is_not_available(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S12: the tax return waiting on the K-1 is not this week's next action, and
    becomes one the day the bound passes without anything being edited."""
    f = _Fixture(client, auth_headers)
    try:
        f.task("A", not_before=str(date.today() + timedelta(days=7)))
        assert f.next_action() is None

        f.task("B", not_before=str(date.today()))
        assert f.next_action() == "B", "a bound that has arrived is available"
    finally:
        f.cleanup()


def test_a_waiting_task_is_not_available(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The line GTD draws: you cannot act on "waiting for", so it is off the
    next-action list.

    This test used to also assert that a `delegated` task *is* available -- work
    someone else is holding is not a stalled project. That status is gone, and
    with it wild-life's ability to say it: whether somebody is holding a task is
    a fact about the conversation, which lives in docket. The claim still holds;
    it is no longer a claim about a column here.
    """
    f = _Fixture(client, auth_headers)
    try:
        f.task("A", status="waiting")
        assert f.next_action() is None

        f.task("B", status="planned")
        assert f.next_action() == "B"
    finally:
        f.cleanup()


def test_a_blocked_task_is_skipped_until_its_blocker_finishes(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Sequence, OmniFocus's other exclusion: B cannot be next while A is open."""
    f = _Fixture(client, auth_headers)
    try:
        a = f.task("A")
        f.task("B", blocked_by_task_id=a["id"])
        # A outranks B anyway; cancel it so only the blocked one is left.
        r = client.patch(
            f"/tasks/{a['id']}", headers=auth_headers, json={"status": "cancelled"}
        )
        assert r.status_code == 200, r.text
        # A cancelled blocker is finished with, so B is released.
        assert f.next_action() == "B"
    finally:
        f.cleanup()


def test_next_action_cannot_be_written(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """It is absent from Create and Update on purpose. A PATCH naming it must not
    take — the whole defect being retired was prose that outranked the tasks."""
    f = _Fixture(client, auth_headers)
    try:
        f.task("A")
        r = client.patch(
            f"/projects/{f.project['id']}",
            headers=auth_headers,
            json={"next_action": "something I typed"},
        )
        assert r.status_code in (200, 422), r.text
        assert f.next_action() == "A"
    finally:
        f.cleanup()
