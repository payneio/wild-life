"""moment_moves: which move an exchange made

The move lived only in the title ("Offer — …"), so nothing could read where
the conversation about a task stood. Backfilled from the moments the
assignment endpoint wrote, whose source_ref names them; the older "Asked —"
moments came from the retired requests model and are not moves.

Revision ID: 519267441280
Revises: 83a0f9a038c1
Create Date: 2026-12-03 14:29:48.128896
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "519267441280"
down_revision: str | None = "83a0f9a038c1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "moment_moves",
        sa.Column("link_id", sa.UUID(), nullable=False),
        sa.Column("move", sa.Text(), nullable=False),
        sa.Column("docket_move_id", sa.UUID(), nullable=True),
        sa.CheckConstraint(
            "move IN ('offer', 'counter', 'accept', 'decline', 'withdraw', "
            "'deliver', 'settle', 'return', 'redirect')",
            name="ck_moment_moves_move",
        ),
        sa.ForeignKeyConstraint(
            ["link_id"], ["wild_life.moment_links.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("link_id"),
        schema="wild_life",
    )
    op.create_index(
        "uq_moment_moves_docket_move",
        "moment_moves",
        ["docket_move_id"],
        unique=True,
        schema="wild_life",
    )
    op.execute(
        """
        INSERT INTO wild_life.moment_moves (link_id, move)
        SELECT l.id, lower(split_part(m.title, ' — ', 1))
        FROM wild_life.moments m
        JOIN wild_life.moment_links l
          ON l.moment_id = m.id AND l.role = 'subject' AND l.entity_type = 'task'
        WHERE m.kind = 'exchange'
          AND split_part(m.source_ref, ':', 1) = 'task'
          AND split_part(m.source_ref, ':', 3) = 'assignment'
          AND lower(split_part(m.title, ' — ', 1)) IN (
            'offer', 'counter', 'accept', 'decline', 'withdraw',
            'deliver', 'settle', 'return', 'redirect'
          )
        """
    )


def downgrade() -> None:
    op.drop_index(
        "uq_moment_moves_docket_move", table_name="moment_moves", schema="wild_life"
    )
    op.drop_table("moment_moves", schema="wild_life")
