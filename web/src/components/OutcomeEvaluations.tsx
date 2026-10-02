import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/services/api/client"
import { formatInstant } from "@/lib/format"
import type { Instant } from "@/lib/date"

interface Evaluation {
  id: string
  evaluated_at: Instant
  holds: boolean | null
  note: string | null
}

const VERDICT: { holds: boolean | null; label: string; tone: string }[] = [
  { holds: true, label: "Holds", tone: "text-emerald-700" },
  { holds: false, label: "Doesn't", tone: "text-red-700" },
  { holds: null, label: "Can't tell", tone: "text-slate-500" },
]

/**
 * A claim's truth history — S16's "one history", read from where it is kept.
 *
 * Judgements were written (the review's "Claims to judge", S18) and read by
 * nothing: no surface ever fetched `/outcomes/{id}/evaluations`, so a standard
 * judged every month showed none of it on its own page. Three answers, as S18
 * asks — "can't tell" is kept apart from "no", because it marks a claim that is
 * badly worded rather than one that failed — and answering joins the history
 * rather than closing anything.
 */
export function OutcomeEvaluations({ outcomeId }: { outcomeId: string }) {
  const qc = useQueryClient()
  const [busy, setBusy] = useState(false)
  const { data } = useQuery({
    queryKey: ["outcomes", outcomeId, "evaluations"],
    queryFn: () => apiClient.get<Evaluation[]>(`/outcomes/${outcomeId}/evaluations`),
  })
  const judge = async (holds: boolean | null) => {
    setBusy(true)
    try {
      await apiClient.post(`/outcomes/${outcomeId}/evaluations`, { holds })
      void qc.invalidateQueries({ queryKey: ["outcomes"] })
    } finally {
      setBusy(false)
    }
  }
  const rows = [...(data ?? [])].sort((a, b) => b.evaluated_at.localeCompare(a.evaluated_at))
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <span className="text-slate-500">Today it</span>
        {VERDICT.map((v) => (
          <button
            key={v.label}
            type="button"
            disabled={busy}
            onClick={() => judge(v.holds)}
            className="rounded-md border border-slate-200 px-2 py-0.5 font-medium text-slate-600 transition hover:border-slate-300 hover:bg-slate-50 disabled:opacity-50"
          >
            {v.label.toLowerCase()}
          </button>
        ))}
      </div>
      {rows.length === 0 ? (
        <p className="text-xs text-slate-400">Never judged.</p>
      ) : (
        <ul className="space-y-0.5 text-xs">
          {rows.map((e) => {
            const v = VERDICT.find((x) => x.holds === e.holds) ?? VERDICT[2]
            return (
              <li key={e.id} className="flex gap-2">
                <span className="w-28 shrink-0 text-slate-400">{formatInstant(e.evaluated_at)}</span>
                <span className={`font-medium ${v.tone}`}>{v.label}</span>
                {e.note && <span className="truncate text-slate-500">{e.note}</span>}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
