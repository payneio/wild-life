import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { Check, Square } from "lucide-react"
import { Fact, Facts, MoreActs } from "@/components/acts"
import { RefName } from "@/components/cells"
import { ProtocolExtra } from "@/components/detailExtras"
import { Pauses } from "@/components/Pauses"
import { QuickCreate } from "@/components/QuickCreate"
import { InHeader, Record, RecordSection } from "@/components/record/Record"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { Serves } from "@/components/Serves"
import { Sheet } from "@/components/Sheet"
import { Button, Textarea } from "@/components/ui/primitives"
import { Segmented } from "@/components/detail/kit"
import { TaskRow } from "@/pages/TasksPage"
import { dayLabel, daysBetween, today, type CalendarDay } from "@/lib/date"
import { protocolState } from "@/lib/protocol"
import { recipes, tasks, useEndCourse, useSaveRecipe } from "@/services/api/hooks"
import { REGISTRY } from "@/services/api/registry"
import type { Entity, Protocol, Recipe, Task } from "@/services/api/types"

const F = recordFields<Protocol>()

type Act = "dates" | "pause" | "stop" | "provider" | "adjustments" | "move"

/**
 * A course — practices and tasks run together from a Day 1, toward outcomes
 * (`api/docs/domain.md` → Protocol).
 *
 * The page leads with what it is for and where it stands: its outcomes, its
 * day, and how it ended once an act has ended it — completed, or stopped with
 * a reason (S54). Then what it asks of you, the practices and the tasks that go
 * with them. Dates, pauses, who set it and how to adjust it are set rarely and
 * sit behind "⋯"; ending it is in view while it is open.
 */
export function ProtocolDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  const course = entity as Protocol
  return (
    <Record
      def={REGISTRY.protocol}
      entity={entity}
      onClose={onClose}
      tabs={false}
      head={
        <>
          <RecordSection>
            <F.Title field="name" placeholder="Course name" />
          </RecordSection>
          <RecordSection>
            <F.Textarea field="purpose" label="Purpose" minRows={2} placeholder="What is this course for?" />
          </RecordSection>
          {/* What it is run in service of — read back from the outcome as what
              was tried against it (S16). */}
          <RecordSection title="Serves" columns={false}>
            <Serves of={{ type: "protocol", id: course.id }} />
          </RecordSection>
          <CourseActs course={course} />
        </>
      }
    >
      <ProtocolExtra entity={entity} />
      <CourseTasks course={course} />
    </Record>
  )
}

function CourseActs({ course }: { course: Protocol }) {
  const [open, setOpen] = useState<Act | null>(null)
  const close = () => setOpen(null)
  const go = (a: Act) => () => setOpen(a)
  const navigate = useNavigate()
  const end = useEndCourse()
  const save = useSaveRecipe()
  const { row } = useFields([
    "start_date",
    "end_date",
    "provider_id",
    "adjustments",
    "effort_id",
    "ending",
    "ended_at",
    "ended_by",
    "clock_from",
    "recipe_id",
    "paused_since",
  ])
  const p = { ...course, ...row } as Protocol
  const state = protocolState(p)
  const start = p.start_date as CalendarDay | null
  const finish = p.end_date as CalendarDay | null
  const ended = p.ending != null
  const recipe = recipes.useGet(p.recipe_id ?? undefined).data as Recipe | undefined
  const t = today()
  const day = start && start <= t ? daysBetween(start, t) + 1 : null
  const length = start && finish ? daysBetween(start, finish) + 1 : null
  const restarted = p.clock_from && start && p.clock_from > start ? (p.clock_from as CalendarDay) : null

  return (
    <div className="space-y-3">
      <Facts>
        {[
          ended && (
            <Fact key="ended" tone={state === "completed" ? "accent" : "warn"}>
              {state === "completed" ? "Completed" : state === "stopped" ? "Stopped" : "Voided"}{" "}
              {p.ended_at ? dayLabel(p.ended_at.slice(0, 10) as CalendarDay) : ""}
            </Fact>
          ),
          state === "ran out" && (
            <Fact key="ranout" tone="warn" onOpen={go("stop")}>
              Ran to {dayLabel(finish!)} — finished, or stopped?
            </Fact>
          ),
          state === "paused" && (
            <Fact key="paused" tone="warn" onOpen={go("pause")}>
              Paused since {dayLabel(p.paused_since as CalendarDay)}
            </Fact>
          ),
          state === "planned" && start && (
            <Fact key="planned" onOpen={go("dates")}>
              Starts {dayLabel(start)}
            </Fact>
          ),
          !ended && state !== "planned" && day && (
            <Fact key="day" onOpen={go("dates")}>
              {length ? `Day ${day} of ${length}` : `Since ${dayLabel(start!)}`}
            </Fact>
          ),
          ended && start && (
            <Fact key="window" onOpen={go("dates")}>
              {dayLabel(start)}
              {finish ? ` – ${dayLabel(finish)}` : ""}
            </Fact>
          ),
          !start && (
            <Fact key="nostart" tone="warn" onOpen={go("dates")}>
              No Day 1
            </Fact>
          ),
          restarted && (
            <Fact key="clock">Clock restarted {dayLabel(restarted)} — dose change</Fact>
          ),
          p.provider_id && (
            <Fact key="provider" onOpen={go("provider")}>
              Set by <RefName kind="people" id={p.provider_id} />
            </Fact>
          ),
          recipe && (
            <Fact key="recipe">
              From <Link className="underline" to={`/recipes/${recipe.id}`}>{recipe.name}</Link>
            </Fact>
          ),
        ]}
      </Facts>

      <div className="flex flex-wrap items-center gap-1.5">
        {ended ? (
          <Button size="sm" variant="secondary" onClick={() => end.mutate({ id: course.id, act: "reopen" })}>
            Reopen
          </Button>
        ) : (
          <>
            <Button size="sm" onClick={() => end.mutate({ id: course.id, act: "complete" })}>
              <Check size={14} /> Complete
            </Button>
            <Button size="sm" variant="secondary" onClick={go("stop")}>
              <Square size={13} /> Stop…
            </Button>
          </>
        )}
        <InHeader>
          <MoreActs
            items={[
              ["Dates", go("dates")],
              [p.paused_since ? "Resume…" : "Pause…", go("pause")],
              ["Set by…", go("provider")],
              ["Adjustments", go("adjustments")],
              ["Move to…", go("move")],
              [
                "Save as recipe",
                () =>
                  save.mutate(course.id, {
                    onSuccess: (r) => navigate(`/recipes/${r.id}`),
                  }),
              ],
            ]}
          />
        </InHeader>
      </div>

      <Sheet open={open === "dates"} title="Dates" onClose={close}>
        {/* Day 1 is what the course's offsets count from ("week six"); the end
            is the plan, not how it ended — that is an act. */}
        <F.Date field="start_date" label="Day 1" />
        <F.Date field="end_date" label="Planned end" />
      </Sheet>
      <Sheet open={open === "pause"} title={p.paused_since ? "Paused" : "Pause"} onClose={close}>
        <Pauses scope="protocol" id={course.id} folded={false} />
      </Sheet>
      <Sheet open={open === "provider"} title="Set by" onClose={close}>
        <F.Ref field="provider_id" label="Who set this course" lookup="people" />
      </Sheet>
      <Sheet open={open === "adjustments"} title="Adjustments" onClose={close}>
        <F.Textarea
          field="adjustments"
          label="How to adjust it"
          placeholder="If it plateaus at week 3, add oregano oil for 2–4 weeks"
        />
      </Sheet>
      <Sheet open={open === "move"} title="Move to…" onClose={close}>
        <F.Ref field="effort_id" label="Effort" lookup="effort" />
      </Sheet>
      <StopSheet
        open={open === "stop"}
        ranOut={state === "ran out"}
        onClose={close}
        onComplete={() => {
          end.mutate({ id: course.id, act: "complete" })
          close()
        }}
        onStop={(cause, why) => {
          end.mutate({ id: course.id, act: "drop", cause, why })
          close()
        }}
      />
    </div>
  )
}

