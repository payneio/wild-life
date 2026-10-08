import { useState } from "react"
import { Link } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { ArrowDownRight, ArrowRight, ArrowUpRight, Pencil, Plus, Trash2 } from "lucide-react"
import { useFields } from "@/components/record/context"
import { Sheet } from "@/components/Sheet"
import { TrendChart } from "@/components/TrendChart"
import { Button, Input, Select, Textarea } from "@/components/ui/primitives"
import { apiClient } from "@/services/api/client"
import { metricEntries, metrics, useMetricSeries, useOutcomeEvaluation } from "@/services/api/hooks"
import { routeFor } from "@/services/api/routes"
import { formatBand, formatInstant } from "@/lib/format"
import {
  agoLabel,
  instantToLocalInput,
  localInputToInstant,
  nowInstant,
  type Instant,
} from "@/lib/date"
import { showActionToast } from "@/lib/toast"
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
 * here.
 */
export function OutcomeTargets({ outcome }: { outcome: Outcome }) {
  // Registers the field for the coverage check; the list itself is read from
  // the row so an edit elsewhere shows here.
  const { row } = useFields(["targets"])
  const targets = (row.targets as Target[] | undefined) ?? []
  const { data: ev } = useOutcomeEvaluation(outcome.id)
  const [adding, setAdding] = useState(false)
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
        <TargetForm outcome={outcome} onDone={() => setAdding(false)} />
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
}: {
  outcome: Outcome
  target: Target
  ev: TargetEval | undefined
  single: boolean
}) {
  const qc = useQueryClient()
  const metric = metrics.useGet(target.metric_id).data as Metric | undefined
  const series = useMetricSeries(target.metric_id).data ?? []
  const [open, setOpen] = useState<"record" | "edit" | null>(null)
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
        {band && (
          <span className="text-xs text-slate-500">
            {band}
            {metric?.unit ? ` ${metric.unit}` : ""}
          </span>
        )}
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
            title="Change"
            onClick={() => setOpen("edit")}
            className="rounded p-1 text-slate-400 hover:text-slate-700"
          >
            <Pencil size={13} />
          </button>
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
        />
      )}
      <Sheet open={open === "record"} title={metric ? `Record ${metric.name}` : "Record"} onClose={() => setOpen(null)}>
        {metric && <ReadingSheet metric={metric} target={target} onDone={() => setOpen(null)} />}
      </Sheet>
      <Sheet open={open === "edit"} title="Change this measure" onClose={() => setOpen(null)}>
        <TargetForm outcome={outcome} target={target} onDone={() => setOpen(null)} />
      </Sheet>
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

/** Choose a metric and the band it must be in; add or change a target. */
function TargetForm({
  outcome,
  target,
  onDone,
}: {
  outcome: Outcome
  target?: Target
  onDone: () => void
}) {
  const qc = useQueryClient()
  const all = (metrics.useList().data ?? []) as Metric[]
  const [metricId, setMetricId] = useState(target?.metric_id ?? "")
  const [lo, setLo] = useState(target?.target_min?.toString() ?? "")
  const [hi, setHi] = useState(target?.target_max?.toString() ?? "")
  const [base, setBase] = useState(target?.baseline?.toString() ?? "")
  const num = (v: string) => (v.trim() === "" ? null : Number(v))
  const save = async () => {
    if (!metricId) return
    const body = {
      metric_id: metricId,
      target_min: num(lo),
      target_max: num(hi),
      baseline: outcome.kind === "target" ? num(base) : null,
    }
    if (target) await apiClient.patch(`/outcomes/${outcome.id}/targets/${target.id}`, body)
    else await apiClient.post(`/outcomes/${outcome.id}/targets`, body)
    void qc.invalidateQueries({ queryKey: ["outcomes"] })
    onDone()
  }
  return (
    <>
      <p className="text-xs text-slate-500">
        A metric and the band it must stay in. For something no instrument reads, a rating
        you record yourself (1–10, say) is a metric too.
      </p>
      <Select value={metricId} onChange={(e) => setMetricId(e.target.value)} aria-label="Metric">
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
      <div className="grid grid-cols-2 gap-2">
        <Input type="number" inputMode="decimal" value={lo} onChange={(e) => setLo(e.target.value)} placeholder="At least" />
        <Input type="number" inputMode="decimal" value={hi} onChange={(e) => setHi(e.target.value)} placeholder="At most" />
      </div>
      {outcome.kind === "target" && (
        <Input type="number" inputMode="decimal" value={base} onChange={(e) => setBase(e.target.value)} placeholder="Started at (baseline)" />
      )}
      <Button disabled={!metricId} onClick={save}>
        {target ? "Save" : "Add"}
      </Button>
    </>
  )
}

/** A reading, now unless you say otherwise, with a word about it if you like. */
function ReadingSheet({
  metric,
  target,
  onDone,
}: {
  metric: Metric
  target: Target
  onDone: () => void
}) {
  const create = metricEntries.useCreate()
  const remove = metricEntries.useRemove()
  const qc = useQueryClient()
  const [value, setValue] = useState("")
  const [when, setWhen] = useState(instantToLocalInput(nowInstant()))
  const [note, setNote] = useState("")
  const save = () => {
    const n = Number(value)
    if (value.trim() === "" || Number.isNaN(n)) return
    create.mutate(
      {
        metric_id: metric.id,
        value: n,
        recorded_at: localInputToInstant(when) ?? nowInstant(),
        context: note.trim() || null,
      },
      {
        onSuccess: (entry) => {
          setValue("")
          setNote("")
          onDone()
          // The verdict reads the metric; refresh it now rather than waiting on
          // the stream — a 1 where a 2 was left "out of range" saying "out of
          // range", and the page looked as if nothing had happened.
          void qc.invalidateQueries({ queryKey: ["outcomes"] })
          const band = formatBand(target.target_min, target.target_max)
          showActionToast(`Recorded ${n}${band ? ` — needs ${band}` : ""}`, {
            label: "Undo",
            onClick: () => remove.mutate(entry.id),
          })
        },
      },
    )
  }
  return (
    <>
      {metric.scale && <p className="text-xs text-slate-500">{metric.scale}</p>}
      <div className="flex items-center gap-2">
        <Input
          type="number"
          inputMode="decimal"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && save()}
          placeholder="Value"
          className="w-32"
        />
        {metric.unit && <span className="text-sm text-slate-500">{metric.unit}</span>}
      </div>
      <Input
        type="datetime-local"
        value={when}
        max={instantToLocalInput(nowInstant())}
        onChange={(e) => setWhen(e.target.value)}
      />
      <Textarea value={note} onChange={(e) => setNote(e.target.value)} placeholder="Note (optional)" rows={2} />
      <Button disabled={create.isPending || value.trim() === ""} onClick={save}>
        Record
      </Button>
    </>
  )
}
