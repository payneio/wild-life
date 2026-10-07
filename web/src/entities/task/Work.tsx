import { useState, type ReactNode } from "react"
import { useQuery } from "@tanstack/react-query"
import {
  Check,
  Clock,
  MoreHorizontal,
  Pause,
  Play,
  Repeat,
  RotateCcw,
  CalendarDays,
} from "lucide-react"
import { AssignmentBar } from "@/components/AssignmentBar"
import { RefName } from "@/components/cells"
import { ScheduleChips, Segmented } from "@/components/detail/kit"
import { Sheet } from "@/components/Sheet"
import { TaskBlockers } from "@/components/TaskBlockers"
import { useField, useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { Button, Textarea } from "@/components/ui/primitives"
import { apiClient } from "@/services/api/client"
import { useTaskAct } from "@/services/api/hooks"
import { STATUS_MOVE } from "@/entities/task/status"
import { useSelfPersonId } from "@/services/api/identity"
import { dayLabel, formatTime, isOverdue, type CalendarDay, type WallTime } from "@/lib/date"
import { cn } from "@/lib/utils"
import type { DropCause, Priority, Task } from "@/services/api/types"

const F = recordFields<Task>()

/** What a task can be filed under — the API's `ScopeType`, and nothing wider. */
const TASK_SCOPES = ["area", "effort"] as const satisfies readonly NonNullable<Task["scope_type"]>[]

const PRIORITIES: { value: Priority; label: string }[] = [
  { value: "low", label: "Low" },
  { value: "medium", label: "Med" },
  { value: "high", label: "High" },
  { value: "urgent", label: "Urgent" },
]

/**
 * The acts a task page offers, each gathering exactly the fields its situation
 * touches. Organised by what you are doing rather than by field: deferring is
 * the scheduled day, the window is both ends of the commitment, handing off is
 * the offer and who answers for it. As a panel of properties these were three
 * hunts for one intent, and five of them had never been used (change_log,
 * 2026-10-07: status 138, description 106, scheduled 40, responsible 13, due 10,
 * priority 2; estimate, recurrence, not-before, acceptance 0).
 */
type Act =
  | "schedule"
  | "window"
  | "waits"
  | "handoff"
  | "move"
  | "repeat"
  | "estimate"
  | "priority"
  | "drop"

/** The rare acts, in the "⋯" menu, by the name of what you are doing. */
const MORE: [Act, string][] = [
  ["window", "Deadline & window"],
  ["waits", "Waits on…"],
  ["handoff", "Hand off…"],
  ["move", "Move to…"],
  ["repeat", "Repeat"],
  ["estimate", "Estimate"],
  ["priority", "Priority"],
  ["drop", "Drop"],
]

type Entry = { is_open: boolean; state: string }

/**
 * Work on a task: what is true of it, and the acts that change it.
 *
 * Under the name, a line of facts — only those set, so a plain task shows
 * nothing and nothing has to be scanned past. Then the acts: Complete and
 * Start, the ones you come for, and Schedule; everything else behind one "⋯",
 * each opening a sheet. A fact opens the sheet that changes it. The pattern is
 * Things': a field does not exist on screen until it has a value.
 */
export function TaskWork({ task }: { task: Task }) {
  const [open, setOpen] = useState<Act | null>(null)
  const [menu, setMenu] = useState(false)
  const close = () => setOpen(null)
  const act = useTaskAct()
  const self = useSelfPersonId()
  const { row, save } = useFields([
    "status",
    "scheduled_date",
    "scheduled_time",
    "not_before",
    "due_date",
    "recurrence",
    "estimated_minutes",
    "priority",
    "responsible_id",
    "accountable_owner_id",
    "acceptance_required",
  ])
  // The offer, if one is open — the same read the hand-off sheet makes.
  const { data: assignment } = useQuery({
    queryKey: ["assignment", task.id],
    queryFn: () => apiClient.get<{ entry: Entry | null }>(`/tasks/${task.id}/assignment`),
  })

  const ended = task.ending != null
  const status = row.status as Task["status"]
  const sched = row.scheduled_date as CalendarDay | null
  const time = row.scheduled_time as WallTime | null
  const notBefore = row.not_before as CalendarDay | null
  const due = row.due_date as CalendarDay | null
  const responsible = row.responsible_id as string
  const accountable = row.accountable_owner_id as string
  const entry = assignment?.entry ?? null

  const facts: ReactNode[] = []
  const fact = (key: string, to: Act | null, body: ReactNode, tone = "") =>
    facts.push(
      to ? (
        <button
          key={key}
          type="button"
          onClick={() => setOpen(to)}
          className={cn("rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700 hover:bg-slate-200", tone)}
        >
          {body}
        </button>
      ) : (
        <span key={key} className={cn("rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-700", tone)}>
          {body}
        </span>
      ),
    )
  if (!ended && status === "in_progress") fact("status", null, "In progress", "bg-indigo-50 text-indigo-700")
  if (sched) fact("sched", "schedule", <>For {dayLabel(sched)}{time ? `, ${formatTime(time)}` : ""}</>)
  if (notBefore) fact("nb", "window", <>Not before {dayLabel(notBefore)}</>)
  if (due)
    fact("due", "window", <>Due {dayLabel(due)}</>, !ended && isOverdue(due) ? "bg-red-50 text-red-700" : "")
  if (!ended && task.unavailable_because === "blocked") fact("waits", "waits", "Waiting", "bg-amber-50 text-amber-800")
  if (entry?.is_open) fact("offer", "handoff", <>Offer {entry.state}</>, "bg-amber-50 text-amber-800")
  if (self && responsible && responsible !== self)
    fact("held", "handoff", <>Held by <RefName kind="people" id={responsible} /></>)
  if (self && accountable && accountable !== self)
    fact("acc", "handoff", <>Accountable: <RefName kind="people" id={accountable} /></>)
  if (row.acceptance_required) fact("accept", "handoff", "Needs acceptance")
  if (row.recurrence)
    fact("rep", "repeat", <><Repeat size={11} className="mr-1 inline" />Repeats {String(row.recurrence)}</>)
  if (row.estimated_minutes)
    fact("est", "estimate", <><Clock size={11} className="mr-1 inline" />~{String(row.estimated_minutes)} min</>)
  if (row.priority && row.priority !== "medium")
    fact("pri", "priority", <>{String(row.priority)} priority</>, row.priority === "urgent" || row.priority === "high" ? "bg-amber-50 text-amber-800" : "")

  return (
    <div className="space-y-3">
      {facts.length > 0 && (
        <div data-testid="task-facts" className="flex flex-wrap gap-1.5">
          {facts}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1.5">
        {ended ? (
          <Button
            variant="secondary"
            size="sm"
            disabled={act.isPending}
            onClick={() => act.mutate({ act: "reopen", id: task.id })}
          >
            <RotateCcw size={14} /> Reopen
          </Button>
        ) : (
          <>
            <Button
              size="sm"
              disabled={act.isPending}
              onClick={() => act.mutate({ act: "complete", id: task.id })}
            >
              <Check size={14} /> Complete
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => save({ status: STATUS_MOVE[status].to })}
            >
              {status === "in_progress" ? <Pause size={14} /> : <Play size={14} />}
              {STATUS_MOVE[status].label}
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setOpen("schedule")}>
              <CalendarDays size={14} /> Schedule
            </Button>
          </>
        )}
        <div className="relative">
          <Button variant="ghost" size="sm" aria-label="More actions" onClick={() => setMenu((v) => !v)}>
            <MoreHorizontal size={16} />
          </Button>
          {menu && (
            <>
              <div className="fixed inset-0 z-10" onClick={() => setMenu(false)} />
              <div className="absolute right-0 z-20 mt-1 w-52 rounded-xl border border-slate-200 bg-surface p-1 shadow-lg">
                {MORE.filter(([a]) => !(ended && a === "drop")).map(([a, label]) => (
                  <button
                    key={a}
                    type="button"
                    onClick={() => {
                      setMenu(false)
                      setOpen(a)
                    }}
                    className="block w-full rounded-lg px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50"
                  >
                    {label}
                  </button>
                ))}
              </div>
            </>
          )}
        </div>
      </div>

      {/* The sheets. Mounted always, shown one at a time — see `Sheet`. */}
      <Sheet open={open === "schedule"} title="Schedule" onClose={close}>
        <p className="text-xs text-slate-500">When you mean to give it attention.</p>
        <DateChips field="scheduled_date" />
        <F.Time field="scheduled_time" />
      </Sheet>

      <Sheet open={open === "window"} title="Deadline & window" onClose={close}>
        {/* The two ends of the commitment, not two ways of saying "when". A
            deadline alone made "sometime this summer" overdue on September 1,
            and made a task waiting on the K-1 indistinguishable from one you
            simply had not started (S11, S12). */}
        <Labelled label="Not before">
          <DateChips field="not_before" />
        </Labelled>
        <Labelled label="Due">
          <DateChips field="due_date" />
        </Labelled>
      </Sheet>

      <Sheet open={open === "waits"} title="Waits on" onClose={close}>
        <TaskBlockers task={task} />
      </Sheet>

      <Sheet open={open === "handoff"} title="Hand off" onClose={close}>
        {/* The moves first, above the fields they move: a picker alone sets who
            holds it while saying nothing about whether they agreed (S21). */}
        <AssignmentBar task={task} />
        <F.Ref field="responsible_id" label="Responsible" lookup="people" required />
        <F.Ref field="accountable_owner_id" label="Accountable" lookup="people" required />
        <F.Checkbox field="acceptance_required" label="Requires acceptance" />
      </Sheet>

      <Sheet open={open === "move"} title="Move to…" onClose={close}>
        <F.Root label="Filed in" typeField="scope_type" idField="scope_id" types={TASK_SCOPES} />
      </Sheet>

      <Sheet open={open === "repeat"} title="Repeat" onClose={close}>
        <F.Recurrence field="recurrence" label="Repeats" />
      </Sheet>

      <Sheet open={open === "estimate"} title="Estimate" onClose={close}>
        <F.Number field="estimated_minutes" label="Minutes" placeholder="—" />
      </Sheet>

      <Sheet open={open === "priority"} title="Priority" onClose={close}>
        <PriorityField />
      </Sheet>

      <Sheet open={open === "drop"} title="Drop" onClose={close}>
        <DropSheet task={task} onDone={close} />
      </Sheet>
    </div>
  )
}

function Labelled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="space-y-1">
      <div className="text-[11px] font-medium uppercase tracking-wide text-slate-400">{label}</div>
      {children}
    </div>
  )
}

