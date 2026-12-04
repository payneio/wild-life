import type { CalendarDay, Instant, WallTime } from "@/lib/date"
import type {
  Allergy,
  Area,
  Entity,
  Outcome,
  InsurancePlan,
  Location,
  Medication,
  Metric,
  MetricGroup,
  Moment,
  Organization,
  Effort,
  Protocol,
  Review,
  Routine,
  Task,
} from "@/services/api/types"

/**
 * A complete row per converted entity, for the coverage suite.
 *
 * Each is annotated with its generated type, so the compiler rejects the fixture
 * the moment the API grows a required field — which is what keeps the coverage
 * assertion honest. A fixture that silently fell behind the schema would assert
 * completeness against a shape that no longer exists.
 */

const BASE = {
  id: "11111111-1111-1111-1111-111111111111",
  created_at: "2026-07-01T10:00:00Z" as Instant,
  updated_at: "2026-07-02T10:00:00Z" as Instant,
}


/** The principal: who answers for everything nobody else has taken on. */
const ME = "99999999-9999-4999-8999-999999999999"

export const TASK: Task = {
  ...BASE,
  title: "Renew the passport",
  description: "Photos, form DS-82, cheque",
  plan: "Photos at the pharmacy, then post the form",
  status: "planned",
  priority: "high",
  // Rank among siblings — set by the API, never left unset.
  position: 1024,
  accountable_owner_id: ME,
  responsible_id: ME,
  due_date: "2026-08-01" as CalendarDay,
  scheduled_date: "2026-07-28" as CalendarDay,
  not_before: null,
  scheduled_time: "09:30" as WallTime,
  estimated_minutes: 45,
  unavailable_because: null,
  done_when: "The form is posted",
  ending: null,
  ended_at: null,
  ended_by: null,
  ended_by_person_id: null,
  // Delivered by whoever holds it, and awaiting your check (S57).
  last_move: "deliver",
  last_move_at: "2026-07-20T15:00:00Z" as Instant,
  asked_of: null,
  protocol_id: null,
  scope_type: "effort" as const,
  scope_id: "33333333-3333-3333-3333-333333333333",
}


export const LOCATION: Location = {
  ...BASE,
  name: "Seattle passport agency",
  category: "venue",
  street: "915 2nd Ave",
  unit: null,
  city: "Seattle",
  region: "WA",
  postcode: "98104",
  country: "United States",
  description: "Appointment only",
  latitude: 47.6042,
  longitude: -122.3327,
  radius_m: 120,
  geo_dirty_at: null,
}

export const AREA: Area = {
  ...BASE,
  name: "Health",
  purpose: "Body and mind upkeep",
  status: "active",
  review_frequency: "weekly",
  accountable_owner_id: ME,
  responsible_lead_id: ME,
  archived_at: null,
}

export const REVIEW: Review = {
  ...BASE,
  review_type: "weekly",
  period_start: "2026-07-13" as CalendarDay,
  period_end: "2026-07-19" as CalendarDay,
  completed_at: null,
  observations: "Inbox stayed under control",
  decisions: null,
  risks: null,
  follow_up_actions: null,
  entities_reviewed: [],
}

export const ORGANIZATION: Organization = {
  ...BASE,
  name: "Northwest Dental",
  org_type: "vendor",
  status: "active",
  industry: "Healthcare",
  description: null,
  website: "https://example.com",
  email: null,
  phone: "206-555-0101",
  street: "100 Pine St",
  unit: "Floor 3",
  city: "Seattle",
  region: "WA",
  postcode: "98101",
  country: "United States",
}

export const MEDICATION: Medication = {
  ...BASE,
  name: "Ibuprofen",
  brand: "Advil",
  med_type: "otc",
  effort_id: null,
  prescriber_id: null,
  pharmacy_id: null,
  reason: "Inflammation",
  instructions: "With food",
  adjustments: null,
}

export const ALLERGY: Allergy = {
  ...BASE,
  substance: "Penicillin",
  allergy_type: "medication",
  severity: "severe",
  status: "active",
  reaction: "Hives, swelling",
  noted_on: "2019-03-11" as CalendarDay,
}

export const INSURANCE_PLAN: InsurancePlan = {
  ...BASE,
  name: "Premera Blue Cross PPO",
  plan_type: "medical",
  status: "active",
  organization_id: null,
  network: "PPO",
  member_id: "ABC123456",
  group_number: "1000042",
  rx_bin: "003858",
  rx_pcn: "A4",
  rx_group: "RX7890",
  phone: "800-555-0100",
}

