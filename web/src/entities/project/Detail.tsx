import { Record, RecordSection } from "@/components/record/Record"
import { ReviewThisScope } from "@/components/ReviewThisScope"
import { ProjectDetail as ProjectBoard } from "@/components/detail/planning"
import { recordFields } from "@/components/record/typed"
import { PRIORITIES, PROJECT_STATUS } from "@/services/api/enums"
import { REGISTRY } from "@/services/api/registry"
import type { Entity, Project } from "@/services/api/types"

const F = recordFields<Project>()


/**
 * A container you operate: the progress ring and task board are the §5 view and
 * carry the page, so they sit high, with the framing fields beneath.
 */
export function ProjectDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  return (
    <Record
      def={REGISTRY.project}
      entity={entity}
      onClose={onClose}
      omit={[
        // Derived by the API from the task list — the first available task's
        // title. The board below renders it as that task, marked "Next", which
        // is the thing you can actually reorder or complete. A field beside it
        // would be a second, uneditable copy of a row already on the page.
        "next_action",
        // Also derived: the day work last happened here, folded from the tasks
        // on the board above and the moments in the Log below. Both are already
        // on this page, in the form you can act on — a date beside them would be
        // the third copy and the only uneditable one. It was a typed column for
        // a year and every value came from one import.
        "last_activity_date",
      ]}
    >
      <RecordSection>
        <F.Title field="name" placeholder="Project name" />
      </RecordSection>

      <ProjectBoard entity={entity} />

      <RecordSection>
        <F.Select field="status" label="Status" options={PROJECT_STATUS} />
        <F.Select field="priority" label="Priority" options={PRIORITIES} />
      </RecordSection>

      <RecordSection title="Purpose">
        {/* What this is and what it is for. Completion criteria are "Done when"
            outcomes — testable claims rather than a paragraph nothing checks. */}
        <F.Textarea field="purpose" label="Purpose" minRows={3} />
      </RecordSection>

      <RecordSection title="Dates">
        <F.Date field="start_date" label="Start" />
        <F.Date field="target_date" label="Target" />
        {/* How often this expects to be *examined* — a different question from
            whether work happened inside it. Usually left blank: the cadence
            inherits from the program above unless this one needs its own. */}
        <F.Text field="review_frequency" label="Review frequency" placeholder="inherits" />
      </RecordSection>

      {/* The cadence above says how often; this is how you satisfy it. Recording
          the examination is what clears the scope from the neglect detector. */}
      <RecordSection columns={false}>
        <ReviewThisScope type="project" id={entity.id} />
      </RecordSection>

      <RecordSection title="Context & ownership">
        {/* The program is the whole of the project's placement — its area is the
            program's, not a second field that could disagree. */}
        <F.Ref field="program_id" label="Program" lookup="program" required />
        <F.Ref field="accountable_owner_id" label="Accountable" lookup="people" />
        <F.Ref field="responsible_lead_id" label="Responsible lead" lookup="people" />
      </RecordSection>
    </Record>
  )
}
