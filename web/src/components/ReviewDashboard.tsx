import { Link } from "react-router-dom"
import { asDay } from "@/lib/date"
import { Card } from "@/components/ui/primitives"
import { EntityRef } from "@/components/graph/EntityRef"
import { cn } from "@/lib/utils"
import { formatDate } from "@/lib/utils"
import type { DashRow, EntityType, ReviewDashboard } from "@/services/api/types"

interface Cat {
  key: keyof ReviewDashboard
  title: string
  /**
   * Where a row links. A function when the rows are of mixed type — the row
   * carries its own, and reading it off the *category* sent every program and
   * project on the Unexamined card to `/areas/<id>`, which is a 404. The row
   * already knew; the link ignored it.
   */
  type: EntityType | ((r: DashRow) => EntityType)
  label: (r: DashRow) => string
  sub?: (r: DashRow) => string
  /**
   * What the row is about, when that is not the row itself. A docket entry is
   * docket's; its subject is ours — linking the entry's own id as a task opened
   * a page that said not found (2026-10-09). Null renders the label unlinked.
   */
  about?: (r: DashRow) => { type: EntityType; id: string } | null
}

/** A docket entry's subject, when it is something in this system. */
const docketSubject = (r: DashRow) =>
  r.subject_type && r.subject_id
    ? { type: String(r.subject_type) as EntityType, id: String(r.subject_id) }
    : null

const linkType = (c: Cat, r: DashRow): EntityType =>
  typeof c.type === "function" ? c.type(r) : c.type

/** "in CSTF" — an effort row's place, since efforts nest and a name alone
 *  does not say which "Communication" is stalled. */
const within = (r: Record<string, unknown>) => (r.within ? `in ${String(r.within)}` : "")

const CATS: Cat[] = [
  { key: "overdue_tasks", title: "Overdue tasks", type: "task", label: (r) => String(r.title ?? ""), sub: (r) => (r.due_date ? `due ${formatDate(asDay(String(r.due_date)))}` : "") },
  { key: "due_today", title: "Due today", type: "task", label: (r) => String(r.title ?? "") },
  // S17's third case. Overdue is a commitment failing and an unexamined scope is
  // attention failing at the top; this is attention failing at the bottom.
  { key: "untouched_tasks", title: "Captured, never returned to", type: "task", label: (r) => String(r.title ?? "") },
  { key: "stale_efforts", title: "Stale efforts", type: "effort", label: (r) => String(r.name ?? ""), sub: within },
  // Derived, not a blank field: an active effort with nothing at or beneath it
  // you could pick up today. GTD's Weekly Review check, asked of the task list
  // rather than of prose — and at every depth, which is why "inactive programs"
  // is gone: a parent with no active child is the same finding one level up.
  { key: "stalled_efforts", title: "No available action", type: "effort", label: (r) => String(r.name ?? ""), sub: within },
  // Attention failure at every altitude, replacing "areas with no work in them".
  // The row already knows which kind it is, so one section covers both and
  // the reader sees them ranked by how late rather than split by type.
  { key: "unexamined_scopes", title: "Unexamined", type: (r) => String(r.type) as EntityType, label: (r) => String(r.name ?? ""), sub: (r) => `${r.type} · ${r.days_overdue}d past its cadence` },
  { key: "inert_objectives", title: "Objectives nothing can evaluate", type: "outcome", label: (r) => String(r.name ?? ""), sub: (r) => `on ${r.type} · no metric, no review cadence` },
  // What is owed between parties, read from the register rather than from three
  // tables that each held part of the answer. `task` because every entry here
  // names one; the label is what was asked, which is what you need to decide.
  { key: "awaiting_me", title: "Somebody is waiting on you", type: "task", label: (r) => String(r.terms ?? r.subject_label ?? ""), about: docketSubject },
  { key: "overdue_entries", title: "Past the date they promised", type: "task", label: (r) => String(r.subject_label ?? r.terms ?? ""), about: docketSubject },
  { key: "quiet_entries", title: "Quiet for a week", type: "task", label: (r) => String(r.subject_label ?? r.terms ?? ""), about: docketSubject },
  { key: "completed_with_open_tasks", title: "Done, but tasks open", type: "effort", label: (r) => String(r.name ?? "") },
  { key: "conditions_without_protocol", title: "Conditions, no protocol", type: "effort", label: (r) => String(r.name ?? "") },
  // Asked for by a measurement step and not had — the step says how often.
  { key: "readings_overdue", title: "Readings overdue", type: "routine", label: (r) => String(r.name ?? ""), sub: (r) => `due ${formatDate(asDay(String(r.due)))} · ${r.latest_entry ? `last ${formatDate(asDay(String(r.latest_entry)))}` : "never measured"}` },
  { key: "outcomes_overdue", title: "Targets past due", type: "outcome", label: (r) => String(r.name ?? "") },
  // Practices of any kind met on under 60% of their expected days this
  // fortnight — a walk you stopped doing lapses as surely as a dose (S9).
  { key: "lapsed_steps", title: "Practices lapsing", type: "routine", label: (r) => String(r.label ?? ""), sub: (r) => `${r.done ?? 0}/${r.expected ?? 0} days${r.protocol ? ` · ${r.protocol}` : ""}` },
  // Past their planned end with nothing said: finished, or stopped? (S54)
  { key: "unclosed_courses", title: "Courses to close", type: "protocol", label: (r) => String(r.name ?? ""), sub: (r) => `ended ${formatDate(asDay(String(r.end_date)))}?` },
]