/** Quick-set chips over a date column. */
function DateChips({ field }: { field: "scheduled_date" | "due_date" | "not_before" }) {
  const { value, save } = useField(field)
  return <ScheduleChips value={value as CalendarDay | null} onSet={(d) => save(d)} />
}

function PriorityField() {
  const { value, save } = useField("priority")
  return <Segmented options={PRIORITIES} value={value as Priority} onChange={(v) => save(v)} />
}

/**
 * Let it go, and say why. It stays — so a year later "I let this go" can be told
 * apart from "I never had it" (S11); delete is for a task that should never have
 * existed.
 */
function DropSheet({ task, onDone }: { task: Task; onDone: () => void }) {
  const act = useTaskAct()
  const [why, setWhy] = useState("")
  const drop = (cause: DropCause) =>
    act.mutate(
      { act: "drop", id: task.id, cause, why: why.trim() || undefined },
      {
        onSuccess: () => {
          setWhy("")
          onDone()
        },
      },
    )
  return (
    <>
      <Textarea value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Why (optional)" rows={2} />
      <div className="flex flex-col gap-1.5">
        <Button variant="secondary" disabled={act.isPending} onClick={() => drop("abandoned")}>
          Not doing it
        </Button>
        <Button variant="secondary" disabled={act.isPending} onClick={() => drop("voided")}>
          No longer applies
        </Button>
      </div>
    </>
  )
}
