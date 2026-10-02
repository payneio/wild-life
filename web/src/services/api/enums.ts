// The one runtime source for enum option lists.
//
// TypeScript unions are erased, so a dropdown still needs a real array at
// runtime — but that array no longer floats free. Each is checked with
// `satisfies readonly X[]` against the union generated from the API, so renaming
// a value on the backend breaks the build here instead of silently producing a
// dropdown option the API rejects.
//
// Both consumers read these: the detail layouts in `entities/`, and the create
// form's FieldSpecs in `fields.ts`. Listing them twice is how a value ends up
// offered in one surface and missing from the other.

import type {
  AllergySeverity,
  AllergyStatus,
  AllergyType,
  AreaStatus,
  HealthCategory,
  OutcomeKind,
  OutcomeStatus,
  MeasurementFrequency,
  MedType,
  MomentKind,
  OrgStatus,
  PlanStatus,
  PlanType,
  Priority,
  EffortStatus,
  ReviewType,
  RoutineStatus,
  TaskStatus,
} from "@/services/api/types"

export const PRIORITIES = ["low", "medium", "high", "urgent"] as const satisfies readonly Priority[]

// The closed set of acts. Here for the list *filter* only — nothing offers this
// as a control, because kind is written by the creating surface and never asked
// (see `KIND_LABEL` in lib/moments.ts for how each reads out loud).
export const MOMENT_KIND = [
  "reflection",
  "observation",
  "occasion",
  "exchange",
  "visit",
  "measurement",
  "dose",
  "activity",
  "completion",
  "withdrawal",
  "decision",
] as const satisfies readonly MomentKind[]


export const AREA_STATUS = [
  "active",
  "inactive",
  "archived",
] as const satisfies readonly AreaStatus[]

export const EFFORT_STATUS = [
  "active",
  // Held without expecting work — a condition you carry, a relationship you
  // keep. Still live, and never stalled for having nothing to do.
  "monitoring",
  // Not committed to — GTD's Someday/Maybe. Reviewed, never stalled, and out of
  // the launcher and every parent's next action.
  "someday",
  "waiting",
  "paused",
  "completed",
  "cancelled",
] as const satisfies readonly EffortStatus[]

export const TASK_STATUS = [
  "inbox",
  "planned",
  "in_progress",
  "waiting",
  "completed",
  "cancelled",
] as const satisfies readonly TaskStatus[]

export const OUTCOME_STATUS = [
  "active",
  "achieved",
  "paused",
  "dropped",
] as const satisfies readonly OutcomeStatus[]

export const OUTCOME_KIND = [
  "standard",
  "target",
] as const satisfies readonly OutcomeKind[]

export const ROUTINE_STATUS = [
  "active",
  "paused",
  "archived",
] as const satisfies readonly RoutineStatus[]

/** How often a metric is expected to be read. Its one effect is the review
 *  dashboard's "overdue for a reading" list, so the labels say that out loud
 *  rather than making you infer it from an adverb. */
export const MEASUREMENT_FREQUENCIES = [
  "daily",
  "weekly",
  "monthly",
  "quarterly",
  "yearly",
] as const satisfies readonly MeasurementFrequency[]

export const FREQUENCY_LABEL: Record<MeasurementFrequency, string> = {
  daily: "a day",
  weekly: "a week",
  monthly: "a month",
  quarterly: "a quarter",
  yearly: "a year",
}

export const REVIEW_TYPE = [
  "daily",
  "weekly",
  "monthly",
  "quarterly",
  "area",
  "effort",
] as const satisfies readonly ReviewType[]

export const HEALTH_CATEGORY = [
  "gastrointestinal",
  "cardiovascular",
  "dermatologic",
  "musculoskeletal",
  "urologic",
  "auditory",
  "mental_health",
  "other",
] as const satisfies readonly HealthCategory[]


export const MED_TYPE = [
  "prescription",
  "otc",
  "supplement",
] as const satisfies readonly MedType[]

export const PLAN_TYPE = [
  "medical",
  "dental",
  "vision",
  "pharmacy",
] as const satisfies readonly PlanType[]

export const ALLERGY_TYPE = [
  "medication",
  "food",
  "environmental",
  "other",
] as const satisfies readonly AllergyType[]

export const ALLERGY_SEVERITY = [
  "mild",
  "moderate",
  "severe",
  "unknown",
] as const satisfies readonly AllergySeverity[]

export const ALLERGY_STATUS = [
  "active",
  "suspected",
  "resolved",
] as const satisfies readonly AllergyStatus[]

export const ORG_STATUS = [
  "active",
  "inactive",
  "archived",
] as const satisfies readonly OrgStatus[]

export const PLAN_STATUS = ["active", "inactive"] as const satisfies readonly PlanStatus[]

// --- lists the API types as plain strings (no Literal on the backend) --------
export const ORG_TYPE = [
  "employer",
  "client",
  "vendor",
  "partner",
  "nonprofit",
  "school",
  "government",
  "community",
  "other",
] as const
export const LOCATION_CATEGORY = ["home", "work", "venue", "city", "other"] as const
export const RESOURCE_TYPE = [
  "link",
  "document",
  "book",
  "template",
  "tool",
  "account",
  "location",
  "reference",
] as const
