import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { X } from "lucide-react"
import { EntityCombobox } from "@/components/EntityCombobox"
import { useField } from "@/components/record/context"
import { apiClient } from "@/services/api/client"
import { routeFor } from "@/services/api/routes"
import type { MentionResult } from "@/services/api/mentions"
import type { Task } from "@/services/api/types"

const REASON: Record<string, string> = {
  not_yet: "Not yet — its earliest start has not arrived.",
  blocked: "Blocked — waiting on an open task, or on someone's answer.",
  held: "Held by someone else.",
}

/**
 * What this task waits on — the one way to say it (S45).
 *
 * "Waiting" was a status you set by hand, a single blocker field, and a free
 * text box, and the next action read two of the three. Now a task waits on
 * other tasks, listed here; on a person's answer while an offer to them is open
 * (the Ownership moves below write that); and on its earliest start. Whether it
 * is waiting is read off those, never set — so it clears itself the moment the
 * thing it waits on is done. Waiting on the world ("the K-1 arrives") is a task
 * too, completed when it happens.
 */
export function TaskBlockers({ task }: { task: Task }) {
  // Through the record's field binding, so coverage sees the reason rendered.
  const { value: why } = useField("unavailable_because")
  const qc = useQueryClient()
  const [picking, setPicking] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { data: blockers } = useQuery({
    queryKey: ["tasks", task.id, "blockers"],
    queryFn: () => apiClient.get<Task[]>(`/tasks/${task.id}/blockers`),
  })
  const refresh = () => qc.invalidateQueries({ queryKey: ["tasks"] })

  const add = async (r: MentionResult) => {
    if (r.type !== "task") return
    setError(null)
    try {
      await apiClient.put(`/tasks/${task.id}/blockers/${r.id}`, {})
      setPicking(false)
      void refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not add that")
    }
  }
  const drop = async (blockerId: string) => {
    await apiClient.delete(`/tasks/${task.id}/blockers/${blockerId}`)
    void refresh()
  }

  return (
    <div className="space-y-2">
      {typeof why === "string" && <p className="text-xs text-amber-700">{REASON[why]}</p>}
      {(blockers ?? []).length > 0 && (
        <ul className="space-y-1">
          {(blockers ?? []).map((b) => {
            // Ended either way — finished or let go — and no longer holding this.
            const done = b.ending != null
            return (
              <li key={b.id} className="flex items-center gap-2 text-sm">
                <Link
                  to={routeFor("task", b.id) ?? "#"}
                  className={done ? "text-slate-400 line-through" : "text-slate-700 hover:text-indigo-700"}
                >
                  {b.title}
                </Link>
                <button
                  type="button"
                  title="No longer waits on this"
                  onClick={() => drop(b.id)}
                  className="text-slate-300 transition hover:text-red-600"
                >
                  <X size={12} />
                </button>
              </li>
            )
          })}
        </ul>
      )}
      {picking ? (
        <EntityCombobox
          intent="assign"
          type="task"
          placeholder="Waits on which task?"
          onSelect={add}
          onClose={() => setPicking(false)}
        />
      ) : (
        <button
          type="button"
          onClick={() => setPicking(true)}
          className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200"
        >
          Waits on…
        </button>
      )}
      {error && <p className="text-xs text-red-600">{error}</p>}
    </div>
  )
}
