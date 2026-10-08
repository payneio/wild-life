import { useState } from "react"
import { Segmented } from "@/components/detail/kit"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { SLOTS, WEEKDAYS } from "@/lib/slots"
import type { Routine } from "@/services/api/types"

const R = recordFields<Routine>()

type Mode = "calendar" | "since" | "start"

const CALENDAR = ["timing", "days_of_week", "interval_days"] as const
const SINCE = ["since_last_min_days", "since_last_max_days"] as const
const START = ["from_start_days", "from_start_window_days"] as const

/** How the rule's columns say it is timed — or null when they say nothing yet. */
function modeOf(row: Record<string, unknown>): Mode | null {
  if (row.from_start_days != null) return "start"
  if (row.since_last_min_days != null || row.since_last_max_days != null) return "since"
  const calendar =
    (row.timing as string[] | undefined)?.length ||
    (row.days_of_week as string[] | undefined)?.length ||
    ((row.interval_days as number | undefined) ?? 1) !== 1
  return calendar ? "calendar" : null
}

/**
 * When a rule is owed, one of three ways (`api/docs/domain.md` → Rule).
 *
 * - **Calendar** — times of day, weekdays, every N days.
 * - **After last** — a window after the last time it was met: not before a
 *   minimum gap, due within a maximum. "Lipids every 3–12 months" is 90 and
 *   365, and a late draw moves the next one.
 * - **From start** — a one-off at an offset from the protocol's start, give or
 *   take: "week six ± a week" is 42 and 7.
 *
 * The rule is timed one way, so switching clears the others in one write —
 * the API refuses a mix. Which way is read off the columns whenever they say;
 * a rule that says nothing yet defers to what you last pressed, as a step's
 * kind does (`detailExtras.tsx`).
 */
export function RuleTiming() {
  const { row, save } = useFields([...CALENDAR, ...SINCE, ...START])
  const [intent, setIntent] = useState<Mode>("calendar")
  const mode = modeOf(row) ?? intent

  const choose = (m: Mode) => {
    setIntent(m)
    const clear: Record<string, unknown> = {}
    if (m !== "calendar") Object.assign(clear, { timing: [], days_of_week: [], interval_days: 1 })
    if (m !== "since") Object.assign(clear, { since_last_min_days: null, since_last_max_days: null })
    if (m !== "start") Object.assign(clear, { from_start_days: null, from_start_window_days: null })
    save(clear)
  }

  return (
    <>
      <div className="sm:col-span-2">
        <Segmented
          options={[
            { value: "calendar", label: "Calendar" },
            { value: "since", label: "After last" },
            { value: "start", label: "From start" },
          ]}
          value={mode}
          onChange={choose}
        />
      </div>
      {mode === "calendar" && (
        <>
          <R.MultiSelect field="timing" label="Times of day" options={SLOTS} />
          <R.MultiSelect field="days_of_week" label="Days (blank = every day)" options={WEEKDAYS} />
          <R.Number field="interval_days" label="Every N days" placeholder="1" />
        </>
      )}
      {mode === "since" && (
        <>
          <R.Number field="since_last_min_days" label="Not before (days after the last)" placeholder="90" />
          <R.Number field="since_last_max_days" label="Due within (days after the last)" placeholder="365" />
        </>
      )}
      {mode === "start" && (
        <>
          <R.Number field="from_start_days" label="Days after the start" placeholder="42" />
          <R.Number field="from_start_window_days" label="Give or take (days)" placeholder="7" />
        </>
      )}
    </>
  )
}
