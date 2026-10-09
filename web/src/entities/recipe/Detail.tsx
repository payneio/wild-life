import { useState } from "react"
import { Link } from "react-router-dom"
import { Play, X } from "lucide-react"
import { Fact, Facts, MoreActs } from "@/components/acts"
import { RefName, StatusBadge } from "@/components/cells"
import { StepRow } from "@/components/detailExtras"
import { QuickCreate } from "@/components/QuickCreate"
import { InHeader, Record, RecordSection } from "@/components/record/Record"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { RunRecipe } from "@/components/RunRecipe"
import { Sheet } from "@/components/Sheet"
import { Button, EmptyState, Input, Select } from "@/components/ui/primitives"
import { formatBand } from "@/lib/format"
import { protocolState } from "@/lib/protocol"
import {
  metrics,
  protocols,
  recipeAims,
  recipePractices,
  recipeTasks,
  routines,
} from "@/services/api/hooks"
import { REGISTRY } from "@/services/api/registry"
import type {
  Entity,
  Metric,
  Protocol,
  Recipe,
  RecipeAim,
  RecipeTask,
  Routine,
} from "@/services/api/types"

const F = recordFields<Recipe>()

/**
 * A recipe — a protocol not yet applied (`api/docs/domain.md` → Protocol).
 *
 * What a course would be: its practices, the tasks that go with it timed from
 * Day 1, how long it runs, and what it aims at by the metrics that measure it.
 * Running it in an effort from a day makes a course (S55); editing it changes
 * no course already run, which are listed below as its runs.
 */
export function RecipeDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  const recipe = entity as Recipe
  return (
    <Record
      def={REGISTRY.recipe}
      entity={entity}
      onClose={onClose}
      tabs={false}
      head={
        <>
          <RecordSection>
            <F.Title field="name" placeholder="Recipe name" />
          </RecordSection>
          <RecordSection>
            <F.Textarea field="purpose" label="Purpose" minRows={2} placeholder="What a course of this is for" />
          </RecordSection>
          <RecipeActs recipe={recipe} />
        </>
      }
    >
      <RecipePractices recipe={recipe} />
      <RecipeTasks recipe={recipe} />
      <RecipeAims recipe={recipe} />
      <RecipeRuns recipe={recipe} />
    </Record>
  )
}

function RecipeActs({ recipe }: { recipe: Recipe }) {
  const [open, setOpen] = useState<"run" | "length" | "adjustments" | null>(null)
  const close = () => setOpen(null)
  const { row } = useFields(["length_days", "adjustments"])
  const length = row.length_days as number | null
  return (
    <div className="space-y-3">
      <Facts>
        {[
          <Fact key="length" onOpen={() => setOpen("length")}>
            {length != null ? `Runs ${length} days` : "Open-ended"}
          </Fact>,
          !!row.adjustments && (
            <Fact key="adj" onOpen={() => setOpen("adjustments")}>
              Has adjustments
            </Fact>
          ),
        ]}
      </Facts>
      <Button size="sm" onClick={() => setOpen("run")}>
        <Play size={13} /> Run…
      </Button>
      <InHeader>
        <MoreActs
          items={[
            ["Length", () => setOpen("length")],
            ["Adjustments", () => setOpen("adjustments")],
          ]}
        />
      </InHeader>
      <RunRecipe open={open === "run"} onClose={close} recipeId={recipe.id} />
      <Sheet open={open === "length"} title="Length" onClose={close}>
        <p className="text-xs text-slate-500">Days from Day 1 to the planned end. Blank for open-ended.</p>
        <F.Number field="length_days" label="Days" placeholder="14" />
      </Sheet>
      <Sheet open={open === "adjustments"} title="Adjustments" onClose={close}>
        <F.Textarea field="adjustments" label="How to adjust a run" />
      </Sheet>
    </div>
  )
}

/** Its practices, edited with the same editor a course's are — the fields
 *  are the same, and from-the-start offsets count from each run's Day 1. */
function RecipePractices({ recipe }: { recipe: Recipe }) {
  const list = (recipePractices.useList({ recipe_id__eq: recipe.id, sort: "sort_order", limit: "200" })
    .data ?? []) as unknown as Routine[]
  const create = recipePractices.useCreate()
  const remove = recipePractices.useRemove()
  const [open, setOpen] = useState<string | null>(null)
  return (
    <RecordSection title={`Practices (${list.length})`} columns={false}>
      <div className="space-y-2">
        {list.length === 0 ? (
          <EmptyState>No practices yet.</EmptyState>
        ) : (
          <ul className="space-y-1 text-sm">
            {list.map((it) => (
              <StepRow
                key={it.id}
                step={it}
                open={open === it.id}
                onToggle={() => setOpen(open === it.id ? null : it.id)}
                onDelete={() => remove.mutate(it.id)}
                crud={recipePractices as unknown as typeof routines}
              />
            ))}
          </ul>
        )}
        <Button
          variant="secondary"
          size="sm"
          onClick={() =>
            create.mutate(
              { recipe_id: recipe.id, sort_order: list.length },
              { onSuccess: (row: { id: string }) => setOpen(row.id) },
            )
          }
        >
          Add practice
        </Button>
      </div>
    </RecordSection>
  )
}

