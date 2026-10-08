"""Unit tests for the canonical lifecycle-phase mapping (no DB)."""

import json
from typing import Any, get_args

import pytest

from wild_life.lifecycle import (
    ENDINGS,
    LIFECYCLE,
    closed_statuses,
    is_open,
    phase_of,
    render,
)
from wild_life.schemas.common import (
    AreaStatus,
    EffortStatus,
    EndingCause,
    OutcomeStatus,
    RoutineStatus,
    TaskStatus,
)
from wild_life.schemas.health import AllergyStatus, PlanStatus
from wild_life.schemas.organizations import OrgStatus

# Every entity whose status vocabulary the table must classify. Adding a
# status-bearing entity means adding it here — the parity test below then makes
# leaving it unclassified impossible.
STATUS_UNIONS: dict[str, Any] = {
    "task": TaskStatus,
    "effort": EffortStatus,
    "outcome": OutcomeStatus,
    "area": AreaStatus,
    "routine": RoutineStatus,
    "allergy": AllergyStatus,
    "insurance_plan": PlanStatus,
    "organization": OrgStatus,
}


def test_phase_mapping() -> None:
    assert phase_of("task", "planned") == "backlog"
    assert phase_of("task", "in_progress") == "active"
    assert phase_of("effort", "waiting") == "blocked"
    # A pause is a dated span, not a status (`models.pauses`).
    assert phase_of("effort", "paused") is None
    # Held without expecting work is still live — never stalled, never over.
    assert phase_of("effort", "monitoring") == "active"
    assert phase_of("task", "bogus") is None
    assert phase_of("unknown_entity", "x") is None
    assert phase_of("task", None) is None


def test_is_open() -> None:
    assert is_open("task", "in_progress")
    assert not is_open("effort", "completed")
    assert not is_open("effort", "cancelled")


def test_every_ending_is_classified() -> None:
    """A task ends by an act, not a status; each cause still needs a phase."""
    assert set(get_args(EndingCause)) == set(ENDINGS)
    assert ENDINGS["discharged"] == "done"


@pytest.mark.parametrize("entity_type,union", STATUS_UNIONS.items())
def test_every_status_is_classified(entity_type: str, union: Any) -> None:
    """The omission-impossible guard.

    Equality, not subset: a new status in a `Literal` fails until it is given a
    phase, and a stale entry for a removed status fails too. Without this, an
    unclassified status silently reports "open" and quietly leaks a dead record
    back into every picker.
    """
    assert set(get_args(union)) == set(LIFECYCLE[entity_type])


def test_no_unclassified_entities_in_table() -> None:
    """The table may not classify an entity the test doesn't know about — that
    would mean a status vocabulary drifting with nothing checking it."""
    assert set(LIFECYCLE) == set(STATUS_UNIONS)


def test_closed_statuses() -> None:
    # No status closes a task: it ends by an act (`Task.ending`).
    assert closed_statuses("task") == set()
    assert closed_statuses("effort") == {"completed", "cancelled"}
    # Dormant is not closed — you still file work under an inactive area/org.
    assert closed_statuses("area") == {"archived"}
    assert closed_statuses("organization") == {"archived"}
    assert closed_statuses("unknown_entity") == set()


def test_render_is_deterministic_json() -> None:
    """The web app compiles this into `lifecycle.gen.ts`; it must be stable."""
    assert json.loads(render()) == {"statuses": LIFECYCLE, "endings": ENDINGS}
    assert render() == render()
