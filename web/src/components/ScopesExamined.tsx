import { useState } from "react"
import { Link } from "react-router-dom"
import { X } from "lucide-react"
import { EntityCombobox } from "@/components/EntityCombobox"
import { useFields } from "@/components/record/context"
import { routeFor } from "@/services/api/routes"
import { useEntityResolver } from "@/services/api/mentions"
import type { MentionResult } from "@/services/api/mentions"
import type { EntityType } from "@/services/api/types"

/**
 * Which scopes this review actually examined — S20.
 *
 * The column existed, `attention.py` read it, and **nothing wrote it**: the
 * review generator this panel's predecessor deferred to does not exist. So no
 * scope had ever been examined, and `unexamined_scopes` on the dashboard counted
 * up forever with no action in the app able to clear a single row. A permanently
 * red panel is worse than a missing one — it teaches you to stop reading the
 * thing that exists to catch neglect.
 *
 * Explicit, and deliberately not derived. A cadence declared at a scope applies
 * downward, but **examination does not inherit**: reviewing a program covers its
 * projects only if you say it did. Deriving it from the hierarchy would let one
 * glance at an area discharge the obligation to look at nine projects.
 *
 * Only a *completed* review examines anything, so adding a scope here is a claim
 * about what you looked at, not a promise to look.
 */
const SCOPES = ["area", "program", "project"] as const

export function ScopesExamined() {
  const { row, save } = useFields(["entities_reviewed"])
  const resolve = useEntityResolver()
  const [picking, setPicking] = useState(false)
  const refs = ((row.entities_reviewed as string[] | null) ?? []).filter(Boolean)

  const add = (r: MentionResult) => {
    // Only a scope can be examined. The picker searches everything (there is one
    // picker, and giving it a per-caller allow-list is how you end up with five),
    // so the constraint is enforced here rather than by narrowing the search.
    if (!SCOPES.includes(r.type as (typeof SCOPES)[number])) return
    const ref = `${r.type}:${r.id}`
    if (!refs.includes(ref)) save({ entities_reviewed: [...refs, ref] })
    setPicking(false)
  }

  const drop = (ref: string) =>
    save({ entities_reviewed: refs.filter((x) => x !== ref) })

  return (
    <div className="space-y-2">
      {refs.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {refs.map((ref) => {
            const [type, id] = ref.split(":") as [EntityType, string]
            const name = resolve(type, id) ?? ref
            return (
              <span
                key={ref}
                className="flex items-center gap-1 rounded bg-indigo-50 px-1.5 py-0.5 text-xs text-indigo-800"
              >
                <Link to={routeFor(type, id) ?? "#"} className="hover:underline">
                  {name}
                </Link>
                <button
                  type="button"
                  title="Didn't actually look at this one"
                  className="text-indigo-300 transition hover:text-red-600"
                  onClick={() => drop(ref)}
                >
                  <X size={11} />
                </button>
              </span>
            )
          })}
        </div>
      )}
      {picking ? (
        <EntityCombobox
          intent="reference"
          placeholder="Which area, program or project?"
          onSelect={add}
          onClose={() => setPicking(false)}
        />
      ) : (
        <button
          type="button"
          onClick={() => setPicking(true)}
          className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200"
        >
          Examined…
        </button>
      )}
    </div>
  )
}
