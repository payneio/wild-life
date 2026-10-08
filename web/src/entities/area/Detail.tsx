import { useState } from "react"
import { Fact, Facts, MoreActs } from "@/components/acts"
import { RefName } from "@/components/cells"
import { AreaTasks } from "@/components/detail/planning"
import { OutcomesHere } from "@/components/OutcomesHere"
import { InHeader, Record, RecordSection } from "@/components/record/Record"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { ScopeContents } from "@/components/ScopeContents"
import { ReviewFact, ReviewNow, ReviewSummary } from "@/components/ScopeReview"
import { Sheet } from "@/components/Sheet"
import { AREA_STATUS } from "@/services/api/enums"
import { useSelfPersonId } from "@/services/api/identity"
import { REGISTRY } from "@/services/api/registry"
import type { Area, Entity } from "@/services/api/types"

const F = recordFields<Area>()

type Act = "status" | "handoff" | "review"

/**
 * An area is a standard you maintain indefinitely (`api/docs/domain.md` →
 * Area). Its page leads with what it means and what must stay true, then its
 * tasks and what it holds — efforts, routines, metrics — in view. Status,
 * owners and cadence are facts shown when they say something, and acts behind
 * "⋯"; reviewing it is the one act in view (S20).
 */
export function AreaDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  return (
    <Record
      def={REGISTRY.area}
      entity={entity}
      onClose={onClose}
      mainLabel="Tasks"
      head={
        <>
          <RecordSection>
            <F.Title field="name" placeholder="Area name" />
          </RecordSection>
          {/* What this area is *and* what it is for — one statement, because
              for a sphere you steward those are the same sentence. */}
          <RecordSection>
            <F.Textarea
              field="purpose"
              label="Purpose"
              placeholder="What does good look like here?"
              minRows={2}
            />
          </RecordSection>
          <OutcomesHere type="area" id={entity.id} kind="standard" />
          <AreaActs area={entity as unknown as Area} />
        </>
      }
    >
      {/* An area accepts tasks, so its page holds them. Without this, the one
          way to give a single action a home was a stand-in effort — the S51
          failure one level up. */}
      <AreaTasks entity={entity} />
      <ScopeContents def={REGISTRY.area} entity={entity} type="area" />
    </Record>
  )
}

function AreaActs({ area }: { area: Area }) {
  const [open, setOpen] = useState<Act | null>(null)
  const close = () => setOpen(null)
  const go = (a: Act) => () => setOpen(a)
  const self = useSelfPersonId()
  const { row } = useFields(["status", "accountable_owner_id", "responsible_lead_id", "archived_at"])
  const status = row.status as Area["status"]
  const accountable = row.accountable_owner_id as string
  const lead = row.responsible_lead_id as string

  return (
    <div className="space-y-3">
      <Facts>
        {[
          status !== "active" && (
            <Fact key="status" tone="warn" onOpen={go("status")}>
              {status}
            </Fact>
          ),
          <ReviewFact key="review" type="area" id={area.id} onOpen={go("review")} />,
          self && accountable !== self && (
            <Fact key="acc" onOpen={go("handoff")}>
              Accountable: <RefName kind="people" id={accountable} />
            </Fact>
          ),
          self && lead !== self && (
            <Fact key="lead" onOpen={go("handoff")}>
              Led by <RefName kind="people" id={lead} />
            </Fact>
          ),
        ]}
      </Facts>

      <div className="flex flex-wrap items-center gap-1.5">
        <ReviewNow type="area" id={area.id} />
        <InHeader>
          <MoreActs
            items={[
              ["Status", go("status")],
              ["Hand off…", go("handoff")],
              ["Review cadence", go("review")],
            ]}
          />
        </InHeader>
      </div>

      <Sheet open={open === "status"} title="Status" onClose={close}>
        <F.Select field="status" label="Status" options={AREA_STATUS} />
        {/* Set when the area is archived; shown so an archived area explains itself. */}
        <F.DateTime field="archived_at" label="Archived at" />
      </Sheet>
      <Sheet open={open === "handoff"} title="Hand off" onClose={close}>
        <F.Ref field="accountable_owner_id" label="Accountable" lookup="people" required />
        <F.Ref field="responsible_lead_id" label="Responsible lead" lookup="people" required />
      </Sheet>
      <Sheet open={open === "review"} title="Review" onClose={close}>
        <ReviewSummary type="area" id={area.id} />
        <F.Text field="review_frequency" label="Cadence" placeholder="weekly" />
        <ReviewNow type="area" id={area.id} />
      </Sheet>
    </div>
  )
}
