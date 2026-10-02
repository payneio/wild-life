"""Resource — references held.

Carries a nullable `entity_type`/`entity_id` scope, which means a row can belong
to nothing and nothing will notice. See `erd.md` -> Soft polymorphic edges.

Decision records lived here until 2026-10-02. Recording a choice is an
occurrence — "on this day we chose X, because Y" — and the timeline already
holds occurrences; the eight there were became observations on the effort they
were about.
"""

import uuid

from sqlalchemy import Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from wild_life.db.base import Base
from wild_life.models.mixins import TimestampMixin, UUIDPrimaryKey


class Resource(UUIDPrimaryKey, TimestampMixin, Base):
    __tablename__ = "resources"

    title: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str | None] = mapped_column(
        Text
    )  # link/document/book/template/tool/account/location/reference
    url: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    entity_type: Mapped[str | None] = mapped_column(Text)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
