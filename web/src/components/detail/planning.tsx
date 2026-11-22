import { useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { ArrowUpToLine, Check, ChevronDown, ChevronRight, Plus } from "lucide-react"
import { Button } from "@/components/ui/primitives"
import { QuickCreate } from "@/components/QuickCreate"
import { LogStepModal } from "@/components/LogStepModal"
import { RecordSheet } from "@/components/RecordSheet"
import {
  efforts,
  outcomes,
  tasks,
  useLogStep,
  useRoutineInstances,
} from "@/services/api/hooks"
import type {
  Effort,
  Entity,
  Outcome,
  Routine,
  Task,
} from "@/services/api/types"
import {
  Heatmap,
  Section,
  StatTile,
  Timeline,
} from "@/components/detail/kit"
import { TaskBoard } from "@/components/detail/TaskBoard"
import { daysFromToday } from "@/components/detail/dates"
import { localDay, todayISO, ymd } from "@/lib/format"
import { agoLabel, asDay, formatDate, type CalendarDay } from "@/lib/date"
import { RefName, StatusBadge } from "@/components/cells"
import { routeFor } from "@/services/api/routes"
import { byLifecycle, isTerminal } from "@/services/api/lifecycle"

// Task's detail surface moved to `entities/task/Detail.tsx` — it composes the
// `Record` primitives directly instead of inserting a fragment below the generic
// field grid.

// --- Effort: the whole subtree, worked from one page ------------------------
/**
 * Everything at or beneath an effort, worked from the effort's own page (S51).
 *
 * The board is a tree because the work is: the effort's own tasks first, then
 * one group per child — live ones first, each in the order the children are
 * ranked — holding its own tasks and its own children. Within a group the board
 * sections by status while the next action reads rank alone, so the task on
 * offer is marked where it sits rather than assumed to be the top row.
 *
 * Each group is its own ranked list, because rank only means something among
 * siblings — a drag that crossed from one effort's tasks into another's would
 * be a re-filing dressed as a reorder. Filing is done on the task.
 *
 * One request for the tasks, not one per group: `?effort_id=` is rooted, so
 * the subtree comes back whole and is split here by `scope_id`.
 */
export function EffortBoard({ entity }: { entity: Entity }) {
  const effort = entity as Effort
  const { data } = tasks.useList({ effort_id: effort.id, include_closed: "true" })
  const all = efforts.useList().data
  const claims = outcomes.useList().data
  const createEffort = efforts.useCreate()
  const byScope = useMemo(() => {
    const out = new Map<string, Task[]>()
    for (const t of data ?? []) {
      if (t.scope_type !== "effort" || !t.scope_id) continue
      out.set(t.scope_id, [...(out.get(t.scope_id) ?? []), t])
    }
    return out
  }, [data])
  const children = useMemo(() => {
    const out = new Map<string, Effort[]>()
    for (const e of all ?? []) {
      if (!e.parent_id) continue
      out.set(e.parent_id, [...(out.get(e.parent_id) ?? []), e])
    }
    // Live children first, then by the rank you gave them — the order the
    // index and the panels already use. A finished child interleaved by rank
    // between two live ones pushed live work further down the page (S51).
    for (const [k, list] of out) {
      out.set(k, byLifecycle("effort", [...list].sort((a, b) => a.position - b.position)))
    }
    return out
  }, [all])

  const stalled = effort.status === "active" && !effort.next_action
  // What would finish it: the target claims homed here. A target is achieved
  // once and stays achieved; a standard never is — so an effort serving only
  // standards has no finish line, and says so by showing none (domain.md →
  // Effort). The date lives on the claim, not on the effort.
  const finishes = ((claims ?? []) as Outcome[]).filter(
    (o) => o.entity_type === "effort" && o.entity_id === effort.id && o.kind === "target",
  )

  return (
    <div className="space-y-5">
      {finishes.length > 0 && (
        <div className="space-y-1 text-sm">
          <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Finishes when
          </div>
          {finishes.map((o) => (
            <div key={o.id} className="flex flex-wrap items-baseline gap-x-2">
              <Link
                to={routeFor("outcome", o.id) ?? "#"}
                className="text-slate-700 hover:text-indigo-700 hover:underline"
              >
                {o.statement}
              </Link>
              {o.by_when && (
                <span className="text-xs text-slate-400">by {formatDate(asDay(o.by_when))}</span>
              )}
              <StatusBadge status={o.status} />
            </div>
          ))}
        </div>
      )}

      {/* The next action is rendered here, once, as the reading it is. An
          active effort with none is stalled (S45) — said plainly, because the
          absence of a line is easy to read as "nothing to worry about". */}
      <div className="text-sm">
        {effort.next_action ? (
          <span className="text-slate-600">
            <span className="font-medium text-slate-500">Next:</span>{" "}
            {effort.next_action_task_id ? (
              <Link
                to={routeFor("task", effort.next_action_task_id) ?? "#"}
                className="hover:text-indigo-700 hover:underline"
              >
                {effort.next_action}
              </Link>
            ) : (
              effort.next_action
            )}
          </span>
        ) : stalled ? (
          <span className="text-amber-700">Nothing you could pick up — this effort is stalled.</span>
        ) : (
          <span className="text-slate-400">Nothing open.</span>
        )}
      </div>

      <Section title="Work">
        <EffortTasks
          effortId={effort.id}
          label={effort.name}
          rows={byScope.get(effort.id) ?? []}
          nextId={effort.next_action_task_id}
        />
        {/* An effort inside this one is made here, beside the others, rather
            than in a panel further down that listed the same children a second
            time in a different order (S51). At the head of them, not the foot:
            below every child's tasks it sat a few thousand pixels down on a
            busy effort and could not be found (2026-10-28) — and a new child,
            ranked 0, appears directly beneath it, where you typed (S10). */}
        <QuickCreate
          placeholder={`New effort inside ${effort.name}…`}
          onCreate={(name) => {
            createEffort.mutate({ name, parent_id: effort.id })
          }}
        />
        <ChildGroups parentId={effort.id} byScope={byScope} children={children} />
      </Section>
    </div>
  )
}

/**
 * The tasks filed directly on an area — single actions that belong to no
 * effort and should not be given one (GTD: a project is an outcome needing
 * more than one step). Only its own, not everything beneath: the area page
 * browses its efforts, and each effort's board works its own subtree.
 */
export function AreaTasks({ entity }: { entity: Entity }) {
  const { data } = tasks.useList({ area_id: entity.id, include_closed: "true" })
  const own = (data ?? []).filter((t) => t.scope_type === "area" && t.scope_id === entity.id)
  return (
    <Section title="Tasks">
      <ScopeTasks scope={{ area_id: entity.id }} label={(entity as { name?: string }).name ?? "this area"} rows={own} />
    </Section>
  )
}

/** One effort's own tasks: capture on top, its ranked board beneath. */
function EffortTasks({
  effortId,
  label,
  rows,
  nextId,
}: {
  effortId: string
  label: string
  rows: Task[]
  nextId?: string | null
}) {
  return <ScopeTasks scope={{ effort_id: effortId }} label={label} rows={rows} nextId={nextId} />
}

/** One scope's own tasks — an area's or an effort's. Every scope a task can be
 *  filed under shows this, and `taskScopes.test.tsx` holds it to that. */
function ScopeTasks({
  scope,
  label,
  rows,
  nextId,
}: {
  scope: { effort_id: string } | { area_id: string }
  label: string
  rows: Task[]
  nextId?: string | null
}) {
  const createTask = tasks.useCreate()
  return (
    <div className="space-y-2">
      {/* `QuickCreate`, not a bare input with a keydown test. A raw `Enter`
          handler never fires on a phone — GBoard and iOS deliver return as a
          composition keydown (`keyCode: 229`) — and with no button beside it
          there was no way to add a task from a phone at all. `QuickCreate`
          submits through a real `<form>`, which is what the keyboard's Go key
          drives; its docstring holds the full reasoning. */}
      {/* Named, because a parent's board carries one of these per open child
          and identical "Add a task…" boxes leave you to work out by position
          which one files where (S51). */}
      <QuickCreate
        placeholder={`Add a task to ${label}…`}
        onCreate={(title) => {
          // Filed here and nowhere else; the area is a walk up the tree away.
          // Rank is left off too — the API puts a new capture first.
          createTask.mutate({ title, ...scope, status: "planned" })
        }}
      />
      {rows.length > 0 && <TaskBoard tasks={rows} nextId={nextId} />}
    </div>
  )
}

/**
 * An effort's children on its board: the unfinished ones as groups, the
 * finished ones folded behind one line. A completed child is part of the record
 * and none of the work, and drawn among the live ones it pushed them down.
 */
function ChildGroups({
  parentId,
  byScope,
  children,
}: {
  parentId: string
  byScope: Map<string, Task[]>
  children: Map<string, Effort[]>
}) {
  const [showFinished, setShowFinished] = useState(false)
  const all = children.get(parentId) ?? []
  const finished = all.filter((c) => isTerminal("effort", c.status))
  const going = all.filter((c) => !isTerminal("effort", c.status))
  return (
    <>
      {going.map((child) => (
        <ChildGroup
          key={child.id}
          effort={child}
          siblings={going}
          byScope={byScope}
          children={children}
        />
      ))}
      {finished.length > 0 &&
        (showFinished ? (
          finished.map((child) => (
            <ChildGroup
              key={child.id}
              effort={child}
              siblings={finished}
              byScope={byScope}
              children={children}
            />
          ))
        ) : (
          <button
            type="button"
            onClick={() => setShowFinished(true)}
            className="text-xs font-medium text-slate-400 hover:text-slate-600"
          >
            {finished.length} finished ›
          </button>
        ))}
    </>
  )
}

/**
 * A child effort, as a group on its parent's board. Open while it is live,
 * folded once it is paused, waiting or over — its work is still one click away,
 * but a parent's page should lead with what can move.
 */
function ChildGroup({
  effort,
  siblings,
  byScope,
  children,
}: {
  effort: Effort
  siblings: Effort[]
  byScope: Map<string, Task[]>
  children: Map<string, Effort[]>
}) {
  // Open only where you are working: live, and something happened in it in
  // the last fortnight (S49's horizon). A quiet child is one line until asked.
  const live =
    (effort.status === "active" || effort.status === "monitoring") && !effort.paused_since
  const recent =
    !!effort.last_activity_date && (daysFromToday(asDay(effort.last_activity_date)) ?? -99) >= -14
  const [open, setOpen] = useState(live && recent)
  const update = efforts.useUpdate()
  const first = siblings[0]
  const href = routeFor("effort", effort.id)
  return (
    <div className="rounded-lg border border-slate-100">
      <div className="flex items-center gap-2 px-3 py-2">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-label={open ? `Fold ${effort.name}` : `Unfold ${effort.name}`}
          className="rounded p-0.5 text-slate-400 hover:text-slate-700"
        >
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </button>
        {href ? (
          <Link to={href} className="truncate text-sm font-medium text-slate-800 hover:text-indigo-700">
            {effort.name}
          </Link>
        ) : (
          <span className="truncate text-sm font-medium text-slate-800">{effort.name}</span>
        )}
        <StatusBadge status={effort.status} />
        <span className="min-w-0 flex-1 truncate text-xs text-slate-400">
          {effort.next_action ? (
            `→ ${effort.next_action}`
          ) : effort.status === "active" ? (
            // The same amber the Efforts index draws (S45): an active child
            // with nothing available is stalled, and on its parent's board it
            // was the one row that said nothing at all.
            <span className="text-amber-600">— no available action</span>
          ) : null}
        </span>
        {effort.last_activity_date && (
          <span className="shrink-0 text-xs text-slate-400">
            {agoLabel(asDay(effort.last_activity_date))}
          </span>
        )}
        {/* Ranking the children is how the parent's next action changes when
            two of them both have work — the S13 gesture one level up. */}
        {first && first.id !== effort.id && (
          <button
            type="button"
            title="Move to top"
            onClick={() => update.mutate({ id: effort.id, body: { position: first.position - 1024 } })}
            className="shrink-0 rounded p-1 text-slate-300 hover:text-indigo-600"
          >
            <ArrowUpToLine size={14} />
          </button>
        )}
      </div>
      {open && (
        <div className="space-y-3 border-t border-slate-100 px-3 py-3">
          <EffortTasks
            effortId={effort.id}
            label={effort.name}
            rows={byScope.get(effort.id) ?? []}
            nextId={effort.next_action_task_id}
          />
          <ChildGroups parentId={effort.id} byScope={byScope} children={children} />
        </div>
      )}
    </div>
  )
}

// --- Outcome: the verdict, and the reading it rests on ----------------------
// --- Routine: consistency heatmap + streak ----------------------------------
export function RoutineDetail({ entity }: { entity: Entity }) {
  const routine = entity as Routine
  // A measurement step is met by its reading and has no check-offs to count:
  // a streak of ticks would always read zero, and "Done" is refused.
  if (routine.kind === "measurement") return <MeasurementStep routine={routine} />
  return <CheckOffConsistency routine={routine} />
}

/** What a measurement step reads, and the one act that meets it. */
function MeasurementStep({ routine }: { routine: Routine }) {
  const [open, setOpen] = useState(false)
  const panel = routine.metric_group_id
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 p-3">
      <p className="text-sm text-slate-600">
        Met by a reading of{" "}
        <Link
          className="font-medium text-indigo-700 hover:underline"
          to={panel ? `/panels/${panel}` : `/metrics/${routine.metric_id}`}
        >
          <RefName kind={panel ? "panel" : "metric"} id={panel ?? routine.metric_id} />
        </Link>{" "}
        — its history lives there.
      </p>
      <Button onClick={() => setOpen(true)}>
        <Plus size={16} /> Record
      </Button>
      <RecordSheet
        open={open}
        onClose={() => setOpen(false)}
        metricId={routine.metric_id}
        panelId={panel}
      />
    </div>
  )
}

