"""retire requests, commitments, delegations, assignee_id and claiming

Four tables held four partial and mutually inconsistent versions of one loop.
What is owed between parties now lives in docket, which one loop describes --
see /data/repos/docket/docs/assignment.md.

Nothing is lost that was ever written. `commitments` and `delegations` had no
rows at all. The seven `requests` were migrated first: the three closed ones
became `exchange` moments on the timeline, which is where a record of what was
asked belongs, and the one live question was re-asked in docket by the agent
that had it, over its own socket.

`assignee_id` named the same person as `responsible_id` on all 446 rows and was
never written apart from it. Claiming was a lock for agents racing a shared
queue; an agent is now offered work and accepts it, which is the same exclusion
expressed as agreement.

Deliberately narrow: autogenerate also offered a dozen unrelated index renames
and NOT NULL tightenings that predate this change. Carrying them here would mean
a migration named for one thing quietly doing another.

Revision ID: 69fc9c259609
Revises: 074048f3e829
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "69fc9c259609"
down_revision: str | None = "074048f3e829"
branch_labels = None
depends_on = None

SCHEMA = "wild_life"


def upgrade() -> None:
    op.drop_table("requests", schema=SCHEMA)
    op.drop_table("commitments", schema=SCHEMA)
    op.drop_table("delegations", schema=SCHEMA)
    op.drop_column("tasks", "assignee_id", schema=SCHEMA)
    op.drop_column("tasks", "claimed_by_id", schema=SCHEMA)
    op.drop_column("tasks", "claimed_at", schema=SCHEMA)


def downgrade() -> None:
    # The columns come back empty. The three tables do not come back at all:
    # their contents are moments and docket entries now, and re-creating shells
    # would assert that the data is here when it is somewhere better.
    op.add_column(
        "tasks", sa.Column("assignee_id", sa.UUID(), nullable=True), schema=SCHEMA
    )
    op.add_column(
        "tasks", sa.Column("claimed_by_id", sa.UUID(), nullable=True), schema=SCHEMA
    )
    op.add_column(
        "tasks",
        sa.Column("claimed_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
        schema=SCHEMA,
    )
