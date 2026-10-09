import { type ReactNode } from "react"
import { Link } from "react-router-dom"
import { ExternalLink, NotebookPen } from "lucide-react"
import { Series } from "@/components/calendar/Series"
import { Button } from "@/components/ui/primitives"
import { Settle } from "@/entities/moment/Occasion"
import { firstLine } from "@/lib/moments"
import { useCalendarRecord } from "@/services/api/hooks"
import { useMeetingNotes } from "@/services/api/meetingNotes"

/**
 * A meeting, glanced at from the calendar.
 *
 * The calendar is where you schedule: what a click there asks is *when is it,
 * where, am I going* — so this answers that, and nothing is written here.
 * Writing is the meeting's own page, full width, reached in one click: "Take
 * notes" lands with the cursor in its notes, "Open" lands on the page. From
 * anywhere else — the timeline, search, a journal entry — a meeting opens as
 * that page directly, because there you came for what it held, not for where it
 * sits among other meetings (2026-10-09).
 */
export function OccasionSummary({
  title,
  start,
  end,
  allDay,
  ruleId,
  momentId,
  page,
  description,
  extra,
}: {
  title: string | null
  start: string
  end: string | null
  allDay: boolean
  ruleId: string | null
  /** Null for a projection: nothing has happened to it, so it has no row. */
  momentId: string | null
  /** The meeting's full page. */
  page: string
  /** The invitation's text, where a join link usually is. */
  description?: string | null
  /** What the calendar may still change here: all day, delete. */
  extra?: ReactNode
}) {
  const record = useCalendarRecord(momentId).data
  const { notes } = useMeetingNotes(momentId)
  const begun = new Date(start) <= new Date()
  const location = record?.location?.trim() ?? ""
  const url = /^https?:\/\/\S+$/.test(location) ? location : findUrl(description)
  const withNotes = `${page}${page.includes("?") ? "&" : "?"}notes`
  const noted = notes?.body ? firstLine(notes.body) : ""

  return (
    <div className="space-y-3">
      <div>
        <h2 className="text-lg font-semibold text-slate-900">{title ?? "(untitled)"}</h2>
        <p className="mt-0.5 text-sm text-slate-600">{when(start, end, allDay)}</p>
        {location && location !== url && (
          <p className="mt-0.5 text-sm text-slate-500">{location}</p>
        )}
      </div>
      {ruleId && <Series ruleId={ruleId} />}
      {url && !begun && (
        <a
          href={url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-sm font-medium text-indigo-700 hover:underline"
        >
          <ExternalLink size={14} /> Join
        </a>
      )}
      {momentId && !begun && <Settle momentId={momentId} />}
      {noted && (
        <p className="text-sm text-slate-600">
          <span className="text-slate-400">Notes · </span>
          {noted}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Link to={withNotes}>
          <Button>
            <NotebookPen size={15} /> {noted ? "Continue notes" : "Take notes"}
          </Button>
        </Link>
        <Link to={page}>
          <Button variant="secondary">Open</Button>
        </Link>
        {extra}
      </div>
    </div>
  )
}

/** The first link in an invitation's text — where a Teams or Zoom join URL is. */
function findUrl(text: string | null | undefined): string | null {
  return /https?:\/\/[^\s<>)"]+/.exec(text ?? "")?.[0] ?? null
}

function when(start: string, end: string | null, allDay: boolean): string {
  const from = new Date(start)
  const day = from.toLocaleDateString(undefined, {
    weekday: "long",
    day: "numeric",
    month: "long",
  })
  if (allDay) return day
  const clock = (d: Date) =>
    d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
  return `${day} · ${clock(from)}${end ? `–${clock(new Date(end))}` : ""}`
}
