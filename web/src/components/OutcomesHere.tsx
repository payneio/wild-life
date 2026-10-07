import { useState } from "react"
import { Link } from "react-router-dom"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Check, HelpCircle, Plus, X } from "lucide-react"
import { apiClient } from "@/services/api/client"
import { outcomes } from "@/services/api/hooks"
import { byLifecycle } from "@/services/api/lifecycle"
import { routeFor } from "@/services/api/routes"
import { agoLabel, type Instant } from "@/lib/date"
import { cn } from "@/lib/utils"
import type { Evaluation, Outcome } from "@/services/api/types"

/** What a metric-backed verdict says, in words. */
const STATE: Record<string, [string, string]> = {
  met: ["in range", "text-emerald-700"],
  achieved: ["achieved", "text-emerald-700"],
  on_pace: ["on pace", "text-emerald-700"],
  breached: ["out of range", "text-red-700"],
  behind: ["behind", "text-amber-700"],
  overdue: ["overdue", "text-red-700"],
  in_progress: ["in progress", "text-slate-500"],
  no_readings: ["no readings yet", "text-slate-400"],
}

/**
 * What must be true here — under the purpose, which says what the scope means.
 *
 * Each claim says where it stands, so the list answers more than its names:
 * a metric's verdict, or your last judgement and when (S18), or that nothing can
 * ever change its truth (S19, inert). A claim judged at review takes its answer
 * here in one click — holds, doesn't, can't tell — and the answer joins its
 * history rather than closing anything.
 */
export function OutcomesHere({
  type,
  id,
  kind,
}: {
  type: "area" | "effort"
  id: string
  /** What a new claim here is: an area keeps standards, an effort aims at targets. */
  kind: Outcome["kind"]
}) {
  const listed = outcomes.useList({ entity_type: type, entity_id: id })
  const rows = byLifecycle("outcome", (listed.data ?? []) as Outcome[])
  const [adding, setAdding] = useState(false)
  const [text, setText] = useState("")
  const create = outcomes.useCreate()

  const add = () => {
    const statement = text.trim()
    if (!statement) return
    create.mutate(
      { statement, kind, entity_type: type, entity_id: id },
      { onSuccess: () => setText("") },
    )
  }

  return (
    <section className="space-y-1.5">
      <div className="flex items-center justify-between">
        <h3 className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
          What must be true
        </h3>
        <button
          type="button"
          onClick={() => setAdding((v) => !v)}
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs text-slate-500 hover:bg-slate-100"
        >
          <Plus size={12} /> Add
        </button>
      </div>
      {rows.length === 0 && !adding && (
        <p className="text-sm text-slate-400">No claims yet.</p>
      )}
      <ul className="space-y-1">
        {rows.map((o) => (
          <OutcomeLine key={o.id} outcome={o} />
        ))}
      </ul>
      {adding && (
        <input
          autoFocus
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") add()
            if (e.key === "Escape") setAdding(false)
          }}
          placeholder={kind === "standard" ? "A standard to hold…" : "Something to make true…"}
          className="w-full rounded-lg border border-slate-200 bg-surface px-3 py-1.5 text-sm outline-none focus:border-indigo-400"
        />
      )}
    </section>
  )
}

function OutcomeLine({ outcome }: { outcome: Outcome }) {
  const qc = useQueryClient()
  const { data: ev } = useQuery({
    queryKey: ["outcomes", "evaluation", outcome.id],
    queryFn: () => apiClient.get<Evaluation>(`/outcomes/${outcome.id}/evaluation`),
  })
  const judge = async (holds: boolean | null) => {
    await apiClient.post(`/outcomes/${outcome.id}/evaluations`, { holds })
    void qc.invalidateQueries({ queryKey: ["outcomes"] })
  }
  // Judged at review: a standard nothing measures, on a scope that is reviewed.
  const judged = outcome.kind === "standard" && !outcome.metric_id && ev && !ev.inert

  let said: [string, string] | null = null
  if (ev?.inert) said = ["inert — nothing will ever ask", "text-slate-400"]
  else if (judged) {
    const when = ev.last_judged_at ? agoLabel(ev.last_judged_at as Instant) : null
    said = !ev.last_judged_at
      ? ["not yet judged", "text-slate-400"]
      : [
          `${ev.last_holds === true ? "holds" : ev.last_holds === false ? "doesn't hold" : "couldn't tell"} · ${when === "today" ? "today" : `${when} ago`}`,
          ev.last_holds === true
            ? "text-emerald-700"
            : ev.last_holds === false
              ? "text-red-700"
              : "text-amber-700",
        ]
  } else if (ev && STATE[ev.state]) said = STATE[ev.state]

  return (
    <li className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-slate-100 bg-surface px-3 py-1.5">
      <Link
        to={routeFor("outcome", outcome.id) ?? "#"}
        className="min-w-0 flex-1 text-sm text-slate-800 hover:text-indigo-700"
      >
        {outcome.statement}
      </Link>
      {said && <span className={cn("text-xs", said[1])}>{said[0]}</span>}
      {judged && (
        <span className="flex gap-0.5" aria-label="Judge it now">
          <JudgeButton label="Holds" onClick={() => judge(true)}>
            <Check size={13} />
          </JudgeButton>
          <JudgeButton label="Doesn't hold" onClick={() => judge(false)}>
            <X size={13} />
          </JudgeButton>
          <JudgeButton label="Can't tell" onClick={() => judge(null)}>
            <HelpCircle size={13} />
          </JudgeButton>
        </span>
      )}
    </li>
  )
}

function JudgeButton({
  label,
  onClick,
  children,
}: {
  label: string
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      onClick={onClick}
      className="rounded p-1 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
    >
      {children}
    </button>
  )
}
