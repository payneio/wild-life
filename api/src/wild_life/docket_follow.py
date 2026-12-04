"""Following docket's stream, so a move made there reaches your tasks.

Optional by construction: with docket unconfigured this loop does nothing, and
every reader of who holds a task reads the core, not docket. With it configured,
a move another party makes in docket — an agent accepting, delivering,
declining — is applied to the task through `wild_life.assignment`, the same
writer a move made here goes through. Before this existed those moves changed
docket and nothing else, so the Agents page read every agent as idle while
they were working (2026-12-03).

**Silence is reported, not assumed.** The stream heartbeats every 20 seconds;
each heartbeat is reported to the job ledger with a cadence, so a follower that
has stopped reads as stale on the ops surface rather than as a quiet register
(S44).
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import httpx
from sqlalchemy import func, select

from wild_life import assignment, docket
from wild_life.config import settings
from wild_life.db.session import AsyncSessionLocal
from wild_life.models.moments import Moment, MomentLink, MomentMove
from wild_life.routers.ops import record_job
from wild_life.schemas.ops import JobReport

log = logging.getLogger("wild_life.docket_follow")

JOB = "docket-follow"
#: Docket heartbeats every 20s. Three missed is a dead link, not a quiet one.
EXPECT_WITHIN_SECONDS = 90
REPORT_EVERY_SECONDS = 30
MAX_BACKOFF_SECONDS = 300


async def _report(ok: bool, detail: str | None = None) -> None:
    try:
        async with AsyncSessionLocal() as session:
            await record_job(
                session,
                JOB,
                JobReport(
                    ok=ok, detail=detail, expect_within_seconds=EXPECT_WITHIN_SECONDS
                ),
            )
            await session.commit()
    except Exception:  # noqa: BLE001 — reporting must not take the loop down
        log.exception("could not report %s to the job ledger", JOB)


async def _resume_from() -> datetime | None:
    """The latest move already known to have come from docket. Docket replays
    what came after it; anything replayed twice is recognised by its id."""
    async with AsyncSessionLocal() as session:
        return await session.scalar(
            select(func.max(Moment.started_at))
            .join(MomentLink, MomentLink.moment_id == Moment.id)
            .join(MomentMove, MomentMove.link_id == MomentLink.id)
            .where(MomentMove.docket_move_id.isnot(None))
        )


async def _frames(response: httpx.Response) -> AsyncIterator[tuple[str, str]]:
    """(event, data) per SSE frame; ("heartbeat", "") per comment frame."""
    event, data = "message", []
    async for line in response.aiter_lines():
        if line == "":
            if data:
                yield event, "\n".join(data)
            event, data = "message", []
        elif line.startswith(":"):
            yield "heartbeat", ""
        elif line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].lstrip())


async def apply(event: dict) -> bool:
    async with AsyncSessionLocal() as session:
        changed = await assignment.apply_docket_event(session, event)
        await session.commit()
    return changed


async def follow_once() -> None:
    """One connection: catch up from where we were, then follow live."""
    # The first time, from the beginning: docket replays what it can (its most
    # recent moves), and a move already recorded here is linked, not repeated.
    since = await _resume_from() or datetime(1970, 1, 1, tzinfo=UTC)
    params = {"since": since.isoformat()}
    headers = {"Authorization": f"Bearer {settings.docket_token}"}
    timeout = httpx.Timeout(10.0, read=EXPECT_WITHIN_SECONDS)
    async with httpx.AsyncClient(base_url=settings.docket_url, timeout=timeout) as c:
        async with c.stream("GET", "/stream", params=params, headers=headers) as r:
            if r.status_code >= 400:
                raise docket.DocketError(f"stream {r.status_code}")
            reported = 0.0
            async for name, data in _frames(r):
                if name == "move":
                    try:
                        await apply(json.loads(data))
                    except Exception:  # noqa: BLE001 — one bad move must not stop the rest
                        log.exception("could not apply docket move %s", data[:200])
                if time.monotonic() - reported > REPORT_EVERY_SECONDS:
                    await _report(True)
                    reported = time.monotonic()


async def follow_loop() -> None:
    """Follow forever; reconnect with backoff. Does nothing without docket."""
    delay = 1.0
    while True:
        if not docket.enabled():
            await asyncio.sleep(60)
            continue
        try:
            await follow_once()
            delay = 1.0  # the server closed a healthy stream; reconnect promptly
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 — say so, then try again
            log.warning("docket stream lost, retrying in %.0fs: %s", delay, exc)
            await _report(False, f"{type(exc).__name__}: {exc}"[:500])
            await asyncio.sleep(delay)
            delay = min(delay * 2, MAX_BACKOFF_SECONDS)
