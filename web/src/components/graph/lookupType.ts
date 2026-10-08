import type { LookupKey } from "@/services/api/lookups"
import type { EntityType } from "@/services/api/types"

/** The one place that bridges the form/read `LookupKey` vocabulary to the
 *  registry-driven `EntityType` used by search, routing, and quick-create.
 *  Only `people` diverges (→ `person`); the rest are identity. */
export const LOOKUP_TO_TYPE: Record<LookupKey, EntityType> = {
  area: "area",
  effort: "effort",
  task: "task",
  people: "person",
  outcome: "outcome",
  metric: "metric",
  panel: "metric_group",
  organization: "organization",
  location: "location",
  medication: "medication",
  protocol: "protocol",
}
