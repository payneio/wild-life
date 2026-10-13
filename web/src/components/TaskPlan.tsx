import { useState } from "react"
import { MentionText } from "@/components/MentionText"
import { MomentProse } from "@/components/MomentProse"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { RecordSection } from "@/components/record/Record"
import { moments } from "@/services/api/hooks"
import { useEntityHistory, versionsOf } from "@/services/api/history"
import type { Moment, Task } from "@/services/api/types"

const F = recordFields<Task>()

/**
 * How you mean to do it — beside what (the description) and before how it went
 * (the completion's words), all three always on the page, so each is worked on
 * when you have something to say rather than unlocked first (S56; 2026-10-13).
 */
export function TaskPlan({ taskId }: { taskId: string }) {
  return (
    <RecordSection columns={false}>
      <F.Textarea field="plan" label="Plan" minRows={3} placeholder="How you mean to do it — steps, a sketch, what to try first" />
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
 * How it went: the words of the act that ended the task (S56), so they sit on
 * the timeline with the finishing, and a reopening takes them back. Shown
 * before then too, saying where they will go — there is no act yet to hold
 * them, and a column holding them meanwhile would be a second writer of what
 * the ending says.
 */
export function TaskResult() {
  const { row } = useFields(["ending", "ended_by"])
  const by = row.ended_by as string | null
  return (
    <RecordSection columns={false}>
      <div className="sm:col-span-2">
        <div className="text-[11px] font-medium uppercase tracking-wide text-slate-400">How it went</div>
        <div className="mt-0.5">
          {by ? (
            <Resolution momentId={by} taskId={String(row.id)} />
          ) : (
            <p className="px-2 py-1 text-sm text-slate-400">Once it is done — complete it, then write here.</p>
          )}
        </div>
      </div>
    </RecordSection>
  )
}

/** The ending act's words, edited in place, since what you can say about an
 *  ending often comes later. */
export function Resolution({ momentId, taskId }: { momentId: string; taskId: string }) {
  const moment = moments.useGet(momentId).data as Moment | undefined
  const update = moments.useUpdate()
  if (!moment) return null
  const body = (moment.body ?? "").trim()
  // Its own completion, or an act that finished it from outside — the errand
  // that met three commitments (S14), whose words are its own, not this task's.
  const own = (moment.source_ref ?? "").startsWith(`task:${taskId}:`)
  if (!own)
    return body ? (
      <div className="px-2 py-1 text-sm text-slate-600">
        <MentionText>{body}</MentionText>
      </div>
    ) : (
      <p className="px-2 py-1 text-sm text-slate-400">Ended by another act, which said nothing.</p>
    )
  return (
    <MomentProse
      moment={moment}
      save={(b) => update.mutate({ id: moment.id, body: b })}
      minRows={3}
      placeholder="How did it go?"
    />
  )
}
