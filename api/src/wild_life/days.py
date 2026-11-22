"""Days, as days.

A moment happens at an instant or on a day, and the two are different kinds of
value — not one value at two precisions. "The 5th" is the 5th for every reader;
an instant is a point every reader converts into their own zone. Storing a day
as an instant (midnight UTC, local midnight, noon UTC — this app had all three,
from four writers) makes which day it means depend on who reads it and how, and
that is how a festival on Saturday was drawn on Friday (2026-11-22).

This is the line every calendar standard draws: iCalendar's ``VALUE=DATE``
(RFC 5545 §3.3.4), Google Calendar's ``start.date`` beside ``start.dateTime``,
JSCalendar's ``showWithoutTime`` (RFC 8984), Temporal's ``PlainDate`` beside
``Instant``. So a day-precision moment stores ``start_day``/``end_day`` as
dates, and the end is exclusive, as DTEND is.

**One day has one encoding.** ``end_day`` is null for a single day — a DATE
DTSTART with no DTEND lasts one day — so a non-null end covers at least two.
Writers pass a span through :func:`day_span` and the table's CHECK refuses any
other form, so ``end = start + 1`` cannot be written beside ``end = null``.

Where a day has to meet an instant — a window, an ordering — it is read in the
box's zone: one box, one person, its zone is his (see ``models/core.py``).
"""

from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from sqlalchemy import DateTime, cast, func


def day_span(start: date | None, end: date | None) -> tuple[date | None, date | None]:
    """A day span in its one stored form: no end for a single day.

    ``end`` is exclusive. An end at or before the start is passed through for
    the table's CHECK to refuse — a span that ends before it starts is a
    mistake to report, not one to repair by guessing.
    """
    if start is None:
        return None, None
    if end is not None and end == start + timedelta(days=1):
        return start, None
    return start, end


def last_day(start: date, end: date | None) -> date:
    """The last day a span covers (inclusive)."""
    return end - timedelta(days=1) if end is not None else start


def local_midnight(day: date) -> datetime:
    """The instant a day opens in the box's zone."""
    return datetime.combine(day, time.min).astimezone()


def local_day(at: datetime) -> date:
    """The day an instant falls on in the box's zone."""
    return at.astimezone().date()


@cache
def zone_name() -> str:
    """The box's IANA zone, for SQL that has to turn a day into an instant.

    Python's local zone carries no name (``astimezone()`` gives a fixed offset),
    and Postgres needs one to get daylight saving right, so it is read where
    the system keeps it: ``TZ``, else the ``/etc/localtime`` link.
    """
    tz = os.environ.get("TZ", "").lstrip(":")
    if tz:
        return tz
    try:
        target = str(Path("/etc/localtime").resolve())
    except OSError:
        return "UTC"
    _, sep, name = target.partition("zoneinfo/")
    return name if sep else "UTC"


def opens_at(day_column: Any) -> Any:
    """SQL: the instant a date column's day opens, in the box's zone."""
    return func.timezone(
        zone_name(),
        cast(day_column, DateTime(timezone=False)),
        type_=DateTime(timezone=True),
    )
