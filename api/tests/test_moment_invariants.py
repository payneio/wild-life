"""Invariants moments must hold, whatever wrote them.

These run against the real Wild PC Postgres like the rest of the suite, but they
only read. They outlived the mirror that used to produce the corpus: what is
worth asserting was never "did the tick run" but "is what is in there still
true", and that question survives the writer changing.

Counts are deliberately not asserted — the corpus grows every time the app is
used, and a test demanding equality would fail on a life being lived. Each
invariant below holds whatever has drifted.
"""

from typing import get_args

import pytest
from sqlalchemy import create_engine, text

from wild_life.config import settings
from wild_life.days import day_span
from wild_life.record_moments import day_of, instant
from wild_life.schemas.common import EntityType, MomentKind, MomentRole


@pytest.fixture
def conn(require_db: None):  # noqa: ANN201 - fixture yields a Connection
    engine = create_engine(settings.sync_database_url, future=True)
    with engine.connect() as c:
        yield c
    engine.dispose()


def _scalar(conn, sql: str) -> int:  # noqa: ANN001
    return conn.execute(text(sql)).scalar_one()


class TestTheFrame:
    """You are the frame, so nothing points at you."""

    def test_nothing_links_to_the_self_person(self, conn) -> None:  # noqa: ANN001
        if settings.self_person_id is None:
            pytest.skip("no self person configured")
        leaked = _scalar(
            conn,
            "SELECT count(*) FROM wild_life.moment_links "
            f"WHERE entity_type = 'person' AND entity_id = '{settings.self_person_id}'",
        )
        # 325 participant edges said "Paul was there" and 15 journal entries
        # mentioned their own author. Both assert nothing, and both destroy the
        # informative link — who *else* was involved.
        assert leaked == 0

    def test_a_reflection_is_about_nothing_else(self, conn) -> None:  # noqa: ANN001
        misfiled = _scalar(
            conn,
            """
            SELECT count(*) FROM wild_life.moments m
            JOIN wild_life.moment_links l
              ON l.moment_id = m.id AND l.role = 'subject'
            WHERE m.kind = 'reflection'
            """,
        )
        # The journal is defined positively by kind. A reflection that also
        # carried a subject would be an observation wearing the wrong name.
        assert misfiled == 0


class TestPayloadBelongsToThePairing:
    """Both directions, because one of them is free.

    The two "no stray payload" checks below pass on an empty table, and that is
    exactly what they were doing: `moment_doses` and `moment_readings` both held
    zero rows while 80 dose and 88 measurement moments sat on the timeline. A
    payload table can be wrong by holding the wrong rows *or* by holding none,
    and only the first was ever asked about.
    """

    def test_every_dose_carries_its_amount(self, conn) -> None:  # noqa: ANN001
        naked = _scalar(
            conn,
            """
            SELECT count(*) FROM wild_life.moments m
            WHERE m.kind = 'dose'
              AND NOT EXISTS (
                SELECT 1 FROM wild_life.moment_links l
                  JOIN wild_life.moment_doses d ON d.link_id = l.id
                 WHERE l.moment_id = m.id
                   AND l.role = 'subject'
                   AND l.entity_type = 'medication')
            """,
        )
        # A dose is untitled — the medication and the amount *are* its content —
        # so one without them renders as the word "Dose" and nothing else.
        assert naked == 0

    def test_every_measurement_carries_its_value(self, conn) -> None:  # noqa: ANN001
        naked = _scalar(
            conn,
            """
            SELECT count(*) FROM wild_life.moments m
            WHERE m.kind = 'measurement'
              AND NOT EXISTS (
                SELECT 1 FROM wild_life.moment_links l
                  JOIN wild_life.moment_readings r ON r.link_id = l.id
                 WHERE l.moment_id = m.id
                   AND l.role = 'subject'
                   AND l.entity_type = 'metric')
            """,
        )
        assert naked == 0

    def test_every_reading_hangs_off_a_metric_subject(self, conn) -> None:  # noqa: ANN001
        stray = _scalar(
            conn,
            """
            SELECT count(*) FROM wild_life.moment_readings r
            JOIN wild_life.moment_links l ON l.id = r.link_id
            JOIN wild_life.moments m ON m.id = l.moment_id
            WHERE l.role <> 'subject'
               OR l.entity_type <> 'metric'
               OR m.kind <> 'measurement'
            """,
        )
        assert stray == 0

    def test_every_dose_hangs_off_a_medication_subject(self, conn) -> None:  # noqa: ANN001
        stray = _scalar(
            conn,
            """
            SELECT count(*) FROM wild_life.moment_doses d
            JOIN wild_life.moment_links l ON l.id = d.link_id
            JOIN wild_life.moments m ON m.id = l.moment_id
            WHERE l.role <> 'subject'
               OR l.entity_type <> 'medication'
               OR m.kind <> 'dose'
            """,
        )
        assert stray == 0


