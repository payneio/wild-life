"""How an agent learns to use this API, and which identity its MCP calls carry.

There are two ways for an assistant to act here: *as the principal*, through
`/mcp`, in a session they are in; and *as itself*, through `/mcp-worker`, under
its own Person and the worker's limits. Which one an agent is in is decided by
the credential it was configured with, so the guarantee worth testing is that
each server acts as exactly the caller — never as a token baked into the server.
`/mcp` used to call the API with `WILD_LIFE_TOKEN` whatever the caller presented,
so a second owner credential's writes were recorded as the first's.

The guide is one text served two ways, `GET /agent-guide` and both servers'
instructions, so no installed copy of it can drift from the code it describes.

No database: identities are resolved from an in-memory lookup.
"""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from wild_life.identity import Identity, registry
from wild_life.main import AGENT_GUIDE

_ACCEPT = "application/json, text/event-stream"


@pytest.fixture
def tokens(monkeypatch: pytest.MonkeyPatch) -> dict[str, Identity]:
    """A second owner credential and a worker, beside whatever the registry holds.

    Patched over `lookup` rather than written into the registry, because the
    startup task that loads worker tokens may rebuild the map mid-test.
    """
    extra = {
        "second-owner": Identity("full", uuid.uuid4()),
        "a-worker": Identity("worker", uuid.uuid4()),
    }
    real = registry.lookup
    monkeypatch.setattr(
        registry, "lookup", lambda raw: extra.get(raw) or real(raw), raising=True
    )
    return extra


def _rpc(
    client: TestClient, path: str, token: str, body: dict, session: str | None = None
):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": _ACCEPT,
        "Content-Type": "application/json",
    }
    if session:
        headers["mcp-session-id"] = session
    return client.post(path, headers=headers, content=json.dumps(body))


def _data(response) -> dict:
    """The JSON-RPC message in a Streamable HTTP response (SSE or plain JSON)."""
    if response.headers.get("content-type", "").startswith("text/event-stream"):
        for line in response.text.splitlines():
            if line.startswith("data:"):
                return json.loads(line[5:])
        raise AssertionError(f"no data line in {response.text!r}")
    return response.json()


def _open(client: TestClient, path: str, token: str) -> tuple[str, dict]:
    r = _rpc(
        client,
        path,
        token,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "0"},
            },
        },
    )
    assert r.status_code == 200, r.text
    session = r.headers["mcp-session-id"]
    _rpc(
        client,
        path,
        token,
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        session,
    )
    return session, _data(r)["result"]


def _me_through(client: TestClient, path: str, token: str) -> dict:
    session, _ = _open(client, path, token)
    r = _rpc(
        client,
        path,
        token,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "identity_me", "arguments": {}},
        },
        session,
    )
    result = _data(r)["result"]
    assert not result.get("isError"), result
    return result["structuredContent"]


def test_the_guide_is_served_without_a_token(client: TestClient) -> None:
    r = client.get("/agent-guide")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    assert r.text == AGENT_GUIDE
    assert "## Which mode you are in" in r.text


def test_the_guide_is_not_also_a_tool() -> None:
    """An MCP client already has it as instructions; a tool would be a second copy."""
    from wild_life.main import app

    assert "/agent-guide" not in app.openapi()["paths"]


@pytest.mark.parametrize("path", ["/mcp/", "/mcp-worker/"])
def test_both_servers_hand_an_agent_the_guide(
    client: TestClient, auth_headers: dict[str, str], path: str
) -> None:
    token = auth_headers["Authorization"].removeprefix("Bearer ")
    _, result = _open(client, path, token)
    assert result["instructions"] == AGENT_GUIDE


def test_the_principals_server_acts_as_the_caller(
    client: TestClient, tokens: dict[str, Identity]
) -> None:
    me = _me_through(client, "/mcp/", "second-owner")
    assert me == {
        "role": "full",
        "person_id": str(tokens["second-owner"].person_id),
    }


def test_the_workers_server_acts_as_the_worker(
    client: TestClient, tokens: dict[str, Identity]
) -> None:
    me = _me_through(client, "/mcp-worker/", "a-worker")
    assert me == {"role": "worker", "person_id": str(tokens["a-worker"].person_id)}


@pytest.mark.usefixtures("tokens")
def test_a_worker_cannot_open_the_principals_server(client: TestClient) -> None:
    r = _rpc(
        client,
        "/mcp/",
        "a-worker",
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    )
    assert r.status_code == 403
