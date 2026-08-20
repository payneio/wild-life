"""Wild-life must survive docket being absent, wrong, or down.

`api/docs/domain.md` -> *Core and external*: external may reference core, core may
not depend on external. A moment is your record of something you did. Losing one
because another service was restarting would be the wrong trade, so the moment is
written first and unconditionally and the mirror is attempted after.

The failure must also be *reported*. A soft failure nobody is told about is the
defect S44 names -- the reminder tick that 500'd for 45 minutes and said so only
to journalctl.
"""

import pytest
from fastapi.testclient import TestClient

from wild_life.config import settings

MARK = "ZZ-docket"


def _post(client: TestClient, h: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=h, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


@pytest.fixture
def docket_down(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configured, and nothing listening. Distinct from not configured."""
    monkeypatch.setattr(settings, "docket_url", "http://127.0.0.1:9")  # discard port
    monkeypatch.setattr(settings, "docket_token", "irrelevant")


def test_a_moment_survives_docket_being_down(
    client, auth_headers: dict, require_db: None, docket_down: None
) -> None:
    h = auth_headers
    person = _post(client, h, "/people", name=f"{MARK} unreachable delegate")
    t = _post(client, h, "/tasks", title=f"{MARK} offered while docket is down")
    try:
        r = client.post(
            f"/tasks/{t['id']}/assignment",
            headers=h,
            json={"event": "offer", "person_id": person["id"], "note": "still mine"},
        )
        assert r.status_code == 200, r.text
        body = r.json()

        # The half that is yours went through. (Not responsible_id: an offer is
        # a question and does not move responsibility -- the moment is the record
        # that survives.)
        moments = client.get(
            "/moments", headers=h, params={"kind": "exchange", "limit": 50}
        ).json()
        rows = moments if isinstance(moments, list) else moments.get("items", [])
        assert any(
            t["id"] in str(m)
            or "offered while docket is down" in (m.get("title") or "")
            for m in rows
        ), "the exchange moment must be written regardless"

        # The half that is shared did not, and says so rather than going quiet.
        assert body["entry"] is None
        assert body["docket_error"], "a failed mirror must be reported, not swallowed"
    finally:
        client.delete(f"/tasks/{t['id']}", headers=h)
        client.delete(f"/people/{person['id']}", headers=h)


def test_reading_an_assignment_never_reports_unassigned_when_it_cannot_ask(
    client, auth_headers: dict, require_db: None, docket_down: None
) -> None:
    """Silence is not a fact. An empty answer here would render as "nobody is
    holding this", which is a different claim from "we could not ask"."""
    h = auth_headers
    t = _post(client, h, "/tasks", title=f"{MARK} unreadable assignment")
    try:
        body = client.get(f"/tasks/{t['id']}/assignment", headers=h).json()
        assert body["configured"] is True
        assert body["reachable"] is False
        assert body["entry"] is None
    finally:
        client.delete(f"/tasks/{t['id']}", headers=h)


def test_with_docket_unconfigured_nothing_is_attempted_and_nothing_is_wrong(
    client, auth_headers: dict, require_db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "docket_url", "")
    h = auth_headers
    t = _post(client, h, "/tasks", title=f"{MARK} no docket at all")
    try:
        body = client.get(f"/tasks/{t['id']}/assignment", headers=h).json()
        assert body == {"configured": False, "reachable": False, "entry": None}
    finally:
        client.delete(f"/tasks/{t['id']}", headers=h)
