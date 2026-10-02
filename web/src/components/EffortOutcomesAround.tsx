import { useMemo } from "react"
import { Section } from "@/components/detail/kit"
import { EntityRef } from "@/components/graph/EntityRef"
import { efforts, outcomes } from "@/services/api/hooks"
import type { Effort, Outcome } from "@/services/api/types"

/**
 * The claims around an effort that are not filed on it.
 *
 * The Outcomes panel below lists the claims whose home is this effort. Two other
 * sets bear on it and were invisible from here (S16, 2026-10-01):
 *
 * - **Above** — claims homed on an ancestor. A sub-effort shows what it
 *   ultimately serves without a link to restate it, dimmed and "via" the
 *   ancestor that answers for it.
 * - **Beneath** — claims homed on an effort inside this one: a twelve-week
 *   intervention's acceptance criterion, read from the effort it serves.
 *
 * Read off the tree, never stored — an outcome has one home (`domain.md`), and
 * this is that home seen from elsewhere in the tree.
 */
export function EffortOutcomesAround({ effort }: { effort: Effort }) {
  const all = efforts.useList().data
  const claims = outcomes.useList().data
  const { above, beneath } = useMemo(() => {
    const rows = (all ?? []) as Effort[]
    const byId = new Map(rows.map((e) => [e.id, e]))
    const ancestors = new Map<string, Effort>()
    let cur = effort.parent_id ? byId.get(effort.parent_id) : undefined
    while (cur && !ancestors.has(cur.id)) {
      ancestors.set(cur.id, cur)
      cur = cur.parent_id ? byId.get(cur.parent_id) : undefined
    }
    const kids = new Map<string, Effort[]>()
    for (const e of rows) {
      if (e.parent_id) kids.set(e.parent_id, [...(kids.get(e.parent_id) ?? []), e])
    }
    const descendants = new Map<string, Effort>()
    const walk = (id: string) => {
      for (const k of kids.get(id) ?? []) {
        if (descendants.has(k.id)) continue
        descendants.set(k.id, k)
        walk(k.id)
      }
    }
    walk(effort.id)
    const on = (o: Outcome, set: Map<string, Effort>) =>
      o.entity_type === "effort" && set.has(o.entity_id) ? set.get(o.entity_id) : undefined
    const list = (claims ?? []) as Outcome[]
    return {
      above: list.flatMap((o) => {
        const home = on(o, ancestors)
        return home ? [{ o, home }] : []
      }),
      beneath: list.flatMap((o) => {
        const home = on(o, descendants)
        return home ? [{ o, home }] : []
      }),
    }
  }, [all, claims, effort.id, effort.parent_id])

  if (above.length === 0 && beneath.length === 0) return null
  const row = ({ o, home }: { o: Outcome; home: Effort }, word: string, dim: boolean) => (
    <li key={o.id} className={dim ? "text-slate-400" : "text-slate-700"}>
      <EntityRef type="outcome" id={o.id} className="hover:text-indigo-700">
        {o.statement}
      </EntityRef>
      <span className="text-xs text-slate-400">
        {" "}
        · {word} {home.name}
      </span>
    </li>
  )
  return (
    <Section title="Claims above and beneath">
      <ul className="space-y-1 text-sm">
        {above.map((x) => row(x, "via", true))}
        {beneath.map((x) => row(x, "in", false))}
      </ul>
    </Section>
  )
}
