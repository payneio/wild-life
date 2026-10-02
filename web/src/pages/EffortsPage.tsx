import { useMemo, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { ChevronDown, ChevronRight } from "lucide-react"
import { DateText, PriorityBadge, StatusBadge } from "@/components/cells"
import { ListToolbar } from "@/components/ListToolbar"
import { QuickCreate } from "@/components/QuickCreate"
import { Card, EmptyState } from "@/components/ui/primitives"
import { agoLabel, asDay } from "@/lib/date"
import { deriveListConfig, useListFilter } from "@/lib/listFilter"
import { cn } from "@/lib/utils"
import { EFFORT_FIELDS } from "@/services/api/fields"
import { areas, efforts } from "@/services/api/hooks"
import { byLifecycle, isTerminal } from "@/services/api/lifecycle"
import { routeFor } from "@/services/api/routes"
import type { Area, Effort } from "@/services/api/types"

/**
 * Efforts, as the tree they are: sectioned by area, each effort's children
 * folded beneath it.
 *
 * The area is the heading because it is the first thing you think in, and
 * capture lives inside each section because the gesture already says which
 * area — there is nothing left to ask (ui-architecture → *Creation is capture*).
 * A child effort is made from its parent's page, where you already are.
 *
 * This page is for browsing containment. Picking up work you are already in is
 * the ⌘K launcher's job (S49): ordering a morning by area name is alphabetical,
 * not attentional. So children start folded — the tree is a map, and the board
 * on each effort's own page is where its whole subtree is worked (S51).
 *
 * The filter runs over every effort, at any depth. An effort the filter hides
 * still appears when something beneath it matches, unfolded, so a search never
 * finds a row you cannot see.
 */
export function EffortsPage() {
  const navigate = useNavigate()
  const { data: areaData } = areas.useList()
  const { data, isLoading } = efforts.useList()
  const create = efforts.useCreate()
  const rows = useMemo(() => data ?? [], [data])
  const areaList = useMemo(() => areaData ?? [], [areaData])

  // No Area filter: the headings already lay every area out, so a dropdown that
  // hides all but one is a worse version of scrolling to it.
  const { filtered, toolbarProps, closedCount } = useListFilter(
    rows as unknown as Record<string, unknown>[],
    useMemo(() => deriveListConfig(EFFORT_FIELDS, "name"), []),
    "list:efforts",
    "effort",
  )

  const tree = useMemo(() => {
    const matched = new Set((filtered as unknown as Effort[]).map((e) => e.id))
    const kids = new Map<string, Effort[]>()
    for (const e of rows) {
      if (!e.parent_id) continue
      kids.set(e.parent_id, [...(kids.get(e.parent_id) ?? []), e])
    }
    // Visible if it matches, or if anything beneath it does — and in the second
    // case it opens, because the match is the reason it is on screen.
    const visible = new Set<string>()
    const forced = new Set<string>()
    // A stalled effort is the finding this page exists to show (S45), so one
    // beneath a parent opens the parent: a folded "+3" under a row that reads
    // healthy hid three of the six on the day this was walked.
    const stalled = (e: Effort) => e.status === "active" && !e.next_action
    const walk = (e: Effort): { shown: boolean; stall: boolean } => {
      let below = false
      let stallBelow = false
      for (const c of kids.get(e.id) ?? []) {
        const r = walk(c)
        below = r.shown || below
        stallBelow = (r.shown && r.stall) || stallBelow
      }
      // Opens when it is on screen only because of what is beneath it — the
      // match is the reason, so hiding it would hide the reason — or when
      // something beneath it is stalled.
      if (below && (stallBelow || !matched.has(e.id))) forced.add(e.id)
      if (below || matched.has(e.id)) visible.add(e.id)
      return { shown: visible.has(e.id), stall: stallBelow || (matched.has(e.id) && stalled(e)) }
    }
    const roots = rows.filter((e) => !e.parent_id)
    roots.forEach(walk)
    const childrenOf = (id: string) =>
      byLifecycle(
        "effort",
        (kids.get(id) ?? []).filter((c) => visible.has(c.id)).sort((a, b) => a.position - b.position),
      )
    return { roots: roots.filter((e) => visible.has(e.id)), childrenOf, forced }
  }, [rows, filtered])

  const sections = useMemo(() => {
    const byArea = new Map<string, Effort[]>()
    for (const e of tree.roots) {
      if (!e.area_id) continue
      byArea.set(e.area_id, [...(byArea.get(e.area_id) ?? []), e])
    }
    return [...areaList]
      .filter((a: Area) => !isTerminal("area", a.status) || byArea.has(a.id))
      .map((a: Area) => ({
        key: a.id,
        label: a.name,
        // Live work first inside each area, then by the rank you gave it; the
        // toolbar's sort still orders within a phase (`byLifecycle` is stable).
        items: byLifecycle(
          "effort",
          [...(byArea.get(a.id) ?? [])].sort((x, y) => x.position - y.position),
        ),
      }))
      .sort((a, b) => a.label.localeCompare(b.label))
  }, [tree.roots, areaList])

  const filled = sections.filter((s) => s.items.length > 0)
  const empty = sections.filter((s) => s.items.length === 0)

  return (
    <div className="mx-auto max-w-3xl space-y-3">
      <div className="min-w-0">
        <h1 className="text-lg font-semibold text-slate-900">Efforts</h1>
        <p className="truncate text-sm text-slate-500">What you give attention to, and what is inside it</p>
      </div>

      <ListToolbar {...toolbarProps} />

      {isLoading ? (
        <EmptyState>Loading…</EmptyState>
      ) : areaList.length === 0 ? (
        <EmptyState>No areas yet — an effort lives in an area, so start one there first.</EmptyState>
      ) : filled.length === 0 && closedCount > 0 ? (
        <EmptyState>No matches — {closedCount} closed hidden.</EmptyState>
      ) : (
        <div className="space-y-4">
          {filled.map((section) => (
            <div key={section.key}>
              <div className="mb-1.5 flex items-center gap-2">
                <span className="text-xs font-medium tracking-wide text-slate-400 uppercase">
                  {section.label}
                </span>
                <span className="text-xs text-slate-400">{section.items.length}</span>
              </div>
              <Card>
                <ul>
                  {section.items.map((e) => (
                    <EffortRow
                      key={e.id}
                      effort={e}
                      depth={0}
                      childrenOf={tree.childrenOf}
                      forced={tree.forced}
                      onOpen={(id) => navigate(id)}
                    />
                  ))}
                </ul>
                <QuickCreate
                  className="border-t border-slate-50 px-2 py-2"
                  placeholder={`New effort in ${section.label}…`}
                  onCreate={(name) => create.mutate({ name, area_id: section.key })}
                />
              </Card>
            </div>
          ))}

          {/* Accounted for, never hidden — the same rule the closed-row count
              follows. One line says how many areas hold nothing open and opens
              them for capture, instead of a heading per area saying it one at a
              time. */}
          {empty.length > 0 && (
            <details className="group">
              <summary className="cursor-pointer list-none text-xs text-slate-400 hover:text-slate-600">
                {empty.length} area{empty.length === 1 ? "" : "s"} with no open effort
                <span className="ml-1 group-open:hidden">…</span>
              </summary>
              <div className="mt-2 space-y-4">
                {empty.map((section) => (
                  <div key={section.key}>
                    <div className="mb-1.5 text-xs font-medium tracking-wide text-slate-400 uppercase">
                      {section.label}
                    </div>
                    <Card>
                      <QuickCreate
                        className="px-2 py-2"
                        placeholder={`New effort in ${section.label}…`}
                        onCreate={(name) => create.mutate({ name, area_id: section.key })}
                      />
                    </Card>
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      )}
    </div>
  )
}

function EffortRow({
  effort: e,
  depth,
  childrenOf,
  forced,
  onOpen,
}: {
  effort: Effort
  depth: number
  childrenOf: (id: string) => Effort[]
  forced: Set<string>
  onOpen: (id: string) => void
}) {
  const kids = childrenOf(e.id)
  const [open, setOpen] = useState(false)
  const unfolded = open || forced.has(e.id)
  return (
    <li className="border-b border-slate-50 last:border-0">
      <div
        role="button"
        tabIndex={0}
        onClick={() => onOpen(e.id)}
        onKeyDown={(ev) => (ev.key === "Enter" || ev.key === " ") && onOpen(e.id)}
        style={{ paddingLeft: `${0.75 + depth * 1.25}rem` }}
        className={cn(
          "flex cursor-pointer items-start gap-2 py-2 pr-3",
          "hover:bg-slate-50/70 focus:bg-slate-50 focus:outline-none",
        )}
      >
        {kids.length > 0 ? (
          <button
            type="button"
            aria-expanded={unfolded}
            aria-label={unfolded ? `Fold ${e.name}` : `Unfold ${e.name}`}
            onClick={(ev) => {
              ev.stopPropagation()
              setOpen((v) => !v)
            }}
            className="mt-0.5 rounded p-0.5 text-slate-400 hover:text-slate-700"
          >
            {unfolded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
        ) : (
          <span className="w-[18px] shrink-0" />
        )}
        <div className="min-w-0 flex-1">
          <div className="break-words text-sm font-medium text-slate-800">
            {e.name}
            {kids.length > 0 && !unfolded && (
              <span className="ml-1.5 text-xs font-normal text-slate-400">+{kids.length}</span>
            )}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
            <StatusBadge status={e.status} />
            <PriorityBadge priority={e.priority} />
            <DateText value={e.target_date} />
            {/* When work last happened here or beneath — folded from tasks and
                moments, so it is a fact rather than a field. It is what tells
                the live part of the tree from the dormant part at a glance. */}
            {e.last_activity_date && (
              <span className="text-slate-400">worked {agoLabel(asDay(e.last_activity_date))}</span>
            )}
          </div>
          {/* What happens next here, or that nothing can (S45). Amber only for
              an effort that expects work: one you are monitoring is meant to be
              quiet, and a closed one is meant to have nothing left. */}
          {!isTerminal("effort", e.status) && (
            <div className="mt-0.5 truncate text-xs">
              {e.next_action && e.next_action_task_id ? (
                // A reference, not prose: it opens the task, which on a parent
                // may live in a child the row does not name.
                <Link
                  to={routeFor("task", e.next_action_task_id) ?? "#"}
                  onClick={(ev) => ev.stopPropagation()}
                  className="text-slate-500 hover:text-indigo-700 hover:underline"
                >
                  → {e.next_action}
                </Link>
              ) : e.next_action ? (
                <span className="text-slate-500">→ {e.next_action}</span>
              ) : e.status === "active" ? (
                <span className="text-amber-600">— no available action</span>
              ) : null}
            </div>
          )}
        </div>
      </div>
      {unfolded && kids.length > 0 && (
        <ul className="border-t border-slate-50">
          {kids.map((c) => (
            <EffortRow
              key={c.id}
              effort={c}
              depth={depth + 1}
              childrenOf={childrenOf}
              forced={forced}
              onOpen={onOpen}
            />
          ))}
        </ul>
      )}
    </li>
  )
}
