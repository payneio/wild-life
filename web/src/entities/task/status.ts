import type { EndingCause, Task } from "@/services/api/types"

/**
 * The move out of each open status. Total over `TaskStatus`, so a status the API
 * adds does not compile until it has a way out — the check the old lane's
 * reachability test made, now made by the type. An earlier lane offered four
 * statuses of eight, and `cancelled` and `delegated` sat unreachable.
 */
export const STATUS_MOVE: Record<Task["status"], { label: string; to: Task["status"] }> = {
  planned: { label: "Start", to: "in_progress" },
  in_progress: { label: "Pause", to: "planned" },
}

/** How a task ended, said in words — under its name, and in its history. */
export const ENDING_SAID: Record<EndingCause, string> = {
  discharged: "Completed",
  abandoned: "Dropped — not doing it",
  voided: "Dropped — no longer applies",
}
