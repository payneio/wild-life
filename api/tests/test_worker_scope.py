"""Integration tests for worker scope authorization (needs the castle Postgres).

Exercises the full stack — auth middleware, token registry, scope resolution — via
the real app + DB. Skips cleanly when the database isn't reachable. All rows created
here are namespaced with a marker and removed in teardown.
"""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life.config import settings

MARK = "ZZ-worker-scope-test"


def _post(client: TestClient, headers: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=headers, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def _cleanup_tokens(token_ids: list[str]) -> None:
    if not token_ids:
        return
    eng = create_engine(settings.sync_database_url)
    with eng.begin() as conn:
        conn.execute(
            text("delete from wild_life.api_tokens where id = any(:ids)"),
            {"ids": token_ids},
        )
    eng.dispose()


def test_worker_scope(client: TestClient, auth_headers: dict, require_db: None) -> None:
    owner = auth_headers
    made: dict[str, list[str]] = {
        "tasks": [],
        "efforts": [],
        "areas": [],
        "people": [],
        "tok": [],
    }
    try:
        person = _post(client, owner, "/people", name=f"{MARK} assistant")
        made["people"].append(person["id"])

        # An effort needs a parent; nothing owns the area or the outer effort, so
        # the only route into the inner effort's scope is the effort itself.
        area = _post(client, owner, "/areas", name=f"{MARK} area")
        made["areas"].append(area["id"])
        outer = _post(
            client, owner, "/efforts", name=f"{MARK} outer", area_id=area["id"]
        )
        effort = _post(
            client,
            owner,
            "/efforts",
            name=f"{MARK} effort",
            parent_id=outer["id"],
            responsible_lead_id=person["id"],
        )
        made["efforts"] += [effort["id"], outer["id"]]

        t_in = _post(
            client, owner, "/tasks", title=f"{MARK} in", effort_id=effort["id"]
        )
        made["tasks"].append(t_in["id"])
        t_out = _post(client, owner, "/tasks", title=f"{MARK} out")
        made["tasks"].append(t_out["id"])

        tok = _post(
            client,
            owner,
            "/admin/tokens",
            label=MARK,
            person_id=person["id"],
            role="worker",
        )
        made["tok"].append(tok["id"])
        wh = {"Authorization": f"Bearer {tok['token']}"}

        # read-all
        assert client.get("/tasks", headers=wh).status_code == 200
        assert client.get("/efforts", headers=wh).status_code == 200

        # update in-scope task (allowed field) -> ok
        r = client.patch(
            f"/tasks/{t_in['id']}", headers=wh, json={"status": "in_progress"}
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "in_progress"

        # update out-of-scope task -> 403
        r = client.patch(
            f"/tasks/{t_out['id']}", headers=wh, json={"status": "in_progress"}
        )
        assert r.status_code == 403, r.text

        # reassign (disallowed field) even in scope -> 403
        r = client.patch(
            f"/tasks/{t_in['id']}", headers=wh, json={"responsible_id": person["id"]}
        )
        assert r.status_code == 403, r.text

        # create inside owned effort -> allowed. Naming no one means the worker
        # itself: responsible is never empty, and left to the default the
        # agent's own work would land on the principal (`models.owners`).
        child = _post(
            client, wh, "/tasks", title=f"{MARK} child", effort_id=effort["id"]
        )
        made["tasks"].append(child["id"])
        assert child["responsible_id"] == person["id"]

        # create with no scope -> assignee forced to self
        own = _post(client, wh, "/tasks", title=f"{MARK} own")
        made["tasks"].append(own["id"])
        assert own["responsible_id"] == person["id"]

        # S57: whoever does the work can write what done means for work they
        # hold — on create and as it sharpens — and not on someone else's.
        own = _post(
            client, wh, "/tasks", title=f"{MARK} criteria", done_when="Tests pass"
        )
        made["tasks"].append(own["id"])
        assert own["done_when"] == "Tests pass"
        r = client.patch(
            f"/tasks/{own['id']}", headers=wh, json={"done_when": "Tests pass; live"}
        )
        assert r.status_code == 200, r.text
        assert r.json()["done_when"] == "Tests pass; live"
        r = client.patch(f"/tasks/{t_out['id']}", headers=wh, json={"done_when": "x"})
        assert r.status_code == 403, r.text

        # coarse denials
        assert client.delete(f"/tasks/{t_in['id']}", headers=wh).status_code == 403
        assert (
            client.post(
                "/efforts",
                headers=wh,
                json={"name": "nope", "parent_id": outer["id"]},
            ).status_code
            == 403
        )
    finally:
        for tid in made["tasks"]:
            client.delete(f"/tasks/{tid}", headers=owner)
        # Children before parents: an effort holding another refuses to go.
        for eid in made["efforts"]:
            client.delete(f"/efforts/{eid}", headers=owner)
        for aid in made["areas"]:
            client.delete(f"/areas/{aid}", headers=owner)
        for pid in made["people"]:
            client.delete(f"/people/{pid}", headers=owner)
        _cleanup_tokens(made["tok"])


def _ids(client: TestClient, headers: dict, path: str) -> set[str]:
    r = client.get(path, headers=headers)
    assert r.status_code == 200, r.text
    return {t["id"] for t in r.json()}


def test_actionable_queue(
    client: TestClient, auth_headers: dict, require_db: None
) -> None:
    """tasks_mine is the *actionable* queue: the open tasks I am responsible for.
    A task assigned to another agent is never in my queue, even if it's within my
    authority scope; and work nobody took on is the principal's, not the scope
    owner's to triage (`models.owners`)."""
    owner = auth_headers
    m: dict[str, list[str]] = {
        "tasks": [],
        "efforts": [],
        "areas": [],
        "people": [],
        "tok": [],
    }
    try:
        planner = _post(client, owner, "/people", name=f"{MARK} planner")
        coder = _post(client, owner, "/people", name=f"{MARK} coder")
        m["people"] += [planner["id"], coder["id"]]

        # Planner owns the AREA; Coder owns an EFFORT two levels inside it
        # (tightest owner). The effort between them is owned by nobody, so it also
        # checks that the area's authority still cascades through an unowned one.
        area = _post(
            client,
            owner,
            "/areas",
            name=f"{MARK} area",
            accountable_owner_id=planner["id"],
        )
        m["areas"].append(area["id"])
        outer = _post(
            client, owner, "/efforts", name=f"{MARK} outer", area_id=area["id"]
        )
        proj = _post(
            client,
            owner,
            "/efforts",
            name=f"{MARK} proj",
            parent_id=outer["id"],
            accountable_owner_id=coder["id"],
            responsible_lead_id=coder["id"],
        )
        m["efforts"] += [proj["id"], outer["id"]]

        t_coder = _post(
            client,
            owner,
            "/tasks",
            title=f"{MARK} assigned-coder",
            responsible_id=coder["id"],
            effort_id=proj["id"],
        )
        t_planner = _post(
            client,
            owner,
            "/tasks",
            title=f"{MARK} assigned-planner",
            responsible_id=planner["id"],
        )
        t_area = _post(
            client, owner, "/tasks", title=f"{MARK} untaken-area", area_id=area["id"]
        )
        t_proj = _post(
            client,
            owner,
            "/tasks",
            title=f"{MARK} untaken-proj",
            effort_id=proj["id"],
        )
        t_wait = _post(
            client,
            owner,
            "/tasks",
            title=f"{MARK} blocked",
            responsible_id=planner["id"],
        )
        # Blocked by an open task, which is what waiting means now.
        r = client.put(f"/tasks/{t_wait['id']}/blockers/{t_area['id']}", headers=owner)
        assert r.status_code == 204, r.text
        m["tasks"] += [
            t_coder["id"],
            t_planner["id"],
            t_area["id"],
            t_proj["id"],
            t_wait["id"],
        ]

        ptok = _post(
            client,
            owner,
            "/admin/tokens",
            label=f"{MARK}-p",
            person_id=planner["id"],
            role="worker",
        )
        ctok = _post(
            client,
            owner,
            "/admin/tokens",
            label=f"{MARK}-c",
            person_id=coder["id"],
            role="worker",
        )
        m["tok"] += [ptok["id"], ctok["id"]]
        ph = {"Authorization": f"Bearer {ptok['token']}"}
        ch = {"Authorization": f"Bearer {ctok['token']}"}

        planner_q = _ids(client, ph, "/tasks/mine")
        coder_q = _ids(client, ch, "/tasks/mine")

        # the bug: a task delegated to the Coder must NOT be in the Planner's queue
        assert t_coder["id"] not in planner_q
        assert t_coder["id"] in coder_q
        # assigned-to-me shows for the assignee
        assert t_planner["id"] in planner_q
        # work nobody took on is the principal's, whoever owns the scope
        assert t_area["id"] not in planner_q and t_area["id"] not in coder_q
        assert t_proj["id"] not in coder_q and t_proj["id"] not in planner_q
        assert t_proj["responsible_id"] == str(settings.self_person_id)
        # a blocked task is not actionable, even though assigned to me
        assert t_wait["id"] not in planner_q

        # authority unchanged: the Planner may still write the Coder's task (oversight)
        r = client.patch(
            f"/tasks/{t_coder['id']}", headers=ph, json={"status": "in_progress"}
        )
        assert r.status_code == 200, r.text
    finally:
        for tid in m["tasks"]:
            client.delete(f"/tasks/{tid}", headers=owner)
        # Children before parents, and efforts before areas: a parent holding
        # anything refuses to go.
        for eid in m["efforts"]:
            client.delete(f"/efforts/{eid}", headers=owner)
        for aid in m["areas"]:
            client.delete(f"/areas/{aid}", headers=owner)
        for pid in m["people"]:
            client.delete(f"/people/{pid}", headers=owner)
        _cleanup_tokens(m["tok"])
