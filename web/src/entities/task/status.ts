import type { TaskStatus } from "@/services/api/types"

/**
 * How a task's status is offered: one control, every value on it.
 *
 * Split out so the reachability test can assert it covers `TaskStatus`. An
 * earlier lane offered four statuses of eight, which left `cancelled` and
 * `delegated` unsettable from the detail page; an overflow select fixed that,
 * and went once `inbox` did and the lane could hold the rest.
 */
export const STEPS: { value: TaskStatus; label: string }[] = [
  { value: "planned", label: "Planned" },
  { value: "in_progress", label: "In progress" },
  { value: "completed", label: "Done" },
  { value: "cancelled", label: "Cancelled" },
]
