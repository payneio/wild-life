"""Reaching down the Area → Effort → … → Task hierarchy.

Each scope stores one link to the scope above it and no copy of the ones further
up: an effort knows its area or its parent, a task knows whichever single scope
it hangs from. That makes "everything under X" a walk rather than a column read,
and this module is where that walk lives so the review dashboard, the derived
metrics and the list filters cannot each grow their own version of it.

The walk itself is `wild_life.effort_subtree`, a SQL function, because it is
needed both here (from a known root) and inside `Effort`'s derived columns
(correlated to each row), and one definition cannot drift from another. The
single-link rule is what makes the results safe to union: a row appears under
exactly one parent, so nothing is counted twice.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import and_, or_, select, true

from wild_life.models.core import Effort, subtree
from wild_life.models.tasks import Task


def efforts_under(effort_id: uuid.UUID) -> Any:
    """Subquery: the ids of an effort and every effort beneath it."""
    tree = subtree(effort_id)
    return select(tree.c.id)


def efforts_in_area(area_id: uuid.UUID) -> Any:
    """Subquery: the ids of every effort in an area, at any depth."""
    tree = subtree(Effort.id).lateral()
    return (
        select(tree.c.id)
        .select_from(Effort)
        .join(tree, true())
        .where(Effort.area_id == area_id)
    )


def tasks_rooted_at(entity_type: str, entity_id: uuid.UUID) -> Any | None:
    """WHERE clause matching every task at or below a root.

    Returns ``None`` for a root that cannot hold tasks, so callers can treat an
    unsupported root as "no rows" rather than as "all rows".
    """
    if entity_type == "effort":
        return and_(
            Task.scope_type == "effort", Task.scope_id.in_(efforts_under(entity_id))
        )
    if entity_type == "area":
        return or_(
            and_(Task.scope_type == "area", Task.scope_id == entity_id),
            and_(
                Task.scope_type == "effort",
                Task.scope_id.in_(efforts_in_area(entity_id)),
            ),
        )
    return None
