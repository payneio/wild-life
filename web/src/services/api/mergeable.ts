import type { EntityType, MergeableType } from "@/services/api/types"

/**
 * Whether `/merge` will take this type at all.
 *
 * Taken from the API's own request schema, so it cannot drift from
 * `TYPE_TO_MODEL`. `Record` offers Merge for every registered object, which
 * included `moment` and `metric_group` — the API answers 400 for both, and
 * until the dialog learned to show an error it said nothing at all.
 */
export function isMergeable(type: EntityType): type is MergeableType {
  return MERGEABLE.has(type as MergeableType)
}

const MERGEABLE: ReadonlySet<MergeableType> = new Set([
  "person",
  "organization",
  "location",
  "area",
  "program",
  "project",
  "task",
  "routine",
  "outcome",
  "metric",
  "commitment",
  "request",
  "delegation",
  "review",
  "resource",
  "decision",
  "medication",
  "protocol",
  "insurance_plan",
  "allergy",
])
