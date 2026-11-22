"""A pause is a dated span, not a state (S9).

Pausing now must leave the weeks before it as they were — a missed week stays
missed — and lifting it must not turn the days it covered into a lapse. One
scope is paused or it is not, so spans do not overlap.

Needs the castle Postgres; rows carry the ZZ- prefix.
"""

from datetime import date, timedelta

from fastapi.testclient import TestClient

MARK = "ZZ-pauses"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def test_pausing_now_leaves_the_past_as_it_was(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    h = auth_headers
    today = date.today()
    area = _post(client, h, "/areas", name=f"{MARK} area")
    effort = _post(client, h, "/efforts", name=f"{MARK} effort", area_id=area["id"])
    try:
        proto = _post(
            client,
            h,
            "/protocols",
            name=f"{MARK} protocol",
            effort_id=effort["id"],
            start_date=(today - timedelta(days=21)).isoformat(),
        )
        _post(client, h, "/routines", name=f"{MARK} walk", protocol_id=proto["id"])
        adherence = _post(
            client,
            h,
            "/metrics",
            name=f"{MARK} adherence",
            entity_type="effort",
            entity_id=effort["id"],
            source="derived",
            derivation="routine_adherence",
        )

        def weeks() -> list[float]:
            got = client.get(f"/metrics/{adherence['id']}/series", headers=h)
            return [p["value"] for p in got.json()]

        before = weeks()
        assert before and all(v == 0 for v in before), "nothing done: every week 0%"

        # Paused from today: the weeks before still expected the walk.
        pause = _post(client, h, "/pauses", effort_id=effort["id"], reason="away")
        assert pause["starts_on"] == today.isoformat() and pause["ends_on"] is None
        assert weeks()[: len(before) - 1] == before[:-1]

        # S9 from the effort: the pause is on its timeline, with its words.
        def paused_moments() -> list[dict]:
            return client.get(
                f"/moments?kind=pause&linked_type=effort&linked_id={effort['id']}",
                headers=h,
            ).json()

        [m] = paused_moments()
        assert m["body"] == "away" and m["ended_at"] is None

        # One scope is paused or it is not.
        r = client.post(
            "/pauses",
            headers=h,
            json={"effort_id": effort["id"], "starts_on": today.isoformat()},
        )
        assert r.status_code == 409, r.text

        # Lifted the day it began, it paused nothing and is gone.
        r = client.post(f"/pauses/{pause['id']}/resume", headers=h)
        assert r.status_code == 204, r.text
        assert client.get(f"/pauses?effort_id={effort['id']}", headers=h).json() == []
        assert paused_moments() == [], "a pause that paused nothing happened nowhere"

        # Begun earlier, lifting it ends it yesterday and keeps the span.
        old = _post(
            client,
            h,
            "/pauses",
            effort_id=effort["id"],
            starts_on=(today - timedelta(days=3)).isoformat(),
        )
        ended = client.post(f"/pauses/{old['id']}/resume", headers=h).json()
        assert ended["ends_on"] == (today - timedelta(days=1)).isoformat()
        # Resuming closes the span the moment covers: the days it was paused,
        # the last of them included (`end_day` is exclusive).
        [m] = paused_moments()
        assert (m["start_day"], m["end_day"]) == (
            (today - timedelta(days=3)).isoformat(),
            today.isoformat(),
        )
        standing = client.get(
            f"/standing/routines?effort_id={effort['id']}", headers=h
        ).json()
        # Live again — and the three paused days are not misses: twenty-one
        # days since the start, less the three it was paused.
        assert standing[0]["live"] is True
        assert standing[0]["missed_in_a_row"] == 21 - 3
    finally:
        for p in client.get("/protocols", headers=h).json():
            if p["name"].startswith(MARK):
                client.delete(f"/protocols/{p['id']}", headers=h)
        for m in client.get(f"/metrics?entity_id={effort['id']}", headers=h).json():
            client.delete(f"/metrics/{m['id']}", headers=h)
        client.delete(f"/efforts/{effort['id']}", headers=h)
        client.delete(f"/areas/{area['id']}", headers=h)


def test_a_pause_names_one_thing(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    r = client.post("/pauses", headers=auth_headers, json={})
    assert r.status_code == 422, r.text
