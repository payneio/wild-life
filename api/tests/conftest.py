"""Test fixtures for wild-life-api."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from wild_life.config import settings
from wild_life.main import app

# The running service follows docket; a test client following it too would apply
# the live register's moves from inside the suite.
settings.docket_follow = False

# Set this to acknowledge that you are running without Postgres and want the
# database-backed tests skipped. Without it, skipping them fails the run — see
# `pytest_sessionfinish`.
_NO_DB_OPT_OUT = "WILD_LIFE_TEST_NO_DB"
_SKIP_COUNT = pytest.StashKey[int]()
_SKIP_REASON = pytest.StashKey[str]()


@pytest.fixture(scope="session")
def db_error() -> str | None:
    """Probe Postgres once per session. The failure message, or None if it works.

    Probed once rather than per-test: 143 tests want the database, and 143
    failed TCP connects is a slow way to learn one fact.
    """
    try:
        eng = create_engine(settings.sync_database_url)
        with eng.connect() as conn:
            conn.execute(text("select 1"))
        eng.dispose()
    except Exception as exc:
        # The message is the whole point. "not available" hid a *wrong password*
        # behind the same words as "no server", and the two want opposite fixes.
        first = str(exc).strip().splitlines()[0]
        return f"{type(exc).__name__}: {first}"
    return None


@pytest.fixture
def require_db(db_error: str | None, request: pytest.FixtureRequest) -> None:
    """Skip the test if Postgres is unreachable — and make the run say so.

    This used to skip in silence. `settings.database_url` defaults to the
    password `castle`, which the real database rejects, so the command AGENTS.md
    documents reported "199 passed" while 143 tests — every invariant among them
    — never ran. A green run that tested 58% of what it claimed is worse than a
    red one, so the skip now records itself and `pytest_sessionfinish` fails the
    run over it.
    """
    if db_error is None:
        return
    stash = request.config.stash
    stash[_SKIP_COUNT] = stash.get(_SKIP_COUNT, 0) + 1
    stash[_SKIP_REASON] = db_error
    pytest.skip(f"database unreachable — {db_error}")


def pytest_terminal_summary(terminalreporter) -> None:  # noqa: ANN001
    """Say plainly what a skipped-for-no-database run did not test."""
    stash = terminalreporter.config.stash
    count = stash.get(_SKIP_COUNT, 0)
    if not count:
        return
    write = terminalreporter.write_line
    write("")
    write(f"{count} database-backed tests did not run: {stash[_SKIP_REASON]}", red=True)
    write(f"  DSN: {settings.sync_database_url}", red=True)
    write("  Set WILD_LIFE_DATABASE_URL to a reachable database, or export", red=True)
    write(f"  {_NO_DB_OPT_OUT}=1 to accept the gap and exit clean.", red=True)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Fail a run that silently skipped the database tests.

    Opting out with `WILD_LIFE_TEST_NO_DB=1` is fine — the point is that it be a
    decision someone made, not the default a bad password lands you in.
    """
    if session.config.stash.get(_SKIP_COUNT, 0) and not os.environ.get(_NO_DB_OPT_OUT):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


# Every table these tests write to, with the column carrying the MARK prefix.
# Children first: a leaked area can only be removed once nothing points at it.
_MARKED = (
    # One row per fake mailbox. `fake_mail` gives every test its own mailbox name
    # so a test cursor can never land on the production INBOX row — which the
    # tick tests would otherwise rewrite with fake UIDs, against the live
    # database they run on.
    ("mailbox_cursors", "mailbox"),
    ("metric_entries", None),  # cascades from metrics; listed so the sweep reports it
    ("group_readings", None),  # cascades from metric_groups
    ("outcomes", "statement"),
    # A panel's moment is the one derived moment with no title — `record_reading`
    # gives it a body and nothing else — so it slips past the title sweep below.
    # Deleting the group is what reaches it: the reading cascades, which orphans
    # the moment, which the orphan pass then collects. Left out, 36 groups and 34
    # measurement moments accumulated in the live app's timeline.
    ("metric_groups", "name"),
    # What /push/send and the reminder tick record (S50). The digest's title is
    # fixed, so no test may call /nudges/digest against this database.
    ("notifications", "title"),
    ("metrics", "name"),
    # A fence outlives the run that drew it. One `ZZ-visit-test departure`
    # survived a crashed run from 2026-08-20 and sat in the live app for five
    # days, where it also broke the next run of the test that made it: the
    # replay found two locations at the same coordinates and could not say
    # which one it had been at.
    ("locations", "name"),
    ("tasks", "title"),
    ("protocols", "name"),
    # One statement takes a whole test subtree: the parent key is NO ACTION, so
    # it is checked once the children are gone too.
    ("efforts", "name"),
    ("areas", "name"),
)


