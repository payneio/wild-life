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

MARK = "[scenario-gap-test]"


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
            assert got.json()["status"] == "completed"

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
        assert got["completed_at"].startswith(when.date().isoformat())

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
        assert after["completed_at"] is None
        assert after["status"] != "completed"
        assert client.get(f"/moments/{trip['id']}/discharges", headers=h).json() == []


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
            f"/routines/{rule['id']}/complete",
            params={"on": date.today().isoformat()},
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
        client.patch(f"/tasks/{task['id']}", json={"status": "completed"}, headers=h)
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
            f"/routines/{rule['id']}/complete",
            params={"on": date.today().isoformat()},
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
