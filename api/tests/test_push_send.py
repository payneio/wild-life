"""POST /push/send broadcasts a caller-supplied message to every subscription."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life import push
from wild_life.config import settings

MARK = "ZZ-push-send-test"


@pytest.fixture
def captured_push(monkeypatch: pytest.MonkeyPatch) -> Generator[list, None, None]:
    """Force push on and capture every send instead of hitting the network."""
    sent: list[dict] = []

    def _fake_send(*, endpoint, p256dh, auth, payload):  # noqa: ANN001, ANN202
        if endpoint.startswith(MARK):
            sent.append(payload)

    monkeypatch.setattr(push, "is_enabled", lambda: True)
    monkeypatch.setattr(push, "send_push", _fake_send)
    yield sent


@pytest.fixture
def subscription(require_db: None) -> Generator[None, None, None]:
    eng = create_engine(settings.sync_database_url, future=True)
    try:
        with eng.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO wild_life.push_subscriptions "
                    "(id, endpoint, p256dh, auth, label, created_at, updated_at) "
                    "VALUES (gen_random_uuid(), :e, 'x', 'y', :l, now(), now()) "
                    "ON CONFLICT (endpoint) DO NOTHING"
                ),
                {"e": f"{MARK}-endpoint", "l": MARK},
            )
        yield
    finally:
        with eng.begin() as conn:
            conn.execute(
                text("DELETE FROM wild_life.push_subscriptions WHERE label = :l"),
                {"l": MARK},
            )
        eng.dispose()


def test_send_broadcasts_message(
    subscription: None, client: TestClient, auth_headers: dict, captured_push: list
) -> None:
    resp = client.post(
        "/push/send",
        headers=auth_headers,
        json={"title": "Teams: Alice", "body": "Can you review?", "tag": "work-1"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["sent"] >= 1
    assert captured_push == [
        {
            "title": "Teams: Alice",
            "body": "Can you review?",
            "url": "/",
            "tag": "work-1",
            "kind": "message",
        }
    ]


def test_send_requires_title(client: TestClient, auth_headers: dict) -> None:
    resp = client.post("/push/send", headers=auth_headers, json={"body": "no title"})
    assert resp.status_code == 422


def test_send_requires_auth(client: TestClient) -> None:
    resp = client.post("/push/send", json={"title": "x"})
    assert resp.status_code == 401