export const PROTOCOL: Protocol = {
  ...BASE,
  name: "Heel rehab",
  purpose: "Pain-free walking",
  paused_since: null,
  effort_id: null,
  start_date: "2026-06-01" as CalendarDay,
  end_date: null,
  provider_id: null,
  adjustments: null,
  ending: null,
  ended_at: null,
  ended_by: null,
  clock_from: "2026-06-01" as CalendarDay,
  recipe_id: null,
}

export const METRIC: Metric = {
  ...BASE,
  name: "Resting heart rate",
  source: "manual",
  derivation: null,
  entity_type: "area",
  entity_id: "00000000-0000-4000-8000-000000000002",
  unit: "bpm",
  reference_min: null,
  reference_max: 65,
  data_source: "Watch",
  scale: null,
  meaningful_change: null,
  meaningful_change_pct: false,
  numerator_metric_id: null,
  denominator_metric_id: null,
}

export const METRIC_GROUP: MetricGroup = {
  ...BASE,
  name: "Lipid panel",
  entity_type: "effort",
  entity_id: "00000000-0000-0000-0000-0000000000aa",
  description: "Cholesterol and triglycerides, drawn together.",
}

export const EFFORT: Effort = {
  ...BASE,
  name: "Kitchen remodel",
  purpose: "Cabinets, counters, lighting",
  // One home: this one sits inside another effort, so its area is a walk up.
  area_id: null,
  parent_id: "22222222-2222-2222-2222-222222222222",
  position: 1024,
  status: "active",
  priority: "high",
  start_date: "2026-06-01" as CalendarDay,
  ended_date: null,
  paused_since: null,
  category: null,
  involves: [],
  accountable_owner_id: ME,
  responsible_lead_id: ME,
  review_frequency: null,
  next_action: "Confirm the cabinet order",
  next_action_task_id: "33333333-3333-3333-3333-333333333333",
  last_activity_date: "2026-07-20" as CalendarDay,
  last_activity_at: "2026-07-20T16:00:00Z" as Instant,
}

export const OUTCOME: Outcome = {
  ...BASE,
  statement: "Run a half marathon",
  kind: "target",
  description: null,
  entity_type: "area",
  entity_id: "00000000-0000-4000-8000-000000000001",
  status: "active",
  not_before: null,
  by_when: "2026-11-01" as CalendarDay,
  satisfied_at: null,
  ending_cause: null,
  ending_note: null,
  served_by: ["effort:22222222-2222-2222-2222-222222222222"],
  targets: [
    {
      ...BASE,
      outcome_id: BASE.id,
      metric_id: "00000000-0000-4000-8000-0000000000c1",
      target_min: 21,
      target_max: null,
      baseline: 5,
      position: 1024,
    },
  ],
}

export const ROUTINE: Routine = {
  ...BASE,
  name: "Heel stretches",
  status: "active",
  paused_since: null,
  area_id: null,
  effort_id: null,
  // Follows what the rule is *of*: no medication, so it generates activities.
  kind: "activity",
  // Null: this rule has no clock slot, so no zone to hold it in. Only a rule
  // that says when in the day (an occasion) needs one.
  timezone: null,
  expected_minutes: null,
  // The calendar family of the cadence — empty for a striding rule like this.
  months: [],
  day_of_month: null,
  week_of_month: null,
  // Optional since the generalisation — a rule may stand on its own, and a
  // protocol is a container that narrows it rather than what makes it a rule.
  protocol_id: "22222222-2222-2222-2222-222222222222",
  medication_id: null,
  metric_id: null,
  metric_group_id: null,
  replaces_id: null,
  since_last_min_days: null,
  since_last_max_days: null,
  from_start_days: null,
  from_start_window_days: null,
  responsible_id: ME,
  amount: null,
  unit: null,
  timing: ["morning", "evening"],
  days_of_week: [],
  interval_days: 1,
  start_date: "2026-06-01" as CalendarDay,
  end_date: null,
  sort_order: 0,
  rationale: null,
}

