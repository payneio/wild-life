"""Canonical lifecycle phases — one uniform notion of "state of work".

Each entity keeps its own status vocabulary; this projects them all onto a shared
set of phases (backlog / active / blocked / done / cancelled) so cross-entity
reasoning can treat "is this open?" uniformly.

This table is the single authority on what "closed" means — for every type but
one. A task does not close by status: it ends by an act, and ``ENDINGS`` gives
that act's cause its phase (``models.tasks.Task.ending``). Its consumers:
  - the web app — exported to ``api/lifecycle.json`` by ``wild-life-lifecycle``
    and compiled into ``web/src/services/api/lifecycle.gen.ts`` by ``pnpm gen:api``,
    where it decides which rows an entity picker may offer.
Add a status to a ``Literal`` in ``schemas/`` and you must classify it here;
``tests/test_lifecycle.py`` fails until you do.
"""

import json
from pathlib import Path

from wild_life.schemas.common import LifecyclePhase

# entity_type -> {status: phase}
LIFECYCLE: dict[str, dict[str, LifecyclePhase]] = {
    "task": {
        # Open states only. Done and dropped are endings, below.
        "planned": "backlog",
        "in_progress": "active",
    },
    "effort": {
        # Not committed to — GTD's Someday/Maybe. Kept, seen at review, and out
        # of everything that asks what you could do now.
        "someday": "backlog",
        "active": "active",
        # Held without expecting work — a condition you carry, a relationship you
        # keep. Live, and the one live status that is never *stalled*: nothing
        # available is the expected state, not a failure.
        "monitoring": "active",
        "waiting": "blocked",
        "paused": "blocked",
        "completed": "done",
        "cancelled": "cancelled",
    },
    "outcome": {
        "active": "active",
        "achieved": "done",
        "paused": "blocked",
        "dropped": "cancelled",
    },
    "area": {
        "active": "active",
        # Dormant, not dead — you still file work under a quiet area.
        "inactive": "blocked",
        "archived": "done",
    },
    "routine": {
        "active": "active",
        "paused": "blocked",
        "archived": "done",
    },
    "allergy": {
        "active": "active",
        "suspected": "active",
        "resolved": "done",
    },
    "insurance_plan": {
        "active": "active",
        # A lapsed plan should never be assignable to new claims/providers.
        "inactive": "done",
    },
    "organization": {
        "active": "active",
        "inactive": "blocked",
        "archived": "done",
    },
}

# A task's ending cause → phase. Total over `EndingCause`; `test_lifecycle.py`
# fails if one goes unclassified.
ENDINGS: dict[str, LifecyclePhase] = {
    "discharged": "done",
    "abandoned": "cancelled",
    "voided": "cancelled",
}

_CLOSED_PHASES: set[LifecyclePhase] = {"done", "cancelled"}


def phase_of(entity_type: str, status: str | None) -> LifecyclePhase | None:
    """The canonical phase for an entity's status, or None if unknown."""
    if status is None:
        return None
    return LIFECYCLE.get(entity_type, {}).get(status)


def is_open(entity_type: str, status: str | None) -> bool:
    """True unless the entity is in a terminal (done/cancelled) phase.

    Status-only: lifecycle facts stored as timestamps rather than a status value
    (``Event.cancelled_at``, ``Review.completed_at``, ``Area.archived_at``) are
    invisible here, as are types with no status column at all. Both cases report
    open, which is what callers filtering a picker want — absence of a terminal
    status is not evidence of one.
    """
    return phase_of(entity_type, status) not in _CLOSED_PHASES


def closed_statuses(entity_type: str) -> set[str]:
    """The statuses of ``entity_type`` that sit in a terminal phase.

    The set form the query layer wants (``status.notin_(...)``); derived so a
    router can never drift from the table the way ``tasks.py`` once did.
    """
    return statuses_in(entity_type, *_CLOSED_PHASES)


def statuses_in(entity_type: str, *phases: LifecyclePhase) -> set[str]:
    """The statuses of ``entity_type`` sitting in any of ``phases``.

    The general form of ``closed_statuses``, for callers whose question is not
    "is it over". ``Effort.next_action`` asks a wider one — a task that is
    blocked is not *available*, which is the same distinction GTD draws by
    keeping "waiting for" off the next-action lists.
    """
    return {s for s, p in LIFECYCLE.get(entity_type, {}).items() if p in phases}


# api/src/wild_life/lifecycle.py → api/lifecycle.json
TABLE_PATH = Path(__file__).resolve().parents[2] / "lifecycle.json"


def render() -> str:
    """The tables as JSON. Sorted so regenerating is deterministic — a diff here
    means the lifecycle really changed."""
    return (
        json.dumps(
            {"statuses": LIFECYCLE, "endings": ENDINGS}, indent=2, sort_keys=True
        )
        + "\n"
    )


def main() -> None:
    TABLE_PATH.write_text(render())
    print(f"wrote {TABLE_PATH}")


if __name__ == "__main__":
    main()