function CheckOffConsistency({ routine }: { routine: Routine }) {
  const instances = useRoutineInstances(routine.id).data ?? []
  const logStep = useLogStep()
  const [logging, setLogging] = useState(false)
  const doneInst = instances.filter((i) => i.status === "done")
  // Consistency counts the scheduled check-off (one per day); ad-hoc/extra doses
  // are shown in Recent but don't inflate the streak or per-day shading.
  const scheduledDone = doneInst.filter((i) => !i.ad_hoc)

  const levels = new Map<CalendarDay, number>()
  for (const i of scheduledDone) {
    const raw = i.completed_at ?? i.scheduled_date
    if (raw) levels.set(localDay(raw), 3)
  }
  // streak: consecutive days back from today (today may be unlogged — grace).
  let streak = 0
  for (let offset = levels.has(todayISO()) ? 0 : 1; ; offset++) {
    const d = new Date()
    d.setDate(d.getDate() - offset)
    if (levels.has(ymd(d))) streak++
    else break
  }
  const weekAgo = daysFromToday
  const thisWeek = scheduledDone.filter((i) => {
    const raw = i.completed_at ?? i.scheduled_date
    const d = raw ? localDay(raw) : null
    const diff = d ? weekAgo(d) : null
    return diff !== null && diff > -7 && diff <= 0
  }).length

  const recent = [...doneInst]
    .sort((a, b) =>
      (b.completed_at ?? b.scheduled_date).localeCompare(a.completed_at ?? a.scheduled_date),
    )
    .slice(0, 8)

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <div className="grid flex-1 grid-cols-3 gap-2">
          <StatTile value={streak} label="Day streak" tone={streak ? "good" : "muted"} />
          <StatTile value={scheduledDone.length} label="Total" />
          <StatTile value={thisWeek} label="This week" />
        </div>
        {/* Two speeds of one act: done now, in one tap, or "Log…" for another
            day, a time, an amount or how it went — the same dialog a dose uses,
            because from here a walk and a dose are the same thing. */}
        <div className="flex shrink-0 items-center gap-2">
          <Button variant="secondary" onClick={() => setLogging(true)}>
            Log…
          </Button>
          <Button onClick={() => logStep.mutate({ routine_id: routine.id })}>
            <Check size={16} /> Done
          </Button>
        </div>
      </div>

      <Section title="Consistency · last 13 weeks">
        <Heatmap levels={levels} />
      </Section>

      {recent.length > 0 && (
        <Section title="Recent">
          <Timeline
            items={recent.map((i) => ({
              key: i.id,
              date: i.completed_at ?? i.scheduled_date,
              title:
                i.amount != null
                  ? `Logged · ${i.amount}${i.unit ? ` ${i.unit}` : ""}`
                  : "Logged",
              meta: [i.ad_hoc ? "extra" : null, i.context]
                .filter(Boolean)
                .join(" · ") || undefined,
              tone: i.ad_hoc ? ("accent" as const) : ("good" as const),
            }))}
          />
        </Section>
      )}

      {logging && (
        <LogStepModal
          medicationId={routine.medication_id}
          routineId={routine.id}
          label={routine.name ?? "Routine"}
          defaultAmount={routine.amount}
          defaultUnit={routine.unit}
          defaultSlot={routine.timing?.[0] ?? ""}
          onClose={() => setLogging(false)}
        />
      )}
    </div>
  )
}
