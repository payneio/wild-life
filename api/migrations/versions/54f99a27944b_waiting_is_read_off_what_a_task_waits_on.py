"""waiting is read off what a task waits on

"Waiting on something" was said five ways — the `waiting` status,
`blocked_by_task_id`, free-text `waiting_on`, a `dependencies` table nothing
read, and docket — and the next action read two of them (S45, 2026-10-01). It is
now one edge and one reading: a task depends on another task, or waits on a
person's answer while an offer to them is open, and `Task.unavailable_because`
reads that together with `not_before` and who is holding it.

On 2026-10-02 no task was `waiting` and none had `blocked_by_task_id` or
`waiting_on` set, so this carries nothing in practice; it is written to carry
them anyway, so running it later loses nothing:

- `blocked_by_task_id` becomes a task → task dependency;
- `waiting_on` text becomes an observation on the task, since prose is what it
  was;
- a `waiting` task becomes `planned` — the wait, where there was one, is now the
  edge above.

Revision ID: 54f99a27944b
Revises: 714697f10390
Create Date: 2026-10-02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "54f99a27944b"
down_revision: str | None = "714697f10390"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    op.execute(f"""
        INSERT INTO {S}.dependencies (dependent_type, dependent_id, blocker_type, blocker_id)
        SELECT 'task', id, 'task', blocked_by_task_id
          FROM {S}.tasks WHERE blocked_by_task_id IS NOT NULL
        ON CONFLICT ON CONSTRAINT uq_dependencies_edge DO NOTHING
    """)
    op.execute(f"""
        WITH made AS (
            INSERT INTO {S}.moments (kind, source, body, started_at, all_day, title)
            SELECT 'observation', 'imported', 'Waiting on: ' || waiting_on, now(), false,
                   'task-waiting-on:' || id
              FROM {S}.tasks WHERE coalesce(waiting_on, '') <> ''
            RETURNING id, title
        )
        INSERT INTO {S}.moment_links (moment_id, role, entity_type, entity_id)
        SELECT made.id, 'subject', 'task', substr(made.title, 17)::uuid FROM made
    """)
    op.execute(
        f"UPDATE {S}.moments SET title = NULL WHERE title LIKE 'task-waiting-on%'"
    )
    op.execute(f"UPDATE {S}.tasks SET status = 'planned' WHERE status = 'waiting'")
    op.drop_column("tasks", "blocked_by_task_id", schema=S)
    op.drop_column("tasks", "waiting_on", schema=S)


def downgrade() -> None:
    op.add_column("tasks", sa.Column("waiting_on", sa.Text(), nullable=True), schema=S)
    op.add_column(
        "tasks",
        sa.Column(
            "blocked_by_task_id",
            sa.UUID(),
            sa.ForeignKey(f"{S}.tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        schema=S,
    )
