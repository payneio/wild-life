import { Link } from "react-router-dom"
import { StatusBadge } from "@/components/cells"
import { dayLabel, dayOf, type CalendarDay } from "@/lib/date"
import { protocolState } from "@/lib/protocol"
import { useOutcomeCourses } from "@/services/api/hooks"

/**
 * What was tried against this outcome — the courses run in its service, each
 * with its window and how it ended (S16). Contribution, not satisfaction: a
 * course completed is not a claim made true; the readings above say that, and
 * each course's window is shaded on their charts.
 */
export function OutcomeCourses({ outcomeId }: { outcomeId: string }) {
  const courses = useOutcomeCourses(outcomeId).data ?? []
  if (courses.length === 0) return null
  return (
    <div className="space-y-1">
      <div className="text-xs font-medium text-slate-500">What was tried</div>
      <ul className="space-y-1 text-sm">
        {courses.map((p) => {
          const end = p.ended_at ? dayOf(p.ended_at) : p.end_date
          return (
            <li key={p.id} className="flex flex-wrap items-center gap-2">
              <Link className="font-medium text-slate-700 hover:underline" to={`/protocols/${p.id}`}>
                {p.name}
              </Link>
              <span className="text-xs text-slate-400">
                {p.start_date ? dayLabel(p.start_date as CalendarDay) : "no Day 1"}
                {end ? ` – ${dayLabel(end as CalendarDay)}` : " – now"}
              </span>
              <StatusBadge status={protocolState(p)} />
            </li>
          )
        })}
      </ul>
    </div>
  )
}
