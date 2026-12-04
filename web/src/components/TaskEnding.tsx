import { Link } from "react-router-dom"
import { CircleCheck, CircleX } from "lucide-react"
import { RefName } from "@/components/cells"
import { useFields } from "@/components/record/context"
import { formatDay, type Instant } from "@/lib/date"
import { routeFor } from "@/services/api/routes"
import { ENDING_SAID } from "@/entities/task/status"
import type { EndingCause } from "@/services/api/types"

/**
 * The ending, said once, under the name — and a way to the act that ended it,
 * which is where a later judgement of the ending belongs (`domain.md`: valence is
 * a moment about the intention, recorded later). Nothing while the task is open.
 */
export function TaskEndingLine() {
  const { row } = useFields(["ending", "ended_at", "ended_by", "ended_by_person_id"])
  const ending = row.ending as EndingCause | null
  if (!ending) return null
  const at = row.ended_at as Instant | null
  const by = row.ended_by as string | null
  // Who ended it, when that was not you: an agent acting on your behalf (S59).
  const actor = row.ended_by_person_id as string | null
  const to = by ? routeFor("moment", by) : undefined
  const Icon = ending === "discharged" ? CircleCheck : CircleX
  const label = (
    <>
      {ENDING_SAID[ending]}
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
      {actor && (
        <span className="text-slate-500">
          · by <RefName kind="people" id={actor} />, for you
        </span>
      )}
    </p>
    </div>
  )
}
