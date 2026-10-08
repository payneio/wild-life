import { useState } from "react"
import { Check, Plus, SkipForward } from "lucide-react"
import { Link } from "react-router-dom"
import { Card } from "@/components/ui/primitives"
import { LogStepModalFor, type StepTarget } from "@/components/LogStepModal"
import { RecordSheet } from "@/components/RecordSheet"
import {
  routineInstances,
  useSkipRoutine,
  useLogStep,
  useRegimen,
} from "@/services/api/hooks"
import { cn } from "@/lib/utils"
import { ymd } from "@/lib/format"
import { dayLabel, isPast } from "@/lib/date"
import { slotRank } from "@/lib/slots"
import type { RegimenEntry } from "@/services/api/types"

// A dose says how much; a panel says how many readings it asks for (S52).
const rowLabel = (e: RegimenEntry): string =>
  e.amount != null
    ? `${e.label} · ${e.amount}${e.unit ? ` ${e.unit}` : ""}`
    : e.panel_size
      ? `${e.label} · ${e.panel_size}`
      : e.label

const rowSub = (e: RegimenEntry): string | undefined => {
  const parts: string[] = []
  if (e.slot) parts.push(`@ ${e.slot}`)
  // A step owed in a window says by when — listed every day it is open.
  if (e.due_by) parts.push(`${isPast(e.due_by) ? "overdue since" : "due by"} ${dayLabel(e.due_by)}`)
  if (e.source_protocol_name) parts.push(e.source_protocol_name)
  return parts.join(" · ") || undefined
}

function CheckRow({
  label,
  sub,
  done,
  to,
  onToggle,
  onLog,
  onSkip,
  skipped,
  toggleTitle,
}: {
  label: string
  sub?: string
  done: boolean
  to: string
  onToggle: () => void
  onLog?: () => void
  onSkip?: () => void
  skipped?: boolean
  /** What the box does, when it is not a tick — a measurement opens its reading. */
  toggleTitle?: string
}) {
  // The checkbox toggles the scheduled completion; the label opens the routine's
  // detail; the trailing "+" opens the full log — a time, an amount for a dose,
  // how it went (see LogStepModal).
  return (
    <div className="group flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 hover:bg-slate-100">
      <button
        onClick={onToggle}
        title={toggleTitle ?? (done ? "Mark not done" : "Mark done")}
        className={cn(
          "flex h-5 w-5 shrink-0 items-center justify-center rounded-md border",
          done ? "border-indigo-600 bg-indigo-600 text-on-accent" : "border-slate-300",
        )}
      >
        {done && <Check size={13} />}
      </button>
      {/* A skip is a decision and reads as one — struck through rather than
          merely unchecked, which is what "not answered yet" looks like. */}
      {onSkip && !done && (
        <button
          onClick={onSkip}
          title={skipped ? "Skipped — click to change the reason" : "Skip, with a reason"}
          className={cn(
            "shrink-0 rounded p-0.5 transition",
            skipped
              ? "text-amber-600"
              : // Visible by default; hidden until hover only where hover exists.
                // The reverse — `opacity-0 group-hover:opacity-100` — never
                // resolves on a phone, and S26 names a phone: the control was
                // present, tappable and permanently invisible. `Log.tsx` had the
                // right form of this already.
                "text-slate-300 opacity-100 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover:opacity-100 hover:text-amber-600",
          )}
        >
          <SkipForward size={13} />
        </button>
      )}
      <Link
        to={to}
        className={cn(
          "min-w-0 flex-1 text-sm",
          done ? "text-slate-400 line-through" : "text-slate-700",
        )}
      >
        {label}
        {sub && <span className="ml-1.5 text-xs text-slate-400">{sub}</span>}
      </Link>
      {onLog && (
        <button
          onClick={onLog}
          title="Log with a time, amount or note"
          // The only control that records a dose other than the prescribed one.
          // Hover-gated, it did not exist on the device S26 is written for.
          className="shrink-0 rounded-md p-1 text-slate-400 opacity-100 transition hover:bg-slate-200 hover:text-slate-700 focus:opacity-100 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover:opacity-100"
        >
          <Plus size={14} />
        </button>
      )}
    </div>
  )
}

