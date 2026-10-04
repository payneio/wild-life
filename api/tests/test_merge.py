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


class TestTheSurvivorKeepsWhatTheLoserHeld:
    """Fill-only silently discarded the second record's contact methods.

    Every non-prose column was copied only when the survivor's was *empty*, and
    `emails`/`phones`/`addresses` are lists with a `[]` default — so merging a
    person who has an email into one who has a different email dropped it. That
    is the S24 case exactly: "made months apart" is when the newer record holds
    the address you added later. `attendee_responses` keys on email, so the
    discarded one was also the only bridge from past RSVPs to the survivor.
    """

    def test_contact_methods_from_both_sides_survive(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        h = auth_headers
        keep = _post(
            client,
            h,
            "/people",
            name=f"{MARK} David Smith",
            emails=[{"label": "home", "value": "david@example.com"}],
        )
        drop = _post(
            client,
            h,
            "/people",
            name=f"{MARK} Dave Smith",
            emails=[{"label": "work", "value": "dave@work.example.com"}],
            phones=[{"label": "mobile", "value": "+12065550100"}],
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
            after = client.get(f"/people/{keep['id']}", headers=h).json()
            values = {e["value"] for e in after["emails"]}
            assert values == {"david@example.com", "dave@work.example.com"}
            assert [p["value"] for p in after["phones"]] == ["+12065550100"]
        finally:
            client.delete(f"/people/{keep['id']}", headers=h)
            client.delete(f"/people/{drop['id']}", headers=h)

    def test_the_name_you_will_search_for_is_not_deleted(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        """The merge used to delete the alias that prevents its own repetition."""
        h = auth_headers
        keep = _post(client, h, "/people", name=f"{MARK} David Smith")
        drop = _post(client, h, "/people", name=f"{MARK} Dave Smith")
        try:
            client.post(
                "/merge",
                headers=h,
                json={
                    "type": "person",
                    "survivor_id": keep["id"],
                    "loser_id": drop["id"],
                },
            )
            after = client.get(f"/people/{keep['id']}", headers=h).json()
            assert after["nickname"] == f"{MARK} Dave Smith"
        finally:
            client.delete(f"/people/{keep['id']}", headers=h)
            client.delete(f"/people/{drop['id']}", headers=h)

    def test_a_duplicate_is_found_by_a_shared_phone(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        """Exact-name grouping found 0 person groups against 315 people.

        Two people do not share a mobile number, and phones are already
        normalised to E.164 centrally — so this is an exact join and a stronger
        signal than the name it was the only test of.
        """
        h = auth_headers
        a = _post(
            client,
            h,
            "/people",
            name=f"{MARK} Seattle Public Schools",
            phones=[{"label": "main", "value": "+12065550199"}],
        )
        b = _post(
            client,
            h,
            "/people",
            name=f"{MARK} SPS Ingraham",
            phones=[{"label": "main", "value": "+12065550199"}],
        )
        try:
            groups = client.get(
                "/merge/duplicates", headers=h, params={"type": "person"}
            ).json()
            found = [
                g
                for g in groups
                if {m["id"] for m in g["members"]} >= {a["id"], b["id"]}
            ]
            assert found, "a pair sharing a phone number was not offered as a duplicate"
            # And reported once, not once per matching signal.
            assert len(found) == 1
        finally:
            client.delete(f"/people/{a['id']}", headers=h)
            client.delete(f"/people/{b['id']}", headers=h)


class TestMergeableTypesAreTheOnesThatMerge:
    """The button was offered where the API answers 400.

    `Record` renders Merge for every object with an `entityType`, which includes
    `moment` and `metric_group` — neither of which `TYPE_TO_MODEL` knows. The
    request schema now names the set, so the generated client carries it and a
    call site passing something broader stops compiling. This keeps the Literal
    and the map from drifting apart, which is the only way the narrowing helps.
    """

    def test_the_literal_matches_the_map(self) -> None:
        from typing import get_args

        from wild_life.routers.merge import TYPE_TO_MODEL, MergeableType

        assert set(get_args(MergeableType)) == set(TYPE_TO_MODEL)

    def test_an_unmergeable_type_is_refused(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        r = client.post(
            "/merge",
            headers=auth_headers,
            json={
                "type": "moment",
                "survivor_id": "00000000-0000-0000-0000-000000000001",
                "loser_id": "00000000-0000-0000-0000-000000000002",
            },
        )
        assert r.status_code == 422, r.text


def test_a_series_in_pieces_is_not_a_duplicate(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """A recurring series edited "this and following" is stored as back-to-back
    rules sharing a name, and a Tuesday series can run beside a Thursday one.
    Neither is a duplicate; the same series twice over the same weeks is."""
    h = auth_headers
    name = "ZZ-dup-series Therapy"
    made: list[str] = []

    def rule(start: str, end: str, day: str) -> str:
        r = client.post(
            "/routines",
            headers=h,
            json={
                "name": name,
                "kind": "occasion",
                "timing": ["09:00"],
                "days_of_week": [day],
                "interval_days": 1,
                "start_date": start,
                "end_date": end,
            },
        )
        assert r.status_code == 201, r.text
        made.append(r.json()["id"])
        return r.json()["id"]

    def groups() -> list[set[str]]:
        r = client.get("/merge/duplicates", headers=h, params={"type": "routine"})
        assert r.status_code == 200, r.text
        return [
            {m["id"] for m in g["members"]}
            for g in r.json()
            if any(m["name"] == name for m in g["members"])
        ]

    try:
        rule("2024-03-01", "2024-03-31", "tue")
        rule("2024-04-01", "2024-04-30", "tue")  # the next piece
        rule("2024-03-01", "2024-04-30", "thu")  # a parallel series
        assert groups() == []

        a = rule("2024-06-01", "2024-06-30", "wed")
        b = rule("2024-06-15", "2024-07-15", "wed")  # imported twice
        assert groups() == [{a, b}]
    finally:
        for rid in made:
            client.delete(f"/routines/{rid}", headers=h)


def test_a_pair_you_say_is_distinct_stops_being_proposed(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """S24: the real duplicate has to stay findable, which a list of answered
    non-duplicates buries. A third record joining later reopens only its pairs."""
    h = auth_headers
    made: list[str] = []

    def area() -> str:
        r = client.post("/areas", headers=h, json={"name": "ZZ-notdup Same Name"})
        assert r.status_code == 201, r.text
        made.append(r.json()["id"])
        return r.json()["id"]

    def groups() -> list[set[str]]:
        r = client.get("/merge/duplicates", headers=h, params={"type": "area"})
        return [{m["id"] for m in g["members"]} & set(made) for g in r.json()]

    try:
        a, b = area(), area()
        assert {a, b} in groups()
        r = client.post(
            "/merge/not-duplicates", headers=h, json={"type": "area", "ids": [a, b]}
        )
        assert r.status_code == 204, r.text
        assert not [g for g in groups() if g]
        c = area()
        assert {a, b, c} in groups()
    finally:
        for rid in made:
            client.delete(f"/areas/{rid}", headers=h)
