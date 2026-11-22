"""The live stream's connection count must be released however a stream ends.

The cap exists so a runaway client cannot hold every Postgres connection, and it
is only as good as the count. A stream that ended before its loop — the
listener failing to connect, or the client gone at the first yield — skipped
the release, the count crept to the cap, and every tab was refused live updates
until the service restarted (2026-10-28).
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from wild_life.routers import stream as stream_mod


def _request() -> MagicMock:
    req = MagicMock()
    req.is_disconnected = AsyncMock(return_value=True)
    return req


async def _open() -> object:
    response = await stream_mod.stream(_request())  # type: ignore[arg-type]
    return response.body_iterator


def test_a_listener_that_fails_to_connect_releases_its_slot() -> None:
    async def run() -> None:
        before = stream_mod._active_streams
        with patch.object(
            stream_mod.asyncpg, "connect", AsyncMock(side_effect=OSError("down"))
        ):
            body = await _open()
            with pytest.raises(OSError):
                async for _ in body:  # type: ignore[attr-defined]
                    pass
        assert stream_mod._active_streams == before

    asyncio.run(run())


def test_a_client_gone_at_the_first_yield_releases_its_slot() -> None:
    async def run() -> None:
        before = stream_mod._active_streams
        conn = MagicMock()
        conn.add_listener = AsyncMock()
        conn.remove_listener = AsyncMock()
        conn.close = AsyncMock()
        with patch.object(stream_mod.asyncpg, "connect", AsyncMock(return_value=conn)):
            body = await _open()
            first = await body.__anext__()  # type: ignore[attr-defined]
            assert "connected" in first["data"]
            await body.aclose()  # type: ignore[attr-defined]
        assert stream_mod._active_streams == before
        conn.close.assert_awaited_once()

    asyncio.run(run())


def test_the_change_trigger_notifies_the_channel_the_stream_listens_on(
    require_db: None,
) -> None:
    """The function in the database, not the migration file, is what fires.

    The rename edited an applied migration's channel and left the live function
    on ``personal_api_events``; the file read correctly and nothing reached any
    tab for three months. So this reads the function back from Postgres.
    """

    async def run() -> str:
        conn = await stream_mod.asyncpg.connect(stream_mod._raw_dsn())
        try:
            return await conn.fetchval(
                "SELECT pg_get_functiondef('wild_life.notify_change'::regproc)"
            )
        finally:
            await conn.close()

    assert f"'{stream_mod.CHANNEL}'" in asyncio.run(run())