/** The one-offs, timed in days from Day 1: "reorder herbs, by day 21". */
function RecipeTasks({ recipe }: { recipe: Recipe }) {
  const list = (recipeTasks.useList({ recipe_id__eq: recipe.id, sort: "position", limit: "200" }).data ??
    []) as RecipeTask[]
  const create = recipeTasks.useCreate()
  const update = recipeTasks.useUpdate()
  const remove = recipeTasks.useRemove()
  const day = (v: string) => (v.trim() === "" ? null : Number(v))
  return (
    <RecordSection title="Tasks" columns={false}>
      <div className="space-y-2">
        <QuickCreate
          placeholder="A task that goes with each run…"
          onCreate={(title) => create.mutate({ recipe_id: recipe.id, title, position: list.length })}
        />
        {list.map((t) => (
          <div key={t.id} className="flex flex-wrap items-center gap-2 text-sm">
            <span className="min-w-0 flex-1">{t.title}</span>
            <label className="flex items-center gap-1 text-xs text-slate-500">
              from day
              <Input
                type="number"
                className="w-16"
                defaultValue={t.not_before_day ?? ""}
                onBlur={(e) => update.mutate({ id: t.id, body: { not_before_day: day(e.target.value) } })}
              />
            </label>
            <label className="flex items-center gap-1 text-xs text-slate-500">
              by day
              <Input
                type="number"
                className="w-16"
                defaultValue={t.due_day ?? ""}
                onBlur={(e) => update.mutate({ id: t.id, body: { due_day: day(e.target.value) } })}
              />
            </label>
            <button
              type="button"
              title="Remove"
              className="text-slate-300 hover:text-red-600"
              onClick={() => remove.mutate(t.id)}
            >
              <X size={13} />
            </button>
          </div>
        ))}
      </div>
    </RecordSection>
  )
}

/** What a run aims at, by the metric that measures it. A run serves the
 *  outcome in its effort that already targets the metric (S16), and makes
 *  one with this band only when there is none. */
function RecipeAims({ recipe }: { recipe: Recipe }) {
  const list = (recipeAims.useList({ recipe_id__eq: recipe.id }).data ?? []) as RecipeAim[]
  const all = (metrics.useList({ limit: "500", sort: "name" }).data ?? []) as Metric[]
  const create = recipeAims.useCreate()
  const remove = recipeAims.useRemove()
  const [metricId, setMetricId] = useState("")
  const [max, setMax] = useState("")
  const [min, setMin] = useState("")
  const num = (v: string) => (v.trim() === "" ? null : Number(v))
  return (
    <RecordSection title="Aims at" columns={false}>
      <div className="space-y-2">
        {list.map((a) => (
          <div key={a.id} className="flex items-center gap-2 text-sm">
            <RefName kind="metric" id={a.metric_id} />
            <span className="text-slate-500">{formatBand(a.target_min, a.target_max) ?? ""}</span>
            <button
              type="button"
              title="Remove"
              className="text-slate-300 hover:text-red-600"
              onClick={() => remove.mutate(a.id)}
            >
              <X size={13} />
            </button>
          </div>
        ))}
        <div className="flex flex-wrap items-center gap-2">
          <Select value={metricId} onChange={(e) => setMetricId(e.target.value)} aria-label="Metric">
            <option value="">A metric…</option>
            {all.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </Select>
          <Input className="w-24" placeholder="at least" value={min} onChange={(e) => setMin(e.target.value)} />
          <Input className="w-24" placeholder="at most" value={max} onChange={(e) => setMax(e.target.value)} />
          <Button
            size="sm"
            variant="secondary"
            disabled={!metricId}
            onClick={() =>
              create.mutate(
                { recipe_id: recipe.id, metric_id: metricId, target_min: num(min), target_max: num(max) },
                {
                  onSuccess: () => {
                    setMetricId("")
                    setMin("")
                    setMax("")
                  },
                },
              )
            }
          >
            Add
          </Button>
        </div>
      </div>
    </RecordSection>
  )
}

/** The courses made from it — each its own record, unchanged by edits here. */
function RecipeRuns({ recipe }: { recipe: Recipe }) {
  const runs = (protocols.useList({ recipe_id__eq: recipe.id, limit: "200" }).data ?? []) as Protocol[]
  if (runs.length === 0) return null
  return (
    <RecordSection title="Runs" columns={false}>
      <ul className="space-y-1 text-sm">
        {[...runs]
          .sort((a, b) => (b.start_date ?? "").localeCompare(a.start_date ?? ""))
          .map((p) => (
            <li key={p.id} className="flex items-center gap-2">
              <Link className="hover:underline" to={`/protocols/${p.id}`}>
                {p.name}
              </Link>
              <span className="text-xs text-slate-400">{p.start_date}</span>
              <StatusBadge status={protocolState(p)} />
            </li>
          ))}
      </ul>
    </RecordSection>
  )
}
