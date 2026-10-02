"""An effort's next action — derived from its tasks, never stored.

Pins the four ways a task can fail to be *available*, because each one was a
reason the retired `next_action` column could assert an action that did not
exist. Needs the castle Postgres; everything is prefixed with MARK and deleted
in a `finally`.
"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from wild_life.config import settings

MARK = "ZZ-next-action-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


class _Fixture:
    """An active effort with no tasks yet, in an area of its own."""

    def __init__(self, client: TestClient, headers: dict) -> None:
        self.client, self.headers = client, headers
        self.area = _post(client, headers, "/areas", name=f"{MARK} area")
        self.effort = _post(
            client,
            headers,
            "/efforts",
            name=f"{MARK} effort",
            area_id=self.area["id"],
            status="active",
        )
        self.children: list[dict] = []

    def child(self, name: str, parent: dict | None = None, **body: object) -> dict:
        made = _post(
            self.client,
            self.headers,
            "/efforts",
            name=f"{MARK} {name}",
            parent_id=(parent or self.effort)["id"],
            **body,
        )
        self.children.append(made)
        return made

    def task(
        self,
        title: str,
        status: str = "planned",
        effort: dict | None = None,
        **body: object,
    ) -> dict:
        return _post(
            self.client,
            self.headers,
            "/tasks",
            title=f"{MARK} {title}",
            effort_id=(effort or self.effort)["id"],
            status=status,
            **body,
        )

    def next_action(self, effort: dict | None = None) -> str | None:
        eid = (effort or self.effort)["id"]
        r = self.client.get(f"/efforts/{eid}", headers=self.headers)
        assert r.status_code == 200, r.text
        got = r.json()["next_action"]
        return got.removeprefix(f"{MARK} ") if got else got

    def cleanup(self) -> None:
        r = self.client.get(
            f"/tasks?effort_id={self.effort['id']}&include_closed=true",
            headers=self.headers,
        )
        for t in r.json():
            self.client.delete(f"/tasks/{t['id']}", headers=self.headers)
        for c in reversed(self.children):
            self.client.delete(f"/efforts/{c['id']}", headers=self.headers)
        self.client.delete(f"/efforts/{self.effort['id']}", headers=self.headers)
        self.client.delete(f"/areas/{self.area['id']}", headers=self.headers)


def test_an_effort_with_no_tasks_has_no_next_action(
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
        # Captured B then A: a new task lands first, so A tops the list.
        b, a = f.task("B"), f.task("A")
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
        # Captured B then A: a new task lands first, so A is next.
        _, a = f.task("B"), f.task("A")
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


@pytest.mark.skipif(
    settings.self_person_id is None,
    reason="'held' is read against WILD_LIFE_SELF_PERSON_ID, which this run does not set",
)
def test_a_task_held_by_someone_else_is_not_available(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The line GTD draws: you cannot act on "waiting for", so it is off the
    next-action list — and an effort whose only work is held by others has
    nothing you could pick up (S45)."""
    f = _Fixture(client, auth_headers)
    person = _post(client, auth_headers, "/people", name=f"{MARK} holder")
    try:
        held = f.task("A", responsible_id=person["id"])
        assert held["unavailable_because"] == "held"
        assert f.next_action() is None

        f.task("B")
        assert f.next_action() == "B"
    finally:
        f.cleanup()
        client.delete(f"/people/{person['id']}", headers=auth_headers)


def test_a_blocked_task_is_skipped_until_its_blocker_finishes(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Sequence, OmniFocus's other exclusion: B cannot be next while A is open."""
    f = _Fixture(client, auth_headers)
    try:
        a = f.task("A")
        b = f.task("B")
        r = client.put(f"/tasks/{b['id']}/blockers/{a['id']}", headers=auth_headers)
        assert r.status_code == 204, r.text
        got = client.get(f"/tasks/{b['id']}", headers=auth_headers).json()
        assert got["unavailable_because"] == "blocked"
        # And the list the task page reads. It answered 500 on the day it
        # shipped: its join on the edge table captured the derived reading's
        # own subquery, which then selected from nothing.
        listed = client.get(f"/tasks/{b['id']}/blockers", headers=auth_headers)
        assert listed.status_code == 200, listed.text
        assert [t["id"] for t in listed.json()] == [a["id"]]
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
            f"/efforts/{f.effort['id']}",
            headers=auth_headers,
            json={"next_action": "something I typed"},
        )
        assert r.status_code in (200, 422), r.text
        assert f.next_action() == "A"
    finally:
        f.cleanup()


