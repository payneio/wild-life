"""Who holds a task, read the same with docket or without (needs castle Postgres).

A move reaches a task by one writer, `wild_life.assignment`, from two places: a
move made here, and a move made in docket and followed off its stream. These
pin that both land the same facts — `responsible_id`, the wait on an answer,
the moment and its move — and that the readings over them (`last_move`,
`asked_of`) are what the Agents page needs without asking docket.

2026-12-03: every agent read as idle on the Agents page while working, because
moves made in docket never reached the task.
"""

import uuid
from datetime import datetime, timedelta, timezone
from typing import get_args

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life import assignment
from wild_life.config import settings
from wild_life.db.session import AsyncSessionLocal
from wild_life.models.moments import ASSIGNMENT_MOVES
from wild_life.schemas.tasks import AssignmentMove

MARK = "ZZ-assignment-core"


def test_the_move_vocabulary_is_one_list() -> None:
    """The API's Literal and the table's CHECK must name the same moves."""
    assert get_args(AssignmentMove) == ASSIGNMENT_MOVES


def _post(client: TestClient, h: dict, path: str, **body: object) -> dict:
    r = client.post(path, headers=h, json=body)
    assert r.status_code in (200, 201), (path, r.status_code, r.text)
    return r.json()


def _task(client: TestClient, h: dict, tid: str) -> dict:
    return client.get(f"/tasks/{tid}", headers=h).json()


def _moves(tid: str) -> list[tuple[str, str | None]]:
    eng = create_engine(settings.sync_database_url)
    with eng.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT mm.move, mm.docket_move_id::text FROM wild_life.moment_moves mm"
                " JOIN wild_life.moment_links l ON l.id = mm.link_id"
                " JOIN wild_life.moments m ON m.id = l.moment_id"
                " WHERE l.entity_type = 'task' AND l.entity_id = :t"
                " ORDER BY m.started_at"
            ),
            {"t": tid},
        ).all()
    eng.dispose()
    return [(r[0], r[1]) for r in rows]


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
            conn.execute(
                text("DELETE FROM wild_life.dependencies WHERE dependent_id = :t"),
                {"t": t},
            )
            conn.execute(text("DELETE FROM wild_life.tasks WHERE id = :t"), {"t": t})
        for k in tokens:
            conn.execute(
                text("DELETE FROM wild_life.api_tokens WHERE id = :k"), {"k": k}
            )
        for p in people:
            conn.execute(text("DELETE FROM wild_life.people WHERE id = :p"), {"p": p})
    eng.dispose()


def _apply(client: TestClient, ev: dict) -> bool:
    async def run() -> bool:
        async with AsyncSessionLocal() as session:
            changed = await assignment.apply_docket_event(session, ev)
            await session.commit()
        return changed

    return client.portal.call(run)


def _ref(kind: str, rid: object) -> str:
    return f"wild-life:{kind}:{rid}"