export const MOMENT: Moment = {
  ...BASE,
  kind: "observation",
  // Null is the owner, which is every moment a person writes. Non-null here so
  // the coverage test sees what an agent-written one renders.
  actor_token_id: "00000000-0000-4000-8000-0000000000aa",
  title: "Contractor call",
  body: "Walked through the cabinet options.",
  // On a day, as writing is: no instant stands in for it.
  started_at: null,
  ended_at: null,
  start_day: "2026-07-21" as CalendarDay,
  end_day: null,
  source: "authored",
  withdrawn_at: null,
  withdrawal_reason: null,
  source_ref: null,
  // Not part of a series: a moment only names a rule when it is that series'
  // anchor, or an occurrence something happened to.
  rule_id: null,
  occurrence_at: null,
  occurrence_day: null,
  links: [],
}


/** Shapes of one object whose layout is conditional, so coverage can check all
 *  of them. An Outcome renders different fields per kind — a standard has no
 *  deadline to miss and only a target has a baseline — so no single row
 *  can exercise the whole layout. */
export const VARIANTS: Record<string, Entity[]> = {
  // An occasion is its own representation, and its lead moves with the clock:
  // before it starts the job is settling the outside world, after it starts the
  // job is what happened. Three shapes, because the branch that renders the
  // RSVP is not the branch that renders what came of it.
  moment: [
    MOMENT,
    {
      ...MOMENT,
      kind: "occasion",
      title: "Team sync",
      started_at: "2026-07-21T12:00:00Z" as Instant,
      ended_at: "2026-07-21T13:00:00Z" as Instant,
      start_day: null,
    } satisfies Moment,
    // All day, over days: the editor shows first and last day, not instants.
    {
      ...MOMENT,
      kind: "occasion",
      title: "Julefest",
      start_day: "2026-12-05" as CalendarDay,
      end_day: "2026-12-07" as CalendarDay,
    } satisfies Moment,
    {
      ...MOMENT,
      kind: "occasion",
      title: "Orientation",
      // Far enough out that the "before" branch is stable however long this
      // suite outlives the person who wrote it.
      started_at: "2099-01-01T17:00:00Z" as Instant,
      ended_at: "2099-01-01T18:00:00Z" as Instant,
      start_day: null,
      withdrawn_at: "2098-12-01T09:00:00Z" as Instant,
      withdrawal_reason: "The venue closed",
    } satisfies Moment,
  ],
  // A derived metric has no entry box and no cadence to be nagged about, so its
  // layout differs from a hand-logged one.
  metric: [
    METRIC,
    {
      ...METRIC,
      name: "Tasks shipped per week",
      source: "derived",
      derivation: "task_throughput",
      unit: "tasks/week",
    } satisfies Metric,
    // A ratio reads two other metrics, so it renders operand pickers that no
    // other shape does.
    {
      ...METRIC,
      name: "Cholesterol / HDL",
      source: "derived",
      derivation: "ratio",
      unit: null,
      numerator_metric_id: "00000000-0000-0000-0000-0000000000b1",
      denominator_metric_id: "00000000-0000-0000-0000-0000000000b2",
    } satisfies Metric,
  ],
  // A condition is an effort, so an effort has a clinical shape too — the
  // Clinical section only renders once the effort says it is one.
  effort: [
    EFFORT,
    {
      ...EFFORT,
      category: "gastrointestinal",
      involves: ["medication", "protocol"],
    } satisfies Effort,
  ],
  outcome: ([
    OUTCOME,
    { ...OUTCOME, kind: "standard", by_when: null },
    {
      ...OUTCOME,
      kind: "standard",
      statement: "Final inspection signed off",
      targets: [],
      by_when: null,
      satisfied_at: null,
    },
  ] satisfies Outcome[]),
}

/** Keyed by `EntityDef.key`. Every def carrying a `detail` needs an entry. */
export const RECIPE = {
  ...BASE,
  name: "Botanical course",
  purpose: "Methane down",
  length_days: 32,
  adjustments: null,
}

export const FIXTURES: Record<string, Entity> = {
  recipe: RECIPE as unknown as Entity,
  effort: EFFORT,
  outcome: OUTCOME,
  routine: ROUTINE,
  moment: MOMENT,
  medication: MEDICATION,
  allergy: ALLERGY,
  insurancePlan: INSURANCE_PLAN,
  protocol: PROTOCOL,
  metric: METRIC,
  metricGroup: METRIC_GROUP,
  task: TASK,
  location: LOCATION,
  area: AREA,
  review: REVIEW,
  organization: ORGANIZATION,
}