# --- the subtree ------------------------------------------------------------
# An effort is worked from its own page with everything beneath it in view
# (S51), so its next action reads beneath it too: its own tasks first, then each
# child's reading in the order the children are ranked.


def test_a_parent_with_no_tasks_of_its_own_reads_its_children(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """CSTF holds no task itself; Fundraising does. CSTF is not stalled."""
    f = _Fixture(client, auth_headers)
    try:
        kid = f.child("kid", status="active")
        f.task("in the kid", effort=kid)
        assert f.next_action() == "in the kid"
    finally:
        f.cleanup()


def test_a_parents_own_tasks_come_before_its_childrens(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    f = _Fixture(client, auth_headers)
    try:
        kid = f.child("kid", status="active")
        f.task("in the kid", effort=kid)
        f.task("on the parent")
        assert f.next_action() == "on the parent"
    finally:
        f.cleanup()


def test_children_are_read_in_the_order_they_are_ranked(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S13 one level up: the rank you gave the children decides which one's next
    action is the parent's."""
    f = _Fixture(client, auth_headers)
    try:
        first = f.child("first", status="active")
        second = f.child("second", status="active")
        assert first["position"] < second["position"]
        f.task("in second", effort=second)
        f.task("in first", effort=first)
        assert f.next_action() == "in first"

        r = client.patch(
            f"/efforts/{second['id']}",
            headers=auth_headers,
            json={"position": first["position"] - 1},
        )
        assert r.status_code == 200, r.text
        assert f.next_action() == "in second"
    finally:
        f.cleanup()


def test_a_paused_child_is_not_somewhere_to_pick_work_up(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A paused child's tasks are not available to its parent — and the paused
    child still reads its own, because that is a fact about it whatever its
    status."""
    f = _Fixture(client, auth_headers)
    try:
        kid = f.child("kid", status="paused")
        f.task("in the paused kid", effort=kid)
        assert f.next_action() is None
        assert f.next_action(kid) == "in the paused kid"
    finally:
        f.cleanup()


def test_the_reading_reaches_any_depth(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    f = _Fixture(client, auth_headers)
    try:
        kid = f.child("kid", status="active")
        grandkid = f.child("grandkid", parent=kid, status="active")
        f.task("two down", effort=grandkid)
        assert f.next_action() == "two down"
        assert f.next_action(kid) == "two down"
    finally:
        f.cleanup()


def test_a_someday_child_is_not_read_by_its_parent(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Someday is not committed to, so nothing in it is something you could pick
    up now — and `proposed`, which this replaced, was read as live here while
    the stall check read it as not expecting work."""
    f = _Fixture(client, auth_headers)
    try:
        kid = f.child("kid", status="someday")
        f.task("in the someday kid", effort=kid)
        assert f.next_action() is None
    finally:
        f.cleanup()


def test_a_new_effort_is_born_active(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """You make one because you decided to; someday is a choice about it."""
    f = _Fixture(client, auth_headers)
    try:
        assert f.child("fresh")["status"] == "active"
    finally:
        f.cleanup()


def test_a_task_cannot_wait_on_itself_or_on_what_waits_on_it(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A cycle leaves every task in it unavailable for ever, with nothing to
    say why."""
    f = _Fixture(client, auth_headers)
    try:
        a, b = f.task("A"), f.task("B")
        ok = client.put(f"/tasks/{b['id']}/blockers/{a['id']}", headers=auth_headers)
        assert ok.status_code == 204, ok.text
        for dep, blk in ((a, a), (a, b)):
            r = client.put(
                f"/tasks/{dep['id']}/blockers/{blk['id']}", headers=auth_headers
            )
            assert r.status_code == 422, r.text
    finally:
        f.cleanup()
