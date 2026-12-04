"""ChangeLog — the write-ahead feed. External to the model, not part of it.

One row per insert/update/delete, driving LISTEN/NOTIFY -> SSE -> a global React
Query invalidation. Nothing in the domain reads it; it exists because clients
need to know something moved.

Two properties to know before using it as evidence about anything:

- **`entity_type` is a different vocabulary from `EntityType`.** It stores plural
  *table* names (`tasks`, `moments`), not the singular type names every soft
  polymorphic reference uses. The two sets share no values.
- **It is never pruned**, so it still carries the names of tables that no longer
  exist (`events`, `notes`, `protocol_items`). That is correct — a record of what
  changed is supposed to outlive the table it changed — but it means the set of
  values here is not a statement about what the schema currently holds.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text, func, select
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column

from wild_life.db.base import Base
from wild_life.models.auth import ApiToken
from wild_life.models.mixins import UUIDPrimaryKey


class ChangeLog(UUIDPrimaryKey, Base):
    """A single recorded change to a domain entity.

    Written automatically by the audit hook (``db.audit``) on every flush, never
    mutated afterward — this table is the history feed. ``changes`` holds a
    per-field ``{old, new}`` diff for updates and a full field snapshot for
    inserts/deletes.
    """

    __tablename__ = "change_log"

    # Source table name, e.g. "tasks" — the entity that changed.
    entity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    # Primary key of the changed entity (null for keyless join-table rows).
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    # Human-readable summary of the entity at change time (name/title/…).
    entity_label: Mapped[str | None] = mapped_column(Text)
    # "insert" | "update" | "delete".
    action: Mapped[str] = mapped_column(Text, nullable=False)
    # Field-level diff (update) or snapshot (insert/delete).
    changes: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")
    # The credential that made the change; null for the principal's own
    # credential and for work with no request behind it (a follower, a tick).
    # Taken from the session, never from a payload: a writer that could name
    # itself could name someone else (S41, S59).
    actor_token_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("api_tokens.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )


# Who the acting credential speaks as — read, not stored, so it follows the
# credential's Person if that is ever corrected.
ChangeLog.actor_person_id = column_property(
    select(ApiToken.person_id)
    .where(ApiToken.id == ChangeLog.actor_token_id)
    .scalar_subquery()
)
