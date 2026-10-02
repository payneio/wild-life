"""an effort finishes by its outcomes

`efforts.target_date` restated a target outcome's `by_when`: the window of a
commitment belongs to the intention (domain.md → Intention), and an effort is
attention. Whether an effort can finish is now read off what it serves — a
target outcome is achieved once and stays achieved; a standard is never done —
and its status says only what is expected of you now.

One row carried a value: Lakehouse, completed, 2026-07-24. It is dropped with
the column; the pre-migration dump in ~/wild-life-backups holds it.

Revision ID: 155d1bcdf234
Revises: 335657367470
Create Date: 2026-10-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "155d1bcdf234"
down_revision: str | None = "335657367470"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("efforts", "target_date", schema="wild_life")


def downgrade() -> None:
    op.add_column(
        "efforts",
        sa.Column("target_date", sa.Date(), nullable=True),
        schema="wild_life",
    )
