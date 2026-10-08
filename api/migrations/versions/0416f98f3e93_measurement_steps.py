"""measurement steps: a protocol step that reads a metric or a panel

A step is fulfilled by the reading itself (`fulfilment.py`), so these are the
only new facts: what the step reads. Nothing is backfilled — no step reads
anything yet.

Revision ID: 0416f98f3e93
Revises: 4242be113b6d
Create Date: 2026-10-08 00:38:11.139725
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0416f98f3e93"
down_revision: str | None = "4242be113b6d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    op.add_column("routines", sa.Column("metric_id", sa.UUID()), schema=S)
    op.add_column("routines", sa.Column("metric_group_id", sa.UUID()), schema=S)
    op.create_index(
        "ix_wild_life_routines_metric_id", "routines", ["metric_id"], schema=S
    )
    op.create_index(
        "ix_wild_life_routines_metric_group_id",
        "routines",
        ["metric_group_id"],
        schema=S,
    )
    op.create_foreign_key(
        "routines_metric_id_fkey",
        "routines",
        "metrics",
        ["metric_id"],
        ["id"],
        source_schema=S,
        referent_schema=S,
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "routines_metric_group_id_fkey",
        "routines",
        "metric_groups",
        ["metric_group_id"],
        ["id"],
        source_schema=S,
        referent_schema=S,
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_routines_measurement_reads_one",
        "routines",
        "CASE WHEN kind = 'measurement' "
        "THEN num_nonnulls(metric_id, metric_group_id) = 1 "
        "ELSE metric_id IS NULL AND metric_group_id IS NULL END",
        schema=S,
    )


def downgrade() -> None:
    n = (
        op.get_bind()
        .exec_driver_sql(
            f"SELECT count(*) FROM {S}.routines WHERE kind = 'measurement'"
        )
        .scalar()
    )
    if n:
        raise RuntimeError(f"{n} measurement steps would lose what they read")
    op.drop_constraint("ck_routines_measurement_reads_one", "routines", schema=S)
    op.drop_constraint("routines_metric_group_id_fkey", "routines", schema=S)
    op.drop_constraint("routines_metric_id_fkey", "routines", schema=S)
    op.drop_index("ix_wild_life_routines_metric_group_id", "routines", schema=S)
    op.drop_index("ix_wild_life_routines_metric_id", "routines", schema=S)
    op.drop_column("routines", "metric_group_id", schema=S)
    op.drop_column("routines", "metric_id", schema=S)
