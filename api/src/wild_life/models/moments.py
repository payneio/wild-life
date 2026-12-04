"""Moment — something that happened, or that you intend to happen.

A life is a series of moments; areas, programs, people and
medications are their subjects and objects, not their owners. See
``api/docs/domain.md`` -> Occurrence for what a moment is, what ``kind`` names,
and why the four link roles are the ones they are.

Three properties of the model are load-bearing enough to state here:

- **A moment is what happened.** It carries no window and no intention. That is
  not a simplification of an earlier design so much as the correction of one:
  `window_start`/`window_end` sat here for a while and every one of the 485 ever
  written was zero-width, because a thing that happened happened at a time and
  there is nothing for a range to say about it. Commitment lives on the
  intention — `tasks.not_before`/`due_date` — where its two ends can close on
  each other as a plan sharpens.
- **A lapse is derived, never written.** An intention whose window passed with
  nothing having happened is a *silence*, and telling that apart from a decision
  is the point: an ending act records each decision (`intention_moments`) and
  nothing records the silence.
- **Involvement, not rootedness.** A moment has no single home; it links to what
  it involves (see :class:`MomentLink`), so an appointment can concern the
  program *and* the medication without choosing.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy import ColumnElement, event, func, or_
from sqlalchemy.orm import Mapped, mapped_column

from wild_life.db.base import Base
from wild_life.days import day_span, local_day, opens_at
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey


class Moment(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "moments"
    __table_args__ = (
        Index("ix_moments_started_at", "started_at"),
        Index("ix_moments_kind_started_at", "kind", "started_at"),
        Index("uq_moments_source_ref", "source_ref", unique=True),
        Index("uq_moments_rule_occurrence", "rule_id", "occurrence_at", unique=True),
        Index(
            "uq_moments_rule_occurrence_day", "rule_id", "occurrence_day", unique=True
        ),
        # A moment is at an instant or on days, never both — see `days.py`.
        CheckConstraint(
            "started_at IS NULL OR start_day IS NULL", name="ck_moments_one_precision"
        ),
        CheckConstraint(
            "ended_at IS NULL OR started_at IS NOT NULL", name="ck_moments_instant_end"
        ),
        # One day has one encoding: no end. A stored end covers two days or more.
        CheckConstraint(
            "end_day IS NULL OR (start_day IS NOT NULL AND end_day >= start_day + 2)",
            name="ck_moments_day_end",
        ),
        CheckConstraint(
            "occurrence_at IS NULL OR occurrence_day IS NULL",
            name="ck_moments_one_slot",
        ),
    )

    # MomentKind. Written by the surface that creates the moment, never asked of
    # the user. No kind means "uncategorised": that state lives in the whiteboard.
    kind: Mapped[str] = mapped_column(Text, nullable=False, index=True)

    # --- occurrence: what happened. Null until it does. ---------------------
    # At an instant, or on days — one pair or the other, never both. A day is
    # not an instant standing in for one: "the 5th" is the 5th for every
    # reader, and stored as a midnight it was the 4th for anyone west of the
    # writer (2026-11-22). See `wild_life/days.py`.
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Exclusive, as iCalendar's DTEND is, and null for a single day.
    start_day: Mapped[date | None] = mapped_column(Date)
    end_day: Mapped[date | None] = mapped_column(Date)

    # --- intention: where it should land, and for how long -------------------

    title: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, nullable=False, server_default="")

    # MomentSource. `derived` rows are rebuildable from their source and a
    # rebuild may replace them; authored ones never may.
    source: Mapped[str] = mapped_column(
        Text, server_default="authored", nullable=False, index=True
    )

    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawal_reason: Mapped[str | None] = mapped_column(Text)

    # --- this moment's place in a series -------------------------------------
    # Two roles, told apart by whether `occurrence_at` is set:
    #
    # - **anchor** (`occurrence_at IS NULL`) — the series' representative row,
    #   which the `calendar_records` projection hangs off so the wire form has
    #   somewhere to live. The rule beside it is *our* expression of the same
    #   cadence; both exist on purpose (decision 8), and the read path expands
    #   from the rule and never from the anchor's wire rule. Doing both put the
    #   same therapy appointment on the calendar twice every week.
    # - **materialised occurrence** (`occurrence_at` set) — something happened to
    #   one projected slot: moved, renamed, or withdrawn. Untouched occurrences
    #   are never rows, which is what makes iCal's override VEVENT unnecessary:
    #   `RECURRENCE-ID`/`EXDATE` exist because a series cannot record an
    #   exception, and ours can.
    rule_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("routines.id", ondelete="CASCADE")
    )
    # The *original* projected slot this row stands in for — the identity of
    # the slot, not the new time. Moving a meeting must not change which
    # occurrence it is. A series with no time of day has days for slots, so its
    # identity is a day, for the same reason its occurrences are.
    occurrence_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    occurrence_day: Mapped[date | None] = mapped_column(Date)

    # Which credential wrote this. Null is the owner, which is almost every row
    # and is why there is no self-row to point at: a column that holds one value
    # on 99% of rows should cost those rows nothing.
    #
    # Deliberately *narrow*. `domain.md` asks whose **attention** a moment
    # consumed and has not decided; this answers only which credential wrote it,
    # a fact the request already carries. Recording the narrow fact must not be
    # read as deciding the wide question — that one should not be settled by
    # whatever happened to be convenient to store.
    actor_token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("api_tokens.id", ondelete="SET NULL"), index=True
    )

    # The row this was backfilled from — "note:<uuid>", "task:<uuid>:completion".
    # Unique, which is what makes the backfill idempotent, and null for anything
    # authored after the inversion. Droppable once nothing has two homes.
    source_ref: Mapped[str | None] = mapped_column(Text)


@event.listens_for(Moment, "before_insert")
@event.listens_for(Moment, "before_update")
def _one_encoding_per_span(_mapper: object, _conn: object, moment: Moment) -> None:
    """A span written through the ORM in the form the CHECK accepts.

    Edits arrive one field at a time — a picker sets the end without the start
    — so this is where the two meet. Core writes go through `day_span` in
    `record_moments.upsert_moment`.
    """
    moment.start_day, moment.end_day = day_span(moment.start_day, moment.end_day)


class MomentLink(UUIDPrimaryKey, Base):
    """What a moment involves, and in what manner.

    Generalises ``EntityLink`` (whose ``relation`` column is the same idea, first
    used for event attendees) and absorbs ``note_mentions``, ``events.location_id``
    and the single ``entity_type``/``entity_id`` root. **The timeline of X is the
    moments linked to X** — one query, whatever X is.

    A surrogate ``id`` rather than the natural five-column tuple, because payload
    hangs off the link and a five-column foreign key from every reading is
    unworkable. The uniqueness the tuple gave is kept as a constraint.

    Both ends are soft (no FK on the target): the target may be any table.
    """

    __tablename__ = "moment_links"
    __table_args__ = (
        UniqueConstraint(
            "moment_id",
            "role",
            "entity_type",
            "entity_id",
            name="uq_moment_links_edge",
        ),
        Index("ix_moment_links_target", "entity_type", "entity_id"),
    )

    moment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("moments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # MomentRole — participant / place / subject / mention.
    role: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


class MomentReading(Base):
    """The value a measurement produced, for one metric it measured.

    Payload belongs to the *pairing* of a moment and a thing, not to either
    alone: a lipid panel is one act with five metrics at five values. This is
    ``MetricEntry`` re-keyed — ``value`` and the per-value ``context`` survive
    unchanged, while the act-level context ("fasting") moves to the moment, which
    is where ``MetricGroup``'s own docstring says it belongs.
    """

    __tablename__ = "moment_readings"

    link_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("moment_links.id", ondelete="CASCADE"),
        primary_key=True,
    )
    value: Mapped[float] = mapped_column(Float, nullable=False)
    context: Mapped[str | None] = mapped_column(Text)


class MomentDose(Base):
    """How much of one medication a dose moment took.

    The same shape as :class:`MomentReading` and for the same reason: a morning
    stack is one act with five medications, each at its own amount.
    """

    __tablename__ = "moment_doses"

    link_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("moment_links.id", ondelete="CASCADE"),
        primary_key=True,
    )
    amount: Mapped[float | None] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(Text)


#: The moves of the conversation for action (`docket/docs/assignment.md`).
#: `update` is absent on purpose: it is somebody speaking without the
#: conversation moving, which is an observation, not a move.
ASSIGNMENT_MOVES = (
    "offer",
    "counter",
    "accept",
    "decline",
    "withdraw",
    "deliver",
    "settle",
    "return",
    "redirect",
)


class MomentMove(Base):
    """Which move an `exchange` moment made in the conversation about a task.

    Keyed on the subject link for the reason a dose is: the move belongs to the
    pairing of the act and the task it is about. Without it the move lived only
    in the title ("Accept — …"), so nothing could read where a conversation
    stood — "delivered, awaiting your check" (S57) was unanswerable from the
    task, and S46 asks that it be answerable without opening docket.

    `docket_move_id` is set when the same move exists in docket, whichever side
    wrote first. It is what keeps a move made here and echoed back on docket's
    stream from being recorded twice.
    """

    __tablename__ = "moment_moves"
    __table_args__ = (
        Index("uq_moment_moves_docket_move", "docket_move_id", unique=True),
        CheckConstraint(
            "move IN (" + ", ".join(f"'{m}'" for m in ASSIGNMENT_MOVES) + ")",
            name="ck_moment_moves_move",
        ),
    )

    link_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("moment_links.id", ondelete="CASCADE"),
        primary_key=True,
    )
    move: Mapped[str] = mapped_column(Text, nullable=False)
    docket_move_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class MomentImage(UUIDPrimaryKey, TimestampMixin, Base):
    """An image attached to a moment.

    Bytes live on disk at ``$DATA_DIR/moment_images/<moment_id>/<image_id>``; this
    row holds the metadata. Referenced inline in the body as the markdown image
    ``![alt](moment-image:<image_id>)`` and served (bearer-protected) from
    ``GET /moment-images/<image_id>``.

    The same shape as ``NoteImage``, which it succeeds. Writing prose without
    being able to attach what you photographed is a smaller app than the one that
    exists, so moments inherit this rather than leaving 13 pictures behind on
    rows nothing renders.
    """

    __tablename__ = "moment_images"
    __table_args__ = (Index("ix_moment_images_moment", "moment_id"),)

    moment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("moments.id", ondelete="CASCADE"),
        nullable=False,
    )
    filename: Mapped[str | None] = mapped_column(Text)
    content_type: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)


class CalendarRecord(Base):
    """A moment's shared projection — the only thing that can leave this system.

    Privacy is structural rather than a filter: a moment with no calendar record
    has nothing to export, so the question is never "did the export query say
    WHERE correctly" but "which moments were given one".

    iCal lives at the edge. Our rules are ours (see the generalised ``Routine``);
    this stores the **wire form verbatim**, because replying to an invitation
    means echoing back exactly what arrived — ``organizer``, ``sequence`` and the
    UID are one system with EXDATE and RECURRENCE-ID and must not be paraphrased.
    An inbound rule we cannot translate is materialised as the occurrences we
    were given; an outbound rule RFC-5545 cannot state exports as RDATE.
    """

    __tablename__ = "calendar_records"

    moment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("moments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # Natural key for a synced/imported occasion ("proton:<uid>", "invite:<uid>").
    external_ref: Mapped[str | None] = mapped_column(Text, index=True)
    # Addresses, not people. Who was actually there is a participant link on the
    # moment; this is the protocol payload, and conflating the two is what made
    # "every moment with Melissa" unanswerable.
    attendees: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    organizer: Mapped[str | None] = mapped_column(Text)
    sequence: Mapped[int | None] = mapped_column(Integer)
    rsvp_status: Mapped[str | None] = mapped_column(Text)
    rsvp_sent_status: Mapped[str | None] = mapped_column(Text)
    invites_enabled: Mapped[bool] = mapped_column(
        Boolean, server_default="false", nullable=False
    )
    # iCalendar's LOCATION: a *string*, and therefore wire form. Where it
    # actually is, is a `place` link on the moment; this is what the sender wrote
    # and what a replay has to echo back, which we cannot always resolve.
    location: Mapped[str | None] = mapped_column(Text)
    # The TZID a DTSTART arrived with.
    timezone: Mapped[str | None] = mapped_column(Text)
    # The material snapshot of the last send — title, time, place — whose change
    # warrants a SEQUENCE bump and a resend to everyone. A fact about what was
    # transmitted, so it lives beside the sequence it guards. Deliberately not
    # the attendee list: adding a guest must not re-notify the others.
    invite_signature: Mapped[str | None] = mapped_column(Text)
    # Wire recurrence, stored losslessly and expanded on demand.
    recurrence: Mapped[str | None] = mapped_column(Text)
    recurrence_exdates: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default="{}"
    )
    recurrence_parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("moments.id", ondelete="CASCADE"), index=True
    )
    recurrence_id: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# --- where a moment sits in time, for SQL ------------------------------------ #
#
# One definition, because a router that orders or windows by `started_at` alone
# drops every day-precision moment out of its results. A day sits at the instant
# it opens in the box's zone — first among that day's moments, which is where a
# calendar draws an all-day item.

AT = func.coalesce(Moment.started_at, opens_at(Moment.start_day))


def reaches(since: datetime) -> ColumnElement[bool]:
    """Still happening at or after ``since``: started then, or a day not yet over."""
    return or_(
        Moment.started_at >= since,
        func.coalesce(Moment.end_day, Moment.start_day + 1) > local_day(since),
    )


def begins_by(until: datetime) -> ColumnElement[bool]:
    """Begun at or before ``until``: an instant then, or a day that has opened."""
    return or_(Moment.started_at <= until, Moment.start_day <= local_day(until))
