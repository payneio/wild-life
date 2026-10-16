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


def test_waiting_on_you_is_your_move_and_links_to_what_it_is_about(
    client, auth_headers: dict, require_db: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """2026-10-09: an answer you had delivered sat under "Somebody is waiting
    on you", and its link opened a task page that said not found — the entry's
    own id, which names nothing here, sent as a task id."""
    from wild_life import docket

    me = docket.owner_party()
    them = "wild-life:person:00000000-0000-0000-0000-0000000000ff"
    task = "11111111-1111-1111-1111-111111111111"

    def entry(n: int, state: str, requester: str, delegate: str) -> dict:
        return {
            "id": f"entry-{n}",
            "subject": f"wild-life:task:{task}",
            "state": state,
            "requester": requester,
            "delegate": delegate,
            "quiet_for_seconds": 0,
        }

    entries = [
        entry(1, "offered", them, me),  # asked of you: yours to answer
        entry(2, "delivered", them, me),  # you answered: theirs to settle
        entry(3, "delivered", me, them),  # they delivered: yours to settle
        entry(4, "accepted", me, them),  # they are doing it: theirs
    ]

    async def fake_entries(party: str, **_: object) -> list[dict]:
        return entries

    monkeypatch.setattr(settings, "docket_url", "http://docket.invalid")
    monkeypatch.setattr(settings, "docket_token", "t")
    monkeypatch.setattr(docket, "entries_for", fake_entries)

    dash = client.get("/review-dashboard", headers=auth_headers).json()
    mine = {r["id"] for r in dash["awaiting_me"]}
    assert mine == {"entry-1", "entry-3"}
    row = dash["awaiting_me"][0]
    assert (row["subject_type"], row["subject_id"]) == ("task", task)


@pytest.mark.asyncio
async def test_a_task_handed_on_shows_your_conversation_not_theirs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """You asked cos; cos asked coder, about the same task. Docket lists the
    latest-moved first, and that is coder's — which the task page once showed,
    and moved, as if it were yours (2026-08-22)."""
    import uuid

    from wild_life import docket

    me, cos, coder = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    monkeypatch.setattr(settings, "self_person_id", me)
    theirs = {
        "id": "b",
        "requester": docket.person_ref(cos),
        "delegate": docket.person_ref(coder),
    }
    yours = {
        "id": "a",
        "requester": docket.person_ref(me),
        "delegate": docket.person_ref(cos),
    }

    async def listed(*_a: object, **_kw: object) -> list[dict]:
        return [theirs, yours]

    monkeypatch.setattr(docket, "_call", listed)
    assert await docket.open_entry_for(uuid.uuid4()) == yours

    async def only_theirs(*_a: object, **_kw: object) -> list[dict]:
        return [theirs]

    monkeypatch.setattr(docket, "_call", only_theirs)
    assert await docket.open_entry_for(uuid.uuid4()) is None
