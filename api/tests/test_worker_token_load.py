"""Tests for the background worker-token load (`main.load_worker_tokens`).

The regression these pin: on 2026-10-16 the API started before postgres accepted
connections, the single best-effort token load raised, a bare
`except Exception: pass` swallowed it, and all six delegated credentials got 401
for seven hours. The owner token kept working, so nothing looked broken, and
nothing reloads the registry after startup except minting a token.

So the behaviour under test is not "it loads" — it is "it survives a database
that is not there yet, and it says so".
"""

import asyncio
import logging
from unittest.mock import patch

import pytest

from wild_life.main import load_worker_tokens
from wild_life.identity import TokenRegistry


class _Recorder:
    """Stands in for AsyncSessionLocal: fails `failures` times, then works."""

    def __init__(self, failures: int) -> None:
        self.remaining = failures
        self.attempts = 0

    def __call__(self):  # noqa: ANN204 - async context manager factory
        self.attempts += 1
        if self.remaining > 0:
            self.remaining -= 1
            raise OSError("Connect call failed ('127.0.0.1', 5432)")
        return self

    async def __aenter__(self):  # noqa: ANN204
        return object()

    async def __aexit__(self, *exc) -> bool:  # noqa: ANN002
        return False


@pytest.mark.asyncio
async def test_retries_until_the_database_arrives() -> None:
    """A database that is down at startup must not lock workers out forever.

    Two failures then success: the point is that attempt 3 happens at all. The
    old code made exactly one attempt and gave up silently.
    """
    sessions = _Recorder(failures=2)
    registry = TokenRegistry()

    async def fake_reload(self, session) -> None:  # noqa: ANN001
        self.loaded = True

    with (
        patch("wild_life.main.AsyncSessionLocal", sessions),
        patch("wild_life.main.registry", registry),
        patch.object(TokenRegistry, "reload", fake_reload),
    ):
        await load_worker_tokens(initial_delay=0)

    assert sessions.attempts == 3
    assert registry.loaded is True


@pytest.mark.asyncio
async def test_each_failure_is_logged_loudly(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The outage was invisible; a swallowed failure must never be silent again."""
    sessions = _Recorder(failures=1)
    registry = TokenRegistry()

    async def fake_reload(self, session) -> None:  # noqa: ANN001
        self.loaded = True

    with (
        caplog.at_level(logging.WARNING, logger="uvicorn.error"),
        patch("wild_life.main.AsyncSessionLocal", sessions),
        patch("wild_life.main.registry", registry),
        patch.object(TokenRegistry, "reload", fake_reload),
    ):
        await load_worker_tokens(initial_delay=0)

    warnings = [r for r in caplog.records if r.levelno >= logging.WARNING]
    assert warnings, "a failed token load must be logged, not swallowed"
    message = warnings[0].getMessage()
    assert "401" in message, "the log should name the symptom an operator will see"


@pytest.mark.asyncio
async def test_cancellation_is_not_swallowed() -> None:
    """Shutdown cancels the task; the retry loop must not trap the cancellation."""
    sessions = _Recorder(failures=99)
    with (
        patch("wild_life.main.AsyncSessionLocal", sessions),
        patch("wild_life.main.registry", TokenRegistry()),
    ):
        task = asyncio.create_task(load_worker_tokens(initial_delay=30))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
