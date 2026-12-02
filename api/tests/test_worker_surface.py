"""What a delegated assistant may reach, and what stops the list going stale.

`/mcp-worker` is described by two hand-written lists — `identity._WORKER_WRITE_ALLOW`
(what a worker may mutate) and `main._WORKER_ROUTES` (what it is handed as a tool).
Both are include-lists, which is the one shape that rots silently: an endpoint is
retired, and the entry naming it keeps sitting there looking like a decision.

It has happened twice, in opposite directions. The policy still permitted
`/requests`, `/delegations` and `/tasks/{id}/claim` long after all three were
gone; the route map still offered `POST /notes` and `POST /delegations` as tools
and never offered `POST /moments`, so a worker could not write a moment — the one
thing S41 says it does. Between them the only writes that actually resolved were
`POST /tasks` and `PATCH /tasks/{id}`.

So this file is the thing that was missing: a pattern that no longer matches a
live route fails here, in the file that references it, rather than being
discovered by an agent that could not do its job.
"""

import re

import pytest

from wild_life.authz import WORKER_TASK_FIELDS
from wild_life.identity import _WORKER_WRITE_ALLOW, worker_write_allowed
from wild_life.main import _MCP_EXCLUDE, _WORKER_ROUTES, app

#: Patterns that are catch-alls by design rather than references to a route.
_CATCH_ALL = {r".*"}
#: The worker's own MCP mount is not an API route, so it has nothing to match.
_NOT_A_ROUTE = {r"^/mcp-worker(/.*)?$"}


def _live() -> list[tuple[str, str]]:
    """Every (method, path) the app serves.

    Recursive: routers include routers, and a walk that only descends one level
    finds 83 of them and silently misses the rest — including every `/people`
    route, which is how a first attempt at this test decided `.*/photo$` matched
    nothing. Each route's `path` already carries its router's prefix.
    """
    found: list[tuple[str, str]] = []
    seen: set[int] = set()

    def walk(node: object) -> None:
        if id(node) in seen:
            return
        seen.add(id(node))
        for route in getattr(node, "routes", None) or []:
            path = getattr(route, "path", None)
            for method in sorted(getattr(route, "methods", None) or []):
                if path:
                    found.append((method, path))
            inner = getattr(route, "original_router", None)
            walk(inner if inner is not None else route)

    walk(app)
    return found


def _matches(pattern: str, methods, live) -> list[tuple[str, str]]:
    rx = re.compile(pattern)
    wanted = None if methods in (None, "*") else set(methods)
    return [(m, p) for m, p in live if rx.match(p) and (wanted is None or m in wanted)]


def _checkable(route_maps):
    return [
        rm
        for rm in route_maps
        if rm.pattern not in _CATCH_ALL and rm.pattern not in _NOT_A_ROUTE
    ]


@pytest.mark.parametrize(
    "route_map", _checkable(_WORKER_ROUTES), ids=lambda rm: rm.pattern
)
def test_every_worker_route_pattern_still_matches_something(route_map):
    assert _matches(route_map.pattern, route_map.methods, _live()), (
        f"{route_map.pattern!r} matches no live route — the endpoint it names is gone. "
        "Remove the entry or point it at what replaced it."
    )


@pytest.mark.parametrize(
    "route_map", _checkable(_MCP_EXCLUDE), ids=lambda rm: rm.pattern
)
def test_every_owner_exclusion_still_matches_something(route_map):
    assert _matches(route_map.pattern, route_map.methods, _live()), (
        f"{route_map.pattern!r} matches no live route. An exclusion for an endpoint "
        "that no longer exists is a claim about this service that stopped being true."
    )


@pytest.mark.parametrize(
    "entry",
    [e for e in _WORKER_WRITE_ALLOW if e[1].pattern not in _NOT_A_ROUTE],
    ids=lambda e: f"{e[0] or 'ANY'} {e[1].pattern}",
)
def test_every_permitted_write_still_matches_something(entry):
    method, pattern = entry
    assert _matches(pattern.pattern, [method] if method else None, _live()), (
        f"{pattern.pattern!r} permits a write to an endpoint that no longer exists"
    )


def test_a_worker_may_write_a_moment():
    """The failure that motivated all of this: the policy permitted it and the
    tool surface did not expose it, so it could not actually be done."""
    assert worker_write_allowed("POST", "/moments")
    exposed = _matches(r"^/moments$", ["POST"], _live())
    assert exposed, "POST /moments is permitted but not reachable"
    assert any(
        rm.pattern == r"^/moments$" and "POST" in (rm.methods or [])
        for rm in _WORKER_ROUTES
    ), "POST /moments is permitted but not offered as a worker tool"


def test_a_worker_may_not_write_what_the_register_owns():
    """Delegation left wild-life for docket. Nothing here should invite it back."""
    for path in ("/delegations", "/requests", "/notes"):
        assert not worker_write_allowed("POST", path)


def test_permitted_writes_and_offered_tools_agree():
    """The two lists drifted apart once in each direction. Every non-GET tool the
    worker surface offers must also be a write the policy permits, or the tool is
    a 403 with extra steps."""
    for rm in _WORKER_ROUTES:
        methods = [m for m in (rm.methods or []) if m != "GET"]
        if (
            not methods
            or rm.pattern in _CATCH_ALL
            or str(rm.mcp_type).endswith("EXCLUDE")
        ):
            continue
        for method, path in _matches(rm.pattern, methods, _live()):
            assert worker_write_allowed(method, path), (
                f"{method} {path} is offered as a worker tool but the write policy refuses it"
            )


def test_every_worker_task_field_is_a_task_field():
    """The same staleness one level down: `context` stayed on this list long
    after tasks stopped having one, permitting a write to nothing."""
    from wild_life.schemas.tasks import TaskUpdate

    stale = WORKER_TASK_FIELDS - set(TaskUpdate.model_fields)
    assert not stale, f"a worker may set {sorted(stale)}, which tasks do not have"
