"""NotDuplicate — a pair you said is not one thing twice.

The duplicates finder works from names and shared contact details, so it will
always propose some pairs that are two real things: two people called Sam, a
school and the district it belongs to. Without a record of the answer the same
pair came back on every visit, and a list that cannot be emptied stops being
read — S24 needs the real duplicate to be findable, which a list of known
non-duplicates buries.

One row per unordered pair (`a_id` < `b_id`), so the answer cannot be stored
twice in two orders. Soft ends, like every cross-type reference here: a pair
whose rows are later merged or deleted names nothing and is simply never matched.
"""

import uuid

from sqlalchemy import CheckConstraint, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from wild_life.db.base import Base
from wild_life.models.mixins import TimestampMixin


class NotDuplicate(TimestampMixin, Base):
    __tablename__ = "not_duplicates"
    __table_args__ = (CheckConstraint("a_id < b_id", name="ck_not_duplicates_ordered"),)

    entity_type: Mapped[str] = mapped_column(Text, primary_key=True)
    a_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    b_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
