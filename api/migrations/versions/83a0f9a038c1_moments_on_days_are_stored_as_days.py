"""moments on days are stored as days

A day-precision moment was a ``timestamptz`` with an ``all_day`` flag, and four
writers chose four instants for "the 5th": midnight UTC (invitations, an early
import), local midnight (the calendar, the ICS importer), noon UTC
(``record_moments.instant``) and local noon (the composer, once). Every reader
converted the instant through its own zone, so the day it meant depended on who
read it: Julefest, Saturday 5 December by invitation, was drawn on the Friday
and labelled "Fri – Sat", and every birthday synced from Google sat a day early
(2026-11-22).

Now a moment is at an instant (``started_at``/``ended_at``) or on days
(``start_day``/``end_day``, the end exclusive as iCalendar's DTEND is), never
both, and ``all_day`` is read off which. One day has one encoding — no end — so
a stored end covers two days or more. See ``wild_life/days.py``.

**Recovering the day.** Every stored hour on an ``all_day`` row falls on the
intended date *in UTC*: midnight UTC means its UTC date by construction, and
every other writer was in Pacific time writing at local midnight or later
(07:00–22:26 UTC), where the UTC and local dates agree. Only an hour from 01 to
06 UTC would be ambiguous, and the upgrade refuses to run on one rather than
guess. An end that is not a midnight (one hand-edited event, ending 09:49)
covers the day it falls in.

Pause moments were day spans written as noon instants without the flag; they
become day spans too, re-read from ``pauses`` (``ends_on`` is inclusive there).
So do doses checked off for a past day with no time given, which were stamped
at that day's noon UTC: the instance keeps its day and loses the invented time.

Revision ID: 83a0f9a038c1
Revises: e5a1c7d3b9f2
Create Date: 2026-11-22 08:31:37.413274
"""

import re
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa
from alembic import op

revision: str = "83a0f9a038c1"
down_revision: str | None = "e5a1c7d3b9f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

S = "wild_life"


def upgrade() -> None:
    op.add_column("moments", sa.Column("start_day", sa.Date()), schema=S)
    op.add_column("moments", sa.Column("end_day", sa.Date()), schema=S)
    op.add_column("moments", sa.Column("occurrence_day", sa.Date()), schema=S)

    bind = op.get_bind()
    odd = bind.exec_driver_sql(
        f"""
        SELECT count(*) FROM {S}.moments
        WHERE all_day AND (
          extract(hour FROM started_at AT TIME ZONE 'UTC') BETWEEN 1 AND 6
          OR extract(hour FROM ended_at AT TIME ZONE 'UTC') BETWEEN 1 AND 6
        )
        """
    ).scalar_one()
    if odd:
        raise RuntimeError(
            f"{odd} all-day moments carry an hour this migration cannot read a day from"
        )

    # All-day moments: the UTC date of each instant is the intended day. An
    # end that is not a midnight covers the day it falls in, so the exclusive
    # end is the day after.
    bind.exec_driver_sql(
        f"""
        WITH d AS (
          SELECT id,
            (started_at AT TIME ZONE 'UTC')::date AS s,
            (ended_at AT TIME ZONE 'UTC')::date
              + CASE WHEN extract(hour FROM ended_at AT TIME ZONE 'UTC')
                          NOT IN (0, 7, 8)
                     THEN 1 ELSE 0 END AS e
          FROM {S}.moments WHERE all_day AND started_at IS NOT NULL
        )
        UPDATE {S}.moments m SET
          start_day = d.s,
          end_day = CASE WHEN d.e >= d.s + 2 THEN d.e END,
          occurrence_day = (occurrence_at AT TIME ZONE 'UTC')::date,
          occurrence_at = NULL,
          started_at = NULL,
          ended_at = NULL
        FROM d WHERE m.id = d.id
        """
    )
    # Pauses: re-read from the span they record, whose end is inclusive.
    bind.exec_driver_sql(
        f"""
        UPDATE {S}.moments m SET
          start_day = p.starts_on,
          end_day = CASE WHEN p.ends_on > p.starts_on THEN p.ends_on + 1 END,
          started_at = NULL,
          ended_at = NULL
        FROM {S}.pauses p
        WHERE m.source_ref = 'pause:' || p.id::text
        """
    )

    # Check-offs for a day already gone, given no time, were stamped at that
    # day's noon UTC and their doses written at it — 4am, read in Pacific. The
    # day was already on the row (`scheduled_date`); the time was invented.
    # A check-off at exactly noon UTC to the microsecond, on its own scheduled
    # day, was written by that rule and no clock.
    bind.exec_driver_sql(
        f"""
        WITH noon AS (
          UPDATE {S}.routine_instances SET completed_at = NULL
          WHERE status = 'done'
            AND completed_at = (scheduled_date + time '12:00') AT TIME ZONE 'UTC'
          RETURNING id, scheduled_date
        )
        UPDATE {S}.moments m SET
          start_day = noon.scheduled_date, started_at = NULL, ended_at = NULL
        FROM noon WHERE m.source_ref = 'routine_instance:' || noon.id::text
        """
    )
    _resign_day_invites(bind)

    op.create_check_constraint(
        "ck_moments_one_precision",
        "moments",
        "started_at IS NULL OR start_day IS NULL",
        schema=S,
    )
    op.create_check_constraint(
        "ck_moments_instant_end",
        "moments",
        "ended_at IS NULL OR started_at IS NOT NULL",
        schema=S,
    )
    op.create_check_constraint(
        "ck_moments_day_end",
        "moments",
        "end_day IS NULL OR (start_day IS NOT NULL AND end_day >= start_day + 2)",
        schema=S,
    )
    op.create_check_constraint(
        "ck_moments_one_slot",
        "moments",
        "occurrence_at IS NULL OR occurrence_day IS NULL",
        schema=S,
    )
    op.create_index(
        "uq_moments_rule_occurrence_day",
        "moments",
        ["rule_id", "occurrence_day"],
        unique=True,
        schema=S,
    )
    op.drop_column("moments", "all_day", schema=S)


