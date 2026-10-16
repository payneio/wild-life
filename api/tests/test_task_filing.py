"""Where a task is filed: one scope reference, said either way.

Needs the castle Postgres. Everything created here is prefixed with MARK and
deleted in a `finally`, since these run against the real database.
"""

from fastapi.testclient import TestClient

MARK = "ZZ-filing-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def test_create_files_under_the_scope_pair_or_a_rung(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """`scope_type`/`scope_id` file a task exactly as `effort_id` does.

    The read model says only the pair, so a caller reuses its names on write.
    The fold used to read the absent rungs as an explicit unfiling and null
    the pair, creating the task unattached with no error (2026-10-16).
    """
    area = _post(client, auth_headers, "/areas", name=f"{MARK} area")
    effort = _post(
        client, auth_headers, "/efforts", name=f"{MARK} effort", area_id=area["id"]
    )
    made: list[dict] = []
    try:
        made.append(
            _post(
                client,
                auth_headers,
                "/tasks",
                title=f"{MARK} pair",
                scope_type="effort",
                scope_id=effort["id"],
            )
        )
        made.append(
            _post(
                client,
                auth_headers,
                "/tasks",
                title=f"{MARK} rung",
                effort_id=effort["id"],
            )
        )
        made.append(
            _post(
                client,
                auth_headers,
                "/tasks",
                title=f"{MARK} area pair",
                scope_type="area",
                scope_id=area["id"],
            )
        )
        assert [(t["scope_type"], t["scope_id"]) for t in made] == [
            ("effort", effort["id"]),
            ("effort", effort["id"]),
            ("area", area["id"]),
        ]
        # A rung, when sent, still wins over the pair: filing moves, it does not
        # add a second home.
        both = _post(
            client,
            auth_headers,
            "/tasks",
            title=f"{MARK} both",
            scope_type="area",
            scope_id=area["id"],
            effort_id=effort["id"],
        )
        made.append(both)
        assert (both["scope_type"], both["scope_id"]) == ("effort", effort["id"])
    finally:
        for t in made:
            client.delete(f"/tasks/{t['id']}", headers=auth_headers)
        client.delete(f"/efforts/{effort['id']}", headers=auth_headers)
        client.delete(f"/areas/{area['id']}", headers=auth_headers)
