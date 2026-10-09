import { useState } from "react"
import { Check } from "lucide-react"
import { Fact, Facts, MoreActs } from "@/components/acts"
import { OutcomeCourses } from "@/components/OutcomeCourses"
import { OutcomeServedBy } from "@/components/OutcomeServedBy"
import { OutcomeTargets } from "@/components/OutcomeTargets"
import { OutcomeTasks } from "@/components/OutcomeTasks"
import { InHeader, Record, RecordSection } from "@/components/record/Record"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { Sheet } from "@/components/Sheet"
import { Button } from "@/components/ui/primitives"
import { dayLabel, isPast, nowInstant, type CalendarDay } from "@/lib/date"
import { OUTCOME_KIND, OUTCOME_STATUS } from "@/services/api/enums"
import { useOutcomeEvaluation } from "@/services/api/hooks"
import { REGISTRY } from "@/services/api/registry"
import type { Entity, Outcome } from "@/services/api/types"

const F = recordFields<Outcome>()

type Act = "dates" | "kind" | "status" | "move" | "end"

/**
 * An outcome: something that must be true, and whether it is.
 *
 * Its truth has one writer — its targets' readings — and it is met only when
 * every target is (`api/docs/domain.md` → Outcome). The page leads with the
 * name and what it means, then the measures, each with its own verdict, trend
 * and Record. What serves it follows, then the Log. Window, kind, status, home
 * and ending are set rarely and sit behind "⋯", as on a task or an effort.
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
          <OutcomeTargets outcome={entity as Outcome} />
        </>
      }
    >
      {/* What is left before it. No progress bar: finishing every contributing
          task does not make it true. */}
      <RecordSection title="What serves this" columns={false}>
        <OutcomeServedBy />
        <OutcomeCourses outcomeId={entity.id} />
        <OutcomeTasks outcomeId={entity.id} />
      </RecordSection>
    </Record>
  )
}

function OutcomeActs({ outcome }: { outcome: Outcome }) {
  const [open, setOpen] = useState<Act | null>(null)
  const close = () => setOpen(null)
  const go = (a: Act) => () => setOpen(a)
  const { row, save } = useFields(["kind", "status", "by_when", "not_before", "satisfied_at"])
  const ev = useOutcomeEvaluation(outcome.id).data
  const target = row.kind === "target"
  const byWhen = row.by_when as CalendarDay | null
  const notBefore = row.not_before as CalendarDay | null
  // A milestone: a target-kind with nothing measuring it, made true by marking.
  const milestone = target && outcome.targets.length === 0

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
            <Fact key="inert" tone="warn">
              Nothing measures it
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

      {milestone && !row.satisfied_at && (
        <Button size="sm" onClick={() => save({ satisfied_at: nowInstant() })}>
          <Check size={14} /> Mark achieved
        </Button>
      )}
      <InHeader>
        <MoreActs
          items={[
            ["Dates", go("dates")],
            ["Kind", go("kind")],
            ["Status", go("status")],
            ["Move to…", go("move")],
            ["End", go("end")],
          ]}
        />
      </InHeader>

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
