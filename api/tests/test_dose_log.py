"""Intakes: the idempotent check-off vs. the self-contained taking event.

``/intakes`` is the one way to log a step or a dose. Against a routine it fills
the day's open slot and is an extra only once the day is done; it carries its own
``amount``+``unit`` (pre-filled from the routine), and may have **no** routine
(un-prescribed). Needs the castle Postgres.
"""

from fastapi.testclient import TestClient

MARK = "ZZ-dose-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def _instances(client: TestClient, headers: dict, **filt: str) -> list:
    r = client.get(
        "/routine-instances", headers=headers, params={"limit": "100", **filt}
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_an_intake_reaches_the_timeline_with_its_medication_and_amount(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """The intake is only half the write — the other half is what you can read.

    Nothing covered the moment side, and the whole file passed while every dose
    moment since 2026-07-24 landed on the timeline with no medication and no
    amount: `moment_doses` held zero rows while `kind='dose'` moments kept
    accruing. `domain.md` — a link carries what the pairing produced, so a dose
    without its amount is the shape of an act with the act removed.
    """
    h = auth_headers
    med = _post(client, h, "/medications", name=f"{MARK} timeline med")
    try:
        _post(client, h, "/intakes", medication_id=med["id"], amount=250, unit="mg")
        doses = client.get(
            "/moments", headers=h, params={"kind": "dose", "limit": "25"}
        ).json()
        mine = [
            m
            for m in doses
            if any(
                link["entity_type"] == "medication" and link["entity_id"] == med["id"]
                for link in m["links"]
            )
        ]
        assert mine, "the intake produced no dose moment naming its medication"
        subject = next(link for link in mine[0]["links"] if link["role"] == "subject")
        assert subject["entity_type"] == "medication"
        assert subject["amount"] == 250
        assert subject["unit"] == "mg"
    finally:
        client.delete(f"/medications/{med['id']}", headers=h)


def test_intakes(client: TestClient, auth_headers: dict, require_db: None) -> None:
    h = auth_headers
    made: dict[str, list[str]] = {"routines": [], "protocols": [], "meds": []}
    try:
        med = _post(client, h, "/medications", name=f"{MARK} med")
        made["meds"].append(med["id"])
        proto = _post(client, h, "/protocols", name=f"{MARK} proto")
        made["protocols"].append(proto["id"])
        routine = _post(
            client,
            h,
            "/routines",
            protocol_id=proto["id"],
            medication_id=med["id"],
            timing=["morning"],
            amount=500,
            unit="mg",
        )
        rid = routine["id"]
        made["routines"].append(rid)

        # Logging against a routine fills the day's slot with the prescribed dose
        # (amount + unit) and the medication; a second log that day is an extra,
        # never a second scheduled check-off.
        _post(client, h, "/intakes", routine_id=rid, scheduled_date="2026-07-18")
        _post(client, h, "/intakes", routine_id=rid, scheduled_date="2026-07-18")
        scheduled = _instances(client, h, routine_id__eq=rid, ad_hoc__eq="false")
        assert len(scheduled) == 1, scheduled
        assert scheduled[0]["amount"] == 500 and scheduled[0]["unit"] == "mg"
        assert scheduled[0]["medication_id"] == med["id"]

        # /intakes against a routine pre-fills amount/unit/medication, and always
        # inserts — two per day both stick, and a deviation amount is honoured.
        # The first fills the day's open slot, because a dose logged after the
        # fact is still the day's dose; only the second, with the slot already
        # taken, is an extra (2026-10-04: a backdated dose read as missed).
        _post(
            client,
            h,
            "/intakes",
            routine_id=rid,
            scheduled_date="2026-07-17",
            completed_at="2026-07-17T15:30:00Z",
        )
        _post(
            client,
            h,
            "/intakes",
            routine_id=rid,
            amount=250,
            scheduled_date="2026-07-17",
        )
        on_17 = _instances(
            client, h, routine_id__eq=rid, scheduled_date__eq="2026-07-17"
        )
        assert len(on_17) == 2, on_17
        filled = [d for d in on_17 if not d["ad_hoc"]]
        extra = [d for d in on_17 if d["ad_hoc"]]
        assert len(filled) == 1 and filled[0]["slot"] == "morning", on_17
        assert float(filled[0]["amount"]) == 500.0
        assert len(extra) == 1 and float(extra[0]["amount"]) == 250.0
        assert all(d["unit"] == "mg" and d["medication_id"] == med["id"] for d in on_17)

        # An UN-PRESCRIBED intake: no routine, self-contained medication + amount + unit.
        loose = _post(
            client,
            h,
            "/intakes",
            medication_id=med["id"],
            amount=200,
            unit="mg",
            scheduled_date="2026-07-16",
        )
        assert loose["routine_id"] is None
        assert loose["medication_id"] == med["id"]
        assert loose["amount"] == 200 and loose["unit"] == "mg"

        # All of this medication's intakes are queryable directly by medication_id
        # (two on the 18th: the check-off and its extra; two on the 17th; one
        # un-prescribed) — 5 so far.
        by_med = _instances(client, h, medication_id__eq=med["id"])
        assert len(by_med) == 5, by_med

        # An intake with neither routine nor medication is rejected.
        bad = client.post("/intakes", headers=h, json={"amount": 1})
        assert bad.status_code == 422, bad.text
    finally:
        for rid in made["routines"]:
            client.delete(f"/routines/{rid}", headers=h)
        for pid in made["protocols"]:
            client.delete(f"/protocols/{pid}", headers=h)
        for mid in made["meds"]:
            client.delete(f"/medications/{mid}", headers=h)


class TestFilingADoseKeepsItsAmount:
    """Saying what a dose was *about* must not destroy how much you took.

    `moment_doses` and `moment_readings` hang off `moment_links.id` with
    `ON DELETE CASCADE`, and `_reconcile_links` used to delete every link and
    re-insert. So one use of the About picker on a dose or a panel — the ordinary
    act `ui-architecture.md` calls filing — silently emptied the payload, and
    `MomentLinkRef` carries no amount, so nothing the client sent could have
    restored it. `backfill_payloads.py` can replay it from `routine_instances`,
    but nothing runs on a PATCH, so the moment just disagreed with its source.

    The links now reconcile by diff: a link that survives keeps its row, and
    therefore its payload.
    """

    def test_adding_a_subject_leaves_the_recorded_amount_alone(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        h = auth_headers
        med = _post(client, h, "/medications", name=f"{MARK} filing med")
        area = _post(client, h, "/areas", name=f"{MARK} filing area")
        try:
            _post(client, h, "/intakes", medication_id=med["id"], amount=250, unit="mg")
            doses = client.get(
                "/moments", headers=h, params={"kind": "dose", "limit": "25"}
            ).json()
            moment = next(
                m
                for m in doses
                if any(
                    link["entity_type"] == "medication"
                    and link["entity_id"] == med["id"]
                    for link in m["links"]
                )
            )

            # What `Involvement`'s About picker sends: the links it knows about,
            # restated, plus the new one. It cannot send an amount.
            links = [
                {
                    "role": link["role"],
                    "entity_type": link["entity_type"],
                    "entity_id": link["entity_id"],
                }
                for link in moment["links"]
            ]
            links.append(
                {"role": "mention", "entity_type": "area", "entity_id": area["id"]}
            )
            r = client.patch(
                f"/moments/{moment['id']}", headers=h, json={"links": links}
            )
            assert r.status_code == 200, r.text

            after = r.json()
            subject = next(x for x in after["links"] if x["role"] == "subject")
            assert subject["amount"] == 250, "filing the dose destroyed its amount"
            assert subject["unit"] == "mg"
            assert any(x["role"] == "mention" for x in after["links"])
        finally:
            client.delete(f"/medications/{med['id']}", headers=h)
            client.delete(f"/areas/{area['id']}", headers=h)

    def test_dropping_a_link_still_drops_it(
        self, client: TestClient, auth_headers: dict, require_db: None
    ) -> None:
        """The diff must still be a reconcile, not an append."""
        h = auth_headers
        med = _post(client, h, "/medications", name=f"{MARK} drop med")
        area = _post(client, h, "/areas", name=f"{MARK} drop area")
        try:
            _post(client, h, "/intakes", medication_id=med["id"], amount=10, unit="mg")
            doses = client.get(
                "/moments", headers=h, params={"kind": "dose", "limit": "25"}
            ).json()
            moment = next(
                m
                for m in doses
                if any(
                    link["entity_type"] == "medication"
                    and link["entity_id"] == med["id"]
                    for link in m["links"]
                )
            )
            base = [
                {
                    "role": link["role"],
                    "entity_type": link["entity_type"],
                    "entity_id": link["entity_id"],
                }
                for link in moment["links"]
            ]
            client.patch(
                f"/moments/{moment['id']}",
                headers=h,
                json={
                    "links": [
                        *base,
                        {
                            "role": "mention",
                            "entity_type": "area",
                            "entity_id": area["id"],
                        },
                    ]
                },
            )
            r = client.patch(
                f"/moments/{moment['id']}", headers=h, json={"links": base}
            )
            assert r.status_code == 200, r.text
            after = r.json()
            assert not any(x["role"] == "mention" for x in after["links"])
            subject = next(x for x in after["links"] if x["role"] == "subject")
            assert subject["amount"] == 10
        finally:
            client.delete(f"/medications/{med['id']}", headers=h)
            client.delete(f"/areas/{area['id']}", headers=h)


def test_a_check_off_for_a_past_day_is_dated_that_day(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """Logging last night's walk this morning: stamped "now", it landed on today
    in the timeline, the streak and the grid (2026-10-04). Stamped at the day's
    noon UTC instead, it read as 4am. No time was given, so it has none: it is
    on its day (`days.py`)."""
    from datetime import date, timedelta

    h = auth_headers
    routine = _post(
        client, h, "/routines", name=f"{MARK} walk", kind="activity", interval_days=1
    )
    try:
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        done = _post(
            client, h, "/intakes", routine_id=routine["id"], scheduled_date=yesterday
        )
        assert done["completed_at"] is None
        assert done["scheduled_date"] == yesterday
        [moment] = client.get(
            "/moments",
            params={"linked_type": "routine", "linked_id": routine["id"]},
            headers=h,
        ).json()
        assert (moment["start_day"], moment["started_at"]) == (yesterday, None)
    finally:
        client.delete(f"/routines/{routine['id']}", headers=h)
