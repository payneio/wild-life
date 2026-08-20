import { CheckCircle2 } from "lucide-react"
import { Button } from "@/components/ui/primitives"
import { reviews } from "@/services/api/hooks"
import type { Entity, Review } from "@/services/api/types"
import { formatDate } from "@/lib/utils"


// --- Review: a period record ------------------------------------------------
export function ReviewDetail({ entity }: { entity: Entity }) {
  const r = entity as Review
  const update = reviews.useUpdate()
  const period = [r.period_start, r.period_end].filter(Boolean).map((d) => formatDate(d!))
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {period.length > 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs">
            <span className="text-slate-400">Period</span>
            <span className="font-medium text-slate-700">{period.join(" – ")}</span>
          </span>
        )}
        {r.completed_at ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-medium text-emerald-700">
            <CheckCircle2 size={12} /> Completed {formatDate(r.completed_at)}
          </span>
        ) : (
          <Button
            size="sm"
            onClick={() => update.mutate({ id: r.id, body: { completed_at: new Date().toISOString() } })}
          >
            <CheckCircle2 size={14} /> Mark complete
          </Button>
        )}
      </div>
    </div>
  )
}

