import { useState } from "react"
import { Check } from "lucide-react"
import { MentionText } from "@/components/MentionText"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { RecordSection } from "@/components/record/Record"
import { Sheet } from "@/components/Sheet"
import { Button, Textarea } from "@/components/ui/primitives"
import { moments, useTaskAct } from "@/services/api/hooks"
import { useEntityHistory, versionsOf } from "@/services/api/history"
import type { Moment, Task } from "@/services/api/types"

const F = recordFields<Task>()

/**
 * How you mean to do it — beside what (the description) and before how it went
 * (the completion's words). Optional: a task with nothing to plan shows only a
 * quiet "+ Plan", and one with a plan gives it room to be worked in (S56).
 */
export function TaskPlan({ taskId }: { taskId: string }) {
  const { row } = useFields(["plan"])
  const [adding, setAdding] = useState(false)
  const plan = String(row.plan ?? "")
  if (!plan.trim() && !adding)
    return (
      <button
        type="button"
        onClick={() => setAdding(true)}
        className="rounded-full border border-dashed border-slate-200 px-2.5 py-1 text-xs text-slate-500 hover:border-slate-300 hover:text-slate-700"
      >
        + Plan
      </button>
    )
  return (
    <RecordSection columns={false}>
      <F.Markdown field="plan" label="Plan" minRows={6} placeholder="How you mean to do it — steps, a sketch, what to try first" />
      <PlanHistory taskId={taskId} />
    </RecordSection>
  )
}

/** The plan changed — and what it first said, since the end is best read
 *  against what you meant at the start. Read off the change history. */
function PlanHistory({ taskId }: { taskId: string }) {
  const log = useEntityHistory(taskId).data ?? []
  const versions = versionsOf(log, "plan")
  const [show, setShow] = useState(false)
  if (versions.length < 2) return null
  return (
    <div className="text-xs text-slate-400">
      <button type="button" className="hover:text-slate-600" onClick={() => setShow((v) => !v)}>
        Rewritten {versions.length - 1} time{versions.length === 2 ? "" : "s"} · {show ? "hide" : "see"} the first
      </button>
      {show && (
        <div className="mt-1 rounded border border-slate-100 p-2 text-slate-500">
          <MentionText>{versions[0]}</MentionText>
        </div>
      )}
    </div>
  )
}

/**
 * Finish a task with the plan in view, and say how it actually went (S56) —
 * the completion's own words, on the timeline where the finishing is. The
 * after-action review in one sheet: what you meant, beside what happened.
 */
export function CompleteSheet({
  task,
  open,
  onClose,
}: {
  task: Task
  open: boolean
  onClose: () => void
}) {
  const act = useTaskAct()
  const [note, setNote] = useState("")
  const log = useEntityHistory(open ? task.id : null).data ?? []
  const versions = versionsOf(log, "plan")
  const plan = (task.plan ?? "").trim()
  return (
    <Sheet open={open} title="Complete" onClose={onClose}>
      {plan && (
        <div className="space-y-1">
          <div className="text-xs font-medium text-slate-500">
            The plan
            {versions.length > 1 && ` — rewritten ${versions.length - 1} time${versions.length === 2 ? "" : "s"}`}
          </div>
          <div className="max-h-48 overflow-y-auto rounded border border-slate-100 p-2 text-sm text-slate-600">
            <MentionText>{plan}</MentionText>
          </div>
        </div>
      )}
      <Textarea
        value={note}
        onChange={(e) => setNote(e.target.value)}
        rows={4}
        placeholder="How did it actually go? (optional)"
      />
      <Button
        disabled={act.isPending}
        onClick={() =>
          act.mutate(
            { act: "complete", id: task.id, resolution: note.trim() || null },
            {
              onSuccess: () => {
                setNote("")
                onClose()
              },
            },
          )
        }
      >
        <Check size={14} /> Complete
      </Button>
    </Sheet>
  )
}

/**
 * How it went, under how it ended — the words of the act, editable after,
 * since what you can say about an ending often comes later.
 */
export function Resolution({ momentId, taskId }: { momentId: string; taskId: string }) {
  const moment = moments.useGet(momentId).data as Moment | undefined
  const update = moments.useUpdate()
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState("")
  if (!moment) return null
  const body = (moment.body ?? "").trim()
  // Its own completion, or an act that finished it from outside — the errand
  // that met three commitments (S14), whose words are its own, not this task's.
  const own = (moment.source_ref ?? "").startsWith(`task:${taskId}:`)
  if (!own) return body ? <div className="text-sm text-slate-600"><MentionText>{body}</MentionText></div> : null
  if (editing)
    return (
      <div className="space-y-1">
        <Textarea
          autoFocus
          rows={3}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="How did it actually go?"
        />
        <div className="flex gap-2">
          <Button
            size="sm"
            onClick={() => {
              update.mutate({ id: moment.id, body: { body: draft } })
              setEditing(false)
            }}
          >
            Save
          </Button>
          <Button size="sm" variant="secondary" onClick={() => setEditing(false)}>
            Cancel
          </Button>
        </div>
      </div>
    )
  return body ? (
    <div className="group text-sm text-slate-700">
      <MentionText>{body}</MentionText>{" "}
      <button
        type="button"
        className="text-xs text-slate-400 hover:text-slate-600"
        onClick={() => {
          setDraft(body)
          setEditing(true)
        }}
      >
        edit
      </button>
    </div>
  ) : (
    <button
      type="button"
      className="text-xs text-slate-500 hover:text-slate-700"
      onClick={() => {
        setDraft("")
        setEditing(true)
      }}
    >
      + How did it go?
    </button>
  )
}
