import type { TaskStatus } from "@/services/api/types"

/**
 * How a task's status is offered: one control, every value on it.
 *
 * Only the open states. A task ends by an act — Complete, or Drop with its
 * cause — not by moving along this lane (`components/TaskEnding.tsx`), so done
 * and dropped are not positions here. Split out so the reachability test can
 * assert the lane covers `TaskStatus`.
 */
export const STEPS: { value: TaskStatus; label: string }[] = [
  { value: "planned", label: "Planned" },
  { value: "in_progress", label: "In progress" },
]
