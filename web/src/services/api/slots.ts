import { useOccurrences } from "@/services/api/hooks"
import { compareInstants, dayOf, endOfDay, startOfDay, type Instant } from "@/lib/date"

/**
 * One occurrence of a series, addressed the way the model names it: `(rule,
 * occurrence_at)`. A projected meeting has no row, so this is its only address.
 *
 * Re-read from the day's occurrences rather than passed through router state,
 * so a permalink opens the same as a click. `compareInstants`, not `===`: the
 * API answers `2026-07-30T08:30:00-07:00` and a URL's copy normalises to
 * `…T15:30:00Z` — the same instant, and two different strings. Text equality
 * found nothing and rendered "no longer on the calendar" over a meeting that
 * was plainly on the grid behind it.
 */
export function useOccurrenceSlot(ruleId: string | undefined, occ: Instant | null) {
  const day = occ ? dayOf(occ) : null
  const { data, isLoading } = useOccurrences(
    day ? { start: startOfDay(day), end: endOfDay(day) } : {},
    !!day,
  )
  const slot = (data ?? []).find(
    (o) =>
      o.rule_id === ruleId &&
      !!o.occurrence_at &&
      !!occ &&
      compareInstants(o.occurrence_at, occ) === 0,
  )
  return { slot, isLoading }
}
