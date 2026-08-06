"""scheduled job ledger

One row per scheduled job, holding where it stands (S44). Not one row per run —
see `models/ops.ScheduledJob` for why.

Autogenerate also proposed a dozen index renames and NOT NULL tightenings on
`intention_moments`, `outcome_evaluations`, `task_objectives`, `routines`,
`rule_links`, `sent_invites`, `attendee_responses` and `tasks`. Every one is
pre-existing drift between the models and the live database, unrelated to this
change, and each carries its own risk — dropping `ix_tasks_scope` in particular
is a live index on a 480-row hot path. They are left alone deliberately: a
migration that also does nine other things cannot be reverted for one of them.

Revision ID: a02cf1c355b0
Revises: 5fd7c6cde694
Create Date: 2026-08-05 17:33:04.553224
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a02cf1c355b0"
down_revision: str | None = "5fd7c6cde694"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scheduled_jobs",
        sa.Column("job", sa.Text(), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_ok_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "consecutive_failures", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column("expect_within_seconds", sa.Integer(), nullable=True),
        sa.Column(
            "id",
            sa.UUID(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job", name="uq_scheduled_job"),
        schema="wild_life",
    )


def downgrade() -> None:
    op.drop_table("scheduled_jobs", schema="wild_life")
