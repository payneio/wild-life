import { Record, RecordSection } from "@/components/record/Record"
import { OutcomeDetail as OutcomeVerdict } from "@/components/detail/planning"
import { recordFields } from "@/components/record/typed"
import { OutcomeEvaluations } from "@/components/OutcomeEvaluations"
import { OutcomeServedBy } from "@/components/OutcomeServedBy"
import { OutcomeTasks } from "@/components/OutcomeTasks"
import { OUTCOME_KIND, OUTCOME_STATUS } from "@/services/api/enums"
import { REGISTRY } from "@/services/api/registry"
import type { Entity, Outcome } from "@/services/api/types"

const F = recordFields<Outcome>()

export function OutcomeRecord({
  entity,
  onClose,
}: {
  entity: Entity
  onClose: () => void
}) {
  const outcome = entity as Outcome
  return (
    <Record def={REGISTRY.outcome} entity={entity} onClose={onClose}>
      <RecordSection>
        {/* The statement *is* the name. "Triglycerides under 100 mg/dL" was
            previously typed once here and again into `target_state`. */}
        <F.Title field="statement" placeholder="What must be true" />
      </RecordSection>

      <OutcomeVerdict entity={entity} />

      <RecordSection>
        <F.Select field="kind" label="Kind" options={OUTCOME_KIND} />
        <F.Select field="status" label="Status" options={OUTCOME_STATUS} />
        <F.Textarea field="description" label="Description" minRows={2} />
      </RecordSection>

      {/* Each kind asks for exactly its own fields — a standard has no deadline
          to miss, so only a target is asked for a baseline and a date. */}
      <RecordSection title="Measurement">
        <F.Ref field="metric_id" label="Metric" lookup="metric" />
        <F.Number field="target_min" label="At least" />
        <F.Number field="target_max" label="At most" />
        {outcome.kind === "target" && <F.Number field="baseline" label="Baseline" />}
        {/* Both ends, and only for a target: a standard is judged today and
            again next month, so neither bound means anything to it. */}
        {outcome.kind === "target" && <F.Date field="not_before" label="Not before" />}
        {outcome.kind === "target" && <F.Date field="by_when" label="By when" />}
        {/* When the claim became true. No longer gated by kind: an outcome being
            satisfied is a resolution worth dating whichever kind it is. */}
        <F.DateTime field="satisfied_at" label="Satisfied at" />
      </RecordSection>

      <RecordSection title="Belongs to">
        <F.Root label="Belongs to" required />
      </RecordSection>
    
      {/* What is left before it. No progress bar: finishing every contributing
          task does not make the claim true. */}
      <RecordSection title="What serves this" columns={false}>
        <OutcomeServedBy />
        <OutcomeTasks outcomeId={entity.id} />
      </RecordSection>

      <RecordSection title="Judgements" columns={false}>
        <OutcomeEvaluations outcomeId={entity.id} />
      </RecordSection>

      {/* A target is discharged once; a standard cannot be, and accumulates
          evaluations instead. This says why a claim stopped being live. */}
      <RecordSection title="Ending">
        <F.Text field="ending_cause" label="Cause" placeholder="open" />
        <F.Textarea field="ending_note" label="Why" />
      </RecordSection>

    </Record>
  )
}
