"""project last activity is derived, not typed

`projects.last_activity_date` was a Date nobody wrote. Across all 35 rows: 19
null, 15 reading `2026-07-17` and 1 reading `2026-07-16` — a single import,
never touched again. `reviews.py` read it to decide staleness, so on 2026-08-25
`stale_projects` named all twelve active projects, four of whose tasks had moved
that morning.

Nothing is preserved onto the timeline the way `preserve_next_actions.py`
preserved the prose next actions, because there is nothing to preserve: two
distinct dates over sixteen rows, both the import's own, and the import date is
already recoverable from `projects.created_at`. The prose next actions were
authored sentences; these are not.

The reading it stood for now comes from what happened — the latest of a moment
whose subject is the project and a task in it changing — as a `column_property`
in `models.core`. The API shape does not move: `ProjectRead.last_activity_date`
is still a nullable date, and it merely stops being writable.

Revision ID: 3e43bfc91cc4
Revises: d38cc9f23d25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3e43bfc91cc4"
down_revision: str | None = "d38cc9f23d25"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "wild_life"


def upgrade() -> None:
    op.drop_column("projects", "last_activity_date", schema=SCHEMA)


def downgrade() -> None:
    # Comes back empty. The values it held were an import artefact and are not
    # reconstructible — nor worth reconstructing, which is the whole finding.
    op.add_column(
        "projects",
        sa.Column("last_activity_date", sa.Date(), nullable=True),
        schema=SCHEMA,
    )