def test_a_worker_answers_and_delivers_without_docket(
    client: TestClient, auth_headers: dict, require_db: None, monkeypatch
) -> None:
    """S57 with docket absent: offered → accepted → delivered, read off the task."""
    monkeypatch.setattr(settings, "docket_url", "")
    owner = auth_headers
    made: dict[str, list[str]] = {"tasks": [], "people": [], "tokens": []}
    try:
        agent = _post(client, owner, "/people", name=f"{MARK} agent")
        made["people"].append(agent["id"])
        tok = _post(
            client,
            owner,
            "/admin/tokens",
            label=MARK,
            person_id=agent["id"],
            role="worker",
        )
        made["tokens"].append(tok["id"])
        wh = {"Authorization": f"Bearer {tok['token']}"}
        task = _post(client, owner, "/tasks", title=f"{MARK} work")
        made["tasks"].append(task["id"])
        other = _post(client, owner, "/tasks", title=f"{MARK} not offered")
        made["tasks"].append(other["id"])
        path = f"/tasks/{task['id']}/assignment"

        _post(client, owner, path, event="offer", person_id=agent["id"])
        t = _task(client, owner, task["id"])
        assert (t["last_move"], t["asked_of"]) == ("offer", agent["id"])
        assert t["responsible_id"] == str(settings.self_person_id), (
            "an offer moved responsibility before anyone agreed"
        )

        # Answering is the worker's; asking, settling and anyone else's task are not.
        r = client.post(
            f"/tasks/{other['id']}/assignment", headers=wh, json={"event": "accept"}
        )
        assert r.status_code == 403, r.text
        r = client.post(path, headers=wh, json={"event": "settle"})
        assert r.status_code == 403, r.text
        r = client.post(path, headers=wh, json={"event": "deliver"})
        assert r.status_code == 403, "delivered work it was not holding"

        accepted = _post(client, wh, path, event="accept")["task"]
        assert accepted["responsible_id"] == agent["id"]
        assert accepted["asked_of"] is None
        assert accepted["last_move"] == "accept"

        _post(client, wh, path, event="deliver", note="pushed branch fix/x")
        t = _task(client, owner, task["id"])
        assert t["last_move"] == "deliver" and t["ending"] is None, (
            "delivered must read as awaiting your check, not as done"
        )
        assert t["responsible_id"] == agent["id"]

        _post(client, owner, path, event="settle")
        t = _task(client, owner, task["id"])
        assert t["last_move"] == "settle" and t["ending"] is None, (
            "settling the assignment is not discharging the task"
        )
        assert [m for m, _ in _moves(task["id"])] == [
            "offer",
            "accept",
            "deliver",
            "settle",
        ]
    finally:
        _sweep(**made)


def test_a_redirect_is_an_offer_to_someone_new(
    client: TestClient, auth_headers: dict, require_db: None, monkeypatch
) -> None:
    """The new person holds nothing until they accept; the work is yours meanwhile."""
    monkeypatch.setattr(settings, "docket_url", "")
    owner = auth_headers
    made: dict[str, list[str]] = {"tasks": [], "people": [], "tokens": []}
    try:
        a = _post(client, owner, "/people", name=f"{MARK} first")
        b = _post(client, owner, "/people", name=f"{MARK} second")
        made["people"] += [a["id"], b["id"]]
        task = _post(client, owner, "/tasks", title=f"{MARK} handed on")
        made["tasks"].append(task["id"])
        path = f"/tasks/{task['id']}/assignment"
        _post(client, owner, path, event="offer", person_id=a["id"])
        # Who accepted is already known: the person it was offered to.
        accepted = _post(client, owner, path, event="accept")["task"]
        assert accepted["responsible_id"] == a["id"]
        t = _post(client, owner, path, event="redirect", person_id=b["id"])["task"]
        assert t["responsible_id"] == str(settings.self_person_id)
        assert t["asked_of"] == b["id"]
    finally:
        _sweep(**made)


