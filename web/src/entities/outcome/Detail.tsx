import { useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { Check, Gauge, Plus } from "lucide-react"
import { Fact, Facts, MoreActs } from "@/components/acts"
import { OutcomeDetail as OutcomeVerdict } from "@/components/detail/planning"
import { OutcomeServedBy } from "@/components/OutcomeServedBy"
import { OutcomeTasks } from "@/components/OutcomeTasks"
import { InHeader, Record, RecordSection } from "@/components/record/Record"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { Sheet } from "@/components/Sheet"
import { Button, Input, Textarea } from "@/components/ui/primitives"
import { dayLabel, instantToLocalInput, isPast, localInputToInstant, nowInstant, type CalendarDay } from "@/lib/date"
import { OUTCOME_KIND, OUTCOME_STATUS } from "@/services/api/enums"
import { metricEntries, metrics, useOutcomeEvaluation } from "@/services/api/hooks"
import { REGISTRY } from "@/services/api/registry"
import { showActionToast } from "@/lib/toast"
import type { Entity, Metric, Outcome } from "@/services/api/types"

const F = recordFields<Outcome>()

type Act = "reading" | "measure" | "dates" | "kind" | "status" | "move" | "end"

/**
 * An outcome: something that must be true, and whether it is.
 *
 * Its truth has one writer — its metric. The page leads with the verdict and
 * the readings behind it, and the act that keeps it current: record a reading
 * (or, with no metric, choose one — a self-rating counts, which is how a
 * judgement becomes a reading). What serves it follows, then the Log. What it
 * is measured by, its window, kind, home and ending are set rarely and sit
 * behind "⋯", the same as on a task or an effort.
 */
export function OutcomeRecord({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  return (
    <Record
      def={REGISTRY.outcome}
      entity={entity}
      onClose={onClose}
      tabs={false}
      head={
        <>
          <RecordSection>
            {/* The statement *is* the name. */}
            <F.Title field="statement" placeholder="What must be true" />
          </RecordSection>
          {/* Under the name, because it says what the name means. */}
          <RecordSection>
            <F.Textarea field="description" label="Description" minRows={2} />
          </RecordSection>
          <OutcomeActs outcome={entity as Outcome} />
          <OutcomeVerdict entity={entity} />
        </>
      }
    >
      {/* What is left before it. No progress bar: finishing every contributing
          task does not make it true. */}
      <RecordSection title="What serves this" columns={false}>
        <OutcomeServedBy />
        <OutcomeTasks outcomeId={entity.id} />
      </RecordSection>
    </Record>
  )
}

function OutcomeActs({ outcome }: { outcome: Outcome }) {
  const [open, setOpen] = useState<Act | null>(null)
  const close = () => setOpen(null)
  const go = (a: Act) => () => setOpen(a)
  const { row, save } = useFields([
    "kind",
    "status",
    "metric_id",
    "by_when",
    "not_before",
    "satisfied_at",
  ])
  const metric = metrics.useGet((row.metric_id as string | null) ?? undefined).data as
    | Metric
    | undefined
  const ev = useOutcomeEvaluation(outcome.id).data
  const target = row.kind === "target"
  const byWhen = row.by_when as CalendarDay | null
  const notBefore = row.not_before as CalendarDay | null
  // A derived metric is computed; there is nothing to type.
  const recordable = !!metric && metric.source !== "derived"

  return (
    <div className="space-y-3">
      <Facts>
        {[
          row.status !== "active" && (
            <Fact key="status" onOpen={go("status")}>
              {String(row.status)}
            </Fact>
          ),
          <Fact key="kind" onOpen={go("kind")}>
            {target ? "target — done once true" : "standard — kept indefinitely"}
          </Fact>,
          ev?.inert && (
            <Fact key="inert" tone="warn" onOpen={go("measure")}>
              No metric — nothing measures it
            </Fact>
          ),
          target && notBefore && (
            <Fact key="nb" onOpen={go("dates")}>
              From {dayLabel(notBefore)}
            </Fact>
          ),
          target && byWhen && (
            <Fact
              key="by"
              tone={isPast(byWhen) && !row.satisfied_at ? "late" : "plain"}
              onOpen={go("dates")}
            >
              By {dayLabel(byWhen)}
            </Fact>
          ),
          !!row.satisfied_at && (
            <Fact key="sat" tone="accent" onOpen={go("dates")}>
              Achieved {dayLabel(String(row.satisfied_at).slice(0, 10) as CalendarDay)}
            </Fact>
          ),
        ]}
      </Facts>

      <div className="flex flex-wrap items-center gap-1.5">
        {recordable ? (
          <Button size="sm" onClick={go("reading")}>
            <Plus size={14} /> Record a reading
          </Button>
        ) : !metric && target ? (
          // A milestone: made true by saying so, once.
          !row.satisfied_at && (
            <Button size="sm" onClick={() => save({ satisfied_at: nowInstant() })}>
              <Check size={14} /> Mark achieved
            </Button>
          )
        ) : (
          !metric && (
            <Button size="sm" variant="secondary" onClick={go("measure")}>
              <Gauge size={14} /> Measure by…
            </Button>
          )
        )}
        <InHeader>
          <MoreActs
            items={[
              ["Measure by…", go("measure")],
              ["Dates", go("dates")],
              ["Kind", go("kind")],
              ["Status", go("status")],
              ["Move to…", go("move")],
              ["End", go("end")],
            ]}
          />
        </InHeader>
      </div>

      <Sheet open={open === "reading"} title={metric ? `Record ${metric.name}` : "Record"} onClose={close}>
        {metric && <ReadingSheet metric={metric} outcome={outcome} onDone={close} />}
      </Sheet>
      <Sheet open={open === "measure"} title="Measure by" onClose={close}>
        <p className="text-xs text-slate-500">
          What decides whether this holds. For something no instrument reads, a rating you
          record yourself (1–10, say) is a metric too.
        </p>
        <F.Ref field="metric_id" label="Metric" lookup="metric" />
        <F.Number field="target_min" label="At least" />
        <F.Number field="target_max" label="At most" />
        {/* Only a target moves from somewhere toward somewhere. */}
        {target && <F.Number field="baseline" label="Baseline" />}
      </Sheet>
      <Sheet open={open === "dates"} title="Dates" onClose={close}>
        {/* Both ends, and only for a target: a standard is judged today and
            again next month, so neither bound means anything to it. */}
        {target && <F.Date field="not_before" label="Not before" />}
        {target && <F.Date field="by_when" label="By when" />}
        {/* When it became true — and stayed true, which is a target's. */}
        <F.DateTime field="satisfied_at" label="Achieved at" />
      </Sheet>
      <Sheet open={open === "kind"} title="Kind" onClose={close}>
        <p className="text-xs text-slate-500">
          A target is done once it is true; a standard is kept, and can stop being true.
        </p>
        <F.Select field="kind" label="Kind" options={OUTCOME_KIND} />
      </Sheet>
      <Sheet open={open === "status"} title="Status" onClose={close}>
        <F.Select field="status" label="Status" options={OUTCOME_STATUS} />
      </Sheet>
      <Sheet open={open === "move"} title="Move to…" onClose={close}>
        <F.Root label="Belongs to" required />
      </Sheet>
      <Sheet open={open === "end"} title="End" onClose={close}>
        {/* Why it stopped being live: done, let go, or no longer applies. */}
        <F.Text field="ending_cause" label="Cause" placeholder="open" />
        <F.Textarea field="ending_note" label="Why" />
      </Sheet>
    </div>
  )
}

/** A reading, now unless you say otherwise, with a word about it if you like. */
function ReadingSheet({
  metric,
  outcome,
  onDone,
}: {
  metric: Metric
  outcome: Outcome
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
          // the stream. Recording a 1 where a 2 was left "Breached" saying
          // "Breached" and the page looked as if nothing had happened.
          void qc.invalidateQueries({ queryKey: ["outcomes"] })
          const band = [
            outcome.target_min != null ? `at least ${outcome.target_min}` : null,
            outcome.target_max != null ? `at most ${outcome.target_max}` : null,
          ]
            .filter(Boolean)
            .join(", ")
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
