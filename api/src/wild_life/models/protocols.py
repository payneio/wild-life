"""Protocol — a named recurring plan that bundles routines toward an outcome.

Not a health object, though health is where they started. An effort's work is
either finite (Task) or repeating (Protocol → Routine), so a protocol is the
recurring counterpart to a task list and belongs to any effort, at any depth: a
medication regimen, a review ritual, a training block, a twelve-week
intervention.
"""

import uuid
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from wild_life.db.base import Base
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey


class Protocol(UUIDPrimaryKey, TimestampMixin, Base):
    """A named recurring plan bundling steps (Routines).

    Lifecycle derives from the window: ``planned`` (start in the future), ``active``
    (in-window), ``completed`` (past end). ``paused`` is the one non-derivable state —
    a deliberate suspension inside the window — and the only stored lifecycle bit.
    """

    __tablename__ = "protocols"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str | None] = mapped_column(Text)
    purpose: Mapped[str | None] = mapped_column(Text)
    paused: Mapped[bool] = mapped_column(
        Boolean, server_default="false", nullable=False
    )
    # The effort it serves. There is no `area_id` beside it: every protocol had
    # one and none had an area without one, so it only ever restated what the
    # effort already says.
    effort_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("efforts.id", ondelete="SET NULL"), index=True
    )
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    duration: Mapped[str | None] = mapped_column(Text)  # e.g. "4-6 wk"
    # Unindexed, as it has always been — protocols are few and never looked up
    # by provider.
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("people.id", ondelete="SET NULL")
    )
    # Standing rules for adapting the protocol ("if plateaued, add oregano oil
    # for 2-4 wk") — part of the plan, not a record of what happened.
    adjustments: Mapped[str | None] = mapped_column(Text)
