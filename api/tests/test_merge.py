"""Merging two records for one person — S24.

There were no tests for merge at all, which is the direct explanation for why a
guard written into `docs/scenarios.md` ("a merge that repoints typed foreign keys
and misses the polymorphic ones") went unmet inside the file that argues for it.
`merge.py` even records having fixed this once, when `moment_links` was added to
`SOFT_POLY` — and the same edge on the rule side was never added.

Needs the castle Postgres.
"""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life.config import settings
from wild_life.db.base import Base

MARK = "ZZ-merge-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


class TestTwoPeopleWhoStoodOnTheSameMoment:
    """The case merge could not do, and did not say so.

    `_repoint` de-duplicated only when the moved column was part of a
    *multi-column primary key*. That was written for `entity_links`, whose PK is
    the five-column edge tuple. `moment_links` replaced it with a surrogate `id`
    PK and kept the uniqueness as a constraint, so the guard stopped matching:
    the bare UPDATE violated `uq_moment_links_edge` and the whole transaction
    rolled back with a 409. Two records for one person are far likelier than a
    random pair to sit on the same meeting — an import that creates both links
    both — so this is the ordinary S24 case, not an edge one.
    """

    def test_a_shared_moment_no_longer_blocks_the_merge(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        h = auth_headers
        keep = _post(client, h, "/people", name=f"{MARK} David Smith")
        drop = _post(client, h, "/people", name=f"{MARK} Dave Smith")
        moment = _post(
            client,
            h,
            "/moments",
            kind="occasion",
            title=f"{MARK} the meeting both attended",
            links=[
                {
                    "role": "participant",
                    "entity_type": "person",
                    "entity_id": keep["id"],
                },
                {
                    "role": "participant",
                    "entity_type": "person",
                    "entity_id": drop["id"],
                },
            ],
        )
        try:
            r = client.post(
                "/merge",
                headers=h,
                json={
                    "type": "person",
                    "survivor_id": keep["id"],
                    "loser_id": drop["id"],
                },
            )
            assert r.status_code == 200, r.text

            after = client.get(f"/moments/{moment['id']}", headers=h).json()
            people = [
                x
                for x in after["links"]
                if x["role"] == "participant" and x["entity_type"] == "person"
            ]
            # One edge, pointing at the survivor: the duplicate collapsed rather
            # than colliding, and nothing was left naming the deleted row.
            assert [x["entity_id"] for x in people] == [keep["id"]]
            assert client.get(f"/people/{drop['id']}", headers=h).status_code == 404
        finally:
            client.delete(f"/moments/{moment['id']}", headers=h)
            client.delete(f"/people/{keep['id']}", headers=h)
            client.delete(f"/people/{drop['id']}", headers=h)

    def test_a_moment_only_the_loser_was_on_still_follows(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        """The de-dup must not become a delete-everything."""
        h = auth_headers
        keep = _post(client, h, "/people", name=f"{MARK} survivor")
        drop = _post(client, h, "/people", name=f"{MARK} loser")
        moment = _post(
            client,
            h,
            "/moments",
            kind="occasion",
            title=f"{MARK} only the loser was here",
            links=[
                {
                    "role": "participant",
                    "entity_type": "person",
                    "entity_id": drop["id"],
                }
            ],
        )
        try:
            r = client.post(
                "/merge",
                headers=h,
                json={
                    "type": "person",
                    "survivor_id": keep["id"],
                    "loser_id": drop["id"],
                },
            )
            assert r.status_code == 200, r.text
            after = client.get(f"/moments/{moment['id']}", headers=h).json()
            assert [
                x["entity_id"] for x in after["links"] if x["entity_type"] == "person"
            ] == [keep["id"]]
        finally:
            client.delete(f"/moments/{moment['id']}", headers=h)
            client.delete(f"/people/{keep['id']}", headers=h)
            client.delete(f"/people/{drop['id']}", headers=h)


class TestNothingIsLeftPointingAtTheDeletedRow:
    """The guard, stated generally rather than table by table.

    Enumerating soft-poly sites by hand is what let `rule_links` be missed for
    the whole life of the fix that added `moment_links`. Walking the metadata
    means the *next* `(x_type, x_id)` column pair is covered by the check that
    covers this one.
    """

    def test_no_soft_poly_column_anywhere_still_names_the_loser(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        h = auth_headers
        keep = _post(client, h, "/people", name=f"{MARK} keeps")
        drop = _post(client, h, "/people", name=f"{MARK} goes")
        moment = _post(
            client,
            h,
            "/moments",
            kind="occasion",
            title=f"{MARK} soft poly sweep",
            links=[
                {
                    "role": "participant",
                    "entity_type": "person",
                    "entity_id": drop["id"],
                }
            ],
        )
        # A recurring meeting the loser attends. Inserted directly because
        # `rule_links` has **no API writer** — the live rows came from the ICS
        # import — and that is precisely why the site stayed missed: nothing
        # reachable from a test could put a person there to be swept.
        rule = _post(
            client,
            h,
            "/routines",
            name=f"{MARK} weekly sync",
            kind="occasion",
            days_of_week=["mon"],
        )
        eng = create_engine(settings.sync_database_url)
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO wild_life.rule_links "
                    "(id, rule_id, role, entity_type, entity_id) "
                    "VALUES (gen_random_uuid(), :rule, 'participant', 'person', :who)"
                ),
                {"rule": rule["id"], "who": drop["id"]},
            )
        try:
            r = client.post(
                "/merge",
                headers=h,
                json={
                    "type": "person",
                    "survivor_id": keep["id"],
                    "loser_id": drop["id"],
                },
            )
            assert r.status_code == 200, r.text

            # Every `(*_type, *_id)` pair in the schema, less the ones that keep
            # history on purpose. `change_log` records what a row *was*, so it
            # must go on naming the deleted id; `sent_reminders` is external and
            # names moments and routines, never people.
            excused = {"change_log", "sent_reminders"}
            offenders: list[str] = []
            with eng.begin() as conn:
                for table in Base.metadata.sorted_tables:
                    if table.name in excused:
                        continue
                    names = {c.name for c in table.columns}
                    for col in list(names):
                        if not col.endswith("_id"):
                            continue
                        if f"{col[:-3]}_type" not in names:
                            continue
                        n = conn.execute(
                            text(
                                f"SELECT count(*) FROM {table.schema}.{table.name} "
                                f"WHERE {col} = :loser"
                            ),
                            {"loser": drop["id"]},
                        ).scalar_one()
                        if n:
                            offenders.append(f"{table.name}.{col} ({n})")
            assert not offenders, (
                "these soft-polymorphic columns still name the deleted person: "
                + ", ".join(offenders)
            )
        finally:
            client.delete(f"/routines/{rule['id']}", headers=h)
            client.delete(f"/moments/{moment['id']}", headers=h)
            client.delete(f"/people/{keep['id']}", headers=h)
            client.delete(f"/people/{drop['id']}", headers=h)
