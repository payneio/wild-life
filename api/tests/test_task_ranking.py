"""Where a task sits among its siblings, and what moving it does.

Needs the castle Postgres. Everything created here is prefixed with MARK and
deleted in a `finally`, since these run against the real database.
"""

from fastapi.testclient import TestClient

from wild_life.ranking import GAP, MIN_GAP

MARK = "ZZ-rank-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def _move(client: TestClient, headers: dict, task_id: str, **body: object) -> dict:
    r = client.post(f"/tasks/{task_id}/move", headers=headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _titles(client: TestClient, headers: dict, effort_id: str) -> list[str]:
    r = client.get(
        f"/tasks?effort_id={effort_id}&sort=position&include_closed=true",
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return [t["title"] for t in r.json()]


class _Fixture:
    """An effort, inside another, holding three ranked tasks laid out A/B/C.

    Capture now ranks a new task *first*, so to lay the list out top-to-bottom
    as A, B, C the tasks are captured in reverse (C, then B, then A). The move
    tests below are about moving, not capturing, and rely on this A/B/C layout.
    """

    def __init__(self, client: TestClient, headers: dict) -> None:
        self.client, self.headers = client, headers
        self.area = _post(client, headers, "/areas", name=f"{MARK} area")
        self.outer = _post(
            client, headers, "/efforts", name=f"{MARK} outer", area_id=self.area["id"]
        )
        self.effort = _post(
            client,
            headers,
            "/efforts",
            name=f"{MARK} effort",
            parent_id=self.outer["id"],
        )
        self.tasks = {
            n: _post(
                client,
                headers,
                "/tasks",
                title=f"{MARK} {n}",
                effort_id=self.effort["id"],
                status="planned",
            )
            for n in ("C", "B", "A")
        }

    def order(self) -> list[str]:
        return [
            t.removeprefix(f"{MARK} ")
            for t in _titles(self.client, self.headers, self.effort["id"])
        ]

    def cleanup(self) -> None:
        for t in self.tasks.values():
            self.client.delete(f"/tasks/{t['id']}", headers=self.headers)
        # Whatever else the test made beneath the outer effort.
        r = self.client.get(
            f"/tasks?effort_id={self.outer['id']}&include_closed=true",
            headers=self.headers,
        )
        for t in r.json():
            self.client.delete(f"/tasks/{t['id']}", headers=self.headers)
        self.client.delete(f"/efforts/{self.effort['id']}", headers=self.headers)
        self.client.delete(f"/efforts/{self.outer['id']}", headers=self.headers)
        self.client.delete(f"/areas/{self.area['id']}", headers=self.headers)


def test_capture_ranks_first(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Each new capture lands at the top, so the newest sits above older peers.

    Paul's preference: adding a task puts it at the top of the list, not the
    bottom. Capturing one, two, three in that order leaves the list reading
    three, two, one.
    """
    area = _post(client, auth_headers, "/areas", name=f"{MARK} cap area")
    effort = _post(
        client, auth_headers, "/efforts", name=f"{MARK} cap effort", area_id=area["id"]
    )
    try:
        made = [
            _post(
                client,
                auth_headers,
                "/tasks",
                title=f"{MARK} {n}",
                effort_id=effort["id"],
                status="planned",
            )
            for n in ("one", "two", "three")
        ]
        titles = _titles(client, auth_headers, effort["id"])
        assert [t.removeprefix(f"{MARK} ") for t in titles] == ["three", "two", "one"]
        # Newest holds the lowest position (the top of the list).
        assert made[2]["position"] < made[1]["position"] < made[0]["position"]
    finally:
        r = client.get(
            f"/tasks?effort_id={effort['id']}&include_closed=true", headers=auth_headers
        )
        for t in r.json():
            client.delete(f"/tasks/{t['id']}", headers=auth_headers)
        client.delete(f"/efforts/{effort['id']}", headers=auth_headers)
        client.delete(f"/areas/{area['id']}", headers=auth_headers)


def test_move_between_two_siblings(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    f = _Fixture(client, auth_headers)
    try:
        # C between A and B.
        moved = _move(
            client,
            auth_headers,
            f.tasks["C"]["id"],
            after_id=f.tasks["A"]["id"],
            before_id=f.tasks["B"]["id"],
        )
        assert f.tasks["A"]["position"] < moved["position"] < f.tasks["B"]["position"]
        assert f.order() == ["A", "C", "B"]
    finally:
        f.cleanup()


def test_move_to_top_and_bottom(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """No anchor above means first; no anchor below means last."""
    f = _Fixture(client, auth_headers)
    try:
        _move(client, auth_headers, f.tasks["C"]["id"], before_id=f.tasks["A"]["id"])
        assert f.order() == ["C", "A", "B"]
        _move(client, auth_headers, f.tasks["C"]["id"], after_id=f.tasks["B"]["id"])
        assert f.order() == ["A", "B", "C"]
    finally:
        f.cleanup()


def test_move_carries_status_in_one_write(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Dragging across a section boundary is one gesture, so it's one write."""
    f = _Fixture(client, auth_headers)
    try:
        moved = _move(
            client,
            auth_headers,
            f.tasks["C"]["id"],
            before_id=f.tasks["A"]["id"],
            status="in_progress",
        )
        assert moved["status"] == "in_progress"
        assert f.order() == ["C", "A", "B"]
    finally:
        f.cleanup()


def test_repeated_midpoints_respace_rather_than_collide(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Halving the gap forever would run out of float; the server respaces.

    Without the rebalance two siblings eventually land on the same position and
    the list order becomes arbitrary again — the exact bug ranking was added to
    fix, reintroduced by the fix.
    """
    f = _Fixture(client, auth_headers)

    def rows() -> list[dict]:
        r = client.get(
            f"/tasks?effort_id={f.effort['id']}&sort=position&include_closed=true",
            headers=auth_headers,
        )
        assert r.status_code == 200, r.text
        return r.json()

    try:
        # Each pass drops the third task into the gap between the first two, so
        # that gap halves every time — 1024 / 2**40 is well under MIN_GAP.
        for _ in range(50):
            current = rows()
            _move(
                client,
                auth_headers,
                current[2]["id"],
                after_id=current[0]["id"],
                before_id=current[1]["id"],
            )

        positions = [t["position"] for t in rows()]
        assert positions == sorted(positions), positions
        assert len(set(positions)) == len(positions), positions
        # This is the assertion that proves respacing ran: 50 unmitigated
        # halvings of a 1024 gap lands near 1e-12, far under MIN_GAP.
        gaps = [b - a for a, b in zip(positions, positions[1:])]
        assert all(g > MIN_GAP for g in gaps), positions
    finally:
        f.cleanup()


def test_rank_is_scoped_to_the_parent(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Two efforts rank independently — positions only mean anything inside one."""
    f = _Fixture(client, auth_headers)
    other = _post(
        client,
        auth_headers,
        "/efforts",
        name=f"{MARK} other effort",
        parent_id=f.outer["id"],
    )
    try:
        first = _post(
            client,
            auth_headers,
            "/tasks",
            title=f"{MARK} elsewhere",
            effort_id=other["id"],
            status="planned",
        )
        # Starts its own sequence rather than continuing the other effort's,
        # and leaves this one's A/B/C layout untouched.
        assert first["position"] == GAP
        assert f.order() == ["A", "B", "C"]
    finally:
        r = client.get(
            f"/tasks?effort_id={other['id']}&include_closed=true", headers=auth_headers
        )
        for t in r.json():
            client.delete(f"/tasks/{t['id']}", headers=auth_headers)
        client.delete(f"/efforts/{other['id']}", headers=auth_headers)
        f.cleanup()
