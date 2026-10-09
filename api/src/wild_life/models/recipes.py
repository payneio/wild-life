"""Recipe — a protocol not yet applied (`api/docs/domain.md` → Protocol).

What a course *would* be, belonging to no effort and dated from no day: its
practices, the tasks that go with them timed in days from Day 1, how long it
runs, and what it aims at. Applying it in an effort from a day makes a
`Protocol` — practices and tasks *created* with real dates, what they act on
(a medication, a metric, an outcome already held) *matched* and never
duplicated (S55). FHIR's PlanDefinition and its `$apply`.

The course remembers its recipe (`protocols.recipe_id`) and is not linked to
it: editing a recipe changes no course already run (S29).
"""

import uuid

from sqlalchemy import CheckConstraint, Float, ForeignKey, Integer, Numeric, Text, text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from wild_life.db.base import Base
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey


class Recipe(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "recipes"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[str | None] = mapped_column(Text)
    # Days from Day 1 to the planned end; null for an open-ended course.
    length_days: Mapped[int | None] = mapped_column(Integer)
    # Standing rules for adapting a run — carried onto each course made from it.
    adjustments: Mapped[str | None] = mapped_column(Text)


class RecipePractice(UUIDPrimaryKey, TimestampMixin, Base):
    """A practice as a recipe states it. The same columns as a `Routine`'s
    practice fields, so applying is a copy and the step editor is one editor."""

    __tablename__ = "recipe_practices"
    __table_args__ = (
        CheckConstraint(
            "CASE WHEN kind = 'measurement' "
            "THEN num_nonnulls(metric_id, metric_group_id) = 1 "
            "ELSE metric_id IS NULL AND metric_group_id IS NULL END",
            name="ck_recipe_practices_measurement_reads_one",
        ),
    )

    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(Text, server_default="activity", nullable=False)
    name: Mapped[str | None] = mapped_column(Text)
    # What it acts on is matched, not copied: the medication you already have.
    medication_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("medications.id", ondelete="SET NULL")
    )
    # RESTRICT, as on a practice: a measurement left reading nothing would
    # break the check above.
    metric_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("metrics.id", ondelete="RESTRICT")
    )
    metric_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("metric_groups.id", ondelete="RESTRICT")
    )
    amount: Mapped[float | None] = mapped_column(Numeric)
    unit: Mapped[str | None] = mapped_column(Text)
    timing: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    days_of_week: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    interval_days: Mapped[int] = mapped_column(
        Integer, server_default="1", nullable=False
    )
    since_last_min_days: Mapped[int | None] = mapped_column(Integer)
    since_last_max_days: Mapped[int | None] = mapped_column(Integer)
    from_start_days: Mapped[int | None] = mapped_column(Integer)
    from_start_window_days: Mapped[int | None] = mapped_column(Integer)
    rationale: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)


class RecipeTask(UUIDPrimaryKey, TimestampMixin, Base):
    """A one-off that goes with the course — "reorder the herbs", "book the
    follow-up test" — timed in days from Day 1, both ends optional."""

    __tablename__ = "recipe_tasks"
    __table_args__ = (
        CheckConstraint(
            "not_before_day IS NULL OR due_day IS NULL OR due_day >= not_before_day",
            name="ck_recipe_tasks_window_ordered",
        ),
    )

    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    not_before_day: Mapped[int | None] = mapped_column(Integer)
    due_day: Mapped[int | None] = mapped_column(Integer)
    position: Mapped[float] = mapped_column(
        Float, server_default=text("0"), nullable=False
    )


class RecipeAim(UUIDPrimaryKey, TimestampMixin, Base):
    """What the course aims at, named by what measures it: "LDL ≤ 100".

    Applied, it serves the outcome in the effort that already targets that
    metric — "Cholesterol in check" — and only creates one when there is none,
    so a claim keeps one history however many courses are tried against it
    (S16).
    """

    __tablename__ = "recipe_aims"

    recipe_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recipes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    metric_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("metrics.id", ondelete="CASCADE"), nullable=False
    )
    # The band, used only when no outcome targets the metric and one is made.
    target_min: Mapped[float | None] = mapped_column(Float)
    target_max: Mapped[float | None] = mapped_column(Float)
