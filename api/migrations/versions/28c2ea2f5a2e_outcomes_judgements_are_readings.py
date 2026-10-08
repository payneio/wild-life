"""outcomes: judgements are readings

An outcome's truth had two writers: its metric's verdict, computed, and a
judgement — holds, doesn't, can't tell — recorded beside it, which on a measured
outcome could disagree with the number. A judgement you would make is a reading
too: a self-rating metric (1–10, with a threshold on the outcome) carries it,
with a trend the three answers never had. "Can't tell" goes with it (Paul,
2026-10-07). An outcome with no metric is inert (S19).

No judgement was ever recorded; the table is dropped empty, and this refuses to
run if that has changed.

Revision ID: 28c2ea2f5a2e
Revises: fc515e3afc15
Create Date: 2026-10-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "28c2ea2f5a2e"
down_revision: str | None = "fc515e3afc15"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    left = (
        op.get_bind()
        .exec_driver_sql("SELECT count(*) FROM wild_life.outcome_evaluations")
        .scalar()
    )
    if left:
        raise RuntimeError(
            f"{left} judgements exist; carry them into metric readings first"
        )
    op.drop_table("outcome_evaluations", schema="wild_life")


def downgrade() -> None:
    op.create_table(
        "outcome_evaluations",
        sa.Column(
            "id",
            sa.UUID(),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "outcome_id",
            sa.UUID(),
            sa.ForeignKey("wild_life.outcomes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("holds", sa.Boolean(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()")
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()")
        ),
        schema="wild_life",
    )
    op.create_index(
        "ix_outcome_evaluations_outcome",
        "outcome_evaluations",
        ["outcome_id", "evaluated_at"],
        schema="wild_life",
    )