export function TodayRhythms() {
  const d = ymd()
  const regimenQ = useRegimen(d)
  // Skips are read alongside completions: a skipped step must look different
  // from one you have not answered yet, or the decision is invisible the moment
  // after you make it.
  const skipQ = routineInstances.useList({
    scheduled_date__eq: d,
    status__eq: "skipped",
    ad_hoc__eq: "false",
    limit: "300",
  })
  const instQ = routineInstances.useList({
    scheduled_date__eq: d,
    status__eq: "done",
    ad_hoc__eq: "false", // only scheduled check-offs flip the checkbox
    limit: "300",
  })
  const logStep = useLogStep()
  const removeInstance = routineInstances.useRemove()
  const skip = useSkipRoutine()
  const [logTarget, setLogTarget] = useState<StepTarget | null>(null)
  const [reading, setReading] = useState<RegimenEntry | null>(null)

  // The server derives what's due today (cadence + protocol/med liveness), so
  // there's nothing to filter here — just render and toggle.
  // The check-off behind each ticked box, so un-ticking deletes exactly it.
  const doneByKey = new Map((instQ.data ?? []).map((x) => [`${x.routine_id}:${x.slot}`, x.id]))
  const skippedByKey = new Set((skipQ.data ?? []).map((x) => `${x.routine_id}:${x.slot}`))
  const entries = [...(regimenQ.data ?? [])].sort((a, b) => slotRank(a.slot) - slotRank(b.slot))
  if (entries.length === 0) return null

  // Ticking logs the step now, through the same endpoint as the dialog; the box
  // shows checked once it lands, so a second tap un-ticks rather than logging
  // twice. Un-ticking deletes the check-off it created.
  const toggle = (e: RegimenEntry) => {
    const existing = doneByKey.get(`${e.routine_id}:${e.slot}`)
    if (existing) removeInstance.mutate(existing)
    else logStep.mutate({ routine_id: e.routine_id, slot: e.slot, scheduled_date: d })
  }

  const openLog = (e: RegimenEntry) => {
    setLogTarget({
      medicationId: e.medication_id,
      routineId: e.routine_id,
      label: e.label,
      defaultAmount: e.amount,
      defaultUnit: e.unit,
      defaultSlot: e.slot,
    })
  }

  // A measurement step is met by its reading, never by a tick (the API refuses
  // one), so its box opens the reading — the panel's sitting or the metric's
  // value — and shows done once a reading today exists.
  const measured = (e: RegimenEntry) => e.measured_at != null
  const isDone = (e: RegimenEntry) =>
    e.kind === "measurement" ? measured(e) : doneByKey.has(`${e.routine_id}:${e.slot}`)
  const linkFor = (e: RegimenEntry) =>
    e.medication_id
      ? `/medications/${e.medication_id}`
      : e.metric_group_id
        ? `/panels/${e.metric_group_id}`
        : e.metric_id
          ? `/metrics/${e.metric_id}`
          : `/routines/${e.routine_id}`

  const section = (title: string, items: RegimenEntry[]) =>
    items.length > 0 ? (
      <div className="mb-3 last:mb-0">
        <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
          {title}
        </div>
        {items.map((e) => (
          <CheckRow
            key={`${e.routine_id}:${e.slot}`}
            label={rowLabel(e)}
            sub={rowSub(e)}
            done={isDone(e)}
            to={linkFor(e)}
            onToggle={() => (e.kind === "measurement" ? setReading(e) : toggle(e))}
            toggleTitle={e.kind === "measurement" ? (measured(e) ? "Record again" : "Record") : undefined}
            onLog={e.kind === "measurement" ? undefined : () => openLog(e)}
            skipped={skippedByKey.has(`${e.routine_id}:${e.slot}`)}
            onSkip={() => {
              const reason = window.prompt(`Skipping ${e.label} — why?`)
              if (reason === null) return
              skip.mutate({
                id: e.routine_id,
                on: d,
                slot: e.slot,
                reason: reason || undefined,
              })
            }}
          />
        ))}
      </div>
    ) : null

  const meds = entries.filter((e) => e.kind === "medication" || e.kind === "supplement")
  const rest = entries.filter((e) => e.kind === "activity" || e.kind === "routine")
  const readings = entries.filter((e) => e.kind === "measurement")

  return (
    <Card className="p-4">
      <div className="mb-2 text-sm font-semibold text-slate-700">Today's rhythms</div>
      {section("Medications", meds)}
      {section("Routines", rest)}
      {section("Measurements", readings)}
      <LogStepModalFor target={logTarget} onClose={() => setLogTarget(null)} />
      <RecordSheet
        open={reading != null}
        onClose={() => setReading(null)}
        metricId={reading?.metric_id}
        panelId={reading?.metric_group_id}
      />
    </Card>
  )
}
