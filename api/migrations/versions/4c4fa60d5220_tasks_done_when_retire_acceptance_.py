"""tasks.done_when: what the result is checked against; retire acceptance_required

`done_when` is a request's conditions of satisfaction, apart from the
description (what) and the plan (how) — `api/docs/domain.md` → Task; S57.
`acceptance_required` was a flag nothing read and no row ever set.

Revision ID: 4c4fa60d5220
Revises: dcd8fa461332
Create Date: 2026-10-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4c4fa60d5220"
down_revision: str | None = "dcd8fa461332"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _count(where: str) -> int:
    return (
        op.get_bind()
        .exec_driver_sql(f"SELECT count(*) FROM wild_life.tasks WHERE {where}")
        .scalar()
    )


def upgrade() -> None:
    n = _count("acceptance_required")
    if n:
        raise RuntimeError(f"{n} tasks require acceptance; say what that meant first")
    op.drop_column("tasks", "acceptance_required", schema="wild_life")
    op.add_column("tasks", sa.Column("done_when", sa.Text()), schema="wild_life")


def downgrade() -> None:
    n = _count("done_when IS NOT NULL")
    if n:
        raise RuntimeError(
            f"{n} tasks say when they are done; fold them into descriptions first"
        )
    op.drop_column("tasks", "done_when", schema="wild_life")
    op.add_column(
        "tasks",
        sa.Column(
            "acceptance_required",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        schema="wild_life",
    )
