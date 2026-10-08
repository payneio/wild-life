import { agoLabel, dayLabel, type CalendarDay } from "@/lib/date"
import { LOOKBACK_DAYS, type RoutineStanding } from "@/services/api/standing"

/**
 * How the steps behind one row stand, said once: paused, a run of missed days,
 * or when one was last done. A pause you declared and a silence nobody did read
 * differently on purpose — that is S9's whole question.
 */
export function StandingBadge({ steps }: { steps: RoutineStanding[] }) {
  if (steps.length === 0) return null
  const live = steps.filter((s) => s.live)
  if (live.length === 0) {
    return <span className="shrink-0 text-xs text-slate-400">paused</span>
  }
  // A step owed in a window lapses on a date, not by a run of days.
  const overdue = live
    .map((s) => s.overdue_since)
    .filter((d): d is CalendarDay => !!d)
    .sort()[0]
  if (overdue) {
    return (
      <span className="shrink-0 rounded bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-800">
        {live.length > 1 ? "a step: " : ""}overdue since {dayLabel(overdue)}
      </span>
    )
  }
  // The worst step speaks for the row, with its own last-done — combining one
  // step's misses with another's last-done said "60+ missed · last done today".
  const worst = live.reduce((a, b) => (b.missed_in_a_row > a.missed_in_a_row ? b : a))
  const since = (d: CalendarDay | null | undefined) => {
    const ago = d ? agoLabel(d) : undefined
    return ago ? `last done ${ago === "today" ? "today" : `${ago} ago`}` : "never done"
  }
  if (worst.missed_in_a_row >= 2) {
    // The count stops at the API's lookback; past it, say so rather than
    // report the window's width as a number of misses.
    const n = worst.missed_in_a_row
    const count = n >= LOOKBACK_DAYS - 1 ? `${LOOKBACK_DAYS}+` : String(n)
    const which = live.length > 1 ? "a step: " : ""
    return (
      <span className="shrink-0 rounded bg-amber-50 px-1.5 py-0.5 text-xs font-medium text-amber-800">
        {which}
        {count} missed · {since(worst.last_done)}
      </span>
    )
  }
  const last = live
    .map((s) => s.last_done)
    .filter((d): d is CalendarDay => !!d)
    .sort()
    .at(-1)
  const ago = last ? agoLabel(last) : undefined
  return (
    <span className="shrink-0 text-xs text-slate-400">
      {ago ? `done ${ago === "today" ? "today" : `${ago} ago`}` : "not yet done"}
    </span>
  )
}
