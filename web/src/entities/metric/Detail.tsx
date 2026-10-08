import { useQuery } from "@tanstack/react-query"
import { EntityRef } from "@/components/graph/EntityRef"
import { Record, RecordSection } from "@/components/record/Record"
import { apiClient } from "@/services/api/client"
import { MetricExtra } from "@/components/detailExtras"
import { MetricSourceField } from "@/entities/metric/SourceField"
import { recordFields } from "@/components/record/typed"
import { FREQUENCY_LABEL, MEASUREMENT_FREQUENCIES } from "@/services/api/enums"
import { REGISTRY } from "@/services/api/registry"
import type { Entity, MeasurementFrequency, Metric, Outcome } from "@/services/api/types"

const F = recordFields<Metric>()

export function MetricDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  const metric = entity as Metric
  const derived = metric.source === "derived"
  return (
    <Record def={REGISTRY.metric} entity={entity} onClose={onClose}>
      <RecordSection>
        <F.Title field="name" placeholder="Metric name" />
        <F.Text field="unit" label="Unit" placeholder="kg, hours, count" />
      </RecordSection>

      {/* Where the readings come from. Owns `source` and `derivation` together,
          because a derived metric with no computation reads nothing and a manual
          one with a computation is a contradiction — the API rejects both. */}
      <MetricSourceField entity={entity} />

      {/* Cadence only means something for a reading someone has to take. A
          derived metric reads itself, so there is nobody to remind. */}
      {!derived && (
        <RecordSection>
          {/* Reads as a sentence — "Remind me if no reading for: a week" — because
              the only thing this field does is put the metric on the review
              dashboard's overdue list. Blank (the "—" option) means never. */}
          <F.Select
            field="measurement_frequency"
            label="Remind me if no reading for"
            options={MEASUREMENT_FREQUENCIES}
            optionLabel={(o) => FREQUENCY_LABEL[o as MeasurementFrequency]}
          />
        </RecordSection>
      )}

      {/* The externally defined normal band — a lab range, a guideline. What
          *I* am aiming for is a claim, and claims live on an Outcome. */}
      <RecordSection title="Normal range">
        <F.Number field="reference_min" label="Normal from" />
        <F.Number field="reference_max" label="Normal to" />
      </RecordSection>

      {/* The smallest change that is real rather than noise. An outcome's
          target says improving or worsening only past it — about 25% for LDL,
          a point or two on a 1–10 rating. Blank claims no direction. */}
      <RecordSection title="Meaningful change">
        <F.Number field="meaningful_change" label="At least" />
        <F.Checkbox field="meaningful_change_pct" label="as a % of the last reading" />
      </RecordSection>

      {/* What this is judged against — through each outcome's targets. */}
      <MetricOutcomes metricId={entity.id} />

      {/* Trend, and the entry box when there is anything to enter. */}
      <MetricExtra entity={entity} />

      <RecordSection title="Context">
        {/* One root: what this measures. It replaced an area/program/condition
            triple that let two readings of the same kind be filed differently. */}
        <F.Root label="Measures" required />
        {!derived && <F.Text field="data_source" label="Data source" />}
        {/* How to read the instrument — a lab's phrasing, or the scale you
            defined. Without it a bare number on the chart means nothing. */}
        <F.Textarea
          field="scale"
          label="How to read it"
          placeholder="A lab's phrasing — or, for a rating, what each end means: 1 = …, 10 = …"
        />
      </RecordSection>
    </Record>
  )
}


/** The outcomes that hold this metric as one of their targets. */
function MetricOutcomes({ metricId }: { metricId: string }) {
  const { data } = useQuery({
    queryKey: ["outcomes", "by-metric", metricId],
    queryFn: () => apiClient.get<Outcome[]>(`/metrics/${metricId}/outcomes`),
  })
  if (!data || data.length === 0) return null
  return (
    <RecordSection title="Outcomes judged by this" columns={false}>
      <ul className="space-y-1">
        {data.map((o) => (
          <li key={o.id}>
            <EntityRef type="outcome" id={o.id} className="text-sm text-slate-700 hover:text-indigo-700">
              {o.statement}
            </EntityRef>
          </li>
        ))}
      </ul>
    </RecordSection>
  )
}