/** Ending a course early is a decision with a reason (S54) — or, for one that
 *  simply ran past its end, saying which it was. */
function StopSheet({
  open,
  ranOut,
  onClose,
  onComplete,
  onStop,
}: {
  open: boolean
  ranOut: boolean
  onClose: () => void
  onComplete: () => void
  onStop: (cause: "abandoned" | "voided", why: string | null) => void
}) {
  const [cause, setCause] = useState<"abandoned" | "voided">("abandoned")
  const [why, setWhy] = useState("")
  return (
    <Sheet open={open} title={ranOut ? "How did it end?" : "Stop the course"} onClose={onClose}>
      {ranOut && (
        <Button onClick={onComplete}>
          <Check size={14} /> It ran as planned
        </Button>
      )}
      <Segmented
        options={[
          { value: "abandoned", label: "Stopped it" },
          { value: "voided", label: "Should never have started" },
        ]}
        value={cause}
        onChange={setCause}
      />
      <Textarea
        value={why}
        onChange={(e) => setWhy(e.target.value)}
        placeholder="Why — side effects, no change, the test came back clear"
        rows={2}
      />
      <Button variant="secondary" onClick={() => onStop(cause, why.trim() || null)}>
        Stop it
      </Button>
    </Sheet>
  )
}

/** The one-offs that go with the course — "book the follow-up breath test".
 *  Attended to in the course's effort; listed here because they are part of
 *  it, and a recipe carries them to the next run (S55). */
function CourseTasks({ course }: { course: Protocol }) {
  const list = (tasks.useList({ protocol_id__eq: course.id, limit: "200" }).data ?? []) as Task[]
  const create = tasks.useCreate()
  const open = list.filter((t) => t.ending == null)
  const done = list.filter((t) => t.ending != null)
  const [showDone, setShowDone] = useState(false)
  return (
    <RecordSection title="Tasks in this course" columns={false}>
      <div className="space-y-2">
        <QuickCreate
          placeholder="A task that goes with this course…"
          onCreate={(title) => create.mutate({ title, protocol_id: course.id })}
        />
        {open.map((t) => (
          <TaskRow key={t.id} task={t} hideProject />
        ))}
        {done.length > 0 &&
          (showDone ? (
            done.map((t) => <TaskRow key={t.id} task={t} hideProject />)
          ) : (
            <button
              type="button"
              className="text-xs text-slate-400 hover:text-slate-600"
              onClick={() => setShowDone(true)}
            >
              {done.length} done ›
            </button>
          ))}
      </div>
    </RecordSection>
  )
}