@pytest.fixture(scope="session", autouse=True)
def protect_the_whiteboard(db_error: str | None) -> Generator[None, None, None]:
    """Put the scratch buffer back exactly as it was.

    The `ZZ-` sweep cannot reach it. Every other table is cleaned by deleting
    rows whose name starts with the prefix; the whiteboard is **one row with no
    name column**, so a test that writes to it is writing over the buffer itself
    and there is nothing for the sweep to match. The only defence was each test
    remembering a `finally`, and on 2026-08-17 a new test did not: 2,801
    characters of real notes were replaced with `ZZ-standing text` and only
    survived because `whiteboard_revisions` had snapshotted them 97 minutes
    earlier. Recovered from v86; it was 200 snapshots from eviction.

    So the buffer is restored here rather than per test, which is the difference
    between a convention and a guarantee. The restore is asserted, because a
    silent failure to put it back is the same loss with extra steps — and this
    file's own sweep already argues that a failing teardown should shout.
    """
    if db_error is not None:  # pragma: no cover - no database, nothing to guard
        yield
        return
    eng = create_engine(settings.sync_database_url)
    with eng.begin() as conn:
        row = conn.execute(
            text("SELECT content, version FROM wild_life.whiteboard WHERE id = 1")
        ).first()
    before = (row[0], row[1]) if row is not None else None

    yield

    if before is None:
        # There was no buffer before the run; leave whatever a test made, and
        # let the revisions carry it.
        return
    content, version = before
    with eng.begin() as conn:
        conn.execute(
            text(
                "UPDATE wild_life.whiteboard SET content = :c, version = version + 1 "
                "WHERE id = 1"
            ),
            {"c": content},
        )
        after = conn.execute(
            text("SELECT content FROM wild_life.whiteboard WHERE id = 1")
        ).scalar_one()
    assert after == content, (
        "the whiteboard was not restored after the run — it held "
        f"{len(content)} characters at version {version} before it"
    )


# The history a run left behind. A test row is one whose label carries the
# marker anywhere ("Offer — ZZ-…" is a test task's exchange); its entries are
# every one about that row. Unlabelled rows a test made — a moment link, a
# review naming a test area as "area:<id>", the moment that review wrote — are
# found by following references: any row *inserted* during the run whose entry
# mentions a test id is a test row too, and so on outward. Only inserts carry
# that on, so a real row a test happened to touch never drags in its own past;
# and only this run's entries are read that way, since it means searching JSON.
# Nothing a person wrote is labelled `ZZ-` (or `[scenario-gap-test]`, the one
# suite's marker before it took the prefix).
_TEST_HISTORY = """
    WITH RECURSIVE ids(id) AS (
        SELECT entity_id FROM wild_life.change_log
         WHERE (
                 entity_label LIKE '%ZZ-%'
                 OR entity_label LIKE '[scenario-gap-test]%'
                 -- Unlabelled rows carry the marker inside: a token's label, a
                 -- fake mailbox's name, an untitled moment's body.
                 OR (
                     created_at >= :since
                     AND (
                         changes::text LIKE '%ZZ-%'
                         OR changes::text LIKE '%[scenario-gap-test]%'
                     )
                 )
               )
           AND entity_id IS NOT NULL
        UNION
        SELECT c.entity_id
          FROM wild_life.change_log c
          JOIN ids ON c.changes::text LIKE '%' || ids.id::text || '%'
         WHERE c.created_at >= :since
           AND c.action = 'insert'
           AND c.entity_id IS NOT NULL
    )
    DELETE FROM wild_life.change_log c
     WHERE c.entity_label LIKE '%ZZ-%'
        OR c.entity_label LIKE '[scenario-gap-test]%'
        OR (
            c.created_at >= :since
            AND (
                c.changes::text LIKE '%ZZ-%'
                OR c.changes::text LIKE '%[scenario-gap-test]%'
            )
        )
        OR c.entity_id IN (SELECT id FROM ids)
        OR (
            c.created_at >= :since
            AND EXISTS (
                SELECT 1 FROM ids WHERE c.changes::text LIKE '%' || ids.id::text || '%'
            )
        )
"""


