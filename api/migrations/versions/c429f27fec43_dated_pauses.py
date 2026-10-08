"""dated pauses: a span on an effort, a protocol or a routine

A pause was state in three places — `protocols.paused`, a routine's status, an
effort's status — so pausing now rewrote every week before it. It becomes one
table of dated spans, and the three state writers retire. Anything paused at
upgrade becomes a span open from the day it was last touched; there was none.

`effort_subtree` learns the same thing: when it prunes (the next-action
reading), an effort paused today is pruned with its subtree, as one in a
dormant status already was.

Revision ID: c429f27fec43
Revises: d57b64d64daa
Create Date: 2026-10-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c429f27fec43"
down_revision: str | None = "d57b64d64daa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def _subtree(pause_pruned: bool) -> str:
    paused = (
        f"""
           AND (cardinality(prune) = 0 OR NOT EXISTS (
                SELECT 1 FROM {S}.pauses p
                 WHERE p.effort_id = c.id
                   AND p.starts_on <= current_date
                   AND (p.ends_on IS NULL OR p.ends_on >= current_date)))"""
        if pause_pruned
        else ""
    )
    return f"""
CREATE OR REPLACE FUNCTION {S}.effort_subtree(root uuid, prune text[] DEFAULT '{{}}')
RETURNS TABLE (id uuid, path double precision[])
LANGUAGE sql STABLE AS $$
    WITH RECURSIVE t(id, path) AS (
        SELECT e.id, ARRAY[]::double precision[]
          FROM {S}.efforts e
         WHERE e.id = root
        UNION ALL
        SELECT c.id, t.path || c.position
          FROM {S}.efforts c
          JOIN t ON c.parent_id = t.id
         WHERE NOT (c.status = ANY (prune)){paused}
    ) CYCLE id SET is_cycle USING seen
    SELECT t.id, t.path FROM t WHERE NOT t.is_cycle
$$;
"""


def upgrade() -> None:
    op.create_table(
        "pauses",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("effort_id", sa.UUID()),
        sa.Column("protocol_id", sa.UUID()),
        sa.Column("routine_id", sa.UUID()),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date()),
        sa.Column("reason", sa.Text()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["effort_id"], [f"{S}.efforts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["protocol_id"], [f"{S}.protocols.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["routine_id"], [f"{S}.routines.id"], ondelete="CASCADE"
        ),
        sa.CheckConstraint(
            "num_nonnulls(effort_id, protocol_id, routine_id) = 1",
            name="ck_pauses_one_scope",
        ),
        sa.CheckConstraint(
            "ends_on IS NULL OR ends_on >= starts_on", name="ck_pauses_ordered"
        ),
        schema=S,
    )
    for c in ("effort_id", "protocol_id", "routine_id"):
        op.create_index(f"ix_wild_life_pauses_{c}", "pauses", [c], schema=S)

    bind = op.get_bind()
    bind.exec_driver_sql(
        f"""
        INSERT INTO {S}.pauses (id, protocol_id, starts_on, reason)
        SELECT gen_random_uuid(), id, updated_at::date, 'paused before pauses were dated'
          FROM {S}.protocols WHERE paused
        """
    )
    for table, column in (("routines", "routine_id"), ("efforts", "effort_id")):
        bind.exec_driver_sql(
            f"""
            INSERT INTO {S}.pauses (id, {column}, starts_on, reason)
            SELECT gen_random_uuid(), id, updated_at::date,
                   'paused before pauses were dated'
              FROM {S}.{table} WHERE status = 'paused'
            """
        )
        bind.exec_driver_sql(
            f"UPDATE {S}.{table} SET status = 'active' WHERE status = 'paused'"
        )
    op.drop_column("protocols", "paused", schema=S)
    bind.exec_driver_sql(_subtree(pause_pruned=True))


def downgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(_subtree(pause_pruned=False))
    op.add_column(
        "protocols",
        sa.Column("paused", sa.Boolean(), server_default="false", nullable=False),
        schema=S,
    )
    # What is paused today goes back to being state; past spans have nowhere to go.
    current = "p.starts_on <= current_date AND (p.ends_on IS NULL OR p.ends_on >= current_date)"
    bind.exec_driver_sql(
        f"UPDATE {S}.protocols SET paused = true FROM {S}.pauses p "
        f"WHERE p.protocol_id = protocols.id AND {current}"
    )
    for table, column in (("routines", "routine_id"), ("efforts", "effort_id")):
        bind.exec_driver_sql(
            f"UPDATE {S}.{table} SET status = 'paused' FROM {S}.pauses p "
            f"WHERE p.{column} = {table}.id AND {current}"
        )
    op.drop_table("pauses", schema=S)