class TestPrivacyIsStructural:
    def test_only_an_occasion_can_leave_the_system(self, conn) -> None:  # noqa: ANN001
        exportable = _scalar(
            conn,
            """
            SELECT count(*) FROM wild_life.calendar_records c
            JOIN wild_life.moments m ON m.id = c.moment_id
            WHERE m.kind <> 'occasion'
            """,
        )
        # A moment with no calendar record has nothing that can be exported, so
        # the privacy question is "which moments were given one" rather than
        # "did the export query say WHERE correctly". A reflection acquiring one
        # would be 29 years of journal becoming eligible for a shared calendar.
        assert exportable == 0


class TestNothingAccumulates:
    """A one-way mirror has to be able to forget, or it only ever grows."""

    def test_no_derived_visit_outlives_its_source(self, conn) -> None:  # noqa: ANN001
        orphans = _scalar(
            conn,
            """
            SELECT count(*) FROM wild_life.moments m
            WHERE m.kind = 'visit' AND m.source = 'derived'
              AND m.source_ref LIKE 'location_visit:%'
              AND m.body = '' AND m.title IS NULL
              AND NOT EXISTS (
                  SELECT 1 FROM wild_life.location_visits v
                  WHERE 'location_visit:' || v.id::text = m.source_ref
              )
            """,
        )
        # Replay deletes and re-derives its window every tick. While a visit's id
        # was minted by the database on insert, every pass produced a visit the
        # mirror had never seen and a moment nobody could reach the source of:
        # 50 rows for 5 visits at one address in three days, growing by three
        # every quarter hour. Two things hold this at zero — a derived visit is
        # named by (place, entered_at) so re-deriving reproduces its id, and the
        # backfill reaps the untouched moments whose source row is gone.
        assert orphans == 0

    def test_one_moment_per_visit(self, conn) -> None:  # noqa: ANN001
        duplicated = _scalar(
            conn,
            """
            SELECT count(*) FROM (
                SELECT 1 FROM wild_life.moments m
                JOIN wild_life.moment_links l
                  ON l.moment_id = m.id AND l.role = 'place'
                WHERE m.kind = 'visit' AND m.source = 'derived'
                GROUP BY l.entity_id, m.started_at
                HAVING count(*) > 1
            ) AS repeated
            """,
        )
        # The symptom the invariant above explains, asserted where a reader would
        # notice it: the same place entered at the same instant is one visit.
        assert duplicated == 0


class TestTheVocabularyIsClosed:
    def test_every_kind_is_in_the_literal(self, conn) -> None:  # noqa: ANN001
        rows = conn.execute(
            text("SELECT DISTINCT kind FROM wild_life.moments")
        ).scalars()
        assert set(rows) <= set(get_args(MomentKind))

    def test_every_role_is_in_the_literal(self, conn) -> None:  # noqa: ANN001
        rows = conn.execute(
            text("SELECT DISTINCT role FROM wild_life.moment_links")
        ).scalars()
        assert set(rows) <= set(get_args(MomentRole))

    @pytest.mark.parametrize(
        "table", ["moment_links", "rule_links"], ids=["moment", "rule"]
    )
    def test_every_linked_type_is_one_the_api_has(self, conn, table: str) -> None:  # noqa: ANN001
        """A link to a type the API no longer has cannot be read, and one such
        row fails every list that includes it: a `request` link outlived
        `requests` by seven weeks and 500'd `GET /moments?kind=completion`."""
        rows = conn.execute(
            text(f"SELECT DISTINCT entity_type FROM wild_life.{table}")
        ).scalars()
        assert set(rows) <= set(get_args(EntityType))


class TestDayPrecision:
    """A day is stored as a day, never as an instant standing in for one.

    Four writers once stored "the 5th" as four different instants — midnight
    UTC, local midnight, noon UTC, local noon — and a reader converting any of
    them through its own zone could land on the 4th. Julefest, on a Saturday,
    was drawn on the Friday (2026-11-22). See ``wild_life/days.py``.
    """

    def test_a_date_is_kept_as_a_date(self) -> None:
        from datetime import date

        assert instant(date(2026, 7, 28)) is None
        assert day_of(date(2026, 7, 28)) == date(2026, 7, 28)

    def test_an_instant_passes_through(self) -> None:
        from datetime import UTC, datetime

        moment = datetime(2026, 7, 28, 9, 15, tzinfo=UTC)
        assert instant(moment) == moment
        assert day_of(moment) is None

    def test_one_day_has_one_encoding(self) -> None:
        from datetime import date

        assert day_span(date(2026, 12, 5), date(2026, 12, 6)) == (
            date(2026, 12, 5),
            None,
        )
        assert day_span(date(2026, 8, 22), date(2026, 8, 24)) == (
            date(2026, 8, 22),
            date(2026, 8, 24),
        )

    def test_no_moment_is_both_a_day_and_an_instant(self, conn) -> None:  # noqa: ANN001
        assert not _scalar(
            conn,
            "SELECT count(*) FROM wild_life.moments"
            " WHERE start_day IS NOT NULL AND started_at IS NOT NULL",
        )

    def test_no_day_span_ends_the_day_after_it_starts(self, conn) -> None:  # noqa: ANN001
        assert not _scalar(
            conn,
            "SELECT count(*) FROM wild_life.moments"
            " WHERE end_day IS NOT NULL AND end_day < start_day + 2",
        )

    def test_the_columns_refuse_a_day_written_as_an_instant(self, conn) -> None:  # noqa: ANN001
        """The CHECKs are the guarantee; the helpers only make them easy to meet."""
        from sqlalchemy.exc import IntegrityError

        for sql in (
            "INSERT INTO wild_life.moments (id, kind, started_at, start_day)"
            " VALUES (gen_random_uuid(), 'occasion', now(), current_date)",
            "INSERT INTO wild_life.moments (id, kind, start_day, end_day)"
            " VALUES (gen_random_uuid(), 'occasion', current_date, current_date + 1)",
        ):
            tx = conn.begin()
            try:
                with pytest.raises(IntegrityError):
                    conn.execute(text(sql))
            finally:
                tx.rollback()


