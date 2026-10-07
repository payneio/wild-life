import { Record, RecordSection } from "@/components/record/Record"
import { ReviewThisScope } from "@/components/ReviewThisScope"
import { EffortBoard } from "@/components/detail/planning"
import { EffortOutcomesAround } from "@/components/EffortOutcomesAround"
import { recordFields } from "@/components/record/typed"
import { EFFORT_STATUS, HEALTH_CATEGORY, PRIORITIES } from "@/services/api/enums"
import { REGISTRY } from "@/services/api/registry"
import type { Effort, Entity } from "@/services/api/types"

const F = recordFields<Effort>()


/**
 * An effort is anything you have decided to give attention to — a campaign you
 * are mounting, a concern you keep, a condition you carry — at any depth. One
 * layout serves all of them, because the differences between the two rungs it
 * replaced were finishability, a facet one side carried, or an accident
 * (`api/docs/domain.md` → Effort).
 *
 * The board leads, because this is a container you operate: everything at or
 * beneath it is worked from here, which is what S51 asks for. Whether it can
 * finish is its status, so there is no kind to choose; the progress ring and
 * the target countdown appear only once there is a target to be counted down
 * to. The clinical parts appear because the effort has them (`involves`),
 * never because something checked which area you are in.
 */
export function EffortDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  const effort = entity as Effort
  return (
    <Record
      def={REGISTRY.effort}
      entity={entity}
      onClose={onClose}
      omit={[
        // Derived over the subtree — the first available task beneath this
        // effort. The board renders it, once, as the reading it is; a field
        // beside it would be a second, uneditable copy.
        "next_action",
        // Also derived: the day work last happened here or beneath. Both inputs
        // are on this page in the form you can act on.
        "last_activity_date",
        // The identity and the instant behind the two readings above, for
        // readers that link to the task or order by time. The board renders
        // the task itself; the day is the display.
        "next_action_task_id",
        "last_activity_at",
        // Rank among siblings is set where the siblings are — on the parent's
        // board, by moving a group to the top. A number on its own says
        // nothing without the list beside it (S13).
        "position",
      ]}
    >
      <RecordSection>
        <F.Title field="name" placeholder="Effort name" />
      </RecordSection>

      {/* Under the name, because it says what the name means — and since
          resources retired, where its things live. What must be *true* is the
          Outcomes panel below. */}
      <RecordSection>
        <F.Textarea field="purpose" label="Purpose" minRows={3} />
      </RecordSection>

      {/* Above the board, so "whether it can finish" stays where you left it as
          the subtree beneath it grows (S51). */}
      <RecordSection>
        <F.Select field="status" label="Status" options={EFFORT_STATUS} />
        <F.Select field="priority" label="Priority" options={PRIORITIES} />
      </RecordSection>

      <EffortBoard entity={entity} />

      {/* The claims filed above and beneath this one. Its own are the Outcomes
          panel further down. */}
      <EffortOutcomesAround effort={effort} />

      <RecordSection title="Dates">
        <F.Date field="start_date" label="Started" />
        <F.Date field="ended_date" label="Ended" />
        {/* How often this expects to be *examined* — a different question from
            whether work happened inside it. Usually left blank: the cadence
            inherits from the nearest effort or area above that declares one. */}
        <F.Text field="review_frequency" label="Review frequency" placeholder="inherits" />
      </RecordSection>

      {/* The cadence above says how often; this is how you satisfy it. Recording
          the examination is what clears the scope from the neglect detector. */}
      <RecordSection columns={false}>
        <ReviewThisScope type="effort" id={entity.id} />
      </RecordSection>

      {/* The health facet, offered once an effort says it's clinical. `category`
          is the one field that only means something for those. */}
      {(effort.category || effort.involves.length > 0) && (
        <RecordSection title="Clinical">
          <F.Select field="category" label="Category" options={HEALTH_CATEGORY} />
        </RecordSection>
      )}

      <RecordSection title="Placement & ownership">
        {/* One home: an area for an effort at the top, another effort for one
            inside it — one field, because it is one fact. Its area when it is
            nested is in the breadcrumb above, read up the tree. */}
        <F.Home
          homes={[
            { type: "effort", field: "parent_id" },
            { type: "area", field: "area_id" },
          ]}
        />
        <F.Ref field="accountable_owner_id" label="Accountable" lookup="people" />
        <F.Ref field="responsible_lead_id" label="Responsible lead" lookup="people" />
      </RecordSection>
    </Record>
  )
}
