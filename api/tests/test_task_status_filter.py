"""`tasks_list` status_filter actually constrains the query.

Regression for the report that the filter was ignored: the only accepted value
used to be a single concrete status, so a caller asking for `open` supplied a
token the query could not use and, because `include_closed` defaults to True,
got the full history back. The filter now takes a *set* and the convenience
tokens `open` / `closed`, and rejects anything it does not recognise.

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
    """A project with one task in each of four statuses."""

    def __init__(self, client: TestClient, headers: dict) -> None:
        self.client, self.headers = client, headers
        prog = _post(client, headers, "/programs", name=f"{MARK} prog")
        self.project = _post(
            client, headers, "/projects", name=f"{MARK} proj", program_id=prog["id"]
        )
        pid = self.project["id"]
        self.by_status = {
            s: _post(client, headers, "/tasks", title=f"{MARK} {s}", project_id=pid,
                     status=s)
            for s in ("planned", "in_progress", "completed", "cancelled")
        }

    def statuses(self, query: str) -> set[str]:
        r = self.client.get(
            f"/tasks?project_id={self.project['id']}&{query}", headers=self.headers
        )
        assert r.status_code == 200, r.text
        return {t["status"] for t in r.json()}

    def get(self, query: str):
        return self.client.get(
            f"/tasks?project_id={self.project['id']}&{query}", headers=self.headers
        )


def test_single_status_constrains(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    assert fx.statuses("status_filter=in_progress") == {"in_progress"}


def test_set_of_statuses(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    assert fx.statuses("status_filter=planned,completed") == {"planned", "completed"}


def test_open_token_excludes_closed(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    got = fx.statuses("status_filter=open")
    assert "completed" not in got and "cancelled" not in got
    assert {"planned", "in_progress"} <= got


def test_closed_token(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    got = fx.statuses("status_filter=closed")
    assert got == {"completed", "cancelled"}
    assert "planned" not in got and "in_progress" not in got


def test_unknown_token_rejected(client: TestClient, auth_headers: dict) -> None:
    fx = _Fixture(client, auth_headers)
    assert fx.get("status_filter=bogus").status_code == 422
