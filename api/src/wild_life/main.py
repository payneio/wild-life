"""Main application for wild-life-api."""

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from importlib.resources import files

import uvicorn
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
import httpx
from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers
from fastmcp.server.providers.openapi import MCPType, RouteMap
from fastmcp.utilities.lifespan import combine_lifespans
from sqlalchemy import text as sa_text
from sqlalchemy.exc import IntegrityError

from wild_life import docket_follow
from wild_life.auth import BearerAuthMiddleware
from wild_life.config import settings
from wild_life.db.session import AsyncSessionLocal
from wild_life.identity import registry
from wild_life.mail import scheduler as mail_scheduler
from wild_life.routers import (
    docket as docket_router,
    me,
    admin,
    calendar_mail,
    core,
    export,
    history,
    ingest,
    locations,
    merge,
    metric_groups,
    metrics,
    moments,
    occurrences,
    notifications,
    nudges,
    ops,
    organizations,
    outcomes,
    pauses,
    people,
    place_candidates,
    preferences,
    protocols,
    recipes,
    push,
    reminders,
    reviews,
    standing,
    routines,
    search,
    stream,
    tasks,
    whiteboard,
)
from wild_life.routers import health as health_routes


TOKEN_LOAD_MAX_DELAY_SECONDS = 60.0


