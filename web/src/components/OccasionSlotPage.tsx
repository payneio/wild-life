import { useState } from "react"
import { Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom"
import { ChevronLeft } from "lucide-react"
import { Series } from "@/components/calendar/Series"
import { MeetingNotes } from "@/components/MeetingNotes"
import { EmptyState } from "@/components/ui/primitives"
import { useEditOccurrence } from "@/services/api/hooks"
import { useOccurrenceSlot } from "@/services/api/slots"
import { asInstant, formatDay, type Instant } from "@/lib/date"
import type { Occurrence } from "@/services/api/types"

/**
 * A meeting's page while it is still a projection — `/moments/slot/:ruleId?occ=…`.
 *
 * The same page a stored meeting has, for the one that nothing has happened to
 * yet: what it is, when, its series, and its notes. Looking creates nothing.
 * The first word written does — writing about this Thursday is what happens to
 * it — and the page stays where it is while you keep typing; the next visit
 * finds the row and opens the full record.
 */
export function OccasionSlotPage() {
  const { ruleId } = useParams()
  const [sp] = useSearchParams()
  const occ = asInstant(sp.get("occ"))
  const { slot, isLoading } = useOccurrenceSlot(ruleId, occ)
  if (isLoading && !slot) return <EmptyState>Loading…</EmptyState>
  if (!slot || !ruleId || !occ) return <EmptyState>That meeting is no longer on the calendar.</EmptyState>
  return <SlotBody key={occ} slot={slot} ruleId={ruleId} occ={occ} focus={sp.has("notes")} />
}

function SlotBody({
  slot,
  ruleId,
  occ,
  focus,
}: {
  slot: Occurrence
  ruleId: string
  occ: Instant
  focus: boolean
}) {
  const navigate = useNavigate()
  const materialise = useEditOccurrence()
  // Decided once, on arrival: a row made by the notes below must not swap the
  // page out from under the sentence being typed.
  const [stored] = useState(slot.moment_id ?? null)
  if (stored) return <Navigate to={`/moments/${stored}${focus ? "?notes" : ""}`} replace />

  const back = () => {
    const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0
    if (idx > 0) navigate(-1)
    else navigate("/calendar")
  }

  // Idempotent on the pair, so two quick saves give one occurrence a row
  // rather than growing a second.
  const ensureMeeting = async () => {
    const got = await materialise.mutateAsync({
      scope: "this",
      rule_id: ruleId,
      occurrence_at: occ,
      changes: {},
    })
    if (!got.moment_id) throw new Error("the occurrence did not become a row")
    return got.moment_id
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <button
        onClick={back}
        className="inline-flex items-center gap-1 text-sm text-slate-500 transition hover:text-slate-800"
      >
        <ChevronLeft size={16} /> Back
      </button>
      <div className="space-y-1.5">
        <h1 className="text-xl font-semibold text-slate-900">{slot.title ?? "(untitled)"}</h1>
        <p className="text-sm text-slate-600">{when(slot)}</p>
        <Series ruleId={ruleId} />
      </div>
      <MeetingNotes meetingId={null} ensureMeeting={ensureMeeting} autoFocus={focus} />
    </div>
  )
}

function when(o: Occurrence): string {
  if (o.all_day) return formatDay(o.start_at as Instant)
  const clock = (s: string) =>
    new Date(s).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
  return `${formatDay(o.start_at as Instant)} · ${clock(o.start_at)}${o.end_at ? `–${clock(o.end_at)}` : ""}`
}
