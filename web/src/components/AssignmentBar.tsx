import { useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { Check, Hand, Undo2, UserPlus } from "lucide-react"
import { EntityCombobox } from "@/components/EntityCombobox"
import { apiClient } from "@/services/api/client"
import type { MentionResult } from "@/services/api/mentions"
import type { Task } from "@/services/api/types"

type Event = "offered" | "accepted" | "declined" | "withdrawn"

/**
 * Who is holding this, and the four moves that change it — S21.
 *
 * `POST /tasks/{id}/assignment` has existed since the assignment lifecycle was
 * built and nothing could reach it: the task detail offered an `assignee_id`
 * picker, which sets who is holding it while saying nothing about whether they
 * agreed to. So a decline was unrecordable, and three weeks of silence looked
 * identical to three weeks of work.
 *
 * The four moves are deliberately not a status dropdown. **Delegation moves
 * Responsible and never Accountable**, so a decline ends the *assignment* and
 * returns responsibility — it does not end the commitment. A control that
 * offered "declined" among a task's statuses would say the opposite.
 */
// Data, not a component defined during render: a nested component is a new type
// every render, which remounts its subtree and loses focus mid-interaction.
const MOVES = [
  ["Accepted", "accepted", Check, "bg-emerald-50 text-emerald-700 hover:bg-emerald-100"],
  ["Declined", "declined", Hand, "bg-amber-50 text-amber-700 hover:bg-amber-100"],
  ["Withdraw", "withdrawn", Undo2, "bg-slate-100 text-slate-500 hover:bg-slate-200"],
] as const satisfies readonly (readonly [string, Event, typeof Check, string])[]

export function AssignmentBar({ task }: { task: Task }) {
  const qc = useQueryClient()
  const [offering, setOffering] = useState(false)
  const [busy, setBusy] = useState(false)

  const held = task.responsible_id ?? task.assignee_id ?? null

  const send = async (event: Event, personId?: string) => {
    setBusy(true)
    try {
      await apiClient.post(`/tasks/${task.id}/assignment`, {
        event,
        person_id: personId ?? null,
      })
      void qc.invalidateQueries()
    } finally {
      setBusy(false)
      setOffering(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {offering ? (
        <EntityCombobox
          intent="reference"
          type="person"
          placeholder="Offer it to…"
          onSelect={(r: MentionResult) => send("offered", r.id)}
          onClose={() => setOffering(false)}
        />
      ) : (
        <>
          <button
            type="button"
            disabled={busy}
            onClick={() => setOffering(true)}
            className="flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200 disabled:opacity-40"
          >
            <UserPlus size={12} />
            {held ? "Offer to someone else" : "Offer"}
          </button>
          {held &&
            MOVES.map(([label, event, Icon, tone]) => (
              <button
                key={event}
                type="button"
                disabled={busy}
                onClick={() => send(event)}
                className={`flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition disabled:opacity-40 ${tone}`}
              >
                <Icon size={12} />
                {label}
              </button>
            ))}
        </>
      )}
      {/* The commitment is yours whoever is holding it, and the bar says so
          rather than leaving the reader to infer it from an empty field. */}
      {!held && !offering && (
        <span className="text-xs text-slate-400">yours, unoffered</span>
      )}
    </div>
  )
}