async def load_worker_tokens(initial_delay: float = 1.0) -> None:
    """Load worker tokens from the DB, retrying until it succeeds.

    The owner credential is in memory, so the owner can be served before the
    database is up; worker tokens cannot, because they live in the database. On
    a cold boot this process reliably wins the race against postgres — which is
    why the load was best-effort in the first place.

    Best-effort was the wrong shape: it was one attempt inside a bare
    ``except Exception: pass``. On 2026-10-16 that swallowed exactly this race
    and all six delegated credentials (assistant, cos, PLANNER, CODER,
    RESEARCHER) answered 401 for seven hours, while the owner token kept working
    and nothing in the log named the cause. Nothing reloads the registry after
    startup except minting a token, so the lockout could not heal on its own.

    So: keep trying, and say so each time it fails. The owner is registered
    before this runs and this runs in the background, so a dead database still
    never locks out the owner. ``initial_delay`` is the first backoff step
    (doubling to ``TOKEN_LOAD_MAX_DELAY_SECONDS``); tests pass 0 to run the loop
    without waiting.
    """
    delay = initial_delay
    while True:
        try:
            async with AsyncSessionLocal() as session:
                await registry.reload(session)
            logger.info("worker tokens loaded from the database")
            return
        except Exception as exc:
            logger.warning(
                "worker token load failed — every delegated agent will get 401 "
                "until this succeeds; retrying in %.0fs: %s",
                delay,
                exc,
            )
            await asyncio.sleep(delay)
            delay = min(delay * 2, TOKEN_LOAD_MAX_DELAY_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan handler."""
    settings.ensure_data_dir()
    # Owner credential is in-memory (no DB); worker tokens load from the DB in
    # the background, retrying, so neither a slow nor a dead database at startup
    # locks out the owner *or* leaves the workers permanently locked out.
    registry.set_owner(settings.token, settings.self_person_id)
    token_task = asyncio.create_task(load_worker_tokens())
    # Calendar-mail runs in-process: a background loop drives the two-way iMIP
    # sync on an interval (no external job). It self-gates on mail.is_enabled().
    mail_task = (
        asyncio.create_task(mail_scheduler.poll_loop())
        if settings.mail_poll_seconds > 0
        else None
    )
    # Moves made in docket reach your tasks. Does nothing without docket.
    docket_task = (
        asyncio.create_task(docket_follow.follow_loop())
        if settings.docket_follow
        else None
    )
    try:
        yield
    finally:
        for task in (mail_task, token_task, docket_task):
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass


app = FastAPI(
    title="Wild Life API",
    description="Wild Life — single-user CRM/Calendar/Journal/Planner backend",
    version="0.1.0",
    lifespan=lifespan,
)

# Auth added first so it sits *inside* CORS: CORS handles preflight, then the
# bearer check runs on real requests. (Last-added middleware is outermost.)
app.add_middleware(BearerAuthMiddleware, registry=registry)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Use uvicorn's error logger — it already has a handler wired to stderr (journald),
# so our warnings/exceptions actually surface (a bare "wild_life" logger would fall
# through to the unconfigured root and be dropped).
logger = logging.getLogger("uvicorn.error")


@app.exception_handler(RequestValidationError)
async def _log_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """422s are otherwise invisible in the logs — log the offending fields + body."""
    logger.warning(
        "422 %s %s — errors=%s body=%r",
        request.method,
        request.url.path,
        exc.errors(),
        getattr(exc, "body", None),
    )
    return JSONResponse(
        status_code=422, content={"detail": jsonable_encoder(exc.errors())}
    )


@app.exception_handler(IntegrityError)
async def _integrity_error(request: Request, exc: IntegrityError) -> JSONResponse:
    """A constraint the caller violated is a 409, not a 500.

    Two of them are reachable by ordinary use: deleting an area that still
    holds efforts (the foreign key refuses, since a parent has nothing to be
    set to), and giving an effort two parents or none (the one-parent CHECK).
    Both are the caller asking for something the model forbids, so they read
    back as conflicts with the database's own message rather than as a server
    fault.
    """
    # asyncpg renders as "<class '…ForeignKeyViolationError'>: <message>"; the
    # class name is noise to a caller, and the message after it is the useful
    # half ("still referenced from table \"efforts\"").
    detail = str(getattr(exc, "orig", exc))
    if detail.startswith("<class "):
        detail = detail.split(">: ", 1)[-1]
    detail = detail.split("\nDETAIL:", 1)[0].strip()
    logger.warning("409 %s %s — %s", request.method, request.url.path, detail)
    return JSONResponse(status_code=409, content={"detail": detail})


@app.exception_handler(Exception)
async def _log_unhandled(request: Request, exc: Exception) -> JSONResponse:
    """Log any unhandled error with a full traceback (returns a 500)."""
    logger.exception("500 %s %s — %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/health")
async def health() -> JSONResponse:
    """Health check (unauthenticated — used by castle readiness).

    It touches the database, because the thing this probe exists to answer is
    "can the app serve a request", and every real request needs a session. A
    probe that only proves the process is up reports healthy through a database
    outage — castle's `requires: postgres` gate then keeps routing to an app
    that 500s on everything. One `SELECT 1` is the difference between "running"
    and "working".
    """
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(sa_text("SELECT 1"))
    except Exception as exc:
        logger.warning("health check failed — database unreachable: %s", exc)
        return JSONResponse(
            status_code=503, content={"status": "unhealthy", "database": "unreachable"}
        )
    # Serving the owner while every worker token is missing is *working* by this
    # probe's own definition, so it stays a 200 — taking the service out of
    # rotation would be the larger outage. But it is not the same as healthy, and
    # the seven-hour lockout this reports was invisible precisely because no
    # surface said so. `tokens` is that surface.
    return JSONResponse(
        content={
            "status": "ok",
            "database": "ok",
            "tokens": "ok" if registry.loaded else "owner-only",
        }
    )


#: How an agent should use this API: what the concepts mean, how to behave, and
#: what each mode may write. One text, read at import, served two ways — here
#: for an agent with a shell, and as both MCP servers' instructions — so no copy
#: of it can drift from the code it describes.
AGENT_GUIDE = files("wild_life").joinpath("agent_guide.md").read_text()


@app.get("/agent-guide", include_in_schema=False)
async def agent_guide() -> PlainTextResponse:
    """The agent guide, as markdown (unauthenticated, like the schema it explains).

    Out of the schema so it is not also generated as a tool: an MCP client
    already receives it as the server's instructions.
    """
    return PlainTextResponse(AGENT_GUIDE, media_type="text/markdown; charset=utf-8")


app.include_router(admin.router)
app.include_router(docket_router.router)
app.include_router(export.router)
app.include_router(me.router)
app.include_router(core.router)
app.include_router(tasks.router)
app.include_router(people.router)
app.include_router(organizations.router)
app.include_router(locations.router)
app.include_router(ingest.router)
app.include_router(place_candidates.router)
app.include_router(merge.router)
app.include_router(search.router)
app.include_router(routines.router)
app.include_router(outcomes.router)
app.include_router(pauses.router)
app.include_router(metrics.router)
app.include_router(metric_groups.router)
app.include_router(calendar_mail.router)
app.include_router(calendar_mail.event_invites_router)
app.include_router(preferences.router)
app.include_router(whiteboard.router)
app.include_router(moments.router)
app.include_router(moments.images_router)
app.include_router(occurrences.router)
app.include_router(reviews.router)
app.include_router(standing.router)
app.include_router(health_routes.router)
app.include_router(protocols.router)
app.include_router(recipes.router)
app.include_router(history.router)
app.include_router(stream.router)
app.include_router(push.router)
app.include_router(reminders.router)
app.include_router(notifications.router)
app.include_router(nudges.router)
app.include_router(ops.router)


# --- MCP server -----------------------------------------------------------
# Auto-generate an MCP server from the assembled FastAPI app and mount it at
# /mcp (Streamable HTTP). Every data endpoint becomes a tool; the plumbing
# below (SSE, uploads, web-push, health, cron ticks) is excluded because it
# doesn't map cleanly onto tool calls. Anything not matched falls through to
# the default (-> Tool).
_MCP_EXCLUDE = [
    RouteMap(pattern=r"^/stream$", mcp_type=MCPType.EXCLUDE),
    RouteMap(pattern=r"^/health$", mcp_type=MCPType.EXCLUDE),
    RouteMap(pattern=r"^/push.*", mcp_type=MCPType.EXCLUDE),
    RouteMap(pattern=r".*/images.*", mcp_type=MCPType.EXCLUDE),
    RouteMap(pattern=r".*/photo$", mcp_type=MCPType.EXCLUDE),
    RouteMap(pattern=r"^/calendar/reminders/tick$", mcp_type=MCPType.EXCLUDE),
    RouteMap(pattern=r"^/calendar/mail/tick$", mcp_type=MCPType.EXCLUDE),
    RouteMap(pattern=r"^/nudges/digest$", mcp_type=MCPType.EXCLUDE),
    # The job ledger is wiring between the schedule and a banner, not a tool.
    RouteMap(pattern=r"^/ops/.*", mcp_type=MCPType.EXCLUDE),
    # A whole-database dump is a download, not a tool call.
    RouteMap(pattern=r"^/export$", mcp_type=MCPType.EXCLUDE),
    # Device ingest: a wire endpoint for a tracker, not a tool anyone should call.
    RouteMap(pattern=r"^/ingest/.*", mcp_type=MCPType.EXCLUDE),
]


async def _forward_auth(request: httpx.Request) -> None:
    """Forward the caller's bearer token to the internal API call.

    from_fastapi calls the app in-process (httpx + ASGITransport), so each tool
    call passes through BearerAuthMiddleware again. FastMCP strips
    ``authorization`` from forwarded headers by default; we re-add it (via the
    ``include`` override) so the caller's identity — a worker's scope limits, or
    which owner credential acted — applies to the internal request. Nothing is
    baked in, so a missing token fails closed rather than escalating.
    """
    auth = get_http_headers(include={"authorization"}).get("authorization")
    if auth:
        request.headers["authorization"] = auth


# The principal's MCP, for an assistant working *as* them in a session they are
# in. Both mounts sit behind BearerAuthMiddleware, which keeps a worker token out
# of this one (its POSTs are not on the worker allow-list), and both forward the
# caller's own token, so every write is recorded as whoever presented it.
mcp = FastMCP.from_fastapi(
    app=app,
    name="wild-life",
    instructions=AGENT_GUIDE,
    route_maps=_MCP_EXCLUDE,
    httpx_client_kwargs={"event_hooks": {"request": [_forward_auth]}},
)
mcp_app = mcp.http_app(path="/")


# --- Scoped worker MCP ----------------------------------------------------
# A second, leaner MCP surface for delegated assistants at /mcp-worker: read
# tools plus only the writes a worker may perform (tasks, moments). Auth and
# row/field scope are enforced by the API itself —
# FastMCP forwards the caller's bearer token to the internal call, so the
# worker's identity and its limits apply. No owner token is baked in here (a
# missing forward fails closed with 401 rather than escalating privilege).
_TOOL = MCPType.TOOL
_EXCL = MCPType.EXCLUDE
_WORKER_ROUTES = [
    # The writes a worker may make. Kept in step with `identity._WORKER_WRITE_ALLOW`
    # by tests/test_worker_surface.py, which also fails if a pattern here stops
    # matching a live route — this list pointed at POST /notes and /delegations
    # for weeks after both were retired, and did not expose POST /moments at all,
    # so a worker could not write the one thing S41 says it writes.
    RouteMap(methods=["POST"], pattern=r"^/tasks$", mcp_type=_TOOL),
    RouteMap(methods=["POST"], pattern=r"^/tasks/[^/]+/assignment$", mcp_type=_TOOL),
    RouteMap(methods=["PATCH"], pattern=r"^/tasks/[^/]+$", mcp_type=_TOOL),
    RouteMap(methods=["POST"], pattern=r"^/moments$", mcp_type=_TOOL),
    # infra / admin never exposed to workers
    RouteMap(pattern=r"^/stream$", mcp_type=_EXCL),
    RouteMap(pattern=r"^/health$", mcp_type=_EXCL),
    RouteMap(pattern=r"^/admin.*", mcp_type=_EXCL),
    RouteMap(pattern=r"^/ops.*", mcp_type=_EXCL),
    RouteMap(pattern=r"^/export$", mcp_type=_EXCL),
    RouteMap(pattern=r"^/push.*", mcp_type=_EXCL),
    RouteMap(pattern=r".*/images.*", mcp_type=_EXCL),
    RouteMap(pattern=r".*/photo$", mcp_type=_EXCL),
    # any other mutation is not permitted for workers
    RouteMap(methods=["POST", "PUT", "PATCH", "DELETE"], pattern=r".*", mcp_type=_EXCL),
    # everything else (reads) -> tool
    RouteMap(methods=["GET"], pattern=r".*", mcp_type=_TOOL),
]


worker_mcp = FastMCP.from_fastapi(
    app=app,
    name="wild-life-worker",
    instructions=AGENT_GUIDE,
    route_maps=_WORKER_ROUTES,
    httpx_client_kwargs={"event_hooks": {"request": [_forward_auth]}},
)
worker_mcp_app = worker_mcp.http_app(path="/")

# from_fastapi needs the fully-built app, but each MCP session manager needs its
# own lifespan to run — so combine all three and reassign after construction.
app.router.lifespan_context = combine_lifespans(
    lifespan, mcp_app.lifespan, worker_mcp_app.lifespan
)
app.mount("/mcp", mcp_app)
app.mount("/mcp-worker", worker_mcp_app)


def run() -> None:
    """Run the application with uvicorn."""
    uvicorn.run(
        "wild_life.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )


if __name__ == "__main__":
    run()
