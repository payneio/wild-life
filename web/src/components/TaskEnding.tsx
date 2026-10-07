import { useState } from "react"
import { Link } from "react-router-dom"
import { Check, ChevronDown, CircleCheck, CircleX, RotateCcw } from "lucide-react"
import { Button, Textarea } from "@/components/ui/primitives"
import { useFields } from "@/components/record/context"
import { formatDay, type Instant } from "@/lib/date"
import { routeFor } from "@/services/api/routes"
import { useTaskAct } from "@/services/api/hooks"
import type { DropCause, EndingCause, Task } from "@/services/api/types"

/**
 * How a task ends: by an act, never by a status (`api/docs/domain.md` ->
 * *Endings are acts*). Complete when it was done; Drop when it was let go, with
 * the cause asked once, at the moment it is known. Delete stays for a task that
 * should never have existed — the difference is whether a year later "I let
 * this go" can be told apart from "I never had it" (S11).
 */
export function TaskEndActions({ task }: { task: Task }) {
  const act = useTaskAct()
  const [open, setOpen] = useState(false)
  const [why, setWhy] = useState("")
  const ended = task.ending != null

  if (ended) {
    return (
      <Button
        variant="secondary"
        size="sm"
        className="mr-1"
        disabled={act.isPending}
        onClick={() => act.mutate({ act: "reopen", id: task.id })}
      >
        <RotateCcw size={14} /> Reopen
      </Button>
    )
  }

  const drop = (cause: DropCause) =>
    act.mutate(
      { act: "drop", id: task.id, cause, why: why.trim() || undefined },
      {
        onSuccess: () => {
          setOpen(false)
          setWhy("")
        },
      },
    )

  return (
    <>
      <Button
        size="sm"
        disabled={act.isPending}
        onClick={() => act.mutate({ act: "complete", id: task.id })}
      >
        <Check size={14} /> Complete
      </Button>
      <div className="relative mr-1">
        <Button variant="ghost" size="sm" onClick={() => setOpen((v) => !v)}>
          Drop <ChevronDown size={13} />
        </Button>
        {open && (
          <>
            <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
            <div className="absolute left-0 z-20 mt-1 w-72 space-y-2 rounded-xl border border-slate-200 bg-surface p-3 shadow-lg">
              <p className="text-xs text-slate-500">
                Let it go — it stays, so you can tell later that you decided.
              </p>
              <Textarea
                value={why}
                onChange={(e) => setWhy(e.target.value)}
                placeholder="Why (optional)"
                rows={2}
                autoFocus
              />
              <div className="flex flex-col gap-1.5">
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={act.isPending}
                  onClick={() => drop("abandoned")}
                >
                  Not doing it
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={act.isPending}
                  onClick={() => drop("voided")}
                >
                  No longer applies
                </Button>
              </div>
            </div>
          </>
        )}
      </div>
    </>
  )
}

const SAID: Record<EndingCause, string> = {
  discharged: "Completed",
  abandoned: "Dropped — not doing it",
  voided: "Dropped — no longer applies",
}

/**
 * The ending, said once, under the name — and a way to the act that ended it,
 * which is where a later judgement of the ending belongs (`domain.md`: valence is
 * a moment about the intention, recorded later). Nothing while the task is open.
 */
export function TaskEndingLine() {
  const { row } = useFields(["ending", "ended_at", "ended_by"])
  const ending = row.ending as EndingCause | null
  if (!ending) return null
  const at = row.ended_at as Instant | null
  const by = row.ended_by as string | null
  const to = by ? routeFor("moment", by) : undefined
  const Icon = ending === "discharged" ? CircleCheck : CircleX
  const label = (
    <>
      {SAID[ending]}
      {at && <> · {formatDay(at)}</>}
    </>
  )
  return (
    <p
      className={`flex items-center gap-1.5 text-sm ${
        ending === "discharged" ? "text-emerald-700" : "text-slate-500"
      }`}
    >
      <Icon size={15} className="shrink-0" />
      {to ? (
        <Link to={to} className="hover:underline">
          {label}
        </Link>
      ) : (
        label
      )}
    </p>
  )
}
