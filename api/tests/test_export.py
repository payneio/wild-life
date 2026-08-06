"""The whole dataset, out in one call (needs the castle Postgres).

Disk backup lives outside the app; this is the product-level promise that the
data is portable. The tests pin the three things that make it trustworthy: it is
complete (every table appears), it is fresh (a row written now is in it), and it
is owner-only (a scoped worker cannot siphon the store).
"""

import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life.config import DB_SCHEMA
from wild_life.db.base import Base
from wild_life.config import settings

MARK = "ZZ-export-test"


def _cleanup(tables: dict[str, list[str]]) -> None:
    rows = [(t, i) for t, ids in tables.items() for i in ids]
    if not rows:
        return
    eng = create_engine(settings.sync_database_url)
    with eng.begin() as conn:
        for table, ident in rows:
            conn.execute(
                text(f"delete from {DB_SCHEMA}.{table} where id = :id"),  # noqa: S608
                {"id": ident},
            )
    eng.dispose()


def test_requires_a_token(client: TestClient) -> None:
    assert client.get("/export").status_code == 401


def test_owner_gets_every_table(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The dump is generic — every mapped table appears — so it stays complete
    without an edit here when a table is added."""
    r = client.get("/export", headers=auth_headers)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/json")
    assert "attachment" in r.headers.get("content-disposition", "")
    body = json.loads(r.content)
    assert body["format"] == "wild-life/export@1"
    assert body["schema"] == DB_SCHEMA
    expected = {t.name for t in Base.metadata.sorted_tables}
    assert set(body["tables"].keys()) == expected


def test_a_written_row_is_in_the_export(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    made: dict[str, list[str]] = {"areas": []}
    try:
        area = client.post(
            "/areas", headers=auth_headers, json={"name": f"{MARK} area"}
        ).json()
        made["areas"].append(area["id"])

        body = json.loads(client.get("/export", headers=auth_headers).content)
        ids = {row["id"] for row in body["tables"]["areas"]}
        assert area["id"] in ids
    finally:
        _cleanup(made)


def test_a_worker_cannot_export(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A worker holds a scoped view of the graph; a whole-store dump is not in it."""
    made: dict[str, list[str]] = {"people": [], "api_tokens": []}
    try:
        person = client.post(
            "/people", headers=auth_headers, json={"name": f"{MARK} assistant"}
        ).json()
        made["people"].append(person["id"])
        created = client.post(
            "/admin/tokens",
            headers=auth_headers,
            json={"label": f"{MARK} tok", "person_id": person["id"], "role": "worker"},
        ).json()
        made["api_tokens"].append(created["id"])
        worker = {"Authorization": f"Bearer {created['token']}"}

        assert client.get("/export", headers=worker).status_code == 403
    finally:
        _cleanup(made)
