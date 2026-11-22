"""Schemas for Moment — what happened, or what you intend to happen."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel

from wild_life.schemas.common import (
    Entity,
    EntityType,
    MomentKind,
    MomentRole,
    MomentSource,
)


class MomentLinkRef(BaseModel):
    """One thing a moment involves, and the manner of the involvement."""

    role: MomentRole
    entity_type: EntityType
    entity_id: uuid.UUID


class MomentLinkRead(MomentLinkRef):
    """An involvement, plus whatever the pairing produced.

    Payload belongs to the *pairing* of a moment and a thing, not to either
    alone — a lipid panel is one act with five metrics at five values. So a
    reading is read here, beside the link it hangs off, rather than from a
    separate fetch nobody would remember to make.

    Without this a measurement had no content at all: every one of the 325 is
    untitled, because the number *is* the title, and the surfaces could only
    fall back to printing the word "Measurement".
    """

    # Reading payload (a `measurement` of a metric).
    value: float | None = None
    context: str | None = None
    # Dose payload (a `dose` of a medication).
    amount: float | None = None
    unit: str | None = None


class MomentCreate(BaseModel):
    # No default: the surface that creates a moment knows what act it is. There
    # is no "I don't know yet" value to fall back to — writing that has not been
    # categorised is not a moment at all until it is rewritten as one.
    kind: MomentKind
    # At an instant or on days — one pair, never both. `end_day` is exclusive,
    # as iCalendar's DTEND is; a single day may send it or not.
    started_at: datetime | None = None
    ended_at: datetime | None = None
    start_day: date | None = None
    end_day: date | None = None
    title: str | None = None
    body: str = ""
    source: MomentSource = "authored"
    # Which series this belongs to. With `occurrence_at` set it is a
    # materialised occurrence standing in for one projected slot — the thing
    # iCal needs RECURRENCE-ID and a second VEVENT to say. Without it, the
    # series' anchor.
    rule_id: uuid.UUID | None = None
    occurrence_at: datetime | None = None
    occurrence_day: date | None = None
    links: list[MomentLinkRef] = []


class MomentUpdate(BaseModel):
    kind: MomentKind | None = None
    # Setting one precision clears the other: moving a meeting onto a day makes
    # it all-day, and giving an all-day one a time takes it off its days.
    started_at: datetime | None = None
    ended_at: datetime | None = None
    start_day: date | None = None
    end_day: date | None = None
    title: str | None = None
    body: str | None = None
    source: MomentSource | None = None
    # Abandoning by choice is an act and is recorded; abandoning by neglect is a
    # silence, and *that* is derived (window passed, nothing started).
    withdrawn_at: datetime | None = None
    withdrawal_reason: str | None = None
    rule_id: uuid.UUID | None = None
    occurrence_at: datetime | None = None
    occurrence_day: date | None = None
    links: list[MomentLinkRef] | None = None


class MomentImageRead(Entity):
    moment_id: uuid.UUID
    filename: str | None
    content_type: str | None
    sort_order: int


class MomentRead(Entity):
    kind: MomentKind
    started_at: datetime | None
    ended_at: datetime | None
    start_day: date | None
    end_day: date | None
    title: str | None
    body: str
    source: MomentSource
    withdrawn_at: datetime | None
    withdrawal_reason: str | None
    source_ref: str | None
    # Null is the owner. See `models/moments.py`.
    actor_token_id: uuid.UUID | None
    rule_id: uuid.UUID | None
    occurrence_at: datetime | None
    occurrence_day: date | None
    links: list[MomentLinkRead] = []


class CalendarRecordRead(BaseModel):
    """A moment's shared projection — the only part of it that can leave here.

    Privacy is structural rather than a filter: a moment with no calendar record
    has nothing to export, so the question is never "did the export query say
    WHERE correctly" but "which moments were given one".
    """

    moment_id: uuid.UUID | None = None
    external_ref: str | None = None
    attendees: list[str] = []
    organizer: str | None = None
    # Read-only: someone else convened it, so the RSVP is yours to give. Decided
    # once, on the server (`occasions.received`), because an organizer alone does
    # not say whose it is — sending invites stamps your own address there.
    # Required, so no reader can be built without the answer.
    received: bool
    sequence: int | None = None
    rsvp_status: str | None = None
    rsvp_sent_status: str | None = None
    invites_enabled: bool = False
    # Wire form the sender gave us, kept so a replay can echo it back: iCal's
    # LOCATION string (the *place* is a link on the moment) and the TZID a
    # recurring DTSTART arrived in.
    location: str | None = None
    timezone: str | None = None
    recurrence: str | None = None
    recurrence_exdates: list[str] = []
    cancelled_at: datetime | None = None

    model_config = {"from_attributes": True}


class CalendarRecordUpdate(BaseModel):
    """What may be changed about a moment's shared projection.

    Deliberately small. The meeting itself — title, when, body — is the moment's
    and is edited there; this is only what other people have been told, plus the
    two switches that decide whether anything leaves at all.
    """

    attendees: list[str] | None = None
    invites_enabled: bool | None = None
    cancelled_at: datetime | None = None
    location: str | None = None
    organizer: str | None = None


class Occurrence(BaseModel):
    """One thing on the calendar, however it came to be there.

    Three sources reach this one shape, which is the whole point of the read
    path: a plain moment, a wire rule we could not translate and so expand as we
    were given it, and a rule of our own projected forward. A client should not
    have to know which — and before this it did, because it expanded RRULEs
    itself.
    """

    # A stored row, when there is one. Null for a projection nothing has happened
    # to yet: those are not rows, and inventing an id for one would be inventing
    # the row (decision 10).
    moment_id: uuid.UUID | None = None
    rule_id: uuid.UUID | None = None
    # The slot this stands for — a projection's identity, and what a scoped edit
    # names. Stable across a move, unlike `start_at`. A day for a series with
    # no time of day, an instant otherwise.
    occurrence_at: datetime | None = None
    occurrence_day: date | None = None
    # At an instant or on days, as a moment is (`days.py`). `end_day` is
    # exclusive and null for a single day.
    start_at: datetime | None = None
    end_at: datetime | None = None
    start_day: date | None = None
    end_day: date | None = None
    # Read-only: an invitation from someone else that you have not answered yet
    # and that has not ended. Derived from the calendar record (`_rsvp_pending`).
    rsvp_pending: bool = False
    title: str | None = None
    body: str = ""
    kind: MomentKind = "occasion"
    # Derived, never stored: a window that passed with nothing in it.
    withdrawn_at: datetime | None = None
    links: list[MomentLinkRef] = []
    calendar: CalendarRecordRead | None = None
