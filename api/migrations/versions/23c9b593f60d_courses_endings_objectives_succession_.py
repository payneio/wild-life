"""courses: endings, objectives, succession, recipes — and the clean-up

A protocol becomes a course (`api/docs/domain.md` → Protocol): it ends by an
act, as a task does (no column — `intention_moments` with intention_type
'protocol'), serves outcomes (`protocol_objectives`), holds tasks
(`tasks.protocol_id`) and may come from a recipe (`recipes` and its parts,
`protocols.recipe_id`). A practice changes by succession (`routines.replaces_id`).

The clean-up: `protocols.duration` restated the window and `protocols.category`
the effort's health facet; `routines.frequency`, `preferred_days`,
`preferred_time` and `tracking_method` were the free-text cadence the structured
one replaced. The five `frequency` texts still set are kept, moved into the
practice's rationale; the rest were empty or restatements.

Revision ID: 23c9b593f60d
Revises: c429f27fec43
Create Date: 2026-10-09
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "23c9b593f60d"
down_revision: str | None = "c429f27fec43"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def _stamps() -> list[sa.Column]:
    return [
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            primary_key=True,
        ),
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
    ]


def _fk(col: str, table: str, ondelete: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([col], [f"{S}.{table}.id"], ondelete=ondelete)


def upgrade() -> None:
    op.create_table(
        "recipes",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text()),
        sa.Column("length_days", sa.Integer()),
        sa.Column("adjustments", sa.Text()),
        *_stamps(),
        schema=S,
    )
    op.create_table(
        "recipe_practices",
        sa.Column("recipe_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.Text(), server_default="activity", nullable=False),
        sa.Column("name", sa.Text()),
        sa.Column("medication_id", sa.UUID()),
        sa.Column("metric_id", sa.UUID()),
        sa.Column("metric_group_id", sa.UUID()),
        sa.Column("amount", sa.Numeric()),
        sa.Column("unit", sa.Text()),
        sa.Column(
            "timing", postgresql.ARRAY(sa.Text()), server_default="{}", nullable=False
        ),
        sa.Column(
            "days_of_week",
            postgresql.ARRAY(sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("interval_days", sa.Integer(), server_default="1", nullable=False),
        sa.Column("since_last_min_days", sa.Integer()),
        sa.Column("since_last_max_days", sa.Integer()),
        sa.Column("from_start_days", sa.Integer()),
        sa.Column("from_start_window_days", sa.Integer()),
        sa.Column("rationale", sa.Text()),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        *_stamps(),
        _fk("recipe_id", "recipes", "CASCADE"),
        _fk("medication_id", "medications", "SET NULL"),
        _fk("metric_id", "metrics", "RESTRICT"),
        _fk("metric_group_id", "metric_groups", "RESTRICT"),
        sa.CheckConstraint(
            "CASE WHEN kind = 'measurement' "
            "THEN num_nonnulls(metric_id, metric_group_id) = 1 "
            "ELSE metric_id IS NULL AND metric_group_id IS NULL END",
            name="ck_recipe_practices_measurement_reads_one",
        ),
        schema=S,
    )
    op.create_table(
        "recipe_tasks",
        sa.Column("recipe_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("not_before_day", sa.Integer()),
        sa.Column("due_day", sa.Integer()),
        sa.Column("position", sa.Float(), server_default=sa.text("0"), nullable=False),
        *_stamps(),
        _fk("recipe_id", "recipes", "CASCADE"),
        sa.CheckConstraint(
            "not_before_day IS NULL OR due_day IS NULL OR due_day >= not_before_day",
            name="ck_recipe_tasks_window_ordered",
        ),
        schema=S,
    )
    op.create_table(
        "recipe_aims",
        sa.Column("recipe_id", sa.UUID(), nullable=False),
        sa.Column("metric_id", sa.UUID(), nullable=False),
        sa.Column("target_min", sa.Float()),
        sa.Column("target_max", sa.Float()),
        *_stamps(),
        _fk("recipe_id", "recipes", "CASCADE"),
        _fk("metric_id", "metrics", "CASCADE"),
        schema=S,
    )
    for t in ("recipe_practices", "recipe_tasks", "recipe_aims"):
        op.create_index(f"ix_wild_life_{t}_recipe_id", t, ["recipe_id"], schema=S)

    op.create_table(
        "protocol_objectives",
        sa.Column("protocol_id", sa.UUID(), nullable=False),
        sa.Column("outcome_id", sa.UUID(), nullable=False),
        *_stamps(),
        _fk("protocol_id", "protocols", "CASCADE"),
        _fk("outcome_id", "outcomes", "CASCADE"),
        sa.UniqueConstraint("protocol_id", "outcome_id", name="uq_protocol_objective"),
        schema=S,
    )
    op.create_index(
        "ix_protocol_objectives_outcome",
        "protocol_objectives",
        ["outcome_id"],
        schema=S,
    )

    for table, col, ref, ondelete in (
        ("protocols", "recipe_id", "recipes", "SET NULL"),
        ("routines", "replaces_id", "routines", "SET NULL"),
        ("tasks", "protocol_id", "protocols", "SET NULL"),
    ):
        op.add_column(table, sa.Column(col, sa.UUID()), schema=S)
        op.create_index(f"ix_wild_life_{table}_{col}", table, [col], schema=S)
        op.create_foreign_key(
            f"{table}_{col}_fkey",
            table,
            ref,
            [col],
            ["id"],
            source_schema=S,
            referent_schema=S,
            ondelete=ondelete,
        )

    # The free-text cadence that still says something is kept, in words.
    op.get_bind().exec_driver_sql(
        f"UPDATE {S}.routines SET rationale = "
        "concat_ws(E'\\n', nullif(rationale, ''), 'How often, as first written: ' || frequency) "
        "WHERE nullif(trim(frequency), '') IS NOT NULL"
    )
    for col in ("frequency", "preferred_days", "preferred_time", "tracking_method"):
        op.drop_column("routines", col, schema=S)
    op.drop_column("protocols", "duration", schema=S)
    op.drop_column("protocols", "category", schema=S)


def downgrade() -> None:
    n = (
        op.get_bind()
        .exec_driver_sql(
            f"SELECT (SELECT count(*) FROM {S}.recipes)"
            f" + (SELECT count(*) FROM {S}.protocol_objectives)"
            f" + (SELECT count(*) FROM {S}.routines WHERE replaces_id IS NOT NULL)"
            f" + (SELECT count(*) FROM {S}.tasks WHERE protocol_id IS NOT NULL)"
            f" + (SELECT count(*) FROM {S}.intention_moments"
            "     WHERE intention_type = 'protocol')"
        )
        .scalar()
    )
    if n:
        raise RuntimeError(
            f"{n} rows say what only courses can say; they would be lost"
        )
    op.add_column("protocols", sa.Column("category", sa.Text()), schema=S)
    op.add_column("protocols", sa.Column("duration", sa.Text()), schema=S)
    op.add_column("routines", sa.Column("tracking_method", sa.Text()), schema=S)
    op.add_column("routines", sa.Column("preferred_time", sa.Text()), schema=S)
    op.add_column(
        "routines",
        sa.Column(
            "preferred_days",
            postgresql.ARRAY(sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        schema=S,
    )
    op.add_column("routines", sa.Column("frequency", sa.Text()), schema=S)
    for table, col in (
        ("tasks", "protocol_id"),
        ("routines", "replaces_id"),
        ("protocols", "recipe_id"),
    ):
        op.drop_constraint(f"{table}_{col}_fkey", table, schema=S)
        op.drop_index(f"ix_wild_life_{table}_{col}", table, schema=S)
        op.drop_column(table, col, schema=S)
    op.drop_table("protocol_objectives", schema=S)
    for t in ("recipe_aims", "recipe_tasks", "recipe_practices", "recipes"):
        op.drop_table(t, schema=S)
