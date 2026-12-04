import { useState, type ReactNode } from "react"
import { MentionText } from "@/components/MentionText"
import { RefName, RootName } from "@/components/cells"
import { RecordSection } from "@/components/record/Record"
import { asDay, asInstant, formatDay, formatInstant, formatTime, type WallTime } from "@/lib/date"
import { humanize } from "@/lib/format"
import { ENDING_SAID } from "@/entities/task/status"
import { useEntityHistory, type ChangeLog } from "@/services/api/history"
import type { EndingCause, EntityType, Task } from "@/services/api/types"

/**
 * What changed on a task, and when (S40), read where you would look for it.
 *
 * The edits the Log cannot show: a moment is an act, and changing a due date
 * or rewriting a plan is not one. Endings are here too, though the act that
 * made one is in the Log — reopening a task takes its completion back, so
 * "finished, then opened again" survives only here.
 *
 * Who made a change is said when it was not you: a deputy or an agent, read
 * from the credential the change was made with (S59). Your own changes carry
 * no actor, so they say nothing.
 */
export function TaskHistory({ task }: { task: Task }) {
  const log = useEntityHistory(task.id).data ?? []
  const [open, setOpen] = useState(false)
  if (log.length === 0) return null
  const newestFirst = [...log].reverse()
  return (
    <RecordSection
      title="History"
      columns={false}
      action={
        <button
          type="button"
          className="text-xs text-slate-400 hover:text-slate-600"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
        >
          {open ? "Hide" : `${log.length} change${log.length === 1 ? "" : "s"}`}
        </button>
      }
    >
      {open && (
        <ol className="space-y-2">
          {newestFirst.map((c) => (
            <Change key={c.id} change={c} task={task} />
          ))}
        </ol>
      )}
    </RecordSection>
  )
}

/** Bookkeeping that moves with a change worth saying, and says nothing itself. */
const UNSAID = new Set(["id", "created_at", "updated_at", "ended_at", "ended_by", "scope_type"])

const LABEL: Partial<Record<keyof Task, string>> = {
  done_when: "Done when",
  not_before: "Not before",
  due_date: "Due",
  scheduled_date: "Scheduled",
  scheduled_time: "Time",
  estimated_minutes: "Estimate",
  responsible_id: "Responsible",
  accountable_owner_id: "Accountable",
  protocol_id: "Protocol",
}
const labelOf = (field: string) => LABEL[field as keyof Task] ?? humanize(field)

const PROSE = new Set(["description", "done_when", "plan"])
const DAYS = new Set(["due_date", "scheduled_date", "not_before"])
const PEOPLE = new Set(["responsible_id", "accountable_owner_id"])

type Diff = { old: unknown; new: unknown }
const isDiff = (v: unknown): v is Diff => typeof v === "object" && v !== null && "old" in v && "new" in v

function Change({ change, task }: { change: ChangeLog; task: Task }) {
  const at = formatInstant(asInstant(change.created_at))
  let lines: ReactNode[]
  if (change.action === "insert") lines = ["Created"]
  else if (change.action === "delete") lines = ["Deleted"]
  else {
    // The scope's type moves with its id; read it from the same change, or
    // from the task when only the id moved.
    const scopeType = (isDiff(change.changes.scope_type) ? change.changes.scope_type.new : task.scope_type) as
      | EntityType
      | null
    lines = Object.entries(change.changes)
      .filter(([field, v]) => !UNSAID.has(field) && isDiff(v))
      .map(([field, v]) => <FieldChange key={field} field={field} diff={v as Diff} scopeType={scopeType} />)
  }
  if (lines.length === 0) return null
  return (
    <li className="flex gap-3 text-sm">
      <span className="w-36 shrink-0 text-xs leading-5 text-slate-400">{at}</span>
      <div className="min-w-0 flex-1 space-y-0.5 text-slate-700">
        {lines}
        {change.actor_person_id && (
          <div className="text-xs text-slate-400">
            by <RefName kind="people" id={change.actor_person_id} />
          </div>
        )}
      </div>
    </li>
  )
}

function FieldChange({ field, diff, scopeType }: { field: string; diff: Diff; scopeType: EntityType | null }) {
  if (field === "ending")
    return <div>{diff.new ? ENDING_SAID[diff.new as EndingCause] : "Opened again"}</div>
  // Rank means something only beside the list it orders.
  if (field === "position") return <div>Reranked</div>
  if (field === "scope_id")
    return (
      <div>
        Moved to <RootName type={scopeType} id={diff.new as string | null} />
      </div>
    )
  if (field === "title")
    return (
      <div>
        Renamed from <span className="text-slate-500">“{String(diff.old ?? "")}”</span>
      </div>
    )
  if (PROSE.has(field)) return <ProseChange label={labelOf(field)} diff={diff} />
  if (PEOPLE.has(field))
    return (
      <div>
        {labelOf(field)}: <RefName kind="people" id={diff.old as string | null} /> →{" "}
        <RefName kind="people" id={diff.new as string | null} />
      </div>
    )
  if (field === "protocol_id")
    return (
      <div>
        {labelOf(field)}: <RefName kind="protocol" id={diff.old as string | null} /> →{" "}
        <RefName kind="protocol" id={diff.new as string | null} />
      </div>
    )
  const say = (v: unknown) => {
    if (v === null || v === undefined || v === "") return "none"
    if (DAYS.has(field)) return formatDay(asDay(String(v)))
    if (field === "scheduled_time") return formatTime(String(v) as WallTime)
    if (field === "estimated_minutes") return `${v} min`
    if (typeof v === "string") return humanize(v)
    return String(v)
  }
  return (
    <div>
      {labelOf(field)}: <span className="text-slate-500">{say(diff.old)}</span> → {say(diff.new)}
    </div>
  )
}

/** A prose field rewritten: said in a line, with what it said before a click
 *  away — the before is the part a later reading needs. */
function ProseChange({ label, diff }: { label: string; diff: Diff }) {
  const [show, setShow] = useState(false)
  const before = typeof diff.old === "string" ? diff.old.trim() : ""
  const after = typeof diff.new === "string" ? diff.new.trim() : ""
  const verb = !before ? "written" : !after ? "cleared" : "rewritten"
  return (
    <div>
      {label} {verb}
      {before && (
        <>
          {" · "}
          <button type="button" className="text-xs text-slate-400 hover:text-slate-600" onClick={() => setShow((v) => !v)}>
            {show ? "hide" : "see"} what it said
          </button>
          {show && (
            <div className="mt-1 rounded border border-slate-100 p-2 text-slate-500">
              <MentionText keepBreaks>{before}</MentionText>
            </div>
          )}
        </>
      )}
    </div>
  )
}
