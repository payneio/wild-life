"""Unit tests for identity resolution and the worker write policy (no DB)."""

import uuid

from wild_life.identity import (
    Identity,
    TokenRegistry,
    hash_token,
    worker_write_allowed,
)


def test_hash_token_is_stable_and_opaque() -> None:
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != hash_token("abd")
    assert "abc" not in hash_token("abc")


def test_registry_owner_lookup() -> None:
    reg = TokenRegistry()
    pid = uuid.uuid4()
    reg.set_owner("owner-secret", pid)
    ident = reg.lookup("owner-secret")
    assert ident == Identity("full", pid, hash_token("owner-secret"))
    assert reg.lookup("nope") is None


def test_worker_write_allow_matrix() -> None:
    """The writes a worker may make, and the ones it may not.

    This test asserted `/delegations` for weeks after that endpoint was retired,
    which is how the policy came to permit three routes that did not exist. A
    list checked only against itself cannot notice that. `test_worker_surface.py`
    is the other half: it asserts every pattern here still matches a live route,
    so the next retirement fails in the file that references it.
    """
    allow = [
        ("POST", "/tasks"),
        ("PATCH", "/tasks/abc"),
        ("POST", "/moments"),
        ("POST", "/mcp-worker"),
        ("DELETE", "/mcp-worker"),
    ]
    for method, path in allow:
        assert worker_write_allowed(method, path), (method, path)

    deny = [
        ("DELETE", "/tasks/abc"),  # workers may not delete tasks
        ("PATCH", "/moments/abc"),  # what a worker writes, it may not rewrite
        ("DELETE", "/moments/abc"),
        ("POST", "/projects"),
        ("PATCH", "/areas/abc"),
        ("POST", "/people"),
        ("POST", "/mcp"),  # the full server is owner-only
        # Retired. Delegation left wild-life for docket, and nothing here should
        # invite it back by permitting a write to a route that no longer exists.
        ("POST", "/delegations"),
        ("PATCH", "/delegations/abc"),
        ("POST", "/requests"),
        ("POST", "/notes"),
        ("POST", "/tasks/abc/claim"),
        ("POST", "/tasks/abc/release"),
    ]
    for method, path in deny:
        assert not worker_write_allowed(method, path), (method, path)


def test_registry_reports_whether_workers_loaded() -> None:
    """`loaded` separates "owner only" from "owner plus workers".

    The owner credential needs no database, so a registry holding just the owner
    looks identical to a healthy one from the inside — which is how a failed
    worker load went unnoticed for seven hours while owner requests kept
    succeeding. `loaded` is the flag that tells those two states apart.
    """
    reg = TokenRegistry()
    assert reg.loaded is False
    reg.set_owner("owner-secret", uuid.uuid4())
    assert reg.loaded is False, "the owner alone is not a loaded registry"
