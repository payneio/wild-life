"""change_log notifies on the channel the stream listens on

The rename to Wild Life (f52d378) changed the live channel to
``wild_life_events`` in ``routers/stream.py`` and edited the channel inside the
already-applied trigger migration (a199c43d41cf) to match — which changed the
file and not the database. ``wild_life.notify_change()`` kept notifying on
``personal_api_events``, a channel nothing listens to, so from 2026-07-21 no
change reached any open tab: a renamed series kept its old title on the
calendar, and an occasion made on the calendar did not appear until a reload
(2026-10-28).

The channel is read from ``routers/stream.py`` rather than written here again,
so the function and the listener are one name. ``test_stream.py`` checks the
live function against it.

Revision ID: e5a1c7d3b9f2
Revises: 4c4fa60d5220
Create Date: 2026-10-28 15:30:00.000000
"""

from collections.abc import Sequence

from alembic import op

from wild_life.routers.stream import CHANNEL

revision: str = "e5a1c7d3b9f2"
down_revision: str | None = "4c4fa60d5220"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _function(channel: str) -> str:
    return f"""
        CREATE OR REPLACE FUNCTION wild_life.notify_change() RETURNS trigger AS $$
        BEGIN
          PERFORM pg_notify(
            '{channel}',
            json_build_object(
              'kind', 'change',
              'entity_type', NEW.entity_type,
              'entity_id', NEW.entity_id,
              'action', NEW.action
            )::text
          );
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """


def upgrade() -> None:
    op.execute(_function(CHANNEL))


def downgrade() -> None:
    op.execute(_function("personal_api_events"))
