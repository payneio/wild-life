"""The in-app notification list (S50): recorded whether or not push is on."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life import push
from wild_life.config import settings

pytestmark = pytest.mark.usefixtures("fresh_engine")

MARK = "ZZ-notification-test"


@pytest.fixture
def cleanup(require_db: None) -> Generator[None, None, None]:
    yield
    eng = create_engine(settings.sync_database_url, future=True)
    try:
        with eng.begin() as conn:
            conn.execute(
                text("DELETE FROM wild_life.notifications WHERE title LIKE :m"),
                {"m": f"{MARK}%"},
            )
    finally:
        eng.dispose()


def _send(client: TestClient, headers: dict, title: str, **extra) -> str:
    resp = client.post("/push/send", headers=headers, json={"title": title, **extra})
    assert resp.status_code == 200, resp.text
    listed = client.get("/notifications", headers=headers).json()
    return next(n["id"] for n in listed["items"] if n["title"] == title)


def test_recorded_even_when_push_is_off(
    cleanup: None, client: TestClient, auth_headers: dict, monkeypatch
) -> None:
    monkeypatch.setattr(push, "is_enabled", lambda: False)
    resp = client.post(
        "/push/send",
        headers=auth_headers,
        json={"title": f"{MARK} off", "body": "b", "url": "/today", "kind": "work"},
    )
    assert resp.json()["sent"] == 0
    listed = client.get("/notifications", headers=auth_headers).json()
    [note] = [n for n in listed["items"] if n["title"] == f"{MARK} off"]
    assert (note["kind"], note["body"], note["url"]) == ("work", "b", "/today")
    assert note["read_at"] is None


def test_mark_read_by_id(
    cleanup: None, client: TestClient, auth_headers: dict, monkeypatch
) -> None:
    monkeypatch.setattr(push, "is_enabled", lambda: False)
    first = _send(client, auth_headers, f"{MARK} one")
    second = _send(client, auth_headers, f"{MARK} two")
    before = client.get("/notifications", headers=auth_headers).json()["unread"]

    resp = client.post(
        "/notifications/read", headers=auth_headers, json={"ids": [first]}
    )
    assert resp.json()["unread"] == before - 1
    items = {
        n["id"]: n
        for n in client.get("/notifications", headers=auth_headers).json()["items"]
    }
    assert items[first]["read_at"] is not None
    assert items[second]["read_at"] is None


def test_newest_first_and_limited(
    cleanup: None, client: TestClient, auth_headers: dict, monkeypatch
) -> None:
    monkeypatch.setattr(push, "is_enabled", lambda: False)
    _send(client, auth_headers, f"{MARK} older")
    _send(client, auth_headers, f"{MARK} newer")
    items = client.get(
        "/notifications", headers=auth_headers, params={"limit": 2}
    ).json()["items"]
    assert [n["title"] for n in items] == [f"{MARK} newer", f"{MARK} older"]


def test_old_notifications_are_pruned(
    cleanup: None, client: TestClient, auth_headers: dict, monkeypatch
) -> None:
    monkeypatch.setattr(push, "is_enabled", lambda: False)
    eng = create_engine(settings.sync_database_url, future=True)
    try:
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO wild_life.notifications (kind, title, created_at) "
                    "VALUES ('message', :t, now() - interval '91 days')"
                ),
                {"t": f"{MARK} ancient"},
            )
    finally:
        eng.dispose()
    _send(client, auth_headers, f"{MARK} fresh")
    titles = [
        n["title"]
        for n in client.get(
            "/notifications", headers=auth_headers, params={"limit": 200}
        ).json()["items"]
    ]
    assert f"{MARK} fresh" in titles and f"{MARK} ancient" not in titles


def test_requires_auth(client: TestClient) -> None:
    assert client.get("/notifications").status_code == 401
