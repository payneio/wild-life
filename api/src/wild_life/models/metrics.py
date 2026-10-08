"""Metric — a measurable variable tracked over time — and its entries."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from wild_life.db.base import Base
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey


class Metric(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "metrics"
    __table_args__ = (Index("ix_metrics_root", "entity_type", "entity_id"),)

    name: Mapped[str] = mapped_column(Text, nullable=False)
    # What this measures — one root, soft-poly like notes, events and outcomes.
    # It replaced an area/program/condition triple, which is how cholesterol ended
    # up filed against a program while methane was filed against a condition.
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # A manual metric is read from the world and typed in; a derived one is
    # computed on read from data already here, and has no entries of its own.
    source: Mapped[str] = mapped_column(
        Text, server_default="manual", nullable=False
    )  # MetricSource
    derivation: Mapped[str | None] = mapped_column(Text)  # DerivationKey
    unit: Mapped[str | None] = mapped_column(Text)
    # The *externally defined* normal band — a lab's reference range, a clinical
    # guideline. Context to draw behind the trend, never a target: what I'm aiming
    # for is a claim, and claims live on Outcome.
    reference_min: Mapped[float | None] = mapped_column(Float)
    reference_max: Mapped[float | None] = mapped_column(Float)
    # No reading frequency. How often a metric is read is said once, by the
    # measurement step that asks for it (`fulfilment.reading_periods`); a
    # frequency here was a schedule nothing kept.
    data_source: Mapped[str | None] = mapped_column(Text)
    # Operands for a `ratio`/`percent` derivation. Explicit columns rather than a
    # parameter blob: a ratio takes exactly two metrics, and naming them as FKs
    # means deleting an operand can't leave a computation pointing at nothing.
    numerator_metric_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("metrics.id", ondelete="CASCADE")
    )
    denominator_metric_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("metrics.id", ondelete="CASCADE")
    )
    # How to read the instrument: a lab's phrasing, or the scale you defined
    # ("1 = none · 2 = incomplete, straining · …"). Not commentary — without it
    # a bare number on the chart cannot be interpreted.
    scale: Mapped[str | None] = mapped_column(Text)
    # The smallest change that is real rather than noise — measurement error and
    # biological variation (lab medicine's reference change value: ~25% for LDL,
    # ~49% for triglycerides; a point or two for a 1–10 rating). A target's
    # direction is improving or worsening only past it; unset, no direction is
    # claimed (`api/docs/domain.md` → Outcome).
    meaningful_change: Mapped[float | None] = mapped_column(Float)
    #: Whether `meaningful_change` is a percentage of the previous reading
    #: rather than an amount in the metric's unit.
    meaningful_change_pct: Mapped[bool] = mapped_column(
        Boolean, server_default="false", nullable=False
    )


class MetricEntry(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "metric_entries"

    metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("metrics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # A reading happens at a moment, not on a day — some metrics are read several
    # times daily, and the time is what tells those entries apart.
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    value: Mapped[float] = mapped_column(Float, nullable=False)
    # Why this reading looked the way it did — the annotation a number can't carry.
    context: Mapped[str | None] = mapped_column(Text)
    # The occasion that produced this value, when it came from one. Null for a
    # standalone reading (weighing yourself on a Tuesday), which is why it is
    # nullable rather than required. SET NULL on delete: dropping the record of a
    # draw must never take the numbers with it.
    group_reading_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("group_readings.id", ondelete="SET NULL"),
        index=True,
    )
