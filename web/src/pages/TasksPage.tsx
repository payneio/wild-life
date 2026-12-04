import { useMemo } from "react"
import { useNavigate } from "react-router-dom"
import { Check, X } from "lucide-react"
import { GiveToDeputy, HeldBy } from "@/components/Holder"
import { QuickCreate } from "@/components/QuickCreate"
import { PRIORITIES, TASK_STATUS } from "@/services/api/enums"
import { ListToolbar } from "@/components/ListToolbar"
import { DateText, PriorityBadge, RefName } from "@/components/cells"
import type { LookupKey } from "@/services/api/lookups"
import { Card, EmptyState } from "@/components/ui/primitives"
import { useListFilter, type ListConfig } from "@/lib/listFilter"
import { usePersistentState } from "@/lib/persistentState"
import { cn } from "@/lib/utils"
import { tasks, useTaskAct } from "@/services/api/hooks"
import type { Task } from "@/services/api/types"


const CONFIG: ListConfig = {
  searchKeys: ["title", "description"],
  filters: [
    { field: "status", label: "Status", options: TASK_STATUS },
    { field: "priority", label: "Priority", options: PRIORITIES },
  ],
  sorts: [
    { key: "default", label: "Priority", field: "" },
    { key: "due", label: "Due date", field: "due_date" },
    { key: "title", label: "A–Z", field: "title" },
    { key: "recent", label: "Recent", field: "updated_at", desc: true },
  ],
}

export function TaskRow({
  task,
  onEdit,
  selected,
  hideProject,
}: {
  task: Task
  onEdit?: (t: Task) => void
  selected?: boolean
  /** Suppress the project chip where the surface already names the project —
   *  on its own board it repeats the heading once per row. */
  hideProject?: boolean
}) {
  const act = useTaskAct()
  const navigate = useNavigate()
  // Ended either way. The box finishes an open task and reopens an ended one;
  // letting go is on the task itself, where the reason is asked.
  const done = task.ending != null
  const dropped = done && task.ending !== "discharged"
  // Default to opening the task view when no explicit handler is given, so
  // read-only usages (Today, project boards) aren't navigation dead-ends.
  const open = onEdit ?? ((t: Task) => navigate(`/tasks/${t.id}`))
  return (
    // The whole row opens the task; the checkbox and project chip stop
    // propagation so they keep their own actions. role=button (not <button>)
    // keeps the nested checkbox/link valid.
    <div
      role="button"
      tabIndex={0}
      onClick={() => open(task)}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && open(task)}
      className={cn(
        "group flex cursor-pointer items-center gap-3 border-b border-slate-50 px-4 py-2 last:border-0 hover:bg-slate-50/60 focus:bg-slate-50 focus:outline-none",
        selected && "bg-indigo-50 hover:bg-indigo-50",
      )}
    >
      <button
        onClick={(e) => {
          e.stopPropagation()
          act.mutate(done ? { act: "reopen", id: task.id } : { act: "complete", id: task.id })
        }}
        className={cn(
          "flex h-5 w-5 shrink-0 items-center justify-center rounded border",
          dropped
            ? "border-slate-300 bg-slate-100 text-slate-400"
            : done
              ? "border-emerald-500 bg-emerald-500 text-white"
              : "border-slate-300",
        )}
        title={done ? "Reopen" : "Complete"}
      >
        {dropped ? <X size={13} /> : done && <Check size={13} />}
      </button>
      <span
        className={cn(
          "flex min-w-0 flex-1 items-baseline gap-2 text-left text-sm",
          done && "text-slate-400 line-through",
        )}
      >
        <span className="min-w-0 break-words">{task.title}</span>
      </span>
      {/* Who answers to you for it, when that is not you (S58). */}
      {!done && <HeldBy task={task} className="max-w-[10rem] shrink-0 truncate" />}
      <GiveToDeputy task={task} compact />
      {task.scope_id && task.scope_type && !hideProject && (
        <span className="hidden max-w-[9rem] shrink-0 truncate text-xs text-slate-400 sm:block">
          <RefName kind={task.scope_type as LookupKey} id={task.scope_id} />
        </span>
      )}
      {/* The default carries no information — a badge on every row is a word
          repeated, not a signal. Priority shows when someone chose it. */}
      {task.priority !== "medium" && (
        <span className="shrink-0">
          <PriorityBadge priority={task.priority} />
        </span>
      )}
      {/* Both dates, and they are not the same fact. `due_date` is what is owed;
          `scheduled_date` is the day you said you would give it attention. They
          fail separately (`api/docs/domain.md` → Attention / Intention), and
          rendering only the deadline made a task scheduled for a past day
          indistinguishable from one scheduled today — both drew no date at all. */}
      {task.scheduled_date && (
        <span className="hidden shrink-0 text-xs text-slate-400 sm:block">
          for <DateText value={task.scheduled_date} />
        </span>
      )}
      {task.due_date && (
        <span className="shrink-0">
          <DateText value={task.due_date} overdue />
        </span>
      )}
    </div>
  )
}

