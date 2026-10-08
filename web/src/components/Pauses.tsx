import { useState } from "react"
import { X } from "lucide-react"
import { useFields } from "@/components/record/context"
import { Button, Input } from "@/components/ui/primitives"
import { dayLabel, today, type CalendarDay } from "@/lib/date"
import { pauses, useResumePause } from "@/services/api/hooks"
import type { Pause } from "@/services/api/types"

type Scope = "effort" | "protocol" | "routine"

/**
 * Pausing one thing — an effort, a protocol or a routine — and its history.
 *
 * A pause is a dated span, not a switch (`api/docs/domain.md` → Effort): from
 * a day, until a day or until you resume. So pausing now leaves the weeks
 * before it as they were, and a year later the span — with its reason — still
 * says that a silence was a decision (S9). Resuming ends it yesterday, so today
 * expects what it would have; a pause lifted the day it began paused nothing
 * and is removed.
 */
export function Pauses({
  scope,
  id,
  folded = true,
}: {
  scope: Scope
  id: string
  /** Start behind a "Pause…" button — where pausing is a rare act on a page
   *  about something else. A sheet already opened for it starts unfolded. */
  folded?: boolean
}) {
  // The scope's own `paused_since` is this, read back — owned here.
  useFields(["paused_since"])
  const key = `${scope}_id` as const
  const list = (pauses.useList({ [`${key}__eq`]: id, sort: "-starts_on" }).data ?? []) as Pause[]
  const create = pauses.useCreate()
  const remove = pauses.useRemove()
  const resume = useResumePause()
  const [from, setFrom] = useState<string>(today())
  const [until, setUntil] = useState<string>("")
  const [reason, setReason] = useState("")
  const [composing, setComposing] = useState(!folded)
  const t = today()
  const current = list.find((p) => p.starts_on <= t && (p.ends_on == null || p.ends_on >= t))
  const past = list.filter((p) => p !== current)

  return (
    <div className="space-y-3">
      {current ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
          <span>
            Paused since {dayLabel(current.starts_on as CalendarDay)}
            {current.ends_on && `, until ${dayLabel(current.ends_on as CalendarDay)}`}
            {current.reason && ` — ${current.reason}`}
          </span>
          <Button size="sm" onClick={() => resume.mutate(current.id)} disabled={resume.isPending}>
            Resume today
          </Button>
        </div>
      ) : !composing ? (
        <Button variant="secondary" size="sm" onClick={() => setComposing(true)}>
          Pause…
        </Button>
      ) : (
        <div className="space-y-2">
          <Input
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Why — travelling, a flare, waiting on a result"
          />
          <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
            <label className="flex items-center gap-1.5">
              From
              <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="w-auto" />
            </label>
            <label className="flex items-center gap-1.5">
              Until
              <Input type="date" value={until} onChange={(e) => setUntil(e.target.value)} className="w-auto" />
            </label>
          </div>
          <Button
            disabled={create.isPending || !from}
            onClick={() =>
              create.mutate(
                {
                  [key]: id,
                  starts_on: from,
                  ends_on: until || null,
                  reason: reason.trim() || null,
                },
                {
                  onSuccess: () => {
                    setReason("")
                    setComposing(!folded)
                  },
                },
              )
            }
          >
            Pause
          </Button>
        </div>
      )}
      {past.length > 0 && (
        <ul className="space-y-1 text-xs text-slate-500">
          {past.map((p) => (
            <li key={p.id} className="group flex items-center gap-1.5">
              <span className="min-w-0 flex-1">
                {p.starts_on > t ? "Will pause " : "Paused "}
                {dayLabel(p.starts_on as CalendarDay)}
                {p.ends_on ? ` – ${dayLabel(p.ends_on as CalendarDay)}` : " onward"}
                {p.reason && ` · ${p.reason}`}
              </span>
              {/* Removing a past pause rewrites what those days expected —
                  for a pause entered by mistake, not one you regret. */}
              <button
                type="button"
                title="Remove this pause"
                onClick={() => remove.mutate(p.id)}
                className="shrink-0 rounded p-0.5 text-slate-300 hover:text-red-600"
              >
                <X size={12} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
