"""tasks.plan: how you mean to do it, beside what (description)

How it actually went is not a column: it is the words of the completion act
(`api/docs/domain.md` → Task; S56).

Revision ID: dcd8fa461332
Revises: 23c9b593f60d
Create Date: 2026-10-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "dcd8fa461332"
down_revision: str | None = "23c9b593f60d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("plan", sa.Text()), schema="wild_life")


def downgrade() -> None:
    n = (
        op.get_bind()
        .exec_driver_sql("SELECT count(*) FROM wild_life.tasks WHERE plan IS NOT NULL")
        .scalar()
    )
    if n:
        raise RuntimeError(f"{n} tasks have a plan; fold them into descriptions first")
    op.drop_column("tasks", "plan", schema="wild_life")
