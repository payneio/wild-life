"""tasks: endings are acts

A task's ending was said three times — `status` (`completed`, `cancelled`),
`ending_cause`, and for completions a moment linked as `discharges` — and kept
in step by a function. It is now said once: a task is open until a moment ends
it, and the `intention_moments` role says what that act did (`discharges`,
`abandons`, `voids`). `Task.ending` reads it. See `api/docs/domain.md` ->
*Endings are acts*.

Every ended task gets exactly one ending edge: a completed one keeps the
completion it has, or gains its own; a cancelled one gains a withdrawal, dated
at the row's last change (the only time the row kept) and carrying its
`ending_note` as the withdrawal's words. A note on a completion lands on the
task's own completion moment. Anything this cannot carry over without loss
stops the migration instead.

Revision ID: 41b6f5d9eda7
Revises: a832edcd1cff
Create Date: 2026-10-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "41b6f5d9eda7"
down_revision: str | None = "a832edcd1cff"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"
ENDING = "('discharges', 'abandons', 'voids')"


def _sql(sql: str) -> None:
    # Driver-level, so `':completion'` in a literal is not read as a bind
    # parameter the way `op.execute` would read it.
    op.get_bind().exec_driver_sql(sql)


def _count(sql: str) -> int:
    return op.get_bind().exec_driver_sql(sql).scalar() or 0


def _refuse(n: int, what: str) -> None:
    if n:
        raise RuntimeError(f"{n} {what}; resolve before moving endings onto acts")


def _own(kind: str, where: str, started_at: str, body: str) -> None:
    """Give each task matching `where` its own `kind` moment, subject-linked."""
    _sql(f"""
        INSERT INTO {S}.moments (kind, started_at, title, body, source, source_ref)
        SELECT '{kind}', {started_at}, t.title, {body}, 'authored',
               'task:' || t.id || ':{kind}'
        FROM {S}.tasks t WHERE {where}
        ON CONFLICT (source_ref) DO NOTHING
    """)
    _sql(f"""
        INSERT INTO {S}.moment_links (moment_id, role, entity_type, entity_id)
        SELECT m.id, 'subject', 'task', t.id
        FROM {S}.tasks t
        JOIN {S}.moments m ON m.source_ref = 'task:' || t.id || ':{kind}'
        WHERE {where}
        ON CONFLICT DO NOTHING
    """)


def upgrade() -> None:
    has_ending = f"""EXISTS (SELECT 1 FROM {S}.intention_moments e
        WHERE e.intention_type = 'task' AND e.intention_id = t.id
          AND e.role IN {ENDING})"""

    # The old writer cleared the edge on reopen; an open task holding one would
    # be read as ended the moment this lands.
    _refuse(
        _count(f"""SELECT count(*) FROM {S}.tasks t
            WHERE t.status NOT IN ('completed', 'cancelled') AND {has_ending}"""),
        "open tasks carry an ending edge",
    )
    # Words written about an ending on a task that has not ended have nowhere to
    # go once the column does.
    _refuse(
        _count(f"""SELECT count(*) FROM {S}.tasks t
            WHERE t.status NOT IN ('completed', 'cancelled')
              AND coalesce(t.ending_note, '') <> ''"""),
        "open tasks carry an ending note",
    )

    # Completed without a discharge: its own completion, at its completion time.
    done_bare = f"t.status = 'completed' AND NOT {has_ending}"
    _own("completion", done_bare, "coalesce(t.completed_at, t.updated_at)", "''")
    _sql(f"""
        INSERT INTO {S}.intention_moments (intention_type, intention_id, moment_id, role)
        SELECT 'task', t.id, m.id, 'discharges'
        FROM {S}.tasks t
        JOIN {S}.moments m ON m.source_ref = 'task:' || t.id || ':completion'
        WHERE {done_bare}
    """)

    # Cancelled: a withdrawal, carrying the note as its words.
    gone_bare = f"t.status = 'cancelled' AND NOT {has_ending}"
    _own("withdrawal", gone_bare, "t.updated_at", "coalesce(t.ending_note, '')")
    _sql(f"""
        INSERT INTO {S}.intention_moments (intention_type, intention_id, moment_id, role)
        SELECT 'task', t.id, m.id,
               CASE t.ending_cause WHEN 'voided' THEN 'voids' ELSE 'abandons' END
        FROM {S}.tasks t
        JOIN {S}.moments m ON m.source_ref = 'task:' || t.id || ':withdrawal'
        WHERE {gone_bare}
    """)

    # A note on a completion goes onto the task's own completion moment.
    _sql(f"""
        UPDATE {S}.moments m SET body = t.ending_note
        FROM {S}.tasks t
        WHERE t.status = 'completed' AND coalesce(t.ending_note, '') <> ''
          AND m.source_ref = 'task:' || t.id || ':completion' AND m.body = ''
    """)
    _refuse(
        _count(f"""SELECT count(*) FROM {S}.tasks t
            WHERE t.status = 'completed' AND coalesce(t.ending_note, '') <> ''
              AND NOT EXISTS (SELECT 1 FROM {S}.moments m
                  WHERE m.source_ref = 'task:' || t.id || ':completion'
                    AND m.body = t.ending_note)"""),
        "completion notes found no completion moment to land on",
    )
    _refuse(
        _count(f"""SELECT count(*) FROM {S}.tasks t
            WHERE t.status IN ('completed', 'cancelled') AND NOT {has_ending}"""),
        "ended tasks still have no ending act",
    )

    # An ended task keeps an open status; which one it had last was not kept.
    _sql(
        f"UPDATE {S}.tasks SET status = 'planned' "
        "WHERE status IN ('completed', 'cancelled')"
    )
    op.drop_column("tasks", "completed_at", schema=S)
    op.drop_column("tasks", "ending_cause", schema=S)
    op.drop_column("tasks", "ending_note", schema=S)
    # One ending per intention — fails here, loudly, if any has two.
    op.create_index(
        "uq_intention_moments_ending",
        "intention_moments",
        ["intention_type", "intention_id"],
        unique=True,
        schema=S,
        postgresql_where=sa.text(f"role IN {ENDING}"),
    )


def downgrade() -> None:
    op.drop_index("uq_intention_moments_ending", "intention_moments", schema=S)
    op.add_column(
        "tasks", sa.Column("completed_at", sa.DateTime(timezone=True)), schema=S
    )
    op.add_column("tasks", sa.Column("ending_cause", sa.Text()), schema=S)
    op.add_column("tasks", sa.Column("ending_note", sa.Text()), schema=S)
    _sql(f"""
        UPDATE {S}.tasks t SET
            status = CASE e.role WHEN 'discharges' THEN 'completed' ELSE 'cancelled' END,
            completed_at = CASE e.role WHEN 'discharges' THEN m.started_at END,
            ending_cause = CASE e.role WHEN 'discharges' THEN 'discharged'
                                       WHEN 'abandons' THEN 'abandoned'
                                       ELSE 'voided' END,
            -- Only the task's own act's words; an errand's prose was never a note.
            ending_note = CASE WHEN left(m.source_ref, 5) = 'task:' THEN nullif(m.body, '') END
        FROM {S}.intention_moments e
        JOIN {S}.moments m ON m.id = e.moment_id
        WHERE e.intention_type = 'task' AND e.intention_id = t.id
          AND e.role IN {ENDING}
    """)
