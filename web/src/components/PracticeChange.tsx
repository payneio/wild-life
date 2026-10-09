import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { Fact } from "@/components/acts"
import { useFields } from "@/components/record/context"
import { Sheet } from "@/components/Sheet"
import { Button, Input } from "@/components/ui/primitives"
import { dayLabel, today, type CalendarDay } from "@/lib/date"
import { SLOTS, WEEKDAYS } from "@/lib/slots"
import { cn } from "@/lib/utils"
import { routines, useRevisePractice } from "@/services/api/hooks"
import type { Routine } from "@/services/api/types"

/**
 * A practice's place in its succession: what it changed from, and what it
 * changed to. Each version is its own record — judged by what it asked while
 * it was in force (S29) — so the chain is links, not history inside one row.
 */
export function Lineage({ routine }: { routine: Routine }) {
  const { row } = useFields(["replaces_id"])
  const before = row.replaces_id as string | null
  const after = (routines.useList({ replaces_id__eq: routine.id, limit: "1" }).data ?? [])[0]
  return (
    <>
      {before && (
        <Fact>
          Changed {routine.start_date ? `on ${dayLabel(routine.start_date as CalendarDay)}` : ""} from{" "}
          <Link className="underline" to={`/routines/${before}`}>
            the earlier version
          </Link>
        </Fact>
      )}
      {after && (
        <Fact tone="warn">
          Changed {after.start_date ? `on ${dayLabel(after.start_date as CalendarDay)}` : ""} —{" "}
          <Link className="underline" to={`/routines/${after.id}`}>
            see the current version
          </Link>
        </Fact>
      )}
    </>
  )
}

/**
 * Change what a practice asks, from a day (`api/docs/domain.md` → Practice).
 *
 * The practice ends the day before; a successor starts that day with the
 * change and names what it replaces. Adherence before the change is judged
 * against what was asked then, and a dose change inside a course restarts its
 * clock (S53). Fixing a typo is not this — that is an ordinary edit.
 */
export function ChangeSheet({
  routine,
  open,
  onClose,
  follow = true,
}: {
  routine: Routine
  open: boolean
  onClose: () => void
  /** Open the new version once made — off inside a step list, which shows it. */
  follow?: boolean
}) {
  const navigate = useNavigate()
  const revise = useRevisePractice()
  const [from, setFrom] = useState<string>(today())
  const [amount, setAmount] = useState(routine.amount != null ? String(routine.amount) : "")
  const [unit, setUnit] = useState(routine.unit ?? "")
  const [timing, setTiming] = useState<string[]>(routine.timing ?? [])
  const [days, setDays] = useState<string[]>(routine.days_of_week ?? [])
  const dose = routine.kind === "dose"
  const calendar =
    routine.since_last_min_days == null &&
    routine.since_last_max_days == null &&
    routine.from_start_days == null

  const changes: Record<string, unknown> = {}
  if (dose && amount !== (routine.amount != null ? String(routine.amount) : ""))
    changes.amount = amount.trim() === "" ? null : Number(amount)
  if (dose && unit !== (routine.unit ?? "")) changes.unit = unit || null
  if (calendar && timing.join() !== (routine.timing ?? []).join()) changes.timing = timing
  if (calendar && days.join() !== (routine.days_of_week ?? []).join()) changes.days_of_week = days
  const changed = Object.keys(changes).length > 0

  const submit = () =>
    revise.mutate(
      { id: routine.id, from_date: from, changes },
      {
        onSuccess: (next) => {
          onClose()
          if (follow) navigate(`/routines/${next.id}`)
        },
      },
    )

  return (
    <Sheet open={open} title="Change from a day" onClose={onClose}>
      <p className="text-xs text-slate-500">
        What this asked until then stays as it was; from the day you pick, the new version applies.
        To fix a mistake instead, edit the field.
      </p>
      <label className="flex items-center gap-2 text-sm text-slate-600">
        From
        <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="w-auto" />
      </label>
      {dose && (
        <div className="flex gap-2">
          <Input
            type="number"
            inputMode="decimal"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="Amount"
            className="w-28"
            aria-label="Amount"
          />
          <Input value={unit} onChange={(e) => setUnit(e.target.value)} placeholder="mg" className="w-24" aria-label="Unit" />
        </div>
      )}
      {calendar && (
        <>
          <Chips label="Times of day" options={SLOTS} value={timing} onChange={setTiming} />
          <Chips label="Days (none = every day)" options={WEEKDAYS} value={days} onChange={setDays} />
        </>
      )}
      <Button disabled={!changed || !from || revise.isPending} onClick={submit}>
        Change from {from ? dayLabel(from as CalendarDay) : "…"}
      </Button>
    </Sheet>
  )
}

function Chips({
  label,
  options,
  value,
  onChange,
}: {
  label: string
  options: readonly string[]
  value: string[]
  onChange: (v: string[]) => void
}) {
  return (
    <div>
      <div className="mb-1 text-xs text-slate-500">{label}</div>
      <div className="flex flex-wrap gap-1">
        {options.map((o) => {
          const on = value.includes(o)
          return (
            <button
              key={o}
              type="button"
              aria-pressed={on}
              onClick={() => onChange(on ? value.filter((v) => v !== o) : [...value, o])}
              className={cn(
                "rounded-full px-2 py-0.5 text-xs",
                on ? "bg-indigo-600 text-on-accent" : "bg-slate-100 text-slate-600 hover:bg-slate-200",
              )}
            >
              {o}
            </button>
          )
        })}
      </div>
    </div>
  )
}
