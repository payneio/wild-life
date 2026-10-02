"""imported all-day series are all-day

Ten occasion series came from all-day calendar events — nine birthdays and a
five-day lease signing — and the conversion to rules kept the instant they were stored
at (07:00 or 08:00 UTC, midnight Pacific) as a time of day, with no zone. So
each birthday was a 07:00 meeting, and nothing could make it all-day: a rule
could not say "on the day" at all (found 2026-10-02 on Melissa's birthday).

A rule with no time of day now projects all-day occurrences (`rules.project`).
These rules become that: no timing, no duration, and the zone the other
occasion series use, so the day is the day where you live rather than in UTC.
Only rules whose source event says `all_day` are touched, and a duration of 23
to 25 hours counts as a day: the lease signing began on 2025-11-02, the day the
clocks went back, so its imported day was 25 hours long.

Revision ID: 0c616cdbadeb
Revises: 54f99a27944b
Create Date: 2026-10-02
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0c616cdbadeb"
down_revision: str | None = "54f99a27944b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    op.execute(f"""
        UPDATE {S}.routines r
           SET timing = '{{}}',
               expected_minutes = NULL,
               timezone = (
                   SELECT timezone FROM {S}.routines
                    WHERE kind = 'occasion' AND timezone IS NOT NULL
                    GROUP BY timezone ORDER BY count(*) DESC LIMIT 1
               )
         WHERE r.kind = 'occasion'
           AND r.timezone IS NULL
           AND cardinality(r.timing) = 1
           -- A day is 23 to 25 hours long across a daylight-saving change.
           AND (r.expected_minutes IS NULL OR r.expected_minutes BETWEEN 1380 AND 1500)
           AND EXISTS (
               SELECT 1 FROM {S}.moments m
                WHERE m.rule_id = r.id AND m.occurrence_at IS NULL AND m.all_day
           )
    """)


def downgrade() -> None:
    """Not restored: which instant each rule carried is in the source event, and
    the pre-migration dump in ~/wild-life-backups holds the rows as they were."""