@pytest.fixture(scope="session", autouse=True)
def principal_for_the_run(db_error: str | None) -> Generator[None, None, None]:
    """A principal of the run's own, when the environment names none.

    Accountable and responsible are never empty — unset means the principal
    (`models.owners`) — so nothing can be created without one. The run makes a
    `ZZ-self` rather than borrow the real one: then every row a test leaves
    answering to it is a test row, which is what the check below relies on.

    Set up before `sweep_test_rows` so it is torn down after it: the sweep
    deletes the test rows that answer to this person, and only then can it go.
    """
    if db_error is not None or settings.self_person_id is not None:
        yield
        return
    eng = create_engine(settings.sync_database_url)
    with eng.begin() as conn:
        pid = conn.execute(
            text("INSERT INTO wild_life.people (name) VALUES ('ZZ-self') RETURNING id")
        ).scalar_one()
    settings.self_person_id = pid
    try:
        yield
    finally:
        settings.self_person_id = None
        with eng.begin() as conn:
            # A row still answering to the run's principal is a row a test left
            # behind. Say so rather than fail on the foreign key.
            held = {
                f"{table}.{column}": n
                for table, column in (
                    ("tasks", "accountable_owner_id"),
                    ("tasks", "responsible_id"),
                    ("efforts", "accountable_owner_id"),
                    ("efforts", "responsible_lead_id"),
                    ("areas", "accountable_owner_id"),
                    ("areas", "responsible_lead_id"),
                    ("routines", "responsible_id"),
                )
                if (
                    n := conn.execute(
                        text(
                            f"SELECT count(*) FROM wild_life.{table} "  # noqa: S608
                            f"WHERE {column} = :p"
                        ),
                        {"p": pid},
                    ).scalar_one()
                )
            }
            assert not held, f"test rows left answering to ZZ-self: {held}"
            conn.execute(text("DELETE FROM wild_life.people WHERE id = :p"), {"p": pid})
        eng.dispose()


@pytest.fixture(scope="session", autouse=True)
def sweep_test_rows(db_error: str | None) -> Generator[None, None, None]:
    """Remove anything prefixed `ZZ-` once the run is over.

    These tests write to the real castle database on purpose — that is what
    `require_db` is for — so per-test teardown is the only thing standing between
    a run and someone's actual data. It isn't enough: one `finally` that forgot
    its areas left forty of them in the live app, visible in the sidebar.

    So the prefix convention gets teeth. A test that forgets to clean up is now a
    tidiness bug rather than a leak into a life-management app someone uses.

    The history goes too. Deleting a row leaves its `change_log` entries — the
    insert, every update, the delete — and `/history` showed them: two in three
    of its recent rows were test runs (2026-10-02). See `_TEST_HISTORY`.
    """
    started = None
    if db_error is None:
        eng = create_engine(settings.sync_database_url)
        with eng.connect() as conn:
            started = conn.execute(text("SELECT now()")).scalar_one()
        eng.dispose()
    yield
    # `db_error` is the probe: both `create_engine` and `begin()` are lazy, so
    # neither raises on bad credentials and a guard around `create_engine` alone
    # never fired. Every run without a reachable database ended in a teardown
    # error, which is how a pure-filesystem test came to look like it needed
    # Postgres. The sweep itself stays unguarded, so a *failing* sweep shouts.
    if db_error is not None:  # pragma: no cover - no database, nothing to sweep
        return
    eng = create_engine(settings.sync_database_url)
    with eng.begin() as conn:
        # Moments first: a derived moment names its source row, so it has to go
        # before the row does or the ref stops resolving. The surfaces now write
        # moments inline, which means a test that creates a task also creates
        # moments — and the sweep that did not know about them was leaving those
        # in the live app's timeline.
        conn.execute(text("DELETE FROM wild_life.moments WHERE title LIKE 'ZZ-%'"))
        for table, column in _MARKED:
            if column is None:
                continue
            conn.execute(
                text(f"DELETE FROM wild_life.{table} WHERE {column} LIKE 'ZZ-%'")
            )
        # Anything derived whose source row is gone. The app itself never leaves
        # one — deleting a row takes its moments with it — but a test that
        # reaches past the API, or a database cascade, can.
        for prefix, table in (
            ("task", "tasks"),
            ("routine_instance", "routine_instances"),
            ("metric_entry", "metric_entries"),
            ("group_reading", "group_readings"),
            ("location_visit", "location_visits"),
        ):
            conn.execute(
                text(f"""
                    DELETE FROM wild_life.moments m
                     WHERE m.source_ref LIKE '{prefix}:%'
                       AND NOT EXISTS (
                           SELECT 1 FROM wild_life.{table} r
                            WHERE m.source_ref LIKE '{prefix}:' || r.id::text || '%'
                       )
                """)  # noqa: S608
            )
        conn.execute(text(_TEST_HISTORY), {"since": started})
    eng.dispose()


