"""ORM models — import all so Base.metadata and Alembic see every table."""

from wild_life.models.auth import ApiToken
from wild_life.models.calendar import AttendeeResponse, SentInvite
from wild_life.models.core import Area, Effort
from wild_life.models.health import (
    Allergy,
    InsurancePlan,
    Medication,
)
from wild_life.models.protocols import Protocol, ProtocolObjective
from wild_life.models.recipes import Recipe, RecipeAim, RecipePractice, RecipeTask
from wild_life.models.history import ChangeLog
from wild_life.models.duplicates import NotDuplicate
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
    MomentMove,
    MomentReading,
)
from wild_life.models.ops import MailboxCursor, ScheduledJob
from wild_life.models.outcomes import Outcome, OutcomeTarget
from wild_life.models.pauses import Pause
from wild_life.models.organizations import Affiliation, Organization
from wild_life.models.people import Person
from wild_life.models.preferences import Preference
from wild_life.models.push import (
    Notification,
    PushSubscription,
    SentNudge,
    SentReminder,
)
from wild_life.models.reviews import Review
from wild_life.models.routines import Routine, RoutineInstance
from wild_life.models.tasks import Dependency, Task
from wild_life.models.whiteboard import Whiteboard

__all__ = [
    "Area",
    "Effort",
    "Task",
    "TaskObjective",
    "Routine",
    "RoutineInstance",
    "Outcome",
    "OutcomeTarget",
    "Pause",
    "Medication",
    "Protocol",
    "ProtocolObjective",
    "Recipe",
    "RecipeAim",
    "RecipePractice",
    "RecipeTask",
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
    "MailboxCursor",
    "ScheduledJob",
    "Whiteboard",
    "Person",
    "Organization",
    "Affiliation",
    "Notification",
    "PushSubscription",
    "SentReminder",
    "SentNudge",
    "IntentionMoment",
    "Location",
    "LocationPing",
    "LocationVisit",
    "PlaceCandidate",
    "GeocodeCache",
    "Review",
    "NotDuplicate",
    "EntityLink",
    "Moment",
    "MomentLink",
    "MomentImage",
    "MomentReading",
    "MomentDose",
    "MomentMove",
    "CalendarRecord",
    "Dependency",
    "ChangeLog",
    "ApiToken",
]
