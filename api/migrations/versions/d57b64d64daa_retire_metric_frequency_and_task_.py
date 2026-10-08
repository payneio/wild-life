"""retire metrics.measurement_frequency and tasks.recurrence

Two schedules nothing kept. A metric's frequency only fed a review-dashboard
nag; how often a metric is read is now said by the measurement step that asks
for it. A task's recurrence was a second cadence vocabulary with its own parser
and no users — `api/docs/domain.md` asked whether a recurring task is a rule,
and the answer is to have one way to say that something recurs.

The frequencies are dropped, not converted: the one that matched practice
(bowel movement quality, daily) became a step through the API first; the rest
were never read. The pre-migration dump keeps the values.

Revision ID: d57b64d64daa
Revises: a42337f979ff
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d57b64d64daa"
down_revision: str | None = "a42337f979ff"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    n = (
        op.get_bind()
        .exec_driver_sql(f"SELECT count(*) FROM {S}.tasks WHERE recurrence IS NOT NULL")
        .scalar()
    )
    if n:
        raise RuntimeError(f"{n} tasks recur; make each a rule before dropping this")
    op.drop_column("tasks", "recurrence", schema=S)
    op.drop_column("metrics", "measurement_frequency", schema=S)


def downgrade() -> None:
    # The columns come back empty: what they held is in the pre-migration dump.
    op.add_column("metrics", sa.Column("measurement_frequency", sa.Text()), schema=S)
    op.add_column("tasks", sa.Column("recurrence", sa.Text()), schema=S)
