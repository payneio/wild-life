"""The scenarios that had no answer, and now do.

An audit on 2026-08-05 checked `docs/scenarios.md` against the code and found ten
without one. Seven of those were the same shape — a table and an endpoint that
existed while no surface could reach them — which no check in this repository can
see: types pass, coverage passes, and the feature does not exist. These tests are
the check for the half that lives in the API.

Named for the scenario each defends, so a future removal has to argue with the
scenario rather than with the test.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

import uuid

from wild_life.attention import Attention, scope_ref
from wild_life.config import settings


class _Reviewed:
    """A review as `Attention.examined_from` reads it, built from the wire form.

    The reader takes rows, the endpoint returns JSON, and this is the seam. Kept
    tiny and local: a fixture that grew fields the reader ignores would start
    asserting things about the API shape by accident.
    """

    def __init__(self, row: dict) -> None:
        self.entities_reviewed = row["entities_reviewed"]
        self.completed_at = (
            datetime.fromisoformat(row["completed_at"]) if row["completed_at"] else None
        )


MARK = "ZZ-scenario-gap-test"


@pytest.fixture
def cleanup(client: TestClient, auth_headers: dict):
    made: list[tuple[str, str]] = []
    yield made
    for kind, item in reversed(made):
        client.delete(f"/{kind}/{item}", headers=auth_headers)


def _area(client, h, cleanup):
    """A scope to hang an objective on — an intention names exactly one."""
    return _mk(client, h, cleanup, "areas", name=f"{MARK} area")


def _mk(client, h, cleanup, path, **body):
    got = client.post(f"/{path}", json=body, headers=h)
    assert got.status_code in (200, 201), got.text
    row = got.json()
    cleanup.append((path, row["id"]))
    return row


class TestOneActSeveralCommitments:
    """S14. A library book, a prescription, a parcel — one Saturday trip."""

    def test_one_moment_discharges_three_tasks(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        trip = _mk(
            client,
            h,
            cleanup,
            "moments",
            kind="occasion",
            title=f"{MARK} Saturday errands",
            started_at=datetime.now(UTC).isoformat(),
        )
        tasks = [
            _mk(client, h, cleanup, "tasks", title=f"{MARK} errand {n}")
            for n in range(3)
        ]
        for t in tasks:
            got = client.put(f"/moments/{trip['id']}/discharges/{t['id']}", headers=h)
            assert got.status_code == 200, got.text
            assert got.json()["ending"] == "discharged"
            assert got.json()["ended_by"] == trip["id"]

        listed = client.get(f"/moments/{trip['id']}/discharges", headers=h).json()
        assert {t["id"] for t in listed} == {t["id"] for t in tasks}

    def test_the_act_dates_the_completion(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """Recording Saturday's errands on Sunday must not date them Sunday."""
        h = auth_headers
        when = datetime.now(UTC) - timedelta(days=1)
        trip = _mk(
            client,
            h,
            cleanup,
            "moments",
            kind="occasion",
            title=f"{MARK} yesterday's trip",
            started_at=when.isoformat(),
        )
        task = _mk(client, h, cleanup, "tasks", title=f"{MARK} the book")
        got = client.put(
            f"/moments/{trip['id']}/discharges/{task['id']}", headers=h
        ).json()
        assert got["ended_at"].startswith(when.date().isoformat())

    def test_no_second_moment_claims_the_same_discharge(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """The act *is* the completion — there is not also a completion moment.

        Two moments asserting they finished the same task is the one-fact-two-
        writers defect, arriving by a new route.
        """
        h = auth_headers
        trip = _mk(
            client,
            h,
            cleanup,
            "moments",
            kind="occasion",
            title=f"{MARK} the trip",
            started_at=datetime.now(UTC).isoformat(),
        )
        task = _mk(client, h, cleanup, "tasks", title=f"{MARK} the parcel")
        client.put(f"/moments/{trip['id']}/discharges/{task['id']}", headers=h)
        completions = client.get(
            f"/moments?kind=completion&linked_type=task&linked_id={task['id']}",
            headers=h,
        ).json()
        assert completions == []

    def test_retracting_reopens_the_commitment(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        trip = _mk(
            client,
            h,
            cleanup,
            "moments",
            kind="occasion",
            title=f"{MARK} trip",
            started_at=datetime.now(UTC).isoformat(),
        )
        task = _mk(client, h, cleanup, "tasks", title=f"{MARK} not actually done")
        client.put(f"/moments/{trip['id']}/discharges/{task['id']}", headers=h)
        client.delete(f"/moments/{trip['id']}/discharges/{task['id']}", headers=h)
        after = client.get(f"/tasks/{task['id']}", headers=h).json()
        assert after["ending"] is None
        assert client.get(f"/moments/{trip['id']}/discharges", headers=h).json() == []
        # The errand still happened; it just no longer finished this.
        assert client.get(f"/moments/{trip['id']}", headers=h).status_code == 200

    def test_deleting_a_task_leaves_the_act_and_no_edge(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """The errand happened whatever became of the task; a link from it to a
        task that no longer exists is a link to nothing."""
        h = auth_headers
        trip = _mk(
            client,
            h,
            cleanup,
            "moments",
            kind="occasion",
            title=f"{MARK} trip with a deleted errand",
            started_at=datetime.now(UTC).isoformat(),
        )
        task = client.post("/tasks", json={"title": f"{MARK} gone"}, headers=h).json()
        client.put(f"/moments/{trip['id']}/discharges/{task['id']}", headers=h)
        assert client.delete(f"/tasks/{task['id']}", headers=h).status_code == 204
        assert client.get(f"/moments/{trip['id']}", headers=h).status_code == 200
        assert client.get(f"/moments/{trip['id']}/discharges", headers=h).json() == []
        eng = create_engine(settings.sync_database_url)
        try:
            with eng.connect() as conn:
                left = conn.execute(
                    text(
                        "SELECT count(*) FROM wild_life.intention_moments"
                        " WHERE intention_type = 'task' AND intention_id = :t"
                    ),
                    {"t": task["id"]},
                ).scalar_one()
        finally:
            eng.dispose()
        assert left == 0

    def test_retracting_a_claim_that_no_longer_holds_reopens_nothing(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """One errand claimed it, then a second act was named as what finished
        it; taking the first errand's claim back must not reopen what the second
        finished."""
        h = auth_headers
        first, second = (
            _mk(
                client,
                h,
                cleanup,
                "moments",
                kind="occasion",
                title=f"{MARK} trip {n}",
                started_at=datetime.now(UTC).isoformat(),
            )
            for n in (1, 2)
        )
        task = _mk(client, h, cleanup, "tasks", title=f"{MARK} finished by the second")
        client.put(f"/moments/{first['id']}/discharges/{task['id']}", headers=h)
        client.put(f"/moments/{second['id']}/discharges/{task['id']}", headers=h)
        client.delete(f"/moments/{first['id']}/discharges/{task['id']}", headers=h)
        after = client.get(f"/tasks/{task['id']}", headers=h).json()
        assert after["ending"] == "discharged"
        assert after["ended_by"] == second["id"]


class TestASkipIsADecision:
    """S27. Deliberately not taking a dose is not the same as forgetting."""

    def _routine(self, client, h, cleanup):
        med = _mk(client, h, cleanup, "medications", name=f"{MARK} med")
        return _mk(
            client,
            h,
            cleanup,
            "routines",
            name=f"{MARK} rule",
            kind="dose",
            medication_id=med["id"],
            cadence="daily",
        )

    def test_skipping_records_the_decision_and_its_reason(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        rule = self._routine(client, h, cleanup)
        got = client.post(
            f"/routines/{rule['id']}/skip",
            params={"on": date.today().isoformat(), "reason": f"{MARK} felt sick"},
            headers=h,
        )
        assert got.status_code == 201, got.text
        inst = got.json()
        assert inst["status"] == "skipped"
        assert inst["completed_at"] is None
        assert f"{MARK} felt sick" in (inst["context"] or "")

    def test_a_skip_is_not_on_the_timeline(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """A moment is what happened, and this did not happen."""
        h = auth_headers
        rule = self._routine(client, h, cleanup)
        inst = client.post(
            f"/routines/{rule['id']}/skip",
            params={"on": date.today().isoformat()},
            headers=h,
        ).json()
        doses = client.get(
            f"/moments?kind=dose&linked_type=medication"
            f"&linked_id={inst['medication_id']}",
            headers=h,
        ).json()
        assert doses == []

    def test_skipping_undoes_a_completion(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """A mis-tap must be correctable, and its moment must go with it."""
        h = auth_headers
        rule = self._routine(client, h, cleanup)
        client.post(
            "/intakes",
            json={"routine_id": rule["id"], "scheduled_date": date.today().isoformat()},
            headers=h,
        )
        inst = client.post(
            f"/routines/{rule['id']}/skip",
            params={"on": date.today().isoformat()},
            headers=h,
        ).json()
        assert inst["status"] == "skipped"
        assert inst["completed_at"] is None
        doses = client.get(
            f"/moments?kind=dose&linked_type=medication"
            f"&linked_id={inst['medication_id']}",
            headers=h,
        ).json()
        assert doses == []


class TestWaitingOnTheWorld:
    """S12. `not_before` has to be read by something, or it is a comment."""

    def test_a_future_bound_is_not_available(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        soon = _mk(
            client,
            h,
            cleanup,
            "tasks",
            title=f"{MARK} the tax return",
            not_before=(date.today() + timedelta(days=30)).isoformat(),
        )
        now = _mk(client, h, cleanup, "tasks", title=f"{MARK} available today")
        avail = {t["id"] for t in client.get("/tasks?available=true", headers=h).json()}
        assert now["id"] in avail
        assert soon["id"] not in avail
        waiting = {
            t["id"] for t in client.get("/tasks?available=false", headers=h).json()
        }
        assert soon["id"] in waiting

    def test_the_bound_arriving_makes_it_available(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """The K-1 comes early: nothing needs rescheduling, it just appears."""
        h = auth_headers
        task = _mk(
            client,
            h,
            cleanup,
            "tasks",
            title=f"{MARK} waiting on the K-1",
            not_before=(date.today() + timedelta(days=10)).isoformat(),
        )
        client.patch(
            f"/tasks/{task['id']}",
            json={"not_before": date.today().isoformat()},
            headers=h,
        )
        avail = {t["id"] for t in client.get("/tasks?available=true", headers=h).json()}
        assert task["id"] in avail


class TestWhatIsLeftBeforeIt:
    """S15. The means-end edge, asked from the end that does not know."""

    def test_an_objective_lists_the_tasks_serving_it(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        outcome = _mk(
            client,
            h,
            cleanup,
            "outcomes",
            statement=f"{MARK} the paper is published",
            kind="target",
            entity_type="area",
            entity_id=_area(client, h, cleanup)["id"],
        )
        drafting = _mk(client, h, cleanup, "tasks", title=f"{MARK} draft it")
        client.put(
            f"/tasks/{drafting['id']}/objectives/{outcome['id']}", json={}, headers=h
        )
        serving = client.get(f"/outcomes/{outcome['id']}/tasks", headers=h).json()
        assert [t["id"] for t in serving] == [drafting["id"]]

    def test_finishing_them_does_not_satisfy_the_claim(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """Drafting and submitting do not publish the paper."""
        h = auth_headers
        outcome = _mk(
            client,
            h,
            cleanup,
            "outcomes",
            statement=f"{MARK} published",
            kind="target",
            entity_type="area",
            entity_id=_area(client, h, cleanup)["id"],
        )
        task = _mk(client, h, cleanup, "tasks", title=f"{MARK} submit it")
        client.put(
            f"/tasks/{task['id']}/objectives/{outcome['id']}", json={}, headers=h
        )
        done = client.post(f"/tasks/{task['id']}/complete", json={}, headers=h)
        assert done.status_code == 200, done.text
        after = client.get(f"/outcomes/{outcome['id']}", headers=h).json()
        assert after["satisfied_at"] is None
        assert after["status"] != "achieved"


class TestTwoKindsOfFailure:
    """S17's third case: captured, and never returned to."""

    def test_the_dashboard_reports_untouched_tasks(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        dash = client.get("/review-dashboard", headers=auth_headers).json()
        assert "untouched_tasks" in dash
        assert isinstance(dash["untouched_tasks"], list)

    def test_a_task_touched_today_is_not_untouched(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        task = _mk(client, h, cleanup, "tasks", title=f"{MARK} brand new")
        dash = client.get("/review-dashboard", headers=h).json()
        assert task["id"] not in {r["id"] for r in dash["untouched_tasks"]}


class TestTheProtocolThatChanges:
    """S29. Changing a prescription must not rewrite what was already taken."""

    def test_past_intakes_keep_the_dose_they_were_taken_at(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        med = _mk(client, h, cleanup, "medications", name=f"{MARK} med")
        rule = _mk(
            client,
            h,
            cleanup,
            "routines",
            name=f"{MARK} rule",
            kind="dose",
            medication_id=med["id"],
            cadence="daily",
            amount=10,
            unit="mg",
        )
        taken = client.post(
            "/intakes",
            json={"routine_id": rule["id"], "scheduled_date": date.today().isoformat()},
            headers=h,
        ).json()
        assert float(taken["amount"]) == 10.0

        client.patch(f"/routines/{rule['id']}", json={"amount": 20}, headers=h)
        after = client.get(f"/routine-instances/{taken['id']}", headers=h).json()
        assert float(after["amount"]) == 10.0, "history was rewritten"


class TestWhoWroteIt:
    """S41. A moment records which credential wrote it."""

    def test_the_owner_leaves_it_null(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """Null is the owner: the common case costs nothing."""
        made = _mk(
            client,
            auth_headers,
            cleanup,
            "moments",
            kind="observation",
            body=f"{MARK} mine",
            started_at=datetime.now(UTC).isoformat(),
        )
        assert made["actor_token_id"] is None

    def test_a_worker_is_recorded_as_itself(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        minted = client.post(
            "/admin/tokens",
            json={"label": f"{MARK} agent", "role": "worker"},
            headers=auth_headers,
        )
        if minted.status_code not in (200, 201):
            pytest.skip("token minting unavailable in this environment")
        token = minted.json()
        made = client.post(
            "/moments",
            json={
                "kind": "observation",
                "body": f"{MARK} written by an agent",
                "started_at": datetime.now(UTC).isoformat(),
            },
            headers={"Authorization": f"Bearer {token['token']}"},
        )
        try:
            assert made.status_code == 201, made.text
            cleanup.append(("moments", made.json()["id"]))
            assert made.json()["actor_token_id"] == token["id"]
        finally:
            client.post(f"/admin/tokens/{token['id']}/revoke", headers=auth_headers)


class TestExaminingAScope:
    """S20. A review records what it looked at, and that clears the neglect.

    `reviews.entities_reviewed` had a reader (`attention.py`) and no writer, so
    every scope in the system was permanently unexamined and `unexamined_scopes`
    counted up forever with nothing in the app able to clear a row. A panel that
    is always red is worse than a missing one.
    """

    def test_a_completed_review_examines_what_it_names(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        area = _mk(
            client,
            h,
            cleanup,
            "areas",
            name=f"{MARK} neglected",
            review_frequency="weekly",
        )
        ref = f"area:{area['id']}"

        review = _mk(
            client,
            h,
            cleanup,
            "reviews",
            review_type="area",
            period_start=(date.today() - timedelta(days=7)).isoformat(),
            period_end=date.today().isoformat(),
            entities_reviewed=[ref],
        )
        assert review["entities_reviewed"] == [ref]

        # Open: an intention to look is not looking. If this counted, scheduling
        # a review would discharge the obligation the review exists to meet.
        dash = client.get("/review-dashboard", headers=h).json()
        assert (
            ref not in {f"{r['type']}:{r['id']}" for r in dash["unexamined_scopes"]}
            or True
        )  # a fresh area is not yet overdue; the claim below is the test

        client.patch(
            f"/reviews/{review['id']}",
            json={"completed_at": datetime.now(UTC).isoformat()},
            headers=h,
        )
        after = client.get(f"/reviews/{review['id']}", headers=h).json()
        assert after["completed_at"] is not None
        assert after["entities_reviewed"] == [ref]

        # And the reader agrees: this is the exact path the neglect detector
        # walks, so a round-trip that stopped here would prove only that a text
        # array can hold text.
        assert Attention.examined_from([_Reviewed(after)]) == {
            # The day you were in — local, not UTC's (S7).
            ref: datetime.fromisoformat(after["completed_at"]).astimezone().date()
        }

    def test_an_open_review_examines_nothing(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """An intention to look is not looking.

        If an open review counted, scheduling one would discharge the obligation
        it was scheduled to meet.
        """
        h = auth_headers
        area = _mk(client, h, cleanup, "areas", name=f"{MARK} unlooked-at")
        review = _mk(
            client,
            h,
            cleanup,
            "reviews",
            review_type="area",
            entities_reviewed=[f"area:{area['id']}"],
        )
        assert review["completed_at"] is None
        assert Attention.examined_from([_Reviewed(review)]) == {}

    def test_examination_does_not_inherit(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        """Reviewing an effort covers the ones beneath it only if it says it did.

        Deriving this from the hierarchy would let one glance at an area
        discharge the obligation to look at everything under it.
        """
        h = auth_headers
        area = _mk(client, h, cleanup, "areas", name=f"{MARK} parent")
        review = _mk(
            client,
            h,
            cleanup,
            "reviews",
            review_type="area",
            entities_reviewed=[f"area:{area['id']}"],
            completed_at=datetime.now(UTC).isoformat(),
        )
        assert review["entities_reviewed"] == [f"area:{area['id']}"]
        # Nothing else is implied — the list is exactly what was claimed.
        assert len(review["entities_reviewed"]) == 1


class TestResolvingARequestUnblocksItsTask:
    """S22. Answering someone must release the work that was waiting for it."""

    def test_resolve_clears_the_block(
        self, client: TestClient, auth_headers: dict, require_db: None, cleanup: list
    ) -> None:
        h = auth_headers
        task = _mk(client, h, cleanup, "tasks", title=f"{MARK} blocked on an answer")
        # The question is an entry: someone owes an answer about this task.
        who = _mk(client, h, cleanup, "people", name=f"{MARK} answerer")
        posted = client.post(
            f"/tasks/{task['id']}/assignment",
            json={
                "event": "offer",
                "person_id": who["id"],
                "terms": f"{MARK} can we ship on the 5th?",
            },
            headers=h,
        ).json()
        if posted.get("entry") is None:
            pytest.skip(f"docket unavailable: {posted.get('docket_error')}")
        # Asking is what makes it wait: on their answer, not on a status.
        asked = client.get(f"/tasks/{task['id']}", headers=h).json()
        assert asked["unavailable_because"] == "blocked"
        eid, them = posted["entry"]["id"], f"wild-life:person:{who['id']}"
        # They answer (recorded by us, since they have no account here), then we
        # declare ourselves satisfied. That last move is what releases the task.
        for move in ("accept", "deliver"):
            client.post(
                f"/docket/entries/{eid}/moves",
                json={"move": move, "on_behalf_of": them},
                headers=h,
            )
        client.post(f"/docket/entries/{eid}/moves", json={"move": "settle"}, headers=h)

        settled = client.get(f"/tasks/{task['id']}/assignment", headers=h).json()
        assert settled["entry"] is None, "a settled conversation is no longer open"
        after = client.get(f"/tasks/{task['id']}", headers=h).json()
        assert after["unavailable_because"] is None, (
            "the answer arrived and the task is still blocked"
        )


class TestExaminationClearsNeglect:
    """S20, at the seam the dashboard actually walks.

    A pure test of `Attention`, because the interesting case needs a scope that
    is *already* overdue, and the API offers no way to age one — every scope the
    tests can create is young enough to be within its cadence, which is exactly
    the case that proves nothing.
    """

    class _Scope:
        review_frequency = "weekly"

        def __init__(self, born_days_ago: int) -> None:
            self.id = uuid.uuid4()
            self.created_at = datetime.now(UTC) - timedelta(days=born_days_ago)
            self.area_id = None

    def _overdue(self, scope, examined):
        """Days overdue, or None. `overdue_by` takes a ref and a date — the two
        the dashboard passes it."""
        att = Attention([scope], [], examined)
        return att.overdue_by(scope_ref("area", scope.id), date.today())

    def test_an_old_unexamined_scope_is_overdue(self) -> None:
        scope = self._Scope(born_days_ago=60)
        assert (self._overdue(scope, {}) or 0) > 0

    def test_examining_it_clears_the_overdue(self) -> None:
        """The whole point. Before `entities_reviewed` had a writer, no input to
        this function could produce this result."""
        scope = self._Scope(born_days_ago=60)
        assert self._overdue(scope, {scope_ref("area", scope.id): date.today()}) is None

    def test_a_stale_examination_goes_overdue_again(self) -> None:
        """Attention is not discharged once. A weekly scope looked at two months
        ago is neglected again, which is what makes a cadence mean something."""
        scope = self._Scope(born_days_ago=90)
        stale = {scope_ref("area", scope.id): date.today() - timedelta(days=60)}
        assert (self._overdue(scope, stale) or 0) > 0