@pytest.fixture
def temp_data_dir(tmp_path: Path) -> Generator[Path, None, None]:
    """Create a temporary data directory for tests."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    original = settings.data_dir
    settings.data_dir = data_dir
    yield data_dir
    settings.data_dir = original


@pytest.fixture
def client(temp_data_dir: Path) -> Generator[TestClient, None, None]:
    """Create a test client with isolated data directory.

    Each TestClient runs its own event loop, and asyncpg connections belong to
    the loop that opened them: left in the shared pool, they can be neither
    reused by the next test nor closed by anything but the garbage collector,
    so a run held up to a hundred open — the server's limit — and failed
    whichever test asked for the hundred-and-first. Disposing the pool on this
    loop, before it closes, hands them back.
    """
    from wild_life.db.session import engine

    with TestClient(app) as client:
        yield client
        client.portal.call(engine.dispose)


@pytest.fixture
def fresh_engine() -> Generator[None, None, None]:
    """Drop the shared async engine's pool around a test that publishes events.

    ``publish_event`` opens connections on the shared engine, and each
    TestClient runs its own event loop, so a pooled asyncpg connection left
    behind raises 'attached to a different loop' in a *later* test. Anything
    that notifies (``wild_life.notify``) publishes, so its tests need this.
    """
    import asyncio

    from wild_life.db.session import engine

    def dispose() -> None:
        try:
            asyncio.run(engine.dispose())
        except Exception:
            pass

    dispose()
    yield
    dispose()


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """Authorization header carrying the configured bearer token."""
    return {"Authorization": f"Bearer {settings.token}"}


@pytest.fixture(scope="session", autouse=True)
def _purge_docket_test_entries() -> Generator[None, None, None]:
    """Take the suite's docket entries back out of the live register.

    The tests write to the real docket, because a test that skips when the thing
    it tests is unavailable is the failure `require_db` above exists to prevent.
    But a register is a record people read, and leaving eight fictions in it is
    its own kind of wrong. Erasing is owner-only and is not how a conversation
    ends -- see docket's `DELETE /entries/{id}`.
    """
    yield
    if not (settings.docket_url and settings.docket_token):
        return
    import httpx

    try:
        with httpx.Client(base_url=settings.docket_url, timeout=5.0) as c:
            h = {"Authorization": f"Bearer {settings.docket_token}"}
            rows = c.get("/entries", params={"open_only": False}, headers=h).json()
            for e in rows:
                label = (e.get("subject_label") or "") + (e.get("terms") or "")
                if any(m in label for m in _TEST_MARKS):
                    c.delete(f"/entries/{e['id']}", headers=h)
    except Exception as exc:  # never fail a green run on cleanup
        print(f"warning: could not purge docket test entries: {exc}")


#: Every prefix the suite stamps on things it creates.
_TEST_MARKS = ("ZZ-", "[scenario-gap-test]", "MARK", "test:mark")
