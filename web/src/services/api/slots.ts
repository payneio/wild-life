import { useOccurrences } from "@/services/api/hooks"
import { compareInstants, dayOf, endOfDay, startOfDay } from "@/lib/date"
import { isDayKey, slotKeyOf, type SlotKey } from "@/lib/moments"

/**
 * One occurrence of a series, addressed the way the model names it: `(rule,
 * slot)` — an instant for a timed series, a day for an all-day one. A projected
 * meeting has no row, so this is its only address.
 *
 * Re-read from the day's occurrences rather than passed through router state,
 * so a permalink opens the same as a click. `compareInstants`, not `===`: the
 * API answers `2026-07-30T08:30:00-07:00` and a URL's copy normalises to
 * `…T15:30:00Z` — the same instant, and two different strings. Text equality
 * found nothing and rendered "no longer on the calendar" over a meeting that
 * was plainly on the grid behind it. A day has one spelling, so it is equal or
 * it is not.
 */
export function useOccurrenceSlot(ruleId: string | undefined, key: SlotKey | null) {
  const day = key ? (isDayKey(key) ? key : dayOf(key)) : null
  const { data, isLoading } = useOccurrences(
    day ? { start: startOfDay(day), end: endOfDay(day) } : {},
    !!day,
  )
  const slot = (data ?? []).find((o) => {
    if (o.rule_id !== ruleId || !key) return false
    const own = slotKeyOf(o)
    if (!own) return false
    if (isDayKey(key) || isDayKey(own)) return own === key
    return compareInstants(own, key) === 0
  })
  return { slot, isLoading }
}
