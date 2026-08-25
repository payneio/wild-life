import { useMemo } from "react"
import { useNavigate } from "react-router-dom"
import { DateText, StatusBadge } from "@/components/cells"
import { ListToolbar } from "@/components/ListToolbar"
import { QuickCreate } from "@/components/QuickCreate"
import { Card, EmptyState } from "@/components/ui/primitives"
import { agoLabel, asDay } from "@/lib/date"
import { deriveListConfig, useListFilter } from "@/lib/listFilter"
import { cn } from "@/lib/utils"
import { PROGRAM_FIELDS } from "@/services/api/fields"
import { areas, programs, projects } from "@/services/api/hooks"
import { byLifecycle, isTerminal } from "@/services/api/lifecycle"
import type { Area, Program, Project } from "@/services/api/types"

/** Programs with no area, which the model allows and capture here doesn't create. */
const UNASSIGNED = "__unassigned__"

/**
 * Programs, sectioned by the area they serve.
 *
 * A program is an effort to improve *an area* — the area is the first thing you
 * think in, so it's the heading you scan rather than a column you re-read on
 * every row. That's also why capture lives inside each section instead of once
 * at the top: the gesture already says which area, so there's nothing to ask
 * (ui-architecture §2b — "if the object is meaningless without a relationship,
 * capture that one too"). `area_id` is nullable in the API, so the rule is held
 * at the point of creation; anything already orphaned still shows, last.
 *
 * Hand-composed rather than a `SimpleEntityPage` because the sectioning and the
 * per-section capture *are* the design here, and it keeps the shared list rig —
 * `useListFilter`'s search/sort and hide-closed default — exactly as every other
 * list has it.
 *
 * A row carries what is *inside* the program, because its own columns cannot say
 * anything useful: name, a status that is `proposed` on nine of twenty, and an
 * `ended_date` that is null for everything still running. So the row was a name
 * and a pill, and could not answer the one question you open this page with —
 * is there work in here. Open-project count and last activity answer it, and
 * both are read off the projects rather than typed on the program.
 */
export function ProgramsPage() {
  const navigate = useNavigate()
  const { data: areaData } = areas.useList()
  const { data: projectData } = projects.useList()
  const { data, isLoading } = programs.useList()
  const create = programs.useCreate()
  const rows = useMemo(() => data ?? [], [data])
  const areaList = useMemo(() => areaData ?? [], [areaData])

  // No Area filter: the headings already lay every area out, so a dropdown that
  // hides all but one is a worse version of scrolling to it.
  const { filtered, toolbarProps, closedCount } = useListFilter(
    rows as unknown as Record<string, unknown>[],
    useMemo(() => deriveListConfig(PROGRAM_FIELDS, "name"), []),
    "list:programs",
    "program",
  )
  const list = filtered as unknown as Program[]

  // What each program holds, folded from the projects rather than stored on it.
  // `last_activity_date` is itself derived per project (`api/models/core.py`), so
  // this is a fold over a fold and nothing here can go stale.
  const rollup = useMemo(() => {
    const out = new Map<string, { open: number; worked: string | null }>()
    for (const p of (projectData ?? []) as Project[]) {
      if (isTerminal("project", p.status)) continue
      const at = out.get(p.program_id) ?? { open: 0, worked: null }
      at.open += 1
      if (p.last_activity_date && (!at.worked || p.last_activity_date > at.worked)) {
        at.worked = p.last_activity_date
      }
      out.set(p.program_id, at)
    }
    return out
  }, [projectData])

  const sections = useMemo(() => {
    const byArea = new Map<string, Program[]>()
    for (const p of list) {
      const key = p.area_id ?? UNASSIGNED
      const bucket = byArea.get(key)
      if (bucket) bucket.push(p)
      else byArea.set(key, [p])
    }
    // An archived area with nothing in it is just noise; one still holding
    // programs has to stay, or the list would under-report itself.
    const named = [...areaList]
      .sort((a: Area, b: Area) => a.name.localeCompare(b.name))
      .filter((a) => !isTerminal("area", a.status) || byArea.has(a.id))
      .map((a) => ({
        key: a.id,
        label: a.name,
        // Live work first inside each area; the toolbar's sort still orders
        // within a phase (`byLifecycle` is stable).
        items: byLifecycle("program", byArea.get(a.id) ?? []),
        canCreate: true,
      }))
    const orphaned = list.filter((p) => !p.area_id || !areaList.some((a) => a.id === p.area_id))
    return orphaned.length > 0
      ? [
          ...named,
          {
            key: UNASSIGNED,
            label: "No area",
            items: byLifecycle("program", orphaned),
            canCreate: false,
          },
        ]
      : named
  }, [list, areaList])

  return (
    <div className="mx-auto max-w-3xl space-y-3">
      <div className="min-w-0">
        <h1 className="text-lg font-semibold text-slate-900">Programs</h1>
        <p className="truncate text-sm text-slate-500">Long-running efforts to improve an area</p>
      </div>

      <ListToolbar {...toolbarProps} />

      {isLoading ? (
        <EmptyState>Loading…</EmptyState>
      ) : areaList.length === 0 ? (
        <EmptyState>
          No areas yet — a program serves an area, so start one there first.
        </EmptyState>
      ) : sections.every((s) => s.items.length === 0) && closedCount > 0 ? (
        <EmptyState>No matches — {closedCount} closed hidden.</EmptyState>
      ) : (
        <div className="space-y-4">
          {sections.map((section) => (
            <div key={section.key}>
              <div className="mb-1.5 flex items-center gap-2">
                <span className="text-xs font-medium tracking-wide text-slate-400 uppercase">
                  {section.label}
                </span>
                {section.items.length > 0 && (
                  <span className="text-xs text-slate-400">{section.items.length}</span>
                )}
              </div>
              <Card>
                <ul>
                  {section.items.map((p) => (
                    <li key={p.id} className="border-b border-slate-50 last:border-0">
                      <div
                        role="button"
                        tabIndex={0}
                        onClick={() => navigate(p.id)}
                        onKeyDown={(e) =>
                          (e.key === "Enter" || e.key === " ") && navigate(p.id)
                        }
                        className={cn(
                          "flex cursor-pointer items-start gap-2 px-3 py-2",
                          "hover:bg-slate-50/70 focus:bg-slate-50 focus:outline-none",
                        )}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="break-words text-sm font-medium text-slate-800">
                            {p.name}
                          </div>
                          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500">
                            <StatusBadge status={p.status} />
                            <DateText value={p.ended_date} />
                            <span className="text-slate-400">
                              {rollup.get(p.id)?.open
                                ? `${rollup.get(p.id)?.open} open`
                                : "no open project"}
                            </span>
                            {rollup.get(p.id)?.worked && (
                              <span className="text-slate-400">
                                worked {agoLabel(asDay(rollup.get(p.id)!.worked!))}
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    </li>
                  ))}
                </ul>
                {section.canCreate && (
                  <QuickCreate
                    className={cn("px-2 py-2", section.items.length > 0 && "border-t border-slate-50")}
                    placeholder={`New program in ${section.label}…`}
                    onCreate={(name) => create.mutate({ name, area_id: section.key })}
                  />
                )}
              </Card>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
