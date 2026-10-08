"""window timings: a rule timed since the last time, or from the start

Four nullable integers and the checks that keep a rule timed one way. Nothing is
backfilled: every existing rule is on the calendar and stays there.

Revision ID: a42337f979ff
Revises: 0416f98f3e93
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a42337f979ff"
down_revision: str | None = "0416f98f3e93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"
COLUMNS = (
    "since_last_min_days",
    "since_last_max_days",
    "from_start_days",
    "from_start_window_days",
)
CHECKS = {
    "ck_routines_one_timing": (
        "NOT (from_start_days IS NOT NULL AND "
        "(since_last_min_days IS NOT NULL OR since_last_max_days IS NOT NULL))"
    ),
    "ck_routines_window_needs_offset": (
        "from_start_window_days IS NULL OR from_start_days IS NOT NULL"
    ),
    "ck_routines_window_not_calendar": (
        "(from_start_days IS NULL AND since_last_min_days IS NULL "
        "AND since_last_max_days IS NULL) OR (cardinality(timing) = 0 "
        "AND cardinality(days_of_week) = 0 AND cardinality(months) = 0 "
        "AND day_of_month IS NULL AND week_of_month IS NULL "
        "AND interval_days = 1)"
    ),
}


def upgrade() -> None:
    for c in COLUMNS:
        op.add_column("routines", sa.Column(c, sa.Integer()), schema=S)
    for name, sql in CHECKS.items():
        op.create_check_constraint(name, "routines", sql, schema=S)


def downgrade() -> None:
    n = (
        op.get_bind()
        .exec_driver_sql(
            f"SELECT count(*) FROM {S}.routines WHERE "
            + " OR ".join(f"{c} IS NOT NULL" for c in COLUMNS)
        )
        .scalar()
    )
    if n:
        raise RuntimeError(f"{n} rules are timed by a window and would lose it")
    for name in CHECKS:
        op.drop_constraint(name, "routines", schema=S)
    for c in COLUMNS:
        op.drop_column("routines", c, schema=S)