def test_a_move_made_in_docket_reaches_the_task_once(
    client: TestClient, auth_headers: dict, require_db: None, monkeypatch
) -> None:
    """S46: an agent accepting and delivering in docket shows on the task —
    when you, or a deputy you granted, started the conversation (S60)."""
    monkeypatch.setattr(settings, "docket_url", "")
    owner = auth_headers
    made: dict[str, list[str]] = {"tasks": [], "people": [], "tokens": []}
    me = _ref("person", settings.self_person_id)
    try:
        cos = _post(client, owner, "/people", name=f"{MARK} cos")
        coder = _post(client, owner, "/people", name=f"{MARK} coder")
        helper = _post(client, owner, "/people", name=f"{MARK} helper")
        made["people"] += [cos["id"], coder["id"], helper["id"]]
        task = _post(client, owner, "/tasks", title=f"{MARK} via docket")
        made["tasks"].append(task["id"])
        now = datetime.now(timezone.utc)

        def ev(move: str, requester: str, delegate: str, minutes: int) -> dict:
            return {
                "move_id": str(uuid.uuid4()),
                "move": move,
                "at": (now + timedelta(minutes=minutes)).isoformat(),
                "note": None,
                "subject": _ref("task", task["id"]),
                "requester": requester,
                "delegate": delegate,
                "accountable": me,
            }

        # Naming you accountable is not authority: without a grant, cos asking
        # on your behalf is cos's own conversation.
        unauthorised = ev(
            "offer", _ref("person", cos["id"]), _ref("person", coder["id"]), 0
        )
        assert not _apply(client, unauthorised)
        assert _task(client, owner, task["id"])["asked_of"] is None

        # Granted, it speaks for you: its offer and coder's answer reach the task.
        tok = _post(
            client,
            owner,
            "/admin/tokens",
            label=MARK,
            person_id=cos["id"],
            role="deputy",
        )
        made["tokens"].append(tok["id"])
        offer = ev("offer", _ref("person", cos["id"]), _ref("person", coder["id"]), 1)
        assert _apply(client, offer)
        assert not _apply(client, offer), "the same docket move was applied twice"
        assert _task(client, owner, task["id"])["asked_of"] == coder["id"]

        accept = ev("accept", _ref("person", cos["id"]), _ref("person", coder["id"]), 2)
        assert _apply(client, accept)
        assert _task(client, owner, task["id"])["responsible_id"] == coder["id"]

        # coder hands part of it on: that conversation is coder's, not yours.
        hand_on = ev(
            "offer", _ref("person", coder["id"]), _ref("person", helper["id"]), 3
        )
        assert not _apply(client, hand_on)
        t = _task(client, owner, task["id"])
        assert t["responsible_id"] == coder["id"] and t["asked_of"] is None

        deliver = ev(
            "deliver", _ref("person", cos["id"]), _ref("person", coder["id"]), 4
        )
        assert _apply(client, deliver)
        t = _task(client, owner, task["id"])
        assert t["last_move"] == "deliver"
        assert [m for m, _ in _moves(task["id"])] == ["offer", "accept", "deliver"]

        # Revoked, it speaks for nobody again.
        r = client.post(f"/admin/tokens/{tok['id']}/revoke", headers=owner)
        assert r.status_code == 204, r.text
        settle = ev("settle", _ref("person", cos["id"]), _ref("person", coder["id"]), 5)
        assert not _apply(client, settle)
    finally:
        _sweep(**made)


def test_what_cos_holds_stays_with_cos_when_it_hands_work_on(
    client: TestClient, auth_headers: dict, require_db: None, monkeypatch
) -> None:
    """Responsible names whoever answers to you (`domain.md` -> *Acting for the
    principal*): cos, once it accepts, however it splits the work (S58)."""
    monkeypatch.setattr(settings, "docket_url", "")
    owner = auth_headers
    made: dict[str, list[str]] = {"tasks": [], "people": [], "tokens": []}
    me = _ref("person", settings.self_person_id)
    try:
        cos = _post(client, owner, "/people", name=f"{MARK} cos")
        coder = _post(client, owner, "/people", name=f"{MARK} coder")
        made["people"] += [cos["id"], coder["id"]]
        tok = _post(
            client,
            owner,
            "/admin/tokens",
            label=MARK,
            person_id=cos["id"],
            role="deputy",
        )
        made["tokens"].append(tok["id"])
        task = _post(client, owner, "/tasks", title=f"{MARK} for cos")
        made["tasks"].append(task["id"])
        now = datetime.now(timezone.utc)

        def ev(move: str, requester: str, delegate: str, minutes: int) -> dict:
            return {
                "move_id": str(uuid.uuid4()),
                "move": move,
                "at": (now + timedelta(minutes=minutes)).isoformat(),
                "note": None,
                "subject": _ref("task", task["id"]),
                "requester": requester,
                "delegate": delegate,
                "accountable": me,
            }

        c, k = _ref("person", cos["id"]), _ref("person", coder["id"])
        assert _apply(client, ev("offer", me, c, 0))
        assert _apply(client, ev("accept", me, c, 1))
        assert _task(client, owner, task["id"])["responsible_id"] == cos["id"]

        for i, move in enumerate(("offer", "accept", "deliver", "settle")):
            assert not _apply(client, ev(move, c, k, 2 + i)), move
        t = _task(client, owner, task["id"])
        assert t["responsible_id"] == cos["id"] and t["asked_of"] is None
        assert [m for m, _ in _moves(task["id"])] == ["offer", "accept"]
    finally:
        _sweep(**made)


