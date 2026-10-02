"""Efforts — one nestable container where there were two rungs.

Pins what the constraints alone cannot say: a move gives one new home rather
than a second, the tree cannot become a cycle, an effort holding work refuses to
vanish, and which efforts serve an outcome is read off the work rather than
stored beside it. Plus the migration's own invariant — nothing still names the
two types it retired.

Needs the castle Postgres; everything is prefixed with MARK and deleted in a
`finally`, with the conftest sweep behind it.
"""

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life.config import settings

MARK = "ZZ-effort-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


class _Tree:
    """An area holding `outer`, which holds `inner`."""

    def __init__(self, client: TestClient, headers: dict) -> None:
        self.client, self.headers = client, headers
        self.area = _post(client, headers, "/areas", name=f"{MARK} area")
        self.other_area = _post(client, headers, "/areas", name=f"{MARK} other area")
        self.outer = _post(
            client, headers, "/efforts", name=f"{MARK} outer", area_id=self.area["id"]
        )
        self.inner = _post(
            client,
            headers,
            "/efforts",
            name=f"{MARK} inner",
            parent_id=self.outer["id"],
        )
        self.extra: list[str] = []
        self.tasks: list[str] = []
        self.outcomes: list[str] = []

    def patch(self, effort: dict, **body: object):  # noqa: ANN201
        return self.client.patch(
            f"/efforts/{effort['id']}", headers=self.headers, json=body
        )

    def cleanup(self) -> None:
        for oid in self.outcomes:
            self.client.delete(f"/outcomes/{oid}", headers=self.headers)
        for tid in self.tasks:
            self.client.delete(f"/tasks/{tid}", headers=self.headers)
        for eid in [*reversed(self.extra), self.inner["id"], self.outer["id"]]:
            self.client.delete(f"/efforts/{eid}", headers=self.headers)
        for a in (self.area, self.other_area):
            self.client.delete(f"/areas/{a['id']}", headers=self.headers)


