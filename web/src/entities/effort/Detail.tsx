import { useState } from "react"
import { Fact, Facts, MoreActs } from "@/components/acts"
import { RefName } from "@/components/cells"
import { EffortBoard } from "@/components/detail/planning"
import { OutcomesHere } from "@/components/OutcomesHere"
import { Pauses } from "@/components/Pauses"
import { RunRecipe } from "@/components/RunRecipe"
import { InHeader, Record, RecordSection } from "@/components/record/Record"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { ScopeContents } from "@/components/ScopeContents"
import { ReviewFact, ReviewNow, ReviewSummary } from "@/components/ScopeReview"
import { Sheet } from "@/components/Sheet"
import { dayLabel, type CalendarDay } from "@/lib/date"
import { EFFORT_STATUS, HEALTH_CATEGORY, PRIORITIES } from "@/services/api/enums"
import { useSelfPersonId } from "@/services/api/identity"
import { REGISTRY } from "@/services/api/registry"
import type { Effort, Entity } from "@/services/api/types"

const F = recordFields<Effort>()

type Act = "status" | "pause" | "recipe" | "move" | "handoff" | "dates" | "review" | "priority" | "clinical"

/**
 * An effort is anything you have decided to give attention to — a campaign you
 * are mounting, a concern you keep, a condition you carry — at any depth
 * (`api/docs/domain.md` → Effort).
 *
 * The page is for working it, so the work leads: the board, with everything at
 * or beneath it (S51), and what the effort holds — routines, protocols,
 * medications, metrics — in view with how each stands (S9). Above both, what it
 * means (purpose) and what must become true (outcomes, S18/S19). Its properties
 * are read far more than changed — status, owners and its place in the tree
 * changed a few times a year across all efforts — so they are a line of facts,
 * shown only when they say something, and acts behind "⋯". Review is the one
 * act in view: examining the scope is its own act (S20).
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
      mainLabel="Work"
      head={
        <>
          <RecordSection>
            <F.Title field="name" placeholder="Effort name" />
          </RecordSection>
          {/* Under the name, because it says what the name means — and since
              resources retired, where its things live. */}
          <RecordSection>
            <F.Textarea field="purpose" label="Purpose" minRows={2} />
          </RecordSection>
          <OutcomesHere type="effort" id={entity.id} kind="target" />
          <EffortActs effort={effort} />
        </>
      }
    >
      <EffortBoard entity={entity} />
      <ScopeContents def={REGISTRY.effort} entity={entity} type="effort" />
    </Record>
  )
}

const STATUS_TONE: Record<string, "plain" | "accent" | "warn"> = {
  monitoring: "accent",
  waiting: "warn",
}

function EffortActs({ effort }: { effort: Effort }) {
  const [open, setOpen] = useState<Act | null>(null)
  const close = () => setOpen(null)
  const go = (a: Act) => () => setOpen(a)
  const self = useSelfPersonId()
  const { row } = useFields([
    "status",
    "priority",
    "start_date",
    "ended_date",
    "accountable_owner_id",
    "responsible_lead_id",
    "category",
    "paused_since",
  ])
  const status = row.status as Effort["status"]
  const pausedSince = row.paused_since as CalendarDay | null
  const started = row.start_date as CalendarDay | null
  const ended = row.ended_date as CalendarDay | null
  const accountable = row.accountable_owner_id as string
  const lead = row.responsible_lead_id as string
  // The health facet, offered once an effort says it's clinical.
  const clinical = !!row.category || effort.involves.includes("medication")

  return (
    <div className="space-y-3">
      <Facts>
        {[
          status !== "active" && (
            <Fact key="status" tone={STATUS_TONE[status] ?? "plain"} onOpen={go("status")}>
              {status}
            </Fact>
          ),
          pausedSince && (
            <Fact key="paused" tone="warn" onOpen={go("pause")}>
              Paused since {dayLabel(pausedSince)}
            </Fact>
          ),
          <ReviewFact key="review" type="effort" id={effort.id} onOpen={go("review")} />,
          started && (
            <Fact key="start" onOpen={go("dates")}>
              Started {dayLabel(started)}
            </Fact>
          ),
          ended && (
            <Fact key="end" onOpen={go("dates")}>
              Ended {dayLabel(ended)}
            </Fact>
          ),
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
          !!row.priority && row.priority !== "medium" && (
            <Fact key="pri" onOpen={go("priority")}>
              {String(row.priority)} priority
            </Fact>
          ),
          !!row.category && (
            <Fact key="cat" onOpen={go("clinical")}>
              {String(row.category).replace(/_/g, " ")}
            </Fact>
          ),
        ]}
      </Facts>

      <div className="flex flex-wrap items-center gap-1.5">
        <ReviewNow type="effort" id={effort.id} />
        <InHeader>
          <MoreActs
            items={[
              ["Status", go("status")],
              [pausedSince ? "Resume…" : "Pause…", go("pause")],
              ["Run a recipe…", go("recipe")],
              ["Move to…", go("move")],
              ["Hand off…", go("handoff")],
              ["Dates", go("dates")],
              ["Review cadence", go("review")],
              ["Priority", go("priority")],
              ...(clinical ? ([["Clinical category", go("clinical")]] as [string, () => void][]) : []),
            ]}
          />
        </InHeader>
      </div>

      <Sheet open={open === "status"} title="Status" onClose={close}>
        {/* What is expected of you now: work (active), held without work
            (monitoring), not committed to (someday). */}
        <F.Select field="status" label="Status" options={EFFORT_STATUS} />
      </Sheet>
      <Sheet open={open === "pause"} title={pausedSince ? "Paused" : "Pause"} onClose={close}>
        {/* Everything inside it — protocols, routines, child efforts — expects
            nothing while it is paused, and the days before keep what they
            expected. */}
        <Pauses scope="effort" id={effort.id} folded={false} />
      </Sheet>
      {/* A course you have run before, started here from a day (S55). */}
      <RunRecipe open={open === "recipe"} onClose={close} effortId={effort.id} />
      <Sheet open={open === "move"} title="Move to…" onClose={close}>
        {/* One home: an area at the top, another effort inside it — one field,
            because it is one fact. */}
        <F.Home
          homes={[
            { type: "effort", field: "parent_id" },
            { type: "area", field: "area_id" },
          ]}
        />
      </Sheet>
      <Sheet open={open === "handoff"} title="Hand off" onClose={close}>
        <F.Ref field="accountable_owner_id" label="Accountable" lookup="people" required />
        <F.Ref field="responsible_lead_id" label="Responsible lead" lookup="people" required />
      </Sheet>
      <Sheet open={open === "dates"} title="Dates" onClose={close}>
        <F.Date field="start_date" label="Started" />
        <F.Date field="ended_date" label="Ended" />
      </Sheet>
      <Sheet open={open === "review"} title="Review" onClose={close}>
        <ReviewSummary type="effort" id={effort.id} />
        {/* How often this expects to be *examined* — a different question from
            whether work happened inside it. Usually blank: the cadence
            inherits from the nearest effort or area above that declares one. */}
        <F.Text field="review_frequency" label="Cadence" placeholder="inherits" />
        <ReviewNow type="effort" id={effort.id} />
      </Sheet>
      <Sheet open={open === "priority"} title="Priority" onClose={close}>
        <F.Select field="priority" label="Priority" options={PRIORITIES} />
      </Sheet>
      <Sheet open={open === "clinical"} title="Clinical category" onClose={close}>
        <F.Select field="category" label="Category" options={HEALTH_CATEGORY} />
      </Sheet>
    </div>
  )
}
