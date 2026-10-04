"""not duplicates

A pair the duplicates finder proposed and you said is two real things. Without
it the same pair came back on every visit (S24). Autogenerate also reported
unrelated index and NOT NULL drift, left out on purpose.

Revision ID: ca8593bdffd8
Revises: 0c616cdbadeb
Create Date: 2026-10-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "ca8593bdffd8"
down_revision: str | None = "0c616cdbadeb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "not_duplicates",
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("a_id", sa.UUID(), nullable=False),
        sa.Column("b_id", sa.UUID(), nullable=False),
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
        sa.CheckConstraint("a_id < b_id", name="ck_not_duplicates_ordered"),
        sa.PrimaryKeyConstraint("entity_type", "a_id", "b_id"),
        schema="wild_life",
    )


def downgrade() -> None:
    op.drop_table("not_duplicates", schema="wild_life")
