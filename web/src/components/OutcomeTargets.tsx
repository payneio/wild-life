import { useState } from "react"
import { Link } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { ArrowDownRight, ArrowRight, ArrowUpRight, Plus, Trash2 } from "lucide-react"
import { useFields } from "@/components/record/context"
import { Sheet } from "@/components/Sheet"
import { RecordSheet } from "@/components/RecordSheet"
import { TrendChart } from "@/components/TrendChart"
import { Button, Input, Select } from "@/components/ui/primitives"
import { apiClient } from "@/services/api/client"
import {
  metrics,
  useMetricSeries,
  useOutcomeCourses,
  useOutcomeEvaluation,
} from "@/services/api/hooks"
import { routeFor } from "@/services/api/routes"
import { formatBand, formatInstant } from "@/lib/format"
import {
  agoLabel,
  dayOf,
  type Instant,
} from "@/lib/date"
import { cn } from "@/lib/utils"
import type { components } from "@/services/api/schema.gen"
import type { Metric, Outcome } from "@/services/api/types"

type Target = components["schemas"]["OutcomeTargetRead"]
type TargetEval = components["schemas"]["TargetEvaluation"]

/** What each verdict says, in words, and its tone. */
const STATE: Record<string, [string, string]> = {
  met: ["in range", "text-emerald-700"],
  achieved: ["achieved", "text-emerald-700"],
  on_pace: ["on pace", "text-emerald-700"],
  breached: ["out of range", "text-red-700"],
  behind: ["behind", "text-amber-700"],
  overdue: ["overdue", "text-red-700"],
  stale: ["stale — needs a reading", "text-amber-700"],
  in_progress: ["in progress", "text-slate-500"],
  no_readings: ["no readings yet", "text-slate-400"],
  unmeasured: ["nothing measures it", "text-slate-400"],
}

/**
 * The measures an outcome is judged by, and where each stands.
 *
 * The headline is the worst target's state, naming the ones behind it — met
 * only when every target is, never an average (`api/docs/domain.md` →
 * Outcome). Each target says its own: band, latest reading, direction past the
 * metric's meaningful change, trend; and is recorded, changed or removed from
 * here. Its band is edited in place, from the band; a different metric is a
 * different measure, so it is added rather than swapped in.
 */
export function OutcomeTargets({ outcome }: { outcome: Outcome }) {
  // Registers the field for the coverage check; the list itself is read from
  // the row so an edit elsewhere shows here.
  const { row } = useFields(["targets"])
  const targets = (row.targets as Target[] | undefined) ?? []
  const { data: ev } = useOutcomeEvaluation(outcome.id)
  const [adding, setAdding] = useState(false)
  // A measure just added opens on its band, the one thing it still needs.
  const [fresh, setFresh] = useState<string | null>(null)
  const byTarget = new Map((ev?.targets ?? []).map((t) => [t.target_id, t]))

  return (
    <section className="space-y-3">
      {ev && (
        <p className={cn("text-sm font-medium", (STATE[ev.state] ?? ["", "text-slate-600"])[1])}>
          {headline(ev.state, ev.failing, targets.length)}
        </p>
      )}
      <ul className="space-y-3">
        {targets.map((t) => (
          <TargetCard
            key={t.id}
            outcome={outcome}
            target={t}
            ev={byTarget.get(t.id)}
            single={targets.length === 1}
            fresh={t.id === fresh}
          />
        ))}
      </ul>
      <button
        type="button"
        onClick={() => setAdding(true)}
        className="inline-flex items-center gap-1 rounded-full border border-dashed border-slate-200 px-2.5 py-1 text-xs text-slate-500 hover:border-slate-300 hover:text-slate-700"
      >
        <Plus size={12} /> {targets.length ? "Add a measure" : "Measure it by…"}
      </button>
      <Sheet open={adding} title="Add a measure" onClose={() => setAdding(false)}>
        <AddTarget
          outcome={outcome}
          onDone={(id) => {
            setAdding(false)
            setFresh(id)
          }}
        />
      </Sheet>
    </section>
  )
}

function headline(state: string, failing: string[], count: number): string {
  const word = (STATE[state] ?? [state])[0]
  if (state === "unmeasured") return count ? word : ""
  const cap = word.charAt(0).toUpperCase() + word.slice(1)
  if (failing.length && count > 1) return `${cap}: ${failing.join(", ")}`
  if (count > 1 && (state === "met" || state === "achieved")) return `${cap} — all ${count} measures`
  return cap
}

const DIRECTION: Record<string, [string, typeof ArrowRight, string]> = {
  improving: ["improving", ArrowUpRight, "text-emerald-700"],
  worsening: ["worsening", ArrowDownRight, "text-red-700"],
  no_change: ["no clear change", ArrowRight, "text-slate-500"],
}