export function ReviewDashboardView({
  data,
  compact,
}: {
  data: ReviewDashboard
  compact?: boolean
}) {
  if (compact) {
    return (
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {CATS.map((c) => {
          const n = (data[c.key] as DashRow[]).length
          const body = (
            <>
              <div className={cn("text-lg font-semibold", n > 0 ? "text-amber-700" : "text-slate-300")}>
                {n}
              </div>
              <div className="text-xs text-slate-500">{c.title}</div>
            </>
          )
          // Only flagged tiles are actionable — they link to the full dashboard
          // where the individual items are clickable. Empty tiles stay inert.
          return n > 0 ? (
            <Link
              key={c.key}
              to="/reviews"
              className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 transition hover:border-amber-300 hover:bg-amber-100"
            >
              {body}
            </Link>
          ) : (
            <div
              key={c.key}
              className="rounded-lg border border-slate-100 bg-surface px-3 py-2"
            >
              {body}
            </div>
          )
        })}
      </div>
    )
  }
  const active = CATS.filter((c) => (data[c.key] as DashRow[]).length > 0)
  if (active.length === 0) {
    return (
      <Card className="p-6 text-center text-sm text-emerald-600">
        Nothing flagged — everything looks current. 🎉
      </Card>
    )
  }
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
      {active.map((c) => {
        const rows = data[c.key] as DashRow[]
        return (
          <Card key={c.key} className="p-3">
            <div className="mb-2 flex items-center gap-2">
              <span className="text-sm font-semibold text-slate-800">{c.title}</span>
              <span className="rounded-full bg-amber-100 px-2 text-xs font-medium text-amber-700">
                {rows.length}
              </span>
            </div>
            <ul className="space-y-1 text-sm">
              {rows.map((r) => {
                const to = c.about ? c.about(r) : { type: linkType(c, r), id: String(r.id) }
                return (
                  <li key={r.id} className="flex items-start justify-between gap-2">
                    {to ? (
                      <EntityRef
                        type={to.type}
                        id={to.id}
                        className="min-w-0 flex-1 break-words text-slate-700"
                      >
                        {c.label(r)}
                      </EntityRef>
                    ) : (
                      <span className="min-w-0 flex-1 break-words text-slate-700">{c.label(r)}</span>
                    )}
                    {c.sub && <span className="shrink-0 text-xs text-slate-400">{c.sub(r)}</span>}
                  </li>
                )
              })}
            </ul>
          </Card>
        )
      })}
      </div>
    </div>
  )
}
