// The public type surface for the API.
//
// Entity shapes are GENERATED from the API's OpenAPI document (`pnpm gen:api` →
// `schema.gen.ts`), so they cannot drift from what the routers actually return.
// This module only *names* them — `Task` reads better than
// `components["schemas"]["TaskRead"]` at 100+ call sites.
//
// Enum unions are derived from the entity that carries them, so adding a status
// on the backend widens the union here automatically.

import type { Instant } from "@/lib/date"
import type { components } from "@/services/api/schema.gen"

type S = components["schemas"]

export type ID = string

/** The structural base every persisted record satisfies. Not a spec schema —
 *  the API repeats these three fields on each Read model rather than composing. */
export interface Entity {
  id: ID
  created_at: Instant
  updated_at: Instant
}

// --- entities ---------------------------------------------------------------
export type Area = S["AreaRead"]
export type Effort = S["EffortRead"]
export type Task = S["TaskRead"]
export type Person = S["PersonRead"]
export type Organization = S["OrganizationRead"]
export type Location = S["LocationRead"]
export type LocationVisit = S["LocationVisitRead"]
export type Presence = S["Presence"]
export type TrackPoint = S["TrackPoint"]
export type IngestStatus = S["IngestStatus"]
export type PlaceCandidate = S["PlaceCandidateRead"]
export type PromoteResult = S["PromoteResult"]
export type Identification = S["Identification"]
export type Affiliation = S["AffiliationRead"]
export type Routine = S["RoutineRead"]
export type RoutineInstance = S["RoutineInstanceRead"]
export type Outcome = S["OutcomeRead"]
export type Metric = S["MetricRead"]
export type MetricGroup = S["MetricGroupRead"]
export type GroupMember = S["GroupMemberRead"]
export type GroupReading = S["GroupReadingRead"]
export type MetricEntry = S["MetricEntryRead"]
export type Moment = S["MomentRead"]
export type MomentImage = S["MomentImageRead"]
/** One thing a moment involves, the manner of it, and what the pairing produced.
 *  The payload fields are read-only — absent when writing, which is why the same
 *  type serves both. */
export type MomentLink = S["MomentLinkRead"]
export type Review = S["ReviewRead"]
export type Medication = S["MedicationRead"]
export type Protocol = S["ProtocolRead"]
export type Pause = S["PauseRead"]
export type Recipe = S["RecipeRead"]
export type RecipePractice = S["RecipePracticeRead"]
export type RecipeTask = S["RecipeTaskRead"]
export type RecipeAim = S["RecipeAimRead"]
export type RecipeApplied = S["RecipeApplied"]
export type InsurancePlan = S["InsurancePlanRead"]
export type Allergy = S["AllergyRead"]

// --- value shapes carried on entities ---------------------------------------
export type ContactMethod = S["ContactMethod"]
export type ImportantDate = S["ImportantDate"]
export type GuestStatus = S["GuestStatus"]
export type RegimenEntry = S["RegimenEntry"]

/** Who the current token acts as — see `useSelfPersonId`. */
export type Identity = S["IdentityRead"]

// --- computed responses -----------------------------------------------------
export type Evaluation = S["Evaluation"]
export type SeriesPoint = S["SeriesPoint"]
export type DerivationInfo = S["DerivationInfo"]
export type MetricSource = Metric["source"]
export type DerivationKey = NonNullable<Metric["derivation"]>
export type DashRow = S["DashRow"]
export type ReviewDashboard = S["ReviewDashboard"]
export type JobStanding = S["JobStanding"]
/** What the app told you (S50). Named so it doesn't shadow the DOM `Notification`. */
export type AppNotification = S["NotificationRead"]
export type NotificationList = S["NotificationList"]

// --- enums (derived from the entity that carries them) ----------------------
export type Priority = Task["priority"]
export type AreaStatus = Area["status"]
export type EffortStatus = Effort["status"]
export type HealthCategory = NonNullable<Effort["category"]>
export type TaskStatus = Task["status"]
export type EndingCause = NonNullable<Task["ending"]>
export type DropCause = S["TaskDrop"]["cause"]
export type RoutineStatus = Routine["status"]
export type RoutineInstanceStatus = RoutineInstance["status"]
export type OutcomeStatus = Outcome["status"]
export type OutcomeKind = Outcome["kind"]
export type OrgStatus = Organization["status"]
export type ReviewType = Review["review_type"]
// Read off a moment link, which is now the canonical soft-polymorphic reference
// in the model: every involvement flows through one, so the union cannot name a
// type a moment link can't point at.
export type EntityType = MomentLink["entity_type"]
/** The types `/merge` accepts — narrower than `EntityType`, and taken from the
 *  API's own schema so the two cannot drift. `Record` offered Merge for every
 *  registered object, including `moment` and `metric_group`, which the API
 *  refuses. */
export type MergeableType = components["schemas"]["MergeRequest"]["type"]

// --- moments ----------------------------------------------------------------
/** The act a moment *is* — never its subject, its target type, or its tense. */
export type MomentKind = Moment["kind"]
/** How a moment involves a thing: participant · place · subject · mention. */
export type MomentRole = MomentLink["role"]
export type MomentSource = Moment["source"]
/** One thing on the calendar, however it came to be there — a stored moment, an
 *  expanded wire rule, or a projection of one of ours. */
export type Occurrence = S["Occurrence"]
export type CalendarRecord = S["CalendarRecordRead"]
export type RecurrenceScope = "this" | "following" | "all"

// --- health enums -----------------------------------------------------------
export type MedType = Medication["med_type"]
export type PlanType = NonNullable<InsurancePlan["plan_type"]>
export type PlanStatus = InsurancePlan["status"]
export type AllergyType = NonNullable<Allergy["allergy_type"]>
export type AllergySeverity = NonNullable<Allergy["severity"]>
export type AllergyStatus = Allergy["status"]

/** Where a course stands, read off its window, its pauses and its ending act
 *  (`lib/protocol.ts`). Display state, not an API enum. */
export type ProtocolState =
  | "planned"
  | "active"
  | "paused"
  | "completed"
  | "stopped"
  | "voided"
  | "ran out"
