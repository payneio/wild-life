import { useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { apiClient } from "@/services/api/client"
import type { Task } from "@/services/api/types"

/**
 * What came out of this — S23, and the same affordance S9 needs.
 *
 * `TaskCreate.generated_by_moment_id` writes the `generates` edge and no surface
 * ever sent it, so half of the audit that relation exists for was structurally
 * present and permanently empty: discharges are the numerator, generates the
 * denominator, and neither is derivable from the other.
 *
 * A meeting is where commitments are made, and a journal entry is where a
 * decision finally lands — both need the same gesture, which is why this is on
 * every moment rather than on occasions. One line, no form: the origin is
 * already known, so the only missing thing is what you agreed to do.
 */
export function MomentGenerates({ momentId }: { momentId: string }) {
  const qc = useQueryClient()
  const [title, setTitle] = useState("")
  const [busy, setBusy] = useState(false)

  const commit = async () => {
    const text = title.trim()
    if (!text || busy) return
    setBusy(true)
    try {
      await apiClient.post<Task>("/tasks", {
        title: text,
        generated_by_moment_id: momentId,
      })
      setTitle("")
      void qc.invalidateQueries()
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex items-center gap-1.5">
      <Plus size={13} className="shrink-0 text-slate-300" />
      <input
        value={title}
        disabled={busy}
        onChange={(e) => setTitle(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault()
            void commit()
          }
        }}
        onBlur={() => void commit()}
        placeholder="A commitment that came out of this…"
        className="min-w-0 flex-1 rounded-lg border border-transparent bg-slate-50 px-2 py-1 text-sm outline-none transition placeholder:text-slate-400 focus:border-slate-200 focus:bg-surface"
      />
    </div>
  )
}
