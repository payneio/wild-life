"""mailbox cursor: track IMAP sync position instead of flagging mail

Where the calendar-mail tick has read to, kept on our side of the IMAP boundary.
It replaces two mechanisms that stored that fact in Paul's actual mailbox: the
``\\Seen`` flag a bare RFC822 fetch sets as a side effect, and the
``WLCalIngested`` keyword the tick wrote back to every message it ingested.

Autogenerate also proposed ~90 lines of unrelated pre-existing drift (index
renames from a naming-convention change, NOT NULL backfills on other tables).
None of it belongs to this change, so none of it is here.

Revision ID: d38cc9f23d25
Revises: 69fc9c259609
Create Date: 2026-08-25 08:10:37.994883
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d38cc9f23d25"
down_revision: str | None = "69fc9c259609"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mailbox_cursors",
        sa.Column(
            "id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("mailbox", sa.Text(), nullable=False),
        sa.Column("uidvalidity", sa.BigInteger(), nullable=False),
        sa.Column("last_uid", sa.BigInteger(), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("mailbox", name="uq_mailbox_cursor"),
        schema="wild_life",
    )


def downgrade() -> None:
    op.drop_table("mailbox_cursors", schema="wild_life")
