import { Record, RecordSection } from "@/components/record/Record"
import { ProtocolExtra } from "@/components/detailExtras"
import { Pauses } from "@/components/Pauses"
import { recordFields } from "@/components/record/typed"
import { REGISTRY } from "@/services/api/registry"
import type { Entity, Protocol } from "@/services/api/types"

const F = recordFields<Protocol>()

/**
 * Protocols own all scheduling, so the step list is the substance here and the
 * fields are its frame. Lifecycle is derived from the window and its pauses,
 * which are dated spans rather than a switch.
 */
export function ProtocolDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  return (
    <Record def={REGISTRY.protocol} entity={entity} onClose={onClose}>
      <RecordSection>
        <F.Title field="name" placeholder="Protocol name" />
        <F.Text field="category" label="Category" />
        <F.Textarea field="purpose" label="Purpose" minRows={2} />
      </RecordSection>

      <RecordSection title="Window">
        <F.Date field="start_date" label="Start" />
        <F.Date field="end_date" label="End" />
        <F.Text field="duration" label="Duration" placeholder="6 weeks" />
      </RecordSection>

      {/* Dated, so pausing now leaves the weeks before it as they were. */}
      <RecordSection title="Pause">
        <Pauses scope="protocol" id={entity.id} />
      </RecordSection>

      {/* The step list — what this protocol actually schedules. */}
      <ProtocolExtra entity={entity} />

      <RecordSection title="Context">
        <F.Ref field="provider_id" label="Provider" lookup="people" />
        <F.Ref field="effort_id" label="Effort" lookup="effort" />
        <F.Textarea field="adjustments" label="Adjustments" />
      </RecordSection>
    </Record>
  )
}
