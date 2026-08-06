"""ORM models — import all so Base.metadata and Alembic see every table."""

from wild_life.models.auth import ApiToken
from wild_life.models.calendar import AttendeeResponse, SentInvite
from wild_life.models.core import Area, Program, Project, ProjectContributor
from wild_life.models.health import (
    Allergy,
    InsurancePlan,
    Medication,
)
from wild_life.models.protocols import Protocol
from wild_life.models.history import ChangeLog
from wild_life.models.knowledge import Decision, Resource
from wild_life.models.links import EntityLink
from wild_life.models.metric_groups import GroupMember, GroupReading, MetricGroup
from wild_life.models.metrics import Metric, MetricEntry
from wild_life.models.intentions import IntentionMoment, TaskObjective
from wild_life.models.locations import (
    GeocodeCache,
    Location,
    LocationPing,
    LocationVisit,
    PlaceCandidate,
)
from wild_life.models.moments import (
    CalendarRecord,
    Moment,
    MomentDose,
    MomentImage,
    MomentLink,
    MomentReading,
)
from wild_life.models.ops import ScheduledJob
from wild_life.models.outcomes import Outcome
from wild_life.models.organizations import Affiliation, Organization
from wild_life.models.people import Person
from wild_life.models.preferences import Preference
from wild_life.models.push import PushSubscription, SentNudge, SentReminder
from wild_life.models.requests import Request
from wild_life.models.reviews import Review
from wild_life.models.routines import Routine, RoutineInstance
from wild_life.models.tasks import Dependency, Task
from wild_life.models.tracking import Commitment, Delegation
from wild_life.models.whiteboard import Whiteboard

__all__ = [
    "Area",
    "Program",
    "Project",
    "ProjectContributor",
    "Task",
    "TaskObjective",
    "Routine",
    "RoutineInstance",
    "Outcome",
    "Medication",
    "Protocol",
    "InsurancePlan",
    "Allergy",
    "Metric",
    "MetricEntry",
    "MetricGroup",
    "GroupMember",
    "GroupReading",
    "SentInvite",
    "AttendeeResponse",
    "Preference",
    "ScheduledJob",
    "Whiteboard",
    "Person",
    "Organization",
    "Affiliation",
    "PushSubscription",
    "SentReminder",
    "SentNudge",
    "IntentionMoment",
    "Location",
    "LocationPing",
    "LocationVisit",
    "PlaceCandidate",
    "GeocodeCache",
    "Commitment",
    "Request",
    "Delegation",
    "Review",
    "Resource",
    "Decision",
    "EntityLink",
    "Moment",
    "MomentLink",
    "MomentImage",
    "MomentReading",
    "MomentDose",
    "CalendarRecord",
    "Dependency",
    "ChangeLog",
    "ApiToken",
]
