import { RefName } from "@/components/cells"
import { useField } from "@/components/record/context"

/**
 * Where the work for this claim is happening — read off the tasks that serve it.
 *
 * An outcome has one home and many contributors (`api/docs/domain.md`). The home
 * is the "Belongs to" above: who answers for the claim. This is the other half,
 * and it is derived — the API folds it from `task_objectives`, so a claim that
 * cuts across two efforts shows both without either owning it, and without a
 * link beside the work that could come to disagree with it.
 */
export function OutcomeServedBy() {
  const { value } = useField("served_by")
  const refs = (value as string[] | undefined) ?? []
  // Silent when empty: `OutcomeTasks` beside it says "nothing serves this yet"
  // once, and two empty lines said it twice.
  if (refs.length === 0) return null
  return (
    <ul className="flex flex-wrap gap-x-3 gap-y-1 text-sm">
      {refs.map((ref) => {
        const [type, id] = ref.split(":")
        return (
          <li key={ref}>
            <RefName kind={type === "area" ? "area" : "effort"} id={id} />
          </li>
        )
      })}
    </ul>
  )
}
