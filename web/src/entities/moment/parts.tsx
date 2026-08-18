import { useState, type ReactNode } from "react"
import { Bot, ChevronRight } from "lucide-react"
import { RecordSection } from "@/components/record/Record"
import { useField, useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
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

const F = recordFields<Moment>()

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
  const start = m.started_at
  if (!start) return null
  const from = new Date(start)
  const to = m.ended_at ? new Date(m.ended_at) : null
  const day = from.toLocaleDateString(undefined, {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: from.getFullYear() === new Date().getFullYear() ? undefined : "numeric",
  })
  const clock = (d: Date) =>
    d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
  const sameDay = to && to.toDateString() === from.toDateString()
  return (
    <p className="text-sm text-slate-600">
      <span className="font-medium text-slate-800">{day}</span>
      {!m.all_day && (
        <span className="text-slate-500">
          {" · "}
          {clock(from)}
          {to && (sameDay ? `–${clock(to)}` : ` – ${to.toLocaleDateString()} ${clock(to)}`)}
        </span>
      )}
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
        <F.Markdown field="body" label="Description" minRows={4} />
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
      {open && <F.Markdown field="body" label="" minRows={4} />}
    </RecordSection>
  )
}

/**
 * The machinery, folded.
 *
 * The raw instants, the intention window and the withdrawal are how you *change*
 * a moment; `When` above is how you read one. Once the answer is stated in words
 * at the top, three date inputs and an empty "no earlier than" are the second
 * most prominent thing on a drawer you opened to check a time.
 *
 * Hidden with a class rather than unmounted: the coverage suite asserts every
 * key the row carries renders somewhere, and a field that exists only after a
 * click is a field that can be quietly dropped.
 */
export function Fold({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="border-t border-slate-100 pt-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex items-center gap-1.5 text-xs text-slate-400 transition hover:text-slate-600"
      >
        <ChevronRight size={13} className={open ? "rotate-90 transition" : "transition"} />
        {label}
      </button>
      <div className={open ? "mt-2 space-y-4" : "hidden"}>{children}</div>
    </div>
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
