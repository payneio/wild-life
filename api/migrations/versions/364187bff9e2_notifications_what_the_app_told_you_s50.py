"""notifications: what the app told you (S50)

Revision ID: 364187bff9e2
Revises: 3e43bfc91cc4
Create Date: 2026-09-22 18:47:59.916333

What the app told you, whether or not any device received it. Autogenerate also
reported unrelated drift (index renames, NOT NULL on intention/objective
timestamps, ix_tasks_scope); that is deliberately left out of this revision.
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "364187bff9e2"
down_revision: str | None = "3e43bfc91cc4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), server_default="", nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("tag", sa.Text(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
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
        schema="wild_life",
    )
    op.create_index(
        op.f("ix_wild_life_notifications_read_at"),
        "notifications",
        ["read_at"],
        unique=False,
        schema="wild_life",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_wild_life_notifications_read_at"),
        table_name="notifications",
        schema="wild_life",
    )
    op.drop_table("notifications", schema="wild_life")
