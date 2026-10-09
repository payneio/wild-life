import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { Sheet } from "@/components/Sheet"
import { Button, Input, Select } from "@/components/ui/primitives"
import { today } from "@/lib/date"
import { showActionToast } from "@/lib/toast"
import { efforts, recipes, useApplyRecipe } from "@/services/api/hooks"
import type { Effort, Recipe } from "@/services/api/types"

/**
 * Run a recipe in an effort from a day — a course with real dates (S55).
 *
 * Reached from a recipe (pick the effort) or from an effort (pick the recipe).
 * What it makes is said back: which outcomes the course serves, and which had
 * to be made because nothing in the effort measured them yet — a recipe
 * matches the claim you already hold rather than starting a second history
 * of it (S16).
 */
export function RunRecipe({
  open,
  onClose,
  recipeId,
  effortId,
}: {
  open: boolean
  onClose: () => void
  /** Fixed when run from a recipe. */
  recipeId?: string
  /** Fixed when run from an effort. */
  effortId?: string
}) {
  const navigate = useNavigate()
  const apply = useApplyRecipe()
  const recipeList = (recipes.useList({ limit: "200" }).data ?? []) as Recipe[]
  const effortList = (efforts.useList({ limit: "500" }).data ?? []) as Effort[]
  const [recipe, setRecipe] = useState(recipeId ?? "")
  const [effort, setEffort] = useState(effortId ?? "")
  const [day1, setDay1] = useState<string>(today())
  const [name, setName] = useState("")
  const chosen = recipeList.find((r) => r.id === (recipeId ?? recipe))

  const run = () =>
    apply.mutate(
      {
        recipeId: recipeId ?? recipe,
        effort_id: effortId ?? effort,
        start_date: day1,
        name: name.trim() || null,
      },
      {
        onSuccess: (done) => {
          onClose()
          const made = done.created.length
          showActionToast(
            `Started ${done.protocol.name} — serves ${done.serves.length} outcome${done.serves.length === 1 ? "" : "s"}${made ? `, ${made} new` : ""}`,
          )
          navigate(`/protocols/${done.protocol.id}`)
        },
      },
    )

  return (
    <Sheet open={open} title={chosen ? `Run ${chosen.name}` : "Run a recipe"} onClose={onClose}>
      {!recipeId && (
        <Select value={recipe} onChange={(e) => setRecipe(e.target.value)} aria-label="Recipe">
          <option value="" disabled>
            Which recipe?
          </option>
          {recipeList.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </Select>
      )}
      {!effortId && (
        <Select value={effort} onChange={(e) => setEffort(e.target.value)} aria-label="Effort">
          <option value="" disabled>
            In which effort?
          </option>
          {[...effortList]
            .sort((a, b) => a.name.localeCompare(b.name))
            .map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
        </Select>
      )}
      <label className="flex items-center gap-2 text-sm text-slate-600">
        Day 1
        <Input type="date" value={day1} onChange={(e) => setDay1(e.target.value)} className="w-auto" />
      </label>
      <Input
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder={chosen ? `Name (default: ${chosen.name})` : "Name (optional)"}
      />
      {chosen?.length_days != null && (
        <p className="text-xs text-slate-500">Runs {chosen.length_days} days from Day 1.</p>
      )}
      <Button
        disabled={apply.isPending || !day1 || !(recipeId ?? recipe) || !(effortId ?? effort)}
        onClick={run}
      >
        Start the course
      </Button>
    </Sheet>
  )
}
