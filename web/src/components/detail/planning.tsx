import { useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { ArrowUpToLine, Check, ChevronDown, ChevronRight } from "lucide-react"
import { Button } from "@/components/ui/primitives"
import { QuickCreate } from "@/components/QuickCreate"
import {
  efforts,
  tasks,
  useCompleteRoutine,
  useMetricEntries,
  useOutcomeEvaluation,
  useRoutineInstances,
} from "@/services/api/hooks"
import { useMetricLookup } from "@/services/api/lookups"
import type {
  Effort,
  Entity,
  Outcome,
  Routine,
  Task,
} from "@/services/api/types"
import {
  Heatmap,
  ProgressRing,
  Section,
  Sparkline,
  StatTile,
  Timeline,
} from "@/components/detail/kit"
import { TaskBoard } from "@/components/detail/TaskBoard"
import { daysFromToday } from "@/components/detail/dates"
import { formatBand, formatInstant, localDay, todayISO, ymd } from "@/lib/format"
import { agoLabel, asDay, type CalendarDay } from "@/lib/date"
import { StatusBadge } from "@/components/cells"
import { routeFor } from "@/services/api/routes"

// Task's detail surface moved to `entities/task/Detail.tsx` — it composes the
// `Record` primitives directly instead of inserting a fragment below the generic
// field grid.

// --- Effort: the whole subtree, worked from one page ------------------------
/**
 * Everything at or beneath an effort, worked from the effort's own page (S51).
 *
 * The board is a tree because the work is: the effort's own tasks first, then
 * one group per child in the order the children are ranked, each holding its
 * own tasks and its own children. That is the same order the API reads the
 * next action in (`models.core` → `Effort.next_action`), so the first task you
 * see at the top of an open group is the one the effort offers as next.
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
    for (const list of out.values()) list.sort((a, b) => a.position - b.position)
    return out
  }, [all])

  const list = data ?? []
  const done = list.filter((t) => t.status === "completed")
  const cancelled = list.filter((t) => t.status === "cancelled")
  const open = list.filter((t) => t.status !== "completed" && t.status !== "cancelled")
  const targetD = daysFromToday(effort.target_date)
  const stalled = effort.status === "active" && !effort.next_action

  return (
    <div className="space-y-5">
      {/* Progress only for an effort that has somewhere to get to. A share of
          tasks done means nothing for one you hold without expecting an end —
          a networking effort is not 40% networked. */}
      {effort.target_date ? (
        <div className="flex items-center gap-4">
          <ProgressRing
            value={
              list.length
                ? Math.round((done.length / (list.length - cancelled.length || 1)) * 100)
                : 0
            }
          >
            <span className="text-base font-semibold text-slate-900">
              {list.length
                ? Math.round((done.length / (list.length - cancelled.length || 1)) * 100)
                : 0}
              %
            </span>
          </ProgressRing>
          <div className="grid flex-1 grid-cols-3 gap-2">
            <StatTile value={open.length} label="Open" tone={open.length ? "default" : "good"} />
            <StatTile value={done.length} label="Done" />
            <StatTile
              value={Math.abs(targetD ?? 0)}
              label={targetD !== null && targetD < 0 ? "days over" : "days to target"}
              tone={targetD !== null && targetD < 0 ? "danger" : "default"}
            />
          </div>
        </div>
      ) : null}

      {/* The next action is rendered here, once, as the reading it is. An
          active effort with none is stalled (S45) — said plainly, because the
          absence of a line is easy to read as "nothing to worry about". */}
      <div className="text-sm">
        {effort.next_action ? (
          <span className="text-slate-600">
            <span className="font-medium text-slate-500">Next:</span> {effort.next_action}
          </span>
        ) : stalled ? (
          <span className="text-amber-700">Nothing you could pick up — this effort is stalled.</span>
        ) : (
          <span className="text-slate-400">Nothing open.</span>
        )}
      </div>

      <Section title="Work">
        <EffortTasks effortId={effort.id} rows={byScope.get(effort.id) ?? []} />
        {(children.get(effort.id) ?? []).map((child) => (
          <ChildGroup
            key={child.id}
            effort={child}
            siblings={children.get(effort.id) ?? []}
            byScope={byScope}
            children={children}
          />
        ))}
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
      <ScopeTasks scope={{ area_id: entity.id }} rows={own} />
    </Section>
  )
}

/** One effort's own tasks: capture on top, its ranked board beneath. */
function EffortTasks({ effortId, rows }: { effortId: string; rows: Task[] }) {
  return <ScopeTasks scope={{ effort_id: effortId }} rows={rows} />
}

