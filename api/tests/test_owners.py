"""Accountable and responsible are never empty (`models.owners`).

An empty one stood for "unassigned", which with one principal is never true:
work nobody has taken on is still theirs. These pin the three ways it could
come back — saying "nobody", deleting the person named, and merging the
principal away — and that each lands on the principal instead.

Needs the castle Postgres; rows carry the ZZ- prefix.
"""

from fastapi.testclient import TestClient

from wild_life.config import settings

MARK = "ZZ-owners"


def _post(client: TestClient, h: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=h, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def test_unset_and_none_both_mean_the_principal(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    me = str(settings.self_person_id)
    area = _post(client, h, "/areas", name=f"{MARK} area")
    effort = _post(client, h, "/efforts", name=f"{MARK} effort", area_id=area["id"])
    task = _post(client, h, "/tasks", title=f"{MARK} task", responsible_id=None)
    try:
        for row, cols in (
            (area, ("accountable_owner_id", "responsible_lead_id")),
            (effort, ("accountable_owner_id", "responsible_lead_id")),
            (task, ("accountable_owner_id", "responsible_id")),
        ):
            assert all(row[c] == me for c in cols), (row, cols)
        # Clearing a picker is saying "nobody", and nobody is you.
        r = client.patch(
            f"/tasks/{task['id']}", headers=h, json={"accountable_owner_id": None}
        )
        assert r.status_code == 200, r.text
        assert r.json()["accountable_owner_id"] == me
    finally:
        client.delete(f"/tasks/{task['id']}", headers=h)
        client.delete(f"/efforts/{effort['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)


def test_deleting_a_person_hands_their_work_back(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    me = str(settings.self_person_id)
    them = _post(client, h, "/people", name=f"{MARK} colleague")
    task = _post(
        client,
        h,
        "/tasks",
        title=f"{MARK} theirs",
        responsible_id=them["id"],
        accountable_owner_id=them["id"],
    )
    try:
        assert client.delete(f"/people/{them['id']}", headers=h).status_code == 204
        after = client.get(f"/tasks/{task['id']}", headers=h).json()
        assert after["responsible_id"] == me
        assert after["accountable_owner_id"] == me
    finally:
        client.delete(f"/tasks/{task['id']}", headers=h)


def test_the_principal_stays(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Everything unassigned defaults to the principal by id; deleting or merging
    that record away would leave the default naming no one."""
    h = auth_headers
    me = str(settings.self_person_id)
    assert client.delete(f"/people/{me}", headers=h).status_code == 409
    dup = _post(client, h, "/people", name=f"{MARK} duplicate of me")
    try:
        r = client.post(
            "/merge",
            headers=h,
            json={"type": "person", "survivor_id": dup["id"], "loser_id": me},
        )
        assert r.status_code == 422, r.text
        assert client.get(f"/people/{me}", headers=h).status_code == 200
    finally:
        client.delete(f"/people/{dup['id']}", headers=h)
