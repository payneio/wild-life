"""`tasks_list` status_filter actually constrains the query.

Regression for the report that the filter was ignored: the only accepted value
used to be a single concrete status, so a caller asking for `open` supplied a
token the query could not use and, because `include_closed` defaults to True,
got the full history back. The filter now takes a *set* — open statuses and
ending causes — and the convenience tokens `open` / `closed`, and rejects
anything it does not recognise.

Needs the castle Postgres. Everything created here is prefixed with MARK and
cleaned up by the conftest sweep.
"""

from fastapi.testclient import TestClient

MARK = "ZZ-status-filter"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


class _Fixture:
    """An effort with four tasks: two open (one per status), one finished, one
    let go. A task ends by an act, so the last two are ended through theirs."""

    def __init__(self, client: TestClient, headers: dict) -> None:
        self.client, self.headers = client, headers
        area = _post(client, headers, "/areas", name=f"{MARK} area")
        self.effort = _post(
            client, headers, "/efforts", name=f"{MARK} effort", area_id=area["id"]
        )
        eid = self.effort["id"]
        for s in ("planned", "in_progress"):
            _post(
                client, headers, "/tasks", title=f"{MARK} {s}", effort_id=eid, status=s
            )
        done = _post(client, headers, "/tasks", title=f"{MARK} done", effort_id=eid)
        _post(client, headers, f"/tasks/{done['id']}/complete")
        gone = _post(client, headers, "/tasks", title=f"{MARK} gone", effort_id=eid)
        _post(client, headers, f"/tasks/{gone['id']}/drop", cause="abandoned")

    def states(self, query: str) -> set[str]:
        """Each task's ending if it has one, else its open status."""
        r = self.get(query)
        assert r.status_code == 200, r.text
        return {t["ending"] or t["status"] for t in r.json()}

    def get(self, query: str):
        return self.client.get(
            f"/tasks?effort_id={self.effort['id']}&{query}", headers=self.headers
        )


def test_single_status_constrains(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    assert fx.states("status_filter=in_progress") == {"in_progress"}


def test_set_of_statuses_and_endings(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    assert fx.states("status_filter=planned,discharged") == {"planned", "discharged"}


def test_open_token_excludes_ended(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    assert fx.states("status_filter=open") == {"planned", "in_progress"}


def test_closed_token(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    assert fx.states("status_filter=closed") == {"discharged", "abandoned"}


def test_unknown_token_rejected(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    assert fx.get("status_filter=bogus").status_code == 422
    # The statuses that ended a task are gone; the act's cause is the token.
    assert fx.get("status_filter=completed").status_code == 422