class TestNoColumnThatWasRemoved:
    """A reference that outlived its column is an `AttributeError` in waiting.

    `PUT /moments/{id}/calendar` read `moment.window_start` as a fallback anchor.
    The intention windows were retired — every one of the 485 ever written was
    zero-width — and this call site was missed, so publishing a series whose
    anchor moment had no `started_at` raised rather than skipping the rule.
    `ruff` cannot see it (the attribute is resolved at runtime on a mapped
    class), and no test reached the branch.
    """

    def test_no_source_reads_a_retired_moment_column(self) -> None:
        import pathlib

        retired = ("window_start", "window_end")
        src = pathlib.Path(__file__).resolve().parents[1] / "src" / "wild_life"
        offenders: list[str] = []
        for path in src.rglob("*.py"):
            for i, line in enumerate(path.read_text().splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                for name in retired:
                    # Attribute access on a moment, not a local of the same name
                    # (`geofence.py` has its own `window_start` variable).
                    if f".{name}" in line:
                        offenders.append(f"{path.relative_to(src)}:{i}")
        assert not offenders, (
            "these read a column removed from `moments`: " + ", ".join(offenders)
        )


class TestADerivedMomentReachesTheChangeFeed:
    """Every Core write of a moment announces itself.

    `db/audit.py` observes the unit of work, so the Core writers in
    `record_moments.py` produced no `change_log` row — no `pg_notify`, no SSE, no
    history entry. Every dose, completion, measurement and visit went that way:
    ~80% of recent moment writes, and the History page had never contained one.

    Two checks, because either alone is weak. The first says the mechanism works;
    the second says nothing can route around it. Enumerating the *writers* by name
    would be the `SOFT_POLY` mistake — a hand-maintained list is how `rule_links`
    stayed missing for the whole life of the fix that added `moment_links` — so
    the second check reads the module instead.
    """

    def test_completing_a_routine_reaches_the_feed(
        self, client, auth_headers: dict, require_db: None, conn
    ) -> None:  # noqa: ANN001
        med = client.post(
            "/medications", headers=auth_headers, json={"name": "ZZ-feed med"}
        ).json()
        try:
            client.post(
                "/intakes",
                headers=auth_headers,
                json={"medication_id": med["id"], "amount": 5, "unit": "mg"},
            )
            logged = conn.execute(
                text(
                    """
                    SELECT count(*) FROM wild_life.change_log c
                    JOIN wild_life.moments m ON m.id = c.entity_id
                    WHERE c.entity_type = 'moments'
                      AND m.kind = 'dose'
                      AND c.created_at > now() - interval '2 minutes'
                    """
                )
            ).scalar_one()
            assert logged, "a logged dose produced no change_log row"
        finally:
            client.delete(f"/medications/{med['id']}", headers=auth_headers)

    def test_nothing_writes_moments_outside_the_two_logged_paths(self) -> None:
        """`upsert_moment` and `forget` log; a third writer would not.

        Keeping the module to those two is what makes the first test's guarantee
        general instead of a claim about one endpoint.
        """
        import pathlib as _p

        src = (
            _p.Path(__file__).resolve().parents[1]
            / "src"
            / "wild_life"
            / "record_moments.py"
        )
        lines = src.read_text().splitlines()
        writes = [
            f"{i}: {line.strip()}"
            for i, line in enumerate(lines, 1)
            if ("insert(Moment)" in line or "delete(Moment)" in line)
            and not line.lstrip().startswith("#")
        ]
        assert len(writes) == 2, (
            "a moment is written outside `upsert_moment`/`forget`, which are the "
            "only two paths that log to the change feed: " + "; ".join(writes)
        )
