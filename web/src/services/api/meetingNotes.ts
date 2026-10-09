import { moments } from "@/services/api/hooks"
import type { Moment } from "@/services/api/types"

/**
 * The notes for a meeting: the earliest observation written about it.
 *
 * Read, never marked. A meeting holds one notes document, edited over time; the
 * Log beneath holds what came after (a later reflection, a note added a week
 * on). There is no column saying "this one is the notes" — the first thing you
 * wrote about the meeting is, which is also what every meeting already written
 * on turns out to have, so nothing needs migrating to be read this way.
 */
export function notesOf(rows: Moment[] | undefined): Moment | undefined {
  return [...(rows ?? [])]
    .filter((m) => m.kind === "observation")
    .sort((a, b) => a.created_at.localeCompare(b.created_at))[0]
}

/** The query that answers `notesOf` for one meeting. */
export function useMeetingNotes(meetingId: string | null) {
  const q = moments.useList(
    {
      kind: "observation",
      linked_type: "moment",
      linked_id: meetingId ?? "",
      role: "subject",
      limit: "200",
    },
    { enabled: !!meetingId },
  )
  return { notes: meetingId ? notesOf(q.data) : undefined, loading: !!meetingId && q.isLoading }
}
