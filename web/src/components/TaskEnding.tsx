import { Link } from "react-router-dom"
import { CircleCheck, CircleX } from "lucide-react"
import { useFields } from "@/components/record/context"
import { Resolution } from "@/components/TaskPlan"
import { formatDay, type Instant } from "@/lib/date"
import { routeFor } from "@/services/api/routes"
import type { EndingCause } from "@/services/api/types"

const SAID: Record<EndingCause, string> = {
  discharged: "Completed",
  abandoned: "Dropped — not doing it",
  voided: "Dropped — no longer applies",
}

/**
 * The ending, said once, under the name — and a way to the act that ended it,
 * which is where a later judgement of the ending belongs (`domain.md`: valence is
 * a moment about the intention, recorded later). Nothing while the task is open.
 */
export function TaskEndingLine() {
  const { row } = useFields(["ending", "ended_at", "ended_by"])
  const ending = row.ending as EndingCause | null
  if (!ending) return null
  const at = row.ended_at as Instant | null
  const by = row.ended_by as string | null
  const to = by ? routeFor("moment", by) : undefined
  const Icon = ending === "discharged" ? CircleCheck : CircleX
  const label = (
    <>
      {SAID[ending]}
      {at && <> · {formatDay(at)}</>}
    </>
  )
  return (
    <div className="space-y-1">
    <p
      className={`flex items-center gap-1.5 text-sm ${
        ending === "discharged" ? "text-emerald-700" : "text-slate-500"
      }`}
    >
      <Icon size={15} className="shrink-0" />
      {to ? (
        <Link to={to} className="hover:underline">
          {label}
        </Link>
      ) : (
        label
      )}
    </p>
    {/* How it went — the ending act's own words (S56). */}
    {by && <Resolution momentId={by} taskId={String(row.id)} />}
    </div>
  )
}