/** One scope's own tasks — an area's or an effort's. Every scope a task can be
 *  filed under shows this, and `taskScopes.test.tsx` holds it to that. */
function ScopeTasks({
  scope,
  rows,
}: {
  scope: { effort_id: string } | { area_id: string }
  rows: Task[]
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
      <QuickCreate
        placeholder="Add a task…"
        onCreate={(title) => {
          // Filed here and nowhere else; the area is a walk up the tree away.
          // Rank is left off too — the API puts a new capture last.
          createTask.mutate({ title, ...scope, status: "planned" })
        }}
      />
      {rows.length > 0 && <TaskBoard tasks={rows} />}
    </div>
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
  const live = effort.status === "active" || effort.status === "proposed" || effort.status === "monitoring"
  const [open, setOpen] = useState(live)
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
          {effort.next_action ? `→ ${effort.next_action}` : null}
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
          <EffortTasks effortId={effort.id} rows={byScope.get(effort.id) ?? []} />
          {(children.get(effort.id) ?? []).map((child) => (
            <ChildGroup
              key={child.id}
              effort={child}
              siblings={children.get(effort.id) ?? []}
              byScope={byScope}
              children={children}
            />
          ))}
        </div>
      )}
    </div>
  )
}

// --- Outcome: the verdict, and the reading it rests on ----------------------
/** State first, number second.

 *  The old ring showed a single percentage blended from three sources, which
 *  read as precision it didn't have — a goal with no readings still drew a
 *  confident 0%. Progress only exists for a target travelling from a baseline;
 *  a standard is in its band or it isn't, and an unmeasured claim says so. */
const STATE_LABEL: Record<string, string> = {
  met: "In band",
  breached: "Breached",
  achieved: "Achieved",
  on_pace: "On pace",
  behind: "Behind",
  overdue: "Overdue",
  in_progress: "In progress",
  satisfied: "Satisfied",
  outstanding: "Outstanding",
  unmeasured: "Unmeasured",
  no_readings: "Never read",
}

const STATE_TONE: Record<string, "default" | "danger" | "good" | "muted"> = {
  met: "good",
  achieved: "good",
  on_pace: "good",
  satisfied: "good",
  breached: "danger",
  behind: "danger",
  overdue: "danger",
  unmeasured: "muted",
  no_readings: "muted",
}

export function OutcomeDetail({ entity }: { entity: Entity }) {
  const outcome = entity as Outcome
  const evaluation = useOutcomeEvaluation(outcome.id).data
  const entries = useMetricEntries(outcome.metric_id).data ?? []
  const metric = useMetricLookup().nameOf(outcome.metric_id)

  if (!evaluation) return null
  const state = evaluation.state
  const band = formatBand(evaluation.target_min, evaluation.target_max)

  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        <StatTile
          value={STATE_LABEL[state] ?? state}
          label={evaluation.is_stale ? "state · reading is stale" : "state"}
          tone={STATE_TONE[state] ?? "default"}
        />
        {evaluation.latest_value !== null && (
          <StatTile
            value={evaluation.latest_value}
            label={evaluation.latest_at ? `read ${formatInstant(evaluation.latest_at)}` : "latest"}
            tone={evaluation.is_stale ? "muted" : "default"}
          />
        )}
        {evaluation.progress !== null && (
          <StatTile value={`${Math.round(evaluation.progress)}%`} label="of the way" />
        )}
        {outcome.by_when && evaluation.days_remaining !== null && (
          <StatTile
            value={Math.abs(evaluation.days_remaining)}
            label={evaluation.days_remaining < 0 ? "days over" : "days left"}
            tone={evaluation.days_remaining < 0 ? "danger" : "default"}
          />
        )}
        {band && <StatTile value={band} label="target" tone="muted" />}
      </div>

      {state === "unmeasured" && (
        <p className="text-sm text-slate-500">
          No metric bound — this states what should be true but nothing reads it.
          That&rsquo;s a fine place to start; attach a metric below when there is one.
        </p>
      )}

      {outcome.metric_id && entries.length >= 2 && (
        <Section title={`Trend · ${metric ?? "metric"}`}>
          <Sparkline entries={entries} />
        </Section>
      )}
    </div>
  )
}

// --- Routine: consistency heatmap + streak ----------------------------------
export function RoutineDetail({ entity }: { entity: Entity }) {
  const routine = entity as Routine
  const instances = useRoutineInstances(routine.id).data ?? []
  const complete = useCompleteRoutine()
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
        <Button onClick={() => complete.mutate({ id: routine.id })}>
          <Check size={16} /> Log today
        </Button>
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
    </div>
  )
}