function TargetCard({
  outcome,
  target,
  ev,
  single,
  fresh,
}: {
  outcome: Outcome
  target: Target
  ev: TargetEval | undefined
  single: boolean
  fresh: boolean
}) {
  const qc = useQueryClient()
  const metric = metrics.useGet(target.metric_id).data as Metric | undefined
  const series = useMetricSeries(target.metric_id).data ?? []
  // What was tried against the outcome, shaded under its readings (S16).
  const tried = useOutcomeCourses(outcome.id).data ?? []
  const [open, setOpen] = useState<"record" | null>(null)
  const [banding, setBanding] = useState(fresh)
  const band = formatBand(target.target_min, target.target_max)
  const said = ev ? STATE[ev.state] : undefined
  const dir = ev?.direction ? DIRECTION[ev.direction] : undefined
  const recordable = !!metric && metric.source !== "derived"
  const remove = async () => {
    if (!confirm(`Stop judging this outcome by ${metric?.name ?? "this measure"}?`)) return
    await apiClient.delete(`/outcomes/${outcome.id}/targets/${target.id}`)
    void qc.invalidateQueries({ queryKey: ["outcomes"] })
  }

  return (
    <li className="space-y-2 rounded-xl border border-slate-100 bg-surface p-3">
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <Link
          to={routeFor("metric", target.metric_id) ?? "#"}
          className="text-sm font-medium text-slate-800 hover:text-indigo-700"
        >
          {metric?.name ?? "…"}
        </Link>
        <button
          type="button"
          aria-expanded={banding}
          onClick={() => setBanding((v) => !v)}
          className="rounded text-xs text-slate-500 hover:text-slate-800 hover:underline"
        >
          {band ? `${band}${metric?.unit ? ` ${metric.unit}` : ""}` : "set the band"}
        </button>
        {said && <span className={cn("text-xs", said[1])}>{said[0]}</span>}
        {ev?.is_stale && ev.state !== "no_readings" && (
          <span className="text-xs text-amber-700">· stale</span>
        )}
        {dir && <Direction said={dir} />}
        <span className="ml-auto flex items-center gap-0.5">
          {recordable && (
            <Button size="sm" variant={single ? "primary" : "secondary"} onClick={() => setOpen("record")}>
              <Plus size={13} /> Record
            </Button>
          )}
          <button
            type="button"
            title="Remove"
            onClick={remove}
            className="rounded p-1 text-slate-300 hover:text-red-600"
          >
            <Trash2 size={13} />
          </button>
        </span>
      </div>
      {banding && <BandEditor outcome={outcome} target={target} unit={metric?.unit} />}
      {ev?.latest_value != null && (
        <p className="text-xs text-slate-500">
          Last {ev.latest_value}
          {metric?.unit ? ` ${metric.unit}` : ""} · {formatInstant(ev.latest_at)}
          {ev.latest_at && ` (${agoLabel(ev.latest_at as Instant) === "today" ? "today" : `${agoLabel(ev.latest_at as Instant)} ago`})`}
          {ev.progress != null && ` · ${Math.round(ev.progress)}% of the way`}
        </p>
      )}
      {series.length > 0 && (
        <TrendChart
          entries={series}
          min={target.target_min}
          max={target.target_max}
          unit={metric?.unit}
          spans={tried
            .filter((p) => p.start_date)
            .map((p) => ({
              start: p.start_date as string,
              // The day it ended where you are, not the UTC date its instant falls on.
              end: (p.ended_at ? dayOf(p.ended_at) : p.end_date) as string | null,
              label: p.name,
            }))}
        />
      )}
      {/* This measure on its own, with its sitting — the draw, the check-in
          a measurement step reads it through — one tap away. */}
      <RecordSheet
        open={open === "record"}
        onClose={() => setOpen(null)}
        metricId={target.metric_id}
        panelId={ev?.panel_id ?? null}
        needs={band ?? undefined}
      />
    </li>
  )
}

function Direction({ said: [word, Icon, tone] }: { said: [string, typeof ArrowRight, string] }) {
  return (
    <span className={cn("inline-flex items-center gap-0.5 text-xs", tone)}>
      <Icon size={12} /> {word}
    </span>
  )
}

/** The band, each bound saved as you leave it — blank is unbounded. */
function BandEditor({ outcome, target, unit }: { outcome: Outcome; target: Target; unit?: string | null }) {
  const qc = useQueryClient()
  const num = (v: string) => (v.trim() === "" ? null : Number(v))
  const bound = (field: "target_min" | "target_max" | "baseline", placeholder: string) => (
    <label className="flex items-center gap-1.5 text-xs text-slate-500">
      {placeholder}
      <Input
        type="number"
        inputMode="decimal"
        className="w-24"
        defaultValue={target[field] ?? ""}
        onBlur={async (e) => {
          const v = num(e.target.value)
          if (v === target[field] || Number.isNaN(v)) return
          await apiClient.patch(`/outcomes/${outcome.id}/targets/${target.id}`, { [field]: v })
          void qc.invalidateQueries({ queryKey: ["outcomes"] })
        }}
      />
      {unit && <span>{unit}</span>}
    </label>
  )
  return (
    <div className="flex flex-wrap items-center gap-3">
      {bound("target_min", "at least")}
      {bound("target_max", "at most")}
      {outcome.kind === "target" && bound("baseline", "started at")}
    </div>
  )
}

/** Choose the metric, and the measure exists; its band is set on it. */
function AddTarget({ outcome, onDone }: { outcome: Outcome; onDone: (id: string) => void }) {
  const qc = useQueryClient()
  const all = (metrics.useList().data ?? []) as Metric[]
  const add = async (metricId: string) => {
    if (!metricId) return
    const made = await apiClient.post<Target>(`/outcomes/${outcome.id}/targets`, { metric_id: metricId })
    void qc.invalidateQueries({ queryKey: ["outcomes"] })
    onDone(made.id)
  }
  return (
    <>
      <p className="text-xs text-slate-500">
        A metric and the band it must stay in. For something no instrument reads, a rating
        you record yourself (1–10, say) is a metric too.
      </p>
      <Select value="" onChange={(e) => void add(e.target.value)} aria-label="Metric">
        <option value="">Choose a metric…</option>
        {[...all]
          .sort((a, b) => a.name.localeCompare(b.name))
          .map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
              {m.unit ? ` (${m.unit})` : ""}
            </option>
          ))}
      </Select>
    </>
  )
}