def test_an_effort_has_exactly_one_parent(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Neither none nor two: the one-parent CHECK, read back as a conflict."""
    t = _Tree(client, auth_headers)
    try:
        none = client.post("/efforts", headers=auth_headers, json={"name": f"{MARK} x"})
        assert none.status_code == 409, none.text
        both = client.post(
            "/efforts",
            headers=auth_headers,
            json={
                "name": f"{MARK} y",
                "area_id": t.area["id"],
                "parent_id": t.outer["id"],
            },
        )
        assert both.status_code == 409, both.text
    finally:
        t.cleanup()


def test_moving_gives_one_new_home_rather_than_a_second(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Naming an area clears the parent and the reverse. A caller who had to null
    the old home would get a conflict for doing the natural thing."""
    t = _Tree(client, auth_headers)
    try:
        r = t.patch(t.inner, area_id=t.other_area["id"])
        assert r.status_code == 200, r.text
        assert r.json()["area_id"] == t.other_area["id"]
        assert r.json()["parent_id"] is None

        r = t.patch(t.inner, parent_id=t.outer["id"])
        assert r.status_code == 200, r.text
        assert r.json()["parent_id"] == t.outer["id"]
        assert r.json()["area_id"] is None
    finally:
        t.cleanup()


def test_an_effort_cannot_be_filed_beneath_itself(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The one shape the CHECK cannot rule out. A cycle would make every walk of
    the tree — next action, last activity, cadence — loop or lie."""
    t = _Tree(client, auth_headers)
    try:
        assert t.patch(t.outer, parent_id=t.outer["id"]).status_code == 422
        assert t.patch(t.outer, parent_id=t.inner["id"]).status_code == 422
        # Refused without moving anything.
        got = client.get(f"/efforts/{t.outer['id']}", headers=auth_headers).json()
        assert got["area_id"] == t.area["id"]
    finally:
        t.cleanup()


def test_a_new_effort_ranks_last_among_its_siblings(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    t = _Tree(client, auth_headers)
    try:
        second = _post(
            client,
            auth_headers,
            "/efforts",
            name=f"{MARK} second",
            parent_id=t.outer["id"],
        )
        t.extra.append(second["id"])
        assert second["position"] > t.inner["position"]
    finally:
        t.cleanup()


def test_an_effort_holding_work_refuses_to_be_deleted(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A task names its scope softly, so no foreign key refuses for it. Before
    this, deleting a scope left its tasks pointing at nothing — five such
    references were found when the ladder merged."""
    t = _Tree(client, auth_headers)
    try:
        task = _post(
            client,
            auth_headers,
            "/tasks",
            title=f"{MARK} held",
            effort_id=t.inner["id"],
        )
        t.tasks.append(task["id"])
        r = client.delete(f"/efforts/{t.inner['id']}", headers=auth_headers)
        assert r.status_code == 409, r.text
        # And a parent holding a child refuses too.
        r = client.delete(f"/efforts/{t.outer['id']}", headers=auth_headers)
        assert r.status_code == 409, r.text
    finally:
        t.cleanup()


def test_tasks_filed_beneath_an_effort_are_listed_from_it(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """`?effort_id=` is rooted: the outer effort's board shows the inner one's
    work, which is the whole of S51."""
    t = _Tree(client, auth_headers)
    try:
        task = _post(
            client,
            auth_headers,
            "/tasks",
            title=f"{MARK} deep",
            effort_id=t.inner["id"],
        )
        t.tasks.append(task["id"])
        for root in (f"effort_id={t.outer['id']}", f"area_id={t.area['id']}"):
            ids = {
                x["id"]
                for x in client.get(f"/tasks?{root}", headers=auth_headers).json()
            }
            assert task["id"] in ids, root
    finally:
        t.cleanup()


def test_what_an_outcome_is_served_by_is_read_off_the_work(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """domain.md → *An outcome has one home and many contributors.* Homed on the
    outer effort; served by whichever efforts hold the tasks that contribute."""
    t = _Tree(client, auth_headers)
    try:
        outcome = _post(
            client,
            auth_headers,
            "/outcomes",
            statement=f"{MARK} claim",
            kind="target",
            entity_type="effort",
            entity_id=t.outer["id"],
        )
        t.outcomes.append(outcome["id"])
        assert outcome["served_by"] == []

        task = _post(
            client,
            auth_headers,
            "/tasks",
            title=f"{MARK} for it",
            effort_id=t.inner["id"],
        )
        t.tasks.append(task["id"])
        r = client.put(
            f"/tasks/{task['id']}/objectives/{outcome['id']}", headers=auth_headers
        )
        assert r.status_code == 204, r.text

        got = client.get(f"/outcomes/{outcome['id']}", headers=auth_headers).json()
        assert got["served_by"] == [f"effort:{t.inner['id']}"]
        # The home did not move: who answers for a claim is not where its work is.
        assert got["entity_id"] == t.outer["id"]
    finally:
        t.cleanup()


def test_nothing_still_names_a_program_or_a_project(require_db: None) -> None:
    """The migration's invariant, held afterwards. Every soft (type, id) column
    that could have named one of the retired types names `effort` instead, or a
    reference survives that no reader can resolve."""
    soft = [
        ("tasks", "scope_type"),
        ("outcomes", "entity_type"),
        ("metrics", "entity_type"),
        ("metric_groups", "entity_type"),
        ("moment_links", "entity_type"),
        ("rule_links", "entity_type"),
        ("resources", "entity_type"),
        ("entity_links", "source_type"),
        ("entity_links", "target_type"),
        ("dependencies", "dependent_type"),
        ("dependencies", "blocker_type"),
        ("sent_reminders", "subject_type"),
        ("intention_moments", "intention_type"),
        ("reviews", "review_type"),
    ]
    eng = create_engine(settings.sync_database_url)
    try:
        with eng.connect() as conn:
            for table, col in soft:
                n = conn.execute(
                    text(
                        f"SELECT count(*) FROM wild_life.{table} "  # noqa: S608
                        f"WHERE {col} IN ('program', 'project')"
                    )
                ).scalar_one()
                assert n == 0, f"{table}.{col} still names a retired type ({n} rows)"
            tokens = conn.execute(
                text(
                    "SELECT count(*) FROM wild_life.moments "
                    r"WHERE body ~ '\]\((program|project):'"
                )
            ).scalar_one()
            assert tokens == 0, f"{tokens} moments still mention a retired type"
    finally:
        eng.dispose()


def test_a_child_folds_into_its_parent_by_merge(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S51's own repair: dissolve a stand-in child into the parent it serves.
    The parent keeps its place — taking the child's `parent_id` would give it
    two homes, or file it under itself — and the child's work moves up."""
    t = _Tree(client, auth_headers)
    try:
        task = _post(
            client,
            auth_headers,
            "/tasks",
            title=f"{MARK} moving",
            effort_id=t.inner["id"],
        )
        t.tasks.append(task["id"])
        r = client.post(
            "/merge",
            headers=auth_headers,
            json={
                "type": "effort",
                "survivor_id": t.outer["id"],
                "loser_id": t.inner["id"],
            },
        )
        assert r.status_code == 200, r.text
        t.inner = t.outer  # gone; keep cleanup from deleting it twice
        got = client.get(f"/tasks/{task['id']}", headers=auth_headers).json()
        assert got["scope_id"] == t.outer["id"]
        outer = client.get(f"/efforts/{t.outer['id']}", headers=auth_headers).json()
        assert outer["area_id"] == t.area["id"]
        assert outer["parent_id"] is None
    finally:
        t.cleanup()


def test_an_effort_cannot_be_merged_into_one_beneath_it(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The reverse would repoint the loser's children — the survivor among
    them — and file the survivor under itself."""
    t = _Tree(client, auth_headers)
    try:
        r = client.post(
            "/merge",
            headers=auth_headers,
            json={
                "type": "effort",
                "survivor_id": t.inner["id"],
                "loser_id": t.outer["id"],
            },
        )
        assert r.status_code == 422, r.text
    finally:
        t.cleanup()


def test_an_effort_holding_an_outcome_refuses_to_be_deleted(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A claim whose home vanished could be neither shown nor reviewed."""
    t = _Tree(client, auth_headers)
    try:
        outcome = _post(
            client,
            auth_headers,
            "/outcomes",
            statement=f"{MARK} held claim",
            kind="standard",
            entity_type="effort",
            entity_id=t.inner["id"],
        )
        t.outcomes.append(outcome["id"])
        r = client.delete(f"/efforts/{t.inner['id']}", headers=auth_headers)
        assert r.status_code == 409, r.text
    finally:
        t.cleanup()


def test_writing_about_a_medication_the_effort_holds_is_activity_in_it(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A dose's subject is the medication, not the effort that treats with it.
    Without reading through, a condition dosed every morning read as untouched
    since July (S9)."""
    t = _Tree(client, auth_headers)
    med = _post(
        client,
        auth_headers,
        "/medications",
        name=f"{MARK} med",
        effort_id=t.inner["id"],
    )
    moment_id = None
    try:
        before = client.get(f"/efforts/{t.outer['id']}", headers=auth_headers).json()
        assert before["last_activity_at"] is None
        m = _post(
            client,
            auth_headers,
            "/moments",
            kind="observation",
            body=f"{MARK} took it",
            started_at=datetime.now(timezone.utc).isoformat(),
            links=[
                {"role": "subject", "entity_type": "medication", "entity_id": med["id"]}
            ],
        )
        moment_id = m["id"]
        after = client.get(f"/efforts/{t.outer['id']}", headers=auth_headers).json()
        assert after["last_activity_at"] is not None
    finally:
        if moment_id:
            client.delete(f"/moments/{moment_id}", headers=auth_headers)
        client.delete(f"/medications/{med['id']}", headers=auth_headers)
        t.cleanup()


def test_a_parent_and_its_area_read_what_was_written_on_a_child(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Log entries of children show on their parents, up to the area — and only
    when asked, since "moments involving X" elsewhere means X itself."""
    t = _Tree(client, auth_headers)
    m = _post(
        client,
        auth_headers,
        "/moments",
        kind="observation",
        body=f"{MARK} written on the inner effort",
        started_at=datetime.now(timezone.utc).isoformat(),
        links=[
            {"role": "subject", "entity_type": "effort", "entity_id": t.inner["id"]}
        ],
    )
    try:

        def ids(kind: str, id_: str, beneath: bool) -> set[str]:
            params = {"linked_type": kind, "linked_id": id_, "role": "subject"}
            if beneath:
                params["beneath"] = "true"
            r = client.get("/moments", headers=auth_headers, params=params)
            assert r.status_code == 200, r.text
            return {x["id"] for x in r.json()}

        assert m["id"] in ids("effort", t.outer["id"], beneath=True)
        assert m["id"] in ids("area", t.area["id"], beneath=True)
        assert m["id"] not in ids("effort", t.outer["id"], beneath=False)
    finally:
        client.delete(f"/moments/{m['id']}", headers=auth_headers)
        t.cleanup()
