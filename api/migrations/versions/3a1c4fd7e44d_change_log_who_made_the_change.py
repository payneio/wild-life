"""change_log: who made the change

The credential acting through the request, so the history can tell the
principal's acts from a deputy's or an agent's (S41, S59). Null for the
principal's own credential and for rows written before this. Existing rows are
not backfilled: who made them was never recorded.

Revision ID: 3a1c4fd7e44d
Revises: 519267441280
Create Date: 2026-12-04 11:22:47.218208
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "3a1c4fd7e44d"
down_revision: str | None = "519267441280"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "change_log",
        sa.Column("actor_token_id", sa.UUID(), nullable=True),
        schema="wild_life",
    )
    op.create_foreign_key(
        "change_log_actor_token_id_fkey",
        "change_log",
        "api_tokens",
        ["actor_token_id"],
        ["id"],
        source_schema="wild_life",
        referent_schema="wild_life",
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "change_log_actor_token_id_fkey",
        "change_log",
        schema="wild_life",
        type_="foreignkey",
    )
    op.drop_column("change_log", "actor_token_id", schema="wild_life")
