import { Fact } from "@/components/acts"
import { ReviewThisScope } from "@/components/ReviewThisScope"
import { useScopeAttention } from "@/services/api/standing"
import { agoLabel, formatDay } from "@/lib/date"

/**
 * Whether anyone has looked at this scope — the attention failure S17 keeps
 * apart from anything being late, said on the scope itself. Nothing while there
 * is no cadence to fall behind and no review to report.
 */
export function ReviewFact({
  type,
  id,
  onOpen,
}: {
  type: "area" | "effort"
  id: string
  onOpen: () => void
}) {
  const { data: att } = useScopeAttention(type, id)
  if (!att) return null
  if (att.overdue_by != null)
    return (
      <Fact tone="late" onOpen={onOpen}>
        Review overdue{att.overdue_by > 0 ? ` ${att.overdue_by}d` : ""}
      </Fact>
    )
  if (att.last_examined) {
    const ago = agoLabel(att.last_examined)
    return <Fact onOpen={onOpen}>Reviewed {ago === "today" ? "today" : `${ago} ago`}</Fact>
  }
  if (att.cadence)
    return (
      <Fact tone="warn" onOpen={onOpen}>
        Never reviewed
      </Fact>
    )
  return null
}

/**
 * Examine this scope, now — from the period since it was last examined, which
 * is what S20 asks a review to cover; a review that started a month back
 * whatever had happened claimed a period nobody chose.
 */
export function ReviewNow({ type, id }: { type: "area" | "effort"; id: string }) {
  const { data: att } = useScopeAttention(type, id)
  return <ReviewThisScope type={type} id={id} since={att?.last_examined ?? null} />
}

/** What the Review sheet says above its cadence field. */
export function ReviewSummary({ type, id }: { type: "area" | "effort"; id: string }) {
  const { data: att } = useScopeAttention(type, id)
  if (!att) return null
  return (
    <p className="text-xs text-slate-500">
      {att.last_examined ? `Last examined ${formatDay(att.last_examined)}.` : "Never examined."}{" "}
      {att.cadence
        ? `Expected ${att.cadence}${att.inherited ? ", inherited from above" : ""}.`
        : "No cadence here or above, so nothing will ask."}
    </p>
  )
}
