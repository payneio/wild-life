import { useNavigate } from "react-router-dom"
import { ClipboardCheck } from "lucide-react"
import { addDays, today } from "@/lib/date"
import { reviews } from "@/services/api/hooks"
import type { EntityType, Review } from "@/services/api/types"

/**
 * Examine this scope, now — S20.
 *
 * `ReviewsPage` offers the periodic rituals (daily…quarterly) and its own comment
 * says the entity-scoped types are "made from that entity". Nothing on an entity
 * made one, so that sentence described an affordance that did not exist, and a
 * scope could not be examined from the place you are standing when you examine
 * it.
 *
 * The review opens rather than staying put: unlike a capture, this is a thing
 * you are about to write into — observations, decisions, risks — so landing in
 * it is the point.
 *
 * It arrives already naming this scope. That is not a shortcut for typing; it is
 * the reason the review counts. Examination is recorded in `entities_reviewed`,
 * and a review that named nothing would examine nothing while looking, to the
 * dashboard, exactly like one that did.
 */
export function ReviewThisScope({
  type,
  id,
  since,
}: {
  type: Extract<EntityType, "area" | "program" | "project">
  id: string
  /** Last examination, if any — the period this review covers starts there. */
  since?: string | null
}) {
  const navigate = useNavigate()
  const create = reviews.useCreate()

  const start = () => {
    const end = today()
    create.mutate(
      {
        review_type: type,
        // Since the last look, or the last month if there has never been one.
        // A period is a claim about what was covered, so it should not silently
        // start at an arbitrary boundary that predates the previous review.
        period_start: since ?? addDays(end, -30),
        period_end: end,
        entities_reviewed: [`${type}:${id}`],
      },
      { onSuccess: (r: Review) => navigate(`/reviews/${r.id}`) },
    )
  }

  return (
    <button
      type="button"
      disabled={create.isPending}
      onClick={start}
      className="flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200 disabled:opacity-40"
    >
      <ClipboardCheck size={12} />
      Review this {type}
    </button>
  )
}