def test_only_your_own_moves_are_mirrored_to_docket(
    client: TestClient, auth_headers: dict, require_db: None, monkeypatch
) -> None:
    """Wild-life speaks to docket as you, so a deputy's move made here stays
    here: mirroring it would record it in docket as yours."""
    mirrored: list[str] = []

    async def record(task_id, verb, **_kw):  # noqa: ANN001, ANN202
        mirrored.append(verb)
        return None, None

    monkeypatch.setattr(assignment.docket, "record", record)
    owner = auth_headers
    made: dict[str, list[str]] = {"tasks": [], "people": [], "tokens": []}
    try:
        cos = _post(client, owner, "/people", name=f"{MARK} cos")
        coder = _post(client, owner, "/people", name=f"{MARK} coder")
        made["people"] += [cos["id"], coder["id"]]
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
        task = _post(client, owner, "/tasks", title=f"{MARK} mirrored")
        made["tasks"].append(task["id"])

        path = f"/tasks/{task['id']}/assignment"
        _post(client, owner, path, event="offer", person_id=coder["id"])
        _post(client, dh, path, event="withdraw")
        assert mirrored == ["offer"]
        assert [m for m, _ in _moves(task["id"])] == ["offer", "withdraw"]

        # Nor may it move a docket entry through your credential.
        r = client.post("/docket/entries/x/moves", headers=dh, json={"move": "settle"})
        assert r.status_code == 403, r.text
    finally:
        _sweep(**made)


def test_a_move_recorded_here_is_recognised_when_docket_echoes_it(
    client: TestClient, auth_headers: dict, require_db: None, monkeypatch
) -> None:
    """A move made here before the two were linked by id is linked, not repeated."""
    monkeypatch.setattr(settings, "docket_url", "")
    owner = auth_headers
    made: dict[str, list[str]] = {"tasks": [], "people": [], "tokens": []}
    try:
        agent = _post(client, owner, "/people", name=f"{MARK} echoed")
        made["people"].append(agent["id"])
        task = _post(client, owner, "/tasks", title=f"{MARK} echo")
        made["tasks"].append(task["id"])
        _post(
            client,
            owner,
            f"/tasks/{task['id']}/assignment",
            event="offer",
            person_id=agent["id"],
        )
        move_id = str(uuid.uuid4())
        echo = {
            "move_id": move_id,
            "move": "offer",
            "at": datetime.now(timezone.utc).isoformat(),
            "note": None,
            "subject": _ref("task", task["id"]),
            "requester": _ref("person", settings.self_person_id),
            "delegate": _ref("person", agent["id"]),
            "accountable": _ref("person", settings.self_person_id),
        }
        assert _apply(client, echo)
        assert _moves(task["id"]) == [("offer", move_id)]
    finally:
        _sweep(**made)


def test_the_follower_reads_docket_frames() -> None:
    """Moves, heartbeats and the opening frame, as docket's `/stream` sends them."""
    import asyncio

    from wild_life.docket_follow import _frames

    lines = [
        "event: open",
        'data: {"party":"wild-life:person:x"}',
        "",
        ": heartbeat 2026-12-03T00:00:00+00:00",
        "",
        "event: move",
        "id: 2026-12-03T00:00:01+00:00",
        'data: {"move":"accept"}',
        "",
    ]

    class Stream:
        async def aiter_lines(self):  # noqa: ANN202 — the slice of httpx used
            for line in lines:
                yield line

    async def collect() -> list[tuple[str, str]]:
        return [f async for f in _frames(Stream())]  # type: ignore[arg-type]

    assert asyncio.run(collect()) == [
        ("open", '{"party":"wild-life:person:x"}'),
        ("heartbeat", ""),
        ("move", '{"move":"accept"}'),
    ]
