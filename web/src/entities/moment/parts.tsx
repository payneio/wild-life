import { useState } from "react"
import { Bot, ChevronRight } from "lucide-react"
import { MomentProse } from "@/components/MomentProse"
import { Wrap } from "@/components/record/fields"
import { RecordSection } from "@/components/record/Record"
import { useField, useFields } from "@/components/record/context"
import {
  addDays,
  dayOf,
  daySpan,
  daysBetween,
  firstDayOf,
  instantToLocalInput,
  lastDay,
  localInputToInstant,
  momentSpan,
  spanLabel,
  type CalendarDay,
  type Instant,
} from "@/lib/date"
import type { Moment } from "@/services/api/types"

/**
 * The pieces both moment representations need.
 *
 * `Detail` renders every kind that is content-in-a-body or content-in-a-link;
 * `Occasion` renders the calendar ones. They share the parts that are facts
 * about *any* moment — when it was, who wrote it, what prose it carries — and
 * differ in what leads. Extracted here rather than exported from either, because
 * whichever exported would be imported by the other and the cycle would be real.
 */

/**
 * When it is, said the way a person says it.
 *
 * The most important fact about a calendar entry was three rows of raw datetime
 * inputs under a heading reading "What happened", below a wall of imported Teams
 * boilerplate. Reading the time off an occasion meant scrolling past everything
 * that did not matter to reach the one thing that did — the layout was ordered
 * by the data model rather than by the question being asked of it.
 *
 * The inputs are still below and still the way you change it. This only *says*
 * it, at the top, where the answer belongs.
 */
export function When() {
  const { row } = useFields([])
  const m = row as unknown as Moment
  const label = spanLabel(momentSpan(m))
  if (!label) return null
  const [day, ...rest] = label.split(" · ")
  return (
    <p className="text-sm text-slate-600">
      <span className="font-medium text-slate-800">{day}</span>
      {rest.length > 0 && <span className="text-slate-500">{` · ${rest.join(" · ")}`}</span>}
    </p>
  )
}

/**
 * Who wrote this, when it was not you — S41.
 *
 * Read-only and absent for your own moments, which is nearly all of them: null
 * means the owner, so a line saying "written by you" on every entry would be
 * noise on 99% of rows to serve the 1%.
 *
 * It says which *credential* wrote it, and deliberately not whose attention it
 * consumed. `domain.md` has not decided that one, and it should not be settled
 * by whichever fact was convenient to store.
 */
export function WrittenBy() {
  const { value } = useField("actor_token_id")
  if (!value) return null
  return (
    <div className="flex items-center gap-1.5 text-xs text-slate-400">
      <Bot size={12} />
      Written by an agent, not by you
    </div>
  )
}

/**
 * An imported description, folded away — unless you are about to need it.
 *
 * What a synced invitation carries is join links, meeting IDs, passcodes and
 * system references — boilerplate the sender's software wrote, not the meeting.
 * Shown in full it filled the screen above every fact worth reading. Authored
 * prose is never folded: you wrote it, so it *is* the content.
 *
 * `defaultOpen` is how the occasion surface says "this has not happened yet".
 * The same wall of Teams boilerplate that is noise on a meeting three weeks gone
 * contains the join link on one starting in ten minutes, and the reader's job
 * decides which it is — not the length of the string.
 *
 * It renders when empty, which is the whole point of it. Hiding the editor
 * until the body was non-empty meant a slot you had just created — the case
 * where you most want to write — offered nowhere to write, and no way to
 * reach one: the field appeared only once it held text it gave you no way to
 * enter. An empty editor is not clutter on the one surface whose question is
 * "what happened?".
 */
export function Description({ defaultOpen = false }: { defaultOpen?: boolean }) {
  const { row } = useFields(["body"])
  const m = row as unknown as Moment
  const body = (m.body || "").trim()
  const boilerplate = m.source === "imported" && body.length > 240
  const [open, setOpen] = useState(defaultOpen || !boilerplate)
  // An imported description is the *sender's*: `calendar_mail` rewrites `body`
  // from the wire on every newer SEQUENCE, so an empty editor here would invite
  // notes into a field the organiser's next update erases. Nothing of theirs to
  // show means nothing to show. Yours go in the Log band.
  if (!body && m.source === "imported") return null
  if (!boilerplate) {
    return (
      <RecordSection columns={false}>
        <Body label="Description" minRows={4} />
      </RecordSection>
    )
  }
  return (
    <RecordSection columns={false}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex items-center gap-1.5 text-xs text-slate-400 transition hover:text-slate-600"
      >
        <ChevronRight size={13} className={open ? "rotate-90 transition" : "transition"} />
        Details from the invitation
      </button>
      {open && <Body minRows={4} />}
    </RecordSection>
  )
}