# An invitation's signature is the snapshot of what was last sent, and a stored
# one that stops matching resends to every guest (`calendar_mail._signature`).
# A day moment's signature held its start and end as instants; the same days now
# print as dates. The snapshot is rewritten in the new form — not recomputed from
# the moment, which would swallow a resend that was legitimately pending.
_SIGNED = re.compile(
    r"^(?P<title>.*)\|(?P<start>[^|]*)\|(?P<end>[^|]*)\|(?P<loc>[^|]*)\|1\|(?P<rec>[^|]*)$"
)


def _resign_day_invites(bind: sa.engine.Connection) -> None:
    rows = bind.exec_driver_sql(
        f"""
        SELECT c.moment_id, c.invite_signature FROM {S}.calendar_records c
        JOIN {S}.moments m ON m.id = c.moment_id
        WHERE m.start_day IS NOT NULL AND c.invite_signature IS NOT NULL
        """
    ).all()
    for moment_id, signature in rows:
        m = _SIGNED.match(signature)
        if m is None:
            continue
        start = datetime.fromisoformat(m["start"]).astimezone(UTC)
        start_day = start.date()
        end_day = None
        if m["end"]:
            end = datetime.fromisoformat(m["end"]).astimezone(UTC)
            end_day = end.date() + timedelta(days=0 if end.hour in (0, 7, 8) else 1)
            if end_day < start_day + timedelta(days=2):
                end_day = None
        resigned = "|".join(
            [
                m["title"],
                start_day.isoformat(),
                end_day.isoformat() if end_day else "",
                m["loc"],
                "1",
                m["rec"],
            ]
        )
        bind.execute(
            sa.text(
                f"UPDATE {S}.calendar_records SET invite_signature = :sig"
                " WHERE moment_id = :id"
            ),
            {"sig": resigned, "id": moment_id},
        )


def downgrade() -> None:
    op.add_column(
        "moments",
        sa.Column("all_day", sa.Boolean(), server_default="false", nullable=False),
        schema=S,
    )
    op.drop_index("uq_moments_rule_occurrence_day", table_name="moments", schema=S)
    for name in (
        "ck_moments_one_slot",
        "ck_moments_day_end",
        "ck_moments_instant_end",
        "ck_moments_one_precision",
    ):
        op.drop_constraint(name, "moments", schema=S, type_="check")
    # Back to the noon-UTC instants the previous code expected. A pause's end
    # was its inclusive last day; an open pause comes back ending on its first,
    # which the pause row itself still corrects on its next write.
    op.get_bind().exec_driver_sql(
        f"""
        UPDATE {S}.moments SET
          all_day = coalesce(source_ref, '') !~ '^(pause|routine_instance):',
          started_at = (start_day + time '12:00') AT TIME ZONE 'UTC',
          ended_at = CASE
            WHEN coalesce(source_ref, '') ~ '^routine_instance:' THEN NULL
            ELSE (
              coalesce(end_day, start_day + 1)
              - CASE WHEN coalesce(source_ref, '') ~ '^pause:' THEN 1 ELSE 0 END
              + time '12:00'
            ) AT TIME ZONE 'UTC'
          END,
          occurrence_at = coalesce(
            occurrence_at, (occurrence_day + time '12:00') AT TIME ZONE 'UTC'
          ),
          start_day = NULL,
          end_day = NULL,
          occurrence_day = NULL
        WHERE start_day IS NOT NULL OR occurrence_day IS NOT NULL
        """
    )
    op.get_bind().exec_driver_sql(
        f"""
        UPDATE {S}.routine_instances
        SET completed_at = (scheduled_date + time '12:00') AT TIME ZONE 'UTC'
        WHERE status = 'done' AND completed_at IS NULL
        """
    )
    op.drop_column("moments", "occurrence_day", schema=S)
    op.drop_column("moments", "end_day", schema=S)
    op.drop_column("moments", "start_day", schema=S)
