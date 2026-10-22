"""One act of yours is one run in docket.

Recording a move can take more than one call -- find the open entry, then move
it -- and docket shows moves that share a W3C trace id as a single run. No
database: the docket on the other end is a fake that keeps the headers.
"""

import asyncio
import uuid

import httpx
import pytest

from wild_life import docket
from wild_life.config import settings


@pytest.fixture
def fake_docket(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.method == "GET":
            return httpx.Response(
                200, json=[{"id": "e1", "requester": "me", "delegate": "x"}]
            )
        return httpx.Response(200, json={"id": "e1"})

    real = httpx.AsyncClient

    def client(**kw: object) -> httpx.AsyncClient:
        return real(transport=httpx.MockTransport(answer), **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(docket.httpx, "AsyncClient", client)
    monkeypatch.setattr(settings, "docket_url", "http://docket.invalid")
    monkeypatch.setattr(settings, "docket_token", "t")
    monkeypatch.setattr(docket, "owner_party", lambda: "me")
    return seen


def _trace(request: httpx.Request) -> str:
    version, trace_id, span_id, flags = request.headers["traceparent"].split("-")
    assert (version, flags, len(trace_id), len(span_id)) == ("00", "01", 32, 16)
    return trace_id


def _withdraw() -> tuple[dict | None, str | None]:
    return asyncio.run(
        docket.record(
            uuid.uuid4(), "withdraw", person_id=None, label=None, terms=None, note=None
        )
    )


def test_one_move_is_one_run(fake_docket: list[httpx.Request]) -> None:
    entry, error = _withdraw()
    assert error is None and entry is not None
    assert [r.method for r in fake_docket] == ["GET", "POST"]  # find it, then move it
    assert len({_trace(r) for r in fake_docket}) == 1


def test_two_moves_are_two_runs(fake_docket: list[httpx.Request]) -> None:
    for _ in range(2):
        _withdraw()
    first, second = (
        {_trace(r) for r in fake_docket[:2]},
        {_trace(r) for r in fake_docket[2:]},
    )
    assert len(first) == len(second) == 1 and first != second