/**
 * A moment's text, on its own record. Not `F.Textarea`: the text owns its
 * mention links, so a save writes both (`MomentProse`). Lines join as standard
 * markdown reads them, for journal text imported wrapped at a fixed width.
 */
export function Body({ label, minRows, placeholder }: { label?: string; minRows?: number; placeholder?: string }) {
  const { row, save } = useFields(["body"])
  return (
    <Wrap label={label} full>
      <MomentProse moment={row as unknown as Moment} save={save} minRows={minRows} placeholder={placeholder} joinLines />
    </Wrap>
  )
}

/**
 * The act, and where it came from — quiet, and inside a fold.
 *
 * Both are read-only on purpose. `kind` is written by the surface that created
 * the moment and never asked of the user — a hand-set facet does not get set,
 * which is what left `Event.event_type` null on 1,283 of 1,332 rows. The one
 * kind a reader may legitimately resolve is `capture`, and the Inbox is the
 * surface for it. `source_ref` names the row this was backfilled from. It no
 * longer links anywhere: the surfaces it pointed at are retired, and a moment's
 * route is a fact about the moment rather than about the row it was derived
 * from.
 */
export function Provenance({ label }: { label: string }) {
  const { row } = useFields(["kind", "source", "source_ref"])
  const m = row as unknown as Moment
  return (
    <p className="text-[11px] text-slate-400">
      {label} · {m.source}
    </p>
  )
}

/**
 * When it is, edited — at an instant, or on days, and the switch between them.
 *
 * Shared by every moment layout, because every moment has the two precisions
 * and a raw field per column let a day be given a timestamp. Read and written as
 * the API stores it (`api/src/wild_life/days.py`): a span of days is first and
 * last day, inclusive here and exclusive on the wire, and a day is never turned
 * into an instant to be shown. Setting a start of one kind clears the other
 * pair on the server.
 *
 * Moving the start carries the end with it, as dragging on the calendar does.
 */
export function WhenEditor() {
  const { row, save } = useFields(["started_at", "ended_at", "start_day", "end_day"])
  const m = row as unknown as Moment
  const span = momentSpan(m)
  const first = firstDayOf(span)
  if (!first) return null

  const toggle = (
    <label className="flex items-center gap-1.5 text-xs text-slate-500">
      <input
        type="checkbox"
        className="h-3.5 w-3.5"
        checked={!!span.startDay}
        onChange={(e) => {
          if (e.target.checked) {
            const last = span.end ? dayOf(span.end) : first
            save(daySpan(first, last))
          } else {
            save({
              started_at: localInputToInstant(`${first}T09:00`),
              ended_at: localInputToInstant(`${first}T10:00`),
            })
          }
        }}
      />
      all day
    </label>
  )

  if (span.startDay) {
    const last = lastDay(span.startDay, span.endDay)
    return (
      <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
        <input
          type="date"
          aria-label="First day"
          value={first}
          onChange={(e) => {
            if (!e.target.value) return
            const f = e.target.value as CalendarDay
            save(daySpan(f, addDays(f, daysBetween(first, last))))
          }}
          className={WHEN_INPUT}
        />
        <span className="text-slate-400">through</span>
        <input
          type="date"
          aria-label="Last day"
          value={last}
          min={first}
          onChange={(e) => {
            if (!e.target.value) return
            save(daySpan(first, e.target.value as CalendarDay))
          }}
          className={WHEN_INPUT}
        />
        {toggle}
      </div>
    )
  }

  const start = span.start as Instant
  const end = span.end
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
      <LocalDateTime
        key={`s:${start}`}
        label="Starts"
        value={start}
        onCommit={(next) => {
          // Keep the length: moving a meeting does not change how long it is.
          const shift = end ? new Date(end).getTime() - new Date(start).getTime() : null
          save({
            started_at: next,
            ...(shift !== null
              ? { ended_at: new Date(new Date(next).getTime() + shift).toISOString() }
              : {}),
          })
        }}
      />
      <span className="text-slate-400">–</span>
      <LocalDateTime
        key={`e:${end}`}
        label="Ends"
        value={end}
        min={instantToLocalInput(start)}
        onCommit={(next) => save({ ended_at: next })}
      />
      {toggle}
    </div>
  )
}

const WHEN_INPUT =
  "rounded-lg border border-slate-200 bg-surface px-2 py-0.5 text-sm text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"

/** A datetime-local input written when you leave it, not per segment typed. */
function LocalDateTime({
  label,
  value,
  min,
  onCommit,
}: {
  label: string
  value: Instant | null
  min?: string
  onCommit: (next: Instant) => void
}) {
  const [draft, setDraft] = useState(instantToLocalInput(value))
  const commit = () => {
    const next = localInputToInstant(draft)
    if (next && draft !== instantToLocalInput(value)) onCommit(next)
  }
  return (
    <input
      type="datetime-local"
      aria-label={label}
      value={draft}
      min={min}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && commit()}
      className={WHEN_INPUT}
    />
  )
}
