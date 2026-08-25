"""A project's last activity — folded from what happened, never typed.

The column this replaces was written once, by an import, on 2026-07-17: 15 of 35
rows carried that date, 1 carried the day before, 19 were null. `reviews.py`
read it to decide staleness, so it reported every active project stale forever.
These pin the readings that make the derived answer worth ranking a launcher by.

Needs the castle Postgres; everything is prefixed with MARK and deleted in a
`finally`.
"""

from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient

MARK = "ZZ-last-activity-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


class _Fixture:
    """A project with nothing in it and nothing written about it."""

    def __init__(self, client: TestClient, headers: dict) -> None:
        self.client, self.headers = client, headers
        self.moments: list[str] = []
        self.program = _post(client, headers, "/programs", name=f"{MARK} program")
        self.project = _post(
            client,
            headers,
            "/projects",
            name=f"{MARK} project",
            program_id=self.program["id"],
            status="active",
        )

    def task(self, title: str, **body: object) -> dict:
        return _post(
            self.client,
            self.headers,
            "/tasks",
            title=f"{MARK} {title}",
            project_id=self.project["id"],
            **body,
        )

    def moment(
        self, role: str, started_at: datetime, kind: str = "observation"
    ) -> dict:
        # An `observation`, not a `reflection`: writing that is *about* something
        # cannot carry a subject link, which `routers/moments` raises 422 on.
        m = _post(
            self.client,
            self.headers,
            "/moments",
            kind=kind,
            body=f"{MARK} writing",
            started_at=started_at.isoformat(),
            links=[
                {
                    "role": role,
                    "entity_type": "project",
                    "entity_id": self.project["id"],
                }
            ],
        )
        self.moments.append(m["id"])
        return m

    def last_activity(self) -> str | None:
        r = self.client.get(f"/projects/{self.project['id']}", headers=self.headers)
        assert r.status_code == 200, r.text
        return r.json()["last_activity_date"]

    def cleanup(self) -> None:
        for mid in self.moments:
            self.client.delete(f"/moments/{mid}", headers=self.headers)
        r = self.client.get(
            f"/tasks?project_id={self.project['id']}&include_closed=true",
            headers=self.headers,
        )
        for t in r.json():
            self.client.delete(f"/tasks/{t['id']}", headers=self.headers)
        self.client.delete(f"/projects/{self.project['id']}", headers=self.headers)
        self.client.delete(f"/programs/{self.program['id']}", headers=self.headers)


def test_a_project_nothing_has_happened_in_has_no_last_activity(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Null, not a zero date. GREATEST over two nulls is null, and a project with
    no activity has to sort as unknown rather than as oldest."""
    f = _Fixture(client, auth_headers)
    try:
        assert f.last_activity() is None
    finally:
        f.cleanup()


def test_a_task_in_the_project_is_activity(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The reading the dead column could not produce: on 2026-08-25 four projects
    had tasks moving that morning and all four were reported stale."""
    f = _Fixture(client, auth_headers)
    try:
        f.task("A")
        assert f.last_activity() == str(date.today())
    finally:
        f.cleanup()


def test_re_ranking_a_task_is_activity(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S45's own act. Ranking the tasks is how you change what a project offers,
    so a fold that ignored it would call the project dormant the moment you
    finished working on it."""
    f = _Fixture(client, auth_headers)
    try:
        a, b = f.task("A"), f.task("B")
        r = client.post(
            f"/tasks/{b['id']}/move",
            headers=auth_headers,
            json={"before_id": a["id"]},
        )
        assert r.status_code == 200, r.text
        assert f.last_activity() == str(date.today())
    finally:
        f.cleanup()


def test_writing_about_the_project_is_activity(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A project with no tasks at all is not necessarily dormant — S9's weeks of
    prose before anything becomes a commitment."""
    f = _Fixture(client, auth_headers)
    try:
        f.moment("subject", datetime.now(timezone.utc))
        assert f.last_activity() == str(date.today())
    finally:
        f.cleanup()


def test_merely_mentioning_the_project_is_not_activity(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Naming a project in writing about something else is not work in it — the
    same line `moment_links` draws between a timeline and backlinks. Live,
    mentions outnumber subjects on projects 129 to 32, so reading both would make
    every project named in passing look worked-on."""
    f = _Fixture(client, auth_headers)
    try:
        f.moment("mention", datetime.now(timezone.utc))
        assert f.last_activity() is None
    finally:
        f.cleanup()


def test_a_moment_that_has_not_happened_yet_is_not_activity(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """`domain.md` → Occurrence: a moment's `started_at` may be in the future when
    the time is settled. A meeting booked for next week is not work already done,
    and without the cap it would report the project active until it arrived."""
    f = _Fixture(client, auth_headers)
    try:
        f.moment("subject", datetime.now(timezone.utc) + timedelta(days=7), "occasion")
        assert f.last_activity() is None
    finally:
        f.cleanup()


def test_last_activity_cannot_be_written(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Absent from Create and Update on purpose. This is the whole defect: a
    typed value that outranked the record of what happened, and that nothing —
    no task, no moment, no elapsed day — could ever correct."""
    f = _Fixture(client, auth_headers)
    try:
        r = client.patch(
            f"/projects/{f.project['id']}",
            headers=auth_headers,
            json={"last_activity_date": "2026-07-17"},
        )
        assert r.status_code in (200, 422), r.text
        assert f.last_activity() is None
    finally:
        f.cleanup()
