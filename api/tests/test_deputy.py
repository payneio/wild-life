"""A deputy acts for the principal, recorded as itself (needs castle Postgres).

`domain.md` -> *Acting for the principal*: commitment can be delegated,
authority is granted only by the principal, a deputy's act is recorded as the
deputy's (S59), and a deputy finishes only what its *done when* lets it check.
Until 2026-12 the chief of staff held the principal's own credential, and every
task it wrote read as his.
"""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life.config import settings

MARK = "ZZ-deputy"


def _post(client: TestClient, h: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=h, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def _sweep(tasks: list[str], people: list[str], tokens: list[str]) -> None:
    eng = create_engine(settings.sync_database_url)
    with eng.begin() as conn:
        for t in tasks:
            conn.execute(
                text(
                    "DELETE FROM wild_life.moments WHERE id IN (SELECT moment_id"
                    " FROM wild_life.moment_links WHERE entity_type = 'task'"
                    " AND entity_id = :t)"
                ),
                {"t": t},
            )
            conn.execute(text("DELETE FROM wild_life.tasks WHERE id = :t"), {"t": t})
        for k in tokens:
            conn.execute(
                text("DELETE FROM wild_life.change_log WHERE actor_token_id = :k"),
                {"k": k},
            )
            conn.execute(
                text("DELETE FROM wild_life.api_tokens WHERE id = :k"), {"k": k}
            )
        for p in people:
            conn.execute(text("DELETE FROM wild_life.people WHERE id = :p"), {"p": p})
    eng.dispose()


def test_a_deputy_acts_for_you_and_is_recorded_as_itself(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    owner = auth_headers
    made: dict[str, list[str]] = {"tasks": [], "people": [], "tokens": []}
    try:
        cos = _post(client, owner, "/people", name=f"{MARK} cos")
        made["people"].append(cos["id"])
        tok = _post(
            client,
            owner,
            "/admin/tokens",
            label=MARK,
            person_id=cos["id"],
            role="deputy",
        )
        made["tokens"].append(tok["id"])
        dh = {"Authorization": f"Bearer {tok['token']}"}

        # Authority is granted only by the principal.
        r = client.post(
            "/admin/tokens", headers=dh, json={"label": f"{MARK} x", "role": "worker"}
        )
        assert r.status_code == 403, "a deputy minted a credential"
        assert client.get("/admin/tokens", headers=dh).status_code == 403

        # It may do what you can with your tasks — create one anywhere, on you.
        task = _post(
            client, dh, "/tasks", title=f"{MARK} checkable", done_when="The tests pass"
        )
        made["tasks"].append(task["id"])
        assert task["responsible_id"] == str(settings.self_person_id)

        # ...and the history says it was the deputy, not you (S59).
        rows = client.get(
            "/history",
            headers=owner,
            params={"entity_type": "tasks", "entity_id": task["id"]},
        ).json()
        assert rows and rows[-1]["action"] == "insert"
        assert rows[-1]["actor_token_id"] == tok["id"]
        assert rows[-1]["actor_person_id"] == cos["id"]

        # It finishes what its done-when lets it check, and the completion is its own.
        done = _post(client, dh, f"/tasks/{task['id']}/complete", resolution="green")
        assert done["ending"] == "discharged"
        act = client.get(f"/moments/{done['ended_by']}", headers=owner).json()
        assert act["actor_token_id"] == tok["id"]
        # ...and it reads apart from what you closed, from the task and the list.
        assert done["ended_by_person_id"] == cos["id"]
        closed = client.get(
            "/tasks",
            headers=owner,
            params={"status_filter": "closed", "ended_by_person_id": cos["id"]},
        ).json()
        assert [t["id"] for t in closed] == [task["id"]]

        # Nothing to check against: deliver it to the principal instead.
        vague = _post(client, dh, "/tasks", title=f"{MARK} vague")
        made["tasks"].append(vague["id"])
        r = client.post(f"/tasks/{vague['id']}/complete", headers=dh, json={})
        assert r.status_code == 403, r.text
        # Not by the side door either: a moment saying it discharged the task.
        m = _post(client, dh, "/moments", kind="activity", title=f"{MARK} did it")
        r = client.put(f"/moments/{m['id']}/discharges/{vague['id']}", headers=dh)
        assert r.status_code == 403, r.text
        client.delete(f"/moments/{m['id']}", headers=owner)

        # Letting a commitment go stays the principal's.
        r = client.post(
            f"/tasks/{vague['id']}/drop", headers=dh, json={"cause": "abandoned"}
        )
        assert r.status_code == 403, r.text

        # Your own acts carry no actor.
        mine_done = _post(client, owner, f"/tasks/{vague['id']}/complete")
        assert mine_done["ended_by_person_id"] is None
        rows = client.get(
            "/history",
            headers=owner,
            params={"entity_type": "moments", "action": "insert", "limit": 5},
        ).json()
        mine = [r for r in rows if r["entity_label"] == f"{MARK} vague"]
        assert mine and mine[0]["actor_token_id"] is None
    finally:
        _sweep(**made)