export function TasksPage() {
  const navigate = useNavigate()
  const [queue, setQueue] = usePersistentState<"personal" | "delegated" | "all">(
    "tasks:queue",
    "personal",
  )
  const [includeClosed, setIncludeClosed] = usePersistentState("tasks:includeClosed", false)
  const [unscheduledOnly, setUnscheduledOnly] = usePersistentState(
    "tasks:unscheduledOnly",
    false,
  )
  // S12. A task whose earliest bound has not arrived is not actionable today.
  // Off by default: hiding work silently is worse than showing it, and the
  // point of a bound is that the task reappears on its own when the bound
  // passes — not that it stays hidden until a day you invented.
  const [availableOnly, setAvailableOnly] = usePersistentState(
    "tasks:availableOnly",
    false,
  )

  const { data, isLoading } = tasks.useList({
    queue,
    include_closed: String(includeClosed),
    ...(availableOnly ? { available: "true" } : {}),
  })
  const create = tasks.useCreate()
  const rows = useMemo(() => data ?? [], [data])
  const { filtered, toolbarProps } = useListFilter(
    rows as unknown as Record<string, unknown>[],
    CONFIG,
    "tasks",
  )
  const all = filtered as unknown as Task[]
  const list = unscheduledOnly ? all.filter((t) => !t.scheduled_date) : all


  return (
    <div className="mx-auto max-w-3xl space-y-3">
        <h1 className="text-lg font-semibold text-slate-900">Tasks</h1>

        {/* Capture: a task is almost always just a sentence. It lands unfiled —
            a task with no scope yet is a designed state here, not a stray row —
            and the field keeps focus so a run of them can be typed straight in. */}
        <QuickCreate
          placeholder="Add a task…"
          onCreate={(title) => create.mutate({ title })}
        />

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5">
            {(["personal", "delegated", "all"] as const).map((q) => (
              <button
                key={q}
                onClick={() => setQueue(q)}
                className={cn(
                  "rounded-md px-3 py-1 text-sm capitalize",
                  queue === q
                    ? "bg-indigo-600 text-on-accent"
                    : "text-slate-500 hover:text-slate-800",
                )}
              >
                {q}
              </button>
            ))}
          </div>
          <label className="flex items-center gap-1.5 text-sm text-slate-500">
            <input
              type="checkbox"
              checked={includeClosed}
              onChange={(e) => setIncludeClosed(e.target.checked)}
            />
            Include closed
          </label>
          <label className="flex items-center gap-1.5 text-sm text-slate-500">
            <input
              type="checkbox"
              checked={unscheduledOnly}
              onChange={(e) => setUnscheduledOnly(e.target.checked)}
            />
            Unscheduled
          </label>
          <label
            className="flex items-center gap-1.5 text-sm text-slate-500"
            title="Hide tasks waiting on something that hasn't happened yet"
          >
            <input
              type="checkbox"
              checked={availableOnly}
              onChange={(e) => setAvailableOnly(e.target.checked)}
            />
            Available now
          </label>
        </div>

        <ListToolbar {...toolbarProps} />

        {isLoading ? (
          <EmptyState>Loading…</EmptyState>
        ) : rows.length === 0 ? (
          <EmptyState>No tasks yet — add one above.</EmptyState>
        ) : list.length === 0 ? (
          <EmptyState>No tasks match these filters.</EmptyState>
        ) : (
          <Card className="max-h-[75vh] overflow-y-auto">
            {list.map((t) => (
              <TaskRow key={t.id} task={t} onEdit={(task) => navigate(task.id)} />
            ))}
          </Card>
        )}

    </div>
  )
}
