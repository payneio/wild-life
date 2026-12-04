"""Read schema for the change log."""

import uuid
from datetime import datetime
from typing import Any

from wild_life.schemas.common import ORMModel


class ChangeLogRead(ORMModel):
    """A recorded change to an entity."""

    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID | None
    entity_label: str | None
    action: str
    changes: dict[str, Any]
    # Who made the change, when it was not the principal: the credential, and
    # the Person it speaks as (S59). Null on both for the principal's own acts.
    actor_token_id: uuid.UUID | None
    actor_person_id: uuid.UUID | None
    created_at: datetime
