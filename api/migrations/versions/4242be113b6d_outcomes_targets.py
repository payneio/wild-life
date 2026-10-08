"""outcomes: targets

An outcome held at most one metric and its band in four columns, so one idea —
"Cholesterol in check" — was spread over an outcome per measure. It now holds
zero or more targets, each a metric and its band (and a baseline for a
target-kind), met only when every one is (`api/docs/domain.md` → Outcome).
Every outcome's metric, band and baseline become its first target; the columns
go. Metrics gain `meaningful_change`, the bar a target's direction must clear.

Revision ID: 4242be113b6d
Revises: 28c2ea2f5a2e
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4242be113b6d"
down_revision: str | None = "28c2ea2f5a2e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    op.create_table(
        "outcome_targets",
        sa.Column(
            "id",
            sa.UUID(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "outcome_id",
            sa.UUID(),
            sa.ForeignKey(f"{S}.outcomes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "metric_id",
            sa.UUID(),
            sa.ForeignKey(f"{S}.metrics.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("target_min", sa.Float()),
        sa.Column("target_max", sa.Float()),
        sa.Column("baseline", sa.Float()),
        sa.Column("position", sa.Float(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        schema=S,
    )
    op.create_index(
        "ix_outcome_targets_outcome_id", "outcome_targets", ["outcome_id"], schema=S
    )
    op.create_index(
        "ix_outcome_targets_metric", "outcome_targets", ["metric_id"], schema=S
    )
    op.get_bind().exec_driver_sql(f"""
        INSERT INTO {S}.outcome_targets
            (outcome_id, metric_id, target_min, target_max, baseline, position)
        SELECT id, metric_id, target_min, target_max, baseline, 1024
        FROM {S}.outcomes WHERE metric_id IS NOT NULL
    """)
    moved = (
        op.get_bind()
        .exec_driver_sql(f"SELECT count(*) FROM {S}.outcome_targets")
        .scalar()
    )
    expected = (
        op.get_bind()
        .exec_driver_sql(
            f"SELECT count(*) FROM {S}.outcomes WHERE metric_id IS NOT NULL"
        )
        .scalar()
    )
    if moved != expected:
        raise RuntimeError(f"moved {moved} targets, expected {expected}")
    for column in ("metric_id", "target_min", "target_max", "baseline"):
        op.drop_column("outcomes", column, schema=S)
    op.add_column("metrics", sa.Column("meaningful_change", sa.Float()), schema=S)
    op.add_column(
        "metrics",
        sa.Column(
            "meaningful_change_pct",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
        schema=S,
    )


def downgrade() -> None:
    op.drop_column("metrics", "meaningful_change_pct", schema=S)
    op.drop_column("metrics", "meaningful_change", schema=S)
    op.add_column(
        "outcomes",
        sa.Column(
            "metric_id",
            sa.UUID(),
            sa.ForeignKey(f"{S}.metrics.id", ondelete="SET NULL"),
        ),
        schema=S,
    )
    for column in ("target_min", "target_max", "baseline"):
        op.add_column("outcomes", sa.Column(column, sa.Float()), schema=S)
    # The first target goes back on the outcome; any further ones cannot.
    op.get_bind().exec_driver_sql(f"""
        UPDATE {S}.outcomes o SET metric_id = t.metric_id, target_min = t.target_min,
            target_max = t.target_max, baseline = t.baseline
        FROM (SELECT DISTINCT ON (outcome_id) * FROM {S}.outcome_targets
              ORDER BY outcome_id, position) t
        WHERE t.outcome_id = o.id
    """)
    op.drop_table("outcome_targets", schema=S)
