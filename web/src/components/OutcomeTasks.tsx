import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Circle, CircleCheck, CircleX } from "lucide-react"
import { apiClient } from "@/services/api/client"
import { routeFor } from "@/services/api/routes"
import type { EntityType, Task } from "@/services/api/types"

/**
 * What is left before this — S15's other direction.
 *
 * A task has been able to name what it serves since the means-end edge was
 * written. From the objective there was no way back, so the question the edge
 * exists to answer could only be asked from the end that already knew.
 *
 * Open first, and **no progress bar** — deliberately. Contribution is not
 * satisfaction: drafting, editing and submitting do not publish the paper, and
 * a percentage here would say they do. The list answers "what is left", and the
 * claim's truth stays where it belongs, on the claim.
 */
export function OutcomeTasks({ outcomeId }: { outcomeId: string }) {
  const { data: tasks } = useQuery({
    queryKey: ["outcomes", outcomeId, "tasks"],
    queryFn: () => apiClient.get<Task[]>(`/outcomes/${outcomeId}/tasks`),
  })

  if (!tasks || tasks.length === 0) {
    return (
      <p className="text-xs text-slate-400">
        No task serves this yet — a task or a course names what it is for from its own page.
      </p>
    )
  }

  return (
    <ul className="space-y-1">
      {tasks.map((t) => {
        // Finished and let go are different answers to "what is left": a
        // dropped task served nothing, and the claim may still need it done.
        const done = t.ending != null
        return (
          <li key={t.id}>
            <Link
              to={routeFor("task" as EntityType, t.id) ?? "/tasks"}
              className="flex items-center gap-2 rounded-lg px-2 py-1 text-sm transition hover:bg-slate-50"
            >
              {t.ending === "discharged" ? (
                <CircleCheck size={13} className="shrink-0 text-emerald-500" />
              ) : done ? (
                <CircleX size={13} className="shrink-0 text-slate-400" />
              ) : (
                <Circle size={13} className="shrink-0 text-slate-300" />
              )}
              <span
                className={
                  done
                    ? "min-w-0 flex-1 truncate text-slate-400 line-through"
                    : "min-w-0 flex-1 truncate text-slate-700"
                }
              >
                {t.title}
              </span>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
