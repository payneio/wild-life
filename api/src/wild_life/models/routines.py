"""Routine — **the rule**: one cadence expression for everything that recurs.

A rule says *what is expected, of what, how often* — and nothing about whether it
happened. It generates moments of one ``kind``: a `dose` of a medication, an
`activity`, an `occasion` on the calendar, a session of `work`. The evaluator
(``rules.py``) answers "what is expected on day D" for all of them, and the
regimen (``regimen.py``) is that question filtered to the clinical kinds.

This is the generalisation decision 9 asked for. Two things it removes:

- **``protocol_id`` is nullable.** Every routine used to be a step of a protocol,
  so a weekly habit had to pose as a clinical one, and liveness could only ever be
  the protocol's. A rule now carries its own window and status, and a protocol —
  when there is one — narrows it further.
- **The cadence monopoly.** There were three expressions of "when does this
  recur": this FHIR Timing subset, ``Event.recurrence`` as an RRULE string, and
  ``Task.recurrence`` as free text, none of which could answer the question
  together. That is the same shape as the nine tables that each invented a word
  for "when", and adding a fourth is what leaving the calendar on the wire form
  would have been.

Cadence still follows the HL7 FHIR Timing subset (``timing``/``days_of_week``/
``interval_days``), with **slots first-class** — ``timing`` is the list of times
of day a rule expects, and one occurrence is due per slot. An RRULE we cannot
translate is materialised as the occurrences we were given, never paraphrased;
the wire form itself lives on ``calendar_records`` (decision 8).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column

from wild_life.db.base import Base
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey
from wild_life.models.owners import never_empty, owner_fk
from wild_life.models.protocols import Protocol


class Routine(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "routines"
    __table_args__ = (
        Index("uq_routines_source_ref", "source_ref", unique=True),
        # A measurement step reads exactly one thing, and nothing else reads one.
        CheckConstraint(
            "CASE WHEN kind = 'measurement' "
            "THEN num_nonnulls(metric_id, metric_group_id) = 1 "
            "ELSE metric_id IS NULL AND metric_group_id IS NULL END",
            name="ck_routines_measurement_reads_one",
        ),
        # Timed one way. A window after the last time, or one at an offset from
        # the start — and either replaces the calendar cadence, rather than
        # arguing with it (`rules.window`).
        CheckConstraint(
            "NOT (from_start_days IS NOT NULL AND "
            "(since_last_min_days IS NOT NULL OR since_last_max_days IS NOT NULL))",
            name="ck_routines_one_timing",
        ),
        CheckConstraint(
            "from_start_window_days IS NULL OR from_start_days IS NOT NULL",
            name="ck_routines_window_needs_offset",
        ),
        CheckConstraint(
            "(from_start_days IS NULL AND since_last_min_days IS NULL "
            "AND since_last_max_days IS NULL) OR (cardinality(timing) = 0 "
            "AND cardinality(days_of_week) = 0 AND cardinality(months) = 0 "
            "AND day_of_month IS NULL AND week_of_month IS NULL "
            "AND interval_days = 1)",
            name="ck_routines_window_not_calendar",
        ),
    )

    # What this rule is called. Null for a medication schedule, where the label is
    # the medication's name and storing a copy would be a second thing to keep
    # true. It used to be two columns — `activity` beside this one, with every
    # reader spelling `activity or name` — and `activity` was named after one of
    # `kind`'s three values while holding meeting titles for another, which is
    # the "no column named for nothing" rule in a different word.
    name: Mapped[str | None] = mapped_column(Text)

    # What it is: a medication dose and/or a member of a protocol bundle.
    medication_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("medications.id", ondelete="SET NULL"),
        index=True,
    )
    # A protocol is a *container* a rule may belong to, not the thing that makes
    # it a rule. Nullable since the generalisation: a weekly habit is a rule with
    # no protocol, and used to have to invent one.
    protocol_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("protocols.id", ondelete="CASCADE"),
        index=True,
    )
    # The practice this one succeeds. Changing what a practice asks — the dose,
    # the medication, the timing — ends it the day before and starts this,
    # so the past is judged against what was asked then (S29) and a course's
    # clock can restart on a dose change (S53). FHIR MedicationRequest's
    # `priorPrescription`. SET NULL: deleting the old one leaves this standing.
    replaces_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("routines.id", ondelete="SET NULL"), index=True
    )
    # What a `measurement` step reads: one metric, or one panel read at a
    # sitting. It is *fulfilled by the reading* — `fulfilment.py` reads the
    # entries, so recording from Today, an outcome or the panel itself meets it
    # the same way, and no check-off row restates that a reading exists
    # (`api/docs/domain.md` → Rule). RESTRICT: a step left reading nothing would
    # expect a reading nobody can record.
    metric_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("metrics.id", ondelete="RESTRICT"), index=True
    )
    metric_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("metric_groups.id", ondelete="RESTRICT"),
        index=True,
    )
    # The MomentKind this rule generates — `dose`, `activity`, `occasion`, `work`.
    # Stored rather than inferred from which FK is filled: an occasion rule has no
    # medication and no protocol, so the old `medication_id is not None` test
    # cannot name it, and a rule that cannot say what it generates cannot be
    # evaluated alongside the others.
    kind: Mapped[str] = mapped_column(
        Text, server_default="activity", nullable=False, index=True
    )
    # The prescribed dose = ``amount`` + ``unit`` — usually a measure ("500" + "mg",
    # "5" + "ml", "2" + "puffs"), not a pill count.
    amount: Mapped[float | None] = mapped_column(Numeric)
    unit: Mapped[str | None] = mapped_column(Text)

    # Cadence (FHIR Timing subset): times of day, which weekdays (empty = daily),
    # every-N-days. (Scheduling is a protocol's job; ad-hoc dosing is "log a dose".)
    timing: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    days_of_week: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    interval_days: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False
    )
    # --- the monthly and yearly half of the cadence -------------------------
    # Which months this applies in (1-12); empty means every month.
    months: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), server_default="{}", nullable=False
    )
    # The date within them — "every 25 December" is months=[12], day 25.
    day_of_month: Mapped[int | None] = mapped_column(Integer)
    # With `days_of_week`, the nth such weekday of the month; -1 is the last.
    # "First Saturday" is week_of_month=1, days_of_week=['sat'].
    week_of_month: Mapped[int | None] = mapped_column(Integer)

    # --- timed by a window rather than the calendar -------------------------
    # *Since the last time*: not before `min` days after the last fulfilment,
    # due within `max` — either or both. "Lipids every 3–12 months" is 90 and
    # 365, and a late draw moves the next one rather than leaving a fixed
    # quarter to nag (OmniFocus's defer-another / due-again; Todoist's every!).
    since_last_min_days: Mapped[int | None] = mapped_column(Integer)
    since_last_max_days: Mapped[int | None] = mapped_column(Integer)
    # *From the start*: a one-off `offset` days after the protocol's start,
    # give or take `window` — "lipid panel at week six ± a week" is 42 and 7,
    # as a trial's schedule of activities times assessments from Day 1.
    from_start_days: Mapped[int | None] = mapped_column(Integer)
    from_start_window_days: Mapped[int | None] = mapped_column(Integer)

    sort_order: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)
    # The zone this rule's `timing` slots are wall times in. "Every Tuesday at
    # 09:00" is meaningless without saying where: stored as a UTC instant it
    # drifts an hour when daylight saving moves under it. Null means the app's
    # historical behaviour — expand in UTC — which is all the already-synced
    # series can honestly claim, since TZID was discarded at import.
    timezone: Mapped[str | None] = mapped_column(Text)
    # How long a generated occurrence runs. Decision 12 puts expected duration on
    # the intention, and a generated occurrence is one — a dose takes no time, a
    # meeting does, and "9am" without "for an hour" cannot be drawn.
    expected_minutes: Mapped[int | None] = mapped_column(Integer)

    # Context (standalone routines file under an area/effort; med/protocol routines
    # derive liveness from their parent instead).
    area_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("areas.id", ondelete="SET NULL"), index=True
    )
    effort_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("efforts.id", ondelete="SET NULL"), index=True
    )
    # Who keeps this routine — the principal unless someone else (`models.owners`).
    responsible_id: Mapped[uuid.UUID] = owner_fk()
    status: Mapped[str] = mapped_column(
        Text, server_default="active", nullable=False
    )  # active/paused/archived
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    # Why this routine exists, and who prescribed it.
    rationale: Mapped[str | None] = mapped_column(Text)

    # The row this rule was backfilled from — "event:<uuid>:rule". Unique, which
    # is what makes the occasion-rule backfill idempotent, and null for anything
    # authored here. The same device, for the same reason, as `Moment.source_ref`.
    source_ref: Mapped[str | None] = mapped_column(Text)


never_empty(Routine.responsible_id)


class RoutineInstance(UUIDPrimaryKey, TimestampMixin, Base):
    """An **intake** — a taking event: what was taken, how much, and when.

    Self-contained: it always names a ``medication_id`` and carries its own dose
    (``amount`` + ``unit``) and ``completed_at``. ``routine_id`` is **optional** — set
    when the intake fulfils a prescription (drives compliance/adherence), null for an
    un-prescribed one-off. Logging against a routine merely *pre-fills* the dose.

    ``ad_hoc`` tells the two apart:

    - ``ad_hoc=False`` — a **scheduled check-off** (the Today checkbox); at most one per
      ``(routine, scheduled_date, slot)`` via the partial unique index below, so a
      re-check is idempotent.
    - ``ad_hoc=True`` — an **extra / PRN / un-prescribed** intake, unconstrained.
      Absorbs the old ``MedicationDose``. Not *backdated*: a dose logged after
      the fact against a schedule fills that day's open slot (`/intakes`), and is
      an extra only when the day's scheduled doses are already done.

    (Table name kept ``routine_instances`` though routine is now optional.)
    """

    __tablename__ = "routine_instances"

    # What was taken (the owner of an intake's history); which plan it fulfils
    # (optional context). Deleting a medication removes its intakes; deleting a
    # routine keeps them (a med intake still stands on its own).
    medication_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("medications.id", ondelete="CASCADE"),
        index=True,
    )
    routine_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("routines.id", ondelete="SET NULL"),
        index=True,
    )
    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    slot: Mapped[str] = mapped_column(Text, server_default="", nullable=False)
    status: Mapped[str] = mapped_column(
        Text, server_default="pending", nullable=False
    )  # pending/done/skipped
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The dose actually taken (self-contained; pre-filled from the routine if any).
    amount: Mapped[float | None] = mapped_column(Numeric)
    unit: Mapped[str | None] = mapped_column(Text)
    ad_hoc: Mapped[bool] = mapped_column(
        Boolean, server_default="false", nullable=False
    )  # True = extra/PRN/un-prescribed intake (not a scheduled check-off)
    # Why this occurrence went the way it did (skipped, doubled, taken late).
    context: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        # Scheduled check-offs are unique per (routine, day, slot); ad-hoc intakes aren't.
        Index(
            "uq_routine_instance_scheduled",
            "routine_id",
            "scheduled_date",
            "slot",
            unique=True,
            postgresql_where=text("ad_hoc = false"),
        ),
    )


class RuleLink(UUIDPrimaryKey, Base):
    """What a rule's generated moments involve, and in what manner.

    The same four closed roles as :class:`~wild_life.models.moments.MomentLink`,
    and deliberately the same shape: a rule declares the involvement, and each
    moment it generates copies it. One vocabulary for "what does this concern",
    whether the thing concerned has happened yet.

    Typed FKs could not carry this. An occasion rule concerns whatever the meeting
    is about (`subject`), everyone expected at it (`participant`, plural) and where
    it happens (`place`) — and ``medication_id``/``area_id``/``effort_id`` can
    express none of those. The existing FKs stay for now because the regimen reads
    them; they are the rule's *filing*, while this is its *subject matter*.
    """

    __tablename__ = "rule_links"
    __table_args__ = (
        UniqueConstraint(
            "rule_id", "role", "entity_type", "entity_id", name="uq_rule_links_edge"
        ),
        Index("ix_rule_links_target", "entity_type", "entity_id"),
    )

    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("routines.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # MomentRole — participant / place / subject / mention.
    role: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)


# `Protocol.clock_from` — read-only, computed, never stored: the day a course's
# offsets count from. Its Day 1, or the latest dose change inside it, whichever
# is later — the lipid panel after a statin is due weeks after the *change*
# (ACC/AHA 2018; S53), and a dose change is a dose practice succeeded by another
# (`replaces_id`), so the day is read off the successors, never typed.
Protocol.clock_from = column_property(
    func.greatest(
        Protocol.start_date,
        select(func.max(Routine.start_date))
        .where(
            Routine.protocol_id == Protocol.id,
            Routine.replaces_id.isnot(None),
            Routine.kind == "dose",
        )
        .correlate_except(Routine)
        .scalar_subquery(),
    )
)
