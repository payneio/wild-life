import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { X } from "lucide-react"
import { EntityCombobox } from "@/components/EntityCombobox"
import { apiClient } from "@/services/api/client"
import type { MentionResult } from "@/services/api/mentions"
import type { Outcome } from "@/services/api/types"

/**
 * What this task or course is *for* — A9's means-end edge. A course serves
 * outcomes exactly as a task does (`api/docs/domain.md` → Contribution), and
 * the outcome reads both as what serves it — the courses as what was tried.
 *
 * The one thing this deliberately does not do is close anything. Contribution
 * is not satisfaction: an objective becomes true when its claim is true, never
 * because the tasks pointing at it are finished. Drafting, editing and
 * submitting do not publish the paper; publishing does. So this answers "what
 * is left before X" and stays silent on whether X holds.
 *
 * Optional by design. Plenty of what you do serves no declared end, and a task
 * that has to name one before it can exist is a task you stop capturing.
 */
export function Serves({ of }: { of: { type: "task" | "protocol"; id: string } }) {
  const qc = useQueryClient()
  const [picking, setPicking] = useState(false)
  const base = `/${of.type}s/${of.id}/objectives`
  const key = [`${of.type}s`, of.id, "objectives"]

  const { data: serving } = useQuery({
    queryKey: key,
    queryFn: () => apiClient.get<Outcome[]>(base),
  })

  // The outcome side reads these too — what serves it, what was tried.
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: key })
    void qc.invalidateQueries({ queryKey: ["outcomes"] })
  }

  const add = async (r: MentionResult) => {
    if (r.type !== "outcome") return
    await apiClient.put(`${base}/${r.id}`, {})
    setPicking(false)
    refresh()
  }

  const drop = async (outcomeId: string) => {
    await apiClient.delete(`${base}/${outcomeId}`)
    refresh()
  }

  return (
    <div className="space-y-2">
      {(serving ?? []).length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {(serving ?? []).map((o) => (
            <span
              key={o.id}
              className="flex items-center gap-1 rounded bg-emerald-50 px-1.5 py-0.5 text-xs text-emerald-800"
            >
              {o.statement}
              <button
                type="button"
                className="text-emerald-400 transition hover:text-red-600"
                title="No longer serves this"
                onClick={() => drop(o.id)}
              >
                <X size={11} />
              </button>
            </span>
          ))}
        </div>
      )}
      {picking ? (
        <EntityCombobox
          intent="reference"
          type="outcome"
          placeholder={
            of.type === "protocol" ? "Which outcome is this course for?" : "Which objective does this serve?"
          }
          onSelect={add}
          onClose={() => setPicking(false)}
        />
      ) : (
        <button
          type="button"
          onClick={() => setPicking(true)}
          className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200"
        >
          Serves…
        </button>
      )}
    </div>
  )
}
