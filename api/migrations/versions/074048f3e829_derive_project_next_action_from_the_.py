"""derive project next_action from the first available task

Drops `projects.next_action`. The next action is now computed per read as the
title of the first *available* task in the project — open, `not_before` arrived,
no unfinished blocker, ordered by `position` — see `models.core`.

The sixteen non-empty strings were carried onto their projects' timelines as
`observation` moments first (`scripts/preserve_next_actions.py`, source_ref
`project:<id>:next_action`), so this drops no text. `downgrade` restores the
column but not its contents: the moments are the copy that survives.

Revision ID: 074048f3e829
Revises: 842c6c86f239
Create Date: 2026-08-17 10:24:20.462486
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "074048f3e829"
down_revision: str | None = "842c6c86f239"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("projects", "next_action", schema="wild_life")


def downgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("next_action", sa.Text(), nullable=True),
        schema="wild_life",
    )
