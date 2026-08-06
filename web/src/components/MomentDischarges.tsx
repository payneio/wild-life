import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { CheckCircle2, X } from "lucide-react"
import { EntityCombobox } from "@/components/EntityCombobox"
import { apiClient } from "@/services/api/client"
import type { MentionResult } from "@/services/api/mentions"
import type { Task } from "@/services/api/types"

/**
 * What this act finished — S14.
 *
 * A library book, a prescription and a parcel are three commitments in three
 * scopes, and one Saturday trip discharges all three. The M:N has been data
 * since the means-end phase; the only writer was a task's own completion, which
 * writes exactly one edge, so the case the table was built for could not be
 * entered.
 *
 * Attaching a task here *finishes* it, dated by the act rather than by now —
 * recording Saturday's errands on Sunday must not date them Sunday. And the act
 * becomes the finishing act: no separate completion moment is written, because
 * two moments claiming to have finished the same thing is the same
 * one-fact-two-writers defect arriving by a new route.
 */
export function MomentDischarges({ momentId }: { momentId: string }) {
  const qc = useQueryClient()
  const [picking, setPicking] = useState(false)

  const { data: discharged } = useQuery({
    queryKey: ["moments", momentId, "discharges"],
    queryFn: () => apiClient.get<Task[]>(`/moments/${momentId}/discharges`),
  })

  const refresh = () => qc.invalidateQueries()

  const add = async (r: MentionResult) => {
    if (r.type !== "task") return
    await apiClient.put(`/moments/${momentId}/discharges/${r.id}`, {})
    setPicking(false)
    refresh()
  }

  const drop = async (taskId: string) => {
    await apiClient.delete(`/moments/${momentId}/discharges/${taskId}`)
    refresh()
  }

  return (
    <div className="space-y-2">
      {(discharged ?? []).length > 0 && (
        <ul className="space-y-1">
          {(discharged ?? []).map((t) => (
            <li
              key={t.id}
              className="flex items-center gap-2 rounded-lg bg-emerald-50 px-2 py-1 text-sm text-emerald-900"
            >
              <CheckCircle2 size={13} className="shrink-0 text-emerald-600" />
              <span className="min-w-0 flex-1 truncate">{t.title}</span>
              <button
                type="button"
                title="This didn't finish it after all — reopens the commitment"
                className="shrink-0 text-emerald-400 transition hover:text-red-600"
                onClick={() => drop(t.id)}
              >
                <X size={12} />
              </button>
            </li>
          ))}
        </ul>
      )}
      {picking ? (
        <EntityCombobox
          intent="reference"
          type="task"
          placeholder="What did this finish?"
          onSelect={add}
          onClose={() => setPicking(false)}
        />
      ) : (
        <button
          type="button"
          onClick={() => setPicking(true)}
          className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200"
        >
          This finished…
        </button>
      )}
    </div>
  )
}
