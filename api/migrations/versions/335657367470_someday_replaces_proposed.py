"""someday replaces proposed

`proposed` was every new effort's status and meant two things the readings
disagreed about: a parent's next action counted a proposed child as live, and
the stall check ignored it as not expecting work. Fifteen efforts sat there,
twelve with nothing to pick up, reported by nothing.

It becomes `someday` — GTD's Someday/Maybe, not committed to, pruned from every
reading of what you could do now — and new efforts are born `active`. The rows
that held it become `active` (Paul, 2026-10-02): they were made because he had
decided to, and putting one back in someday is a choice made about it, not a
default. Expect the newly active ones with no task to report as stalled; that
is the reading being right.

Revision ID: 335657367470
Revises: 6fe5bd4cdca7
Create Date: 2026-10-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "335657367470"
down_revision: str | None = "6fe5bd4cdca7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    op.execute(f"UPDATE {S}.efforts SET status = 'active' WHERE status = 'proposed'")
    op.alter_column(
        "efforts", "status", server_default=sa.text("'active'::text"), schema=S
    )


def downgrade() -> None:
    """`someday` reads back as `proposed`; which rows were proposed before the
    upgrade is not recoverable, since they were all made active."""
    op.execute(f"UPDATE {S}.efforts SET status = 'proposed' WHERE status = 'someday'")
    op.alter_column(
        "efforts", "status", server_default=sa.text("'proposed'::text"), schema=S
    )
