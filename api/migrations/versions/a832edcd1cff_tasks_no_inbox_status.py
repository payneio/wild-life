"""tasks: no inbox status

`inbox` recorded only which create box a task came from: the board drew it in
To do beside `planned`, the lifecycle put both in backlog, and nothing filtered
or counted it. Every inbox task becomes `planned`, and so does the default.

Revision ID: a832edcd1cff
Revises: 0b4df920a61d
Create Date: 2026-10-07 13:36:56.042132
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a832edcd1cff"
down_revision: str | None = "0b4df920a61d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("UPDATE wild_life.tasks SET status = 'planned' WHERE status = 'inbox'")
    op.alter_column("tasks", "status", server_default="planned", schema="wild_life")


def downgrade() -> None:
    # Which tasks were inbox is not recoverable, and did not mean anything; the
    # default is.
    op.alter_column("tasks", "status", server_default="inbox", schema="wild_life")
