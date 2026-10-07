"""moments: no link names a retired type

`requests` was dropped on 2026-08-20 and its links were not: one completion
moment, carried over from a request, kept a `subject` link to `request`. The API
cannot read a link to a type it no longer has, so every moment list that
included it — `GET /moments?kind=completion`, the timeline around 2026-07-19 —
answered 500. The moment happened and stays; the link names nothing and goes,
as the resources retirement did for its own (`0b4df920a61d`).

`tests/test_moment_invariants.py` now checks every linked type against
`EntityType`, so the next retirement that forgets its links fails a test rather
than a page.

Revision ID: 555851f97153
Revises: 41b6f5d9eda7
Create Date: 2026-10-07
"""

from collections.abc import Sequence

from alembic import op

revision: str = "555851f97153"
down_revision: str | None = "41b6f5d9eda7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.get_bind().exec_driver_sql(
        "DELETE FROM wild_life.moment_links WHERE entity_type = 'request'"
    )


def downgrade() -> None:
    # The request it named is gone; there is nothing for the link to point at.
    pass
