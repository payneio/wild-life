import { AssignmentBar } from "@/components/AssignmentBar"
import { Fold } from "@/components/record/Fold"
import { Record, RecordSection } from "@/components/record/Record"
import { useField } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { ScheduleChips, Segmented } from "@/components/detail/kit"
import { OFF_LANE, STEPS } from "@/entities/task/status"
import { TaskBlockers } from "@/components/TaskBlockers"
import { TaskObjectives } from "@/components/TaskObjectives"
import { REGISTRY } from "@/services/api/registry"
import type { Entity, Priority, Task, TaskStatus } from "@/services/api/types"
import type { CalendarDay } from "@/lib/date"

const F = recordFields<Task>()

/** What a task can be filed under — the API's `ScopeType`, and nothing wider.
 *  Offering every rootable type here put outcomes and people in a picker the
 *  API answers with a 422. */
const TASK_SCOPES = ["area", "effort"] as const satisfies readonly NonNullable<Task["scope_type"]>[]


const PRIORITIES: { value: Priority; label: string }[] = [
  { value: "low", label: "Low" },
  { value: "medium", label: "Med" },
  { value: "high", label: "High" },
  { value: "urgent", label: "Urgent" },
]

/**
 * Status as a lane plus an escape hatch. The lane covers the four states a task
 * actually moves through; the select carries the other four so every value the
 * column accepts is still reachable — the old segmented control silently made
 * `cancelled` and `delegated` unsettable from the detail page.
 */
function StatusField() {
  const { value, save } = useField("status")
  const status = value as TaskStatus
  const offLane = OFF_LANE.includes(status)
  return (
    <RecordSection
      title="Status"
      columns={false}
      action={
        <select
          value={offLane ? status : ""}
          onChange={(e) => e.target.value && save(e.target.value)}
          className="rounded-md border border-slate-200 bg-transparent px-1.5 py-0.5 text-xs text-slate-500 transition hover:border-slate-300 focus:outline-none"
        >
          <option value="">More…</option>
          {OFF_LANE.map((s) => (
            <option key={s} value={s}>
              {s.replace(/_/g, " ")}
            </option>
          ))}
        </select>
      }
    >
      <Segmented
        options={STEPS}
        value={offLane ? undefined : status}
        onChange={(v) => save(v)}
      />
    </RecordSection>
  )
}

function PriorityField() {
  const { value, save } = useField("priority")
  return (
    <RecordSection title="Priority" columns={false}>
      <Segmented options={PRIORITIES} value={value as Priority} onChange={(v) => save(v)} />
    </RecordSection>
  )
}

/** Quick-set chips over a date column. */
function DateChips({ field }: { field: "scheduled_date" | "due_date" | "not_before" }) {
  const { value, save } = useField(field)
  return <ScheduleChips value={value as CalendarDay | null} onSet={(d) => save(d)} />
}

/**
 * A task's page is where you work on it: read the brief, write as you go,
 * finish it. So the column is the title, what it serves, the description and
 * the Log, in one scroll — tabs would put the brief and the notes on different
 * screens. Everything else describes the task while you work and sits at the
 * side: status and priority first, then its window and what it waits on, which
 * are what change mid-work; the fields set about once are folded.
 */
export function TaskDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  const task = entity as unknown as Task
  // Why it ended means nothing until it has.
  const ended = task.ending_cause != null
  const ending = (
    <RecordSection title="Ending">
      <F.Text field="ending_cause" label="Cause" placeholder="open" />
      <F.Textarea field="ending_note" label="Why" />
    </RecordSection>
  )
  return (
    <Record
      def={REGISTRY.task}
      entity={entity}
      onClose={onClose}
      omit={[
        // Derived from `status` by the backend's _sync_completion.
        "completed_at",
        // Set by the worker-token claim flow, never edited by hand.
        "claimed_by_id",
        "claimed_at",
        // Rank among siblings. It has no meaning on its own — a number you
        // could type here would say nothing without the list beside it — so it
        // is expressed by dragging on the board and nowhere else.
        "position",
      ]}
      tabs={false}
      head={
        <>
          <RecordSection>
            <F.Title field="title" placeholder="What needs doing?" />
          </RecordSection>
          {/* What this is for, under what it is. Optional, and deliberately
              says nothing about whether the objective holds — completing every
              contributing task does not make a claim true. */}
          <RecordSection title="Serves" columns={false}>
            <TaskObjectives taskId={entity.id} />
          </RecordSection>
        </>
      }
      aside={
        <>
          <StatusField />
          <PriorityField />

          <RecordSection title="When">
            <div>
              <div className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                Scheduled
              </div>
              <div className="mt-0.5 space-y-1.5">
                <DateChips field="scheduled_date" />
                <F.Time field="scheduled_time" />
              </div>
            </div>
            {/* The two ends of the commitment, not two ways of saying "when". A
                deadline alone made "sometime this summer" report overdue on
                September 1, and made a task that waits on something else — the
                K-1, the permit — indistinguishable from one you simply had not
                started. */}
            <div>
              <div className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                Not before
              </div>
              <div className="mt-0.5">
                <DateChips field="not_before" />
              </div>
            </div>
            <div>
              <div className="text-[11px] font-medium uppercase tracking-wide text-slate-400">
                Due
              </div>
              <div className="mt-0.5">
                <DateChips field="due_date" />
              </div>
            </div>
          </RecordSection>

          <RecordSection title="Waits on" columns={false}>
            <TaskBlockers task={task} />
          </RecordSection>

          {/* Why this ended, once it has. `discharged` is written by
              completing; `abandoned` and `voided` look identical in a status
              and are the distinction valence attaches to — dropping something
              you should never have committed to is good judgement, letting it
              rot is not. */}
          {ended && ending}

          <Fold label="More">
            <RecordSection>
              <F.Number field="estimated_minutes" label="Estimate (min)" placeholder="—" />
              <F.Recurrence field="recurrence" label="Recurrence" />
            </RecordSection>
            <RecordSection title="Where it lives">
              {/* One scope, at whatever altitude — usually an effort, sometimes
                  an area for a single action that has no effort and should not
                  have one invented for it. */}
              <F.Root label="Scope" typeField="scope_type" idField="scope_id" types={TASK_SCOPES} />
            </RecordSection>
            <RecordSection title="Ownership">
              {/* The four moves, above the fields they move. A picker alone sets
                  who is holding it while saying nothing about whether they
                  agreed — which is why a decline was unrecordable and three
                  weeks of silence looked like three weeks of work. */}
              <AssignmentBar task={task} />
              <F.Ref field="responsible_id" label="Responsible" lookup="people" />
              <F.Ref field="accountable_owner_id" label="Accountable" lookup="people" />
              <F.Checkbox field="acceptance_required" label="Requires acceptance" />
            </RecordSection>
            {!ended && ending}
          </Fold>
        </>
      }
    >
      <RecordSection>
        <F.Textarea field="description" label="Description" />
      </RecordSection>
    </Record>
  )
}
