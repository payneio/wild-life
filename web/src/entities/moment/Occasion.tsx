import { useState } from "react"
import { useSearchParams } from "react-router-dom"
import { MeetingNotes } from "@/components/MeetingNotes"
import { useMeetingNotes } from "@/services/api/meetingNotes"
import { CalendarClock, MapPin, MapPinPlus, Send, UserPlus, X } from "lucide-react"
import { InHeader, Record, RecordLog, RecordSection } from "@/components/record/Record"
import { EntityCombobox } from "@/components/EntityCombobox"
import { GuestsPanel } from "@/components/calendar/GuestsPanel"
import { Series } from "@/components/calendar/Series"
import { MentionChip } from "@/components/MentionChip"
import { MomentDischarges } from "@/components/MomentDischarges"
import { MomentGenerates } from "@/components/MomentGenerates"
import { Segmented } from "@/components/detail/kit"
import { Button } from "@/components/ui/primitives"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import {
  useCalendarRecord,
  useMomentGuests,
  useSendInvites,
  useSetRsvp,
  useShareMoment,
} from "@/services/api/hooks"
import { useEntityResolver, type MentionResult } from "@/services/api/mentions"
import { REGISTRY } from "@/services/api/registry"
import { showActionToast } from "@/lib/toast"
import {
  addDays,
  compareDays,
  dayOf,
  daysBetween,
  instantToLocalInput,
  lastDayOf,
  localInputToInstant,
  startOfDay,
  type CalendarDay,
  type Instant,
} from "@/lib/date"
import { Description, Provenance, WrittenBy } from "@/entities/moment/parts"
import { MoreActs } from "@/components/acts"
import { Sheet } from "@/components/Sheet"
import type { CalendarRecord, Entity, Moment, MomentLink } from "@/services/api/types"

const F = recordFields<Moment>()

/**
 * An occasion — a thing you are about to be in, are in, or just were.
 *
 * Its own representation rather than a branch inside the generic moment record,
 * because `ui-architecture.md`'s test for a bespoke view is a structural
 * property and this object has the one it names: **temporality**. It is one of
 * exactly two kinds with an `ended_at` (1,276 of 1,318 carry one; nothing but
 * `visit` ever has), the only kind with a projection outside this system, and
 * the only kind that recurs. None of that is true of a dose or a reflection, and
 * a layout serving all three ranked nothing for any of them.
 *
 * **The lead moves with the clock**, which is the deliberate part. Before it
 * starts, the job is *settle the outside world* — reply, invite, get the join
 * link. Once it has, the job is *what happened*, and 870 of 1,311 past
 * occasions had nothing written on them while the composer sat below five empty
 * section headings. Those are different jobs, they are disjoint, and which one
 * you have is a fact the row already knows.
 *
 * It is one surface rather than two because S33 — notes taken *during* the
 * meeting you are in — wants exactly what "after" wants. During and after
 * differ in urgency, not in affordance.
 */
export function OccasionDetail({
  entity,
  onClose,
  onDelete,
}: {
  entity: Entity
  onClose: () => void
  onDelete?: () => void
}) {
  const m = entity as Moment
  // Has it begun? The whole of the state machine. `started_at` is set on every
  // occasion, so there is no third case to handle — an occasion with no instant
  // is not a calendar entry.
  const begun = !m.started_at || new Date(m.started_at) <= new Date()
  const { notes } = useMeetingNotes(m.id)
  // "Take notes" from the calendar lands here with the cursor in them.
  const [params] = useSearchParams()
  const focusNotes = params.has("notes")
  const [open, setOpen] = useState<"cancel" | "guests" | null>(null)
  const close = () => setOpen(null)

  return (
    <Record
      def={REGISTRY.moment}
      entity={entity}
      onClose={onClose}
      onDelete={onDelete}
      ownsLog
      omit={[
        // A moment's place in a series: which rule, and which projected slot it
        // stands in for. Written by a scoped edit on the calendar, never by
        // hand — re-pointing an occurrence at another series would be editing an
        // identity rather than a fact, and `occurrence_at` must stay the
        // *original* instant or the slot loses its name.
        "rule_id",
        "occurrence_at",
      ]}
    >
      <Brief momentId={m.id} />

      {/* Before: settle what is still open with other people. After: it is
          gone entirely — replying to a meeting you have already attended is an
          affordance that answers nothing, and it was most of what this record
          offered. */}
      {!begun && <Settle momentId={m.id} />}

      {/* The invitation's own text — what one you send carries. Before it
          starts it sits above the notes: the wall of Teams boilerplate that is
          noise on a meeting three weeks gone holds the join link on one
          starting in ten minutes. */}
      {!begun && <Description defaultOpen />}

      {/* The notes: one document per meeting, saved as you type (S33). After
          it has begun they lead — this is the job; before, they are where an
          agenda goes, below what still has to be settled. */}
      <MeetingNotes meetingId={m.id} autoFocus={focusNotes} />

      {begun && (
        <>
          <WhatCameOfThis momentId={m.id} />
          <Description />
        </>
      )}

      {/* Everything else written about it, later or by others. The notes are
          above, so not again here. */}
      <RecordLog type="moment" id={m.id} exclude={notes?.id} />

      <Provenance label="Occasion" />

      <InHeader>
        <MoreActs
          items={[
            [m.withdrawn_at ? "Cancelled…" : "Call this off…", () => setOpen("cancel")],
            // Once it has happened, who replied is machinery rather than news:
            // the brief already says who was there. Before, it is in `Settle`.
            ...(begun ? ([["Guests", () => setOpen("guests")]] as [string, () => void][]) : []),
          ]}
        />
      </InHeader>
      {/* Deciding not to go is an act and is recorded. Letting a date pass is
          a silence, and *that* is derived — S27. */}
      <Sheet open={open === "cancel"} title="Call this off" onClose={close}>
        <Cancel />
      </Sheet>
      <Sheet open={open === "guests"} title="Guests" onClose={close}>
        <GuestsPanel momentId={m.id} />
      </Sheet>
    </Record>
  )
}

/**
 * What this occasion is, in the four facts it already knows.
 *
 * Every part of this was in the database and three of the four were unrendered.
 * `calendar_records.location` is populated on 620 of 1,284 records and no
 * surface in `web/` read it — so "where is this?" was unanswerable on nearly
 * half of them, while the record found room for two permanently-empty section
 * headings. They are not boilerplate: street addresses, venue names, "Zoom",
 * and join URLs.
 */
function Brief({ momentId }: { momentId: string }) {
  const { row } = useFields([])
  const m = row as unknown as Moment
  const record = useCalendarRecord(momentId).data

  return (
    <div className="space-y-1.5">
      <F.Title field="title" placeholder="Untitled" />
      <Cancelled />
      <WhenEditor />
      <Where momentId={momentId} record={record ?? null} />
      <Who attendeeCount={(record?.attendees ?? []).length} />
      {m.rule_id && <Series ruleId={m.rule_id} />}
      <WrittenBy />
    </div>
  )
}

/**
 * When it runs — the fact the page leads with, so it is edited where it is
 * read rather than inside a fold at the bottom.
 *
 * All-day spans are edited as the days they cover. The stored end is the next
 * midnight (iCalendar's DTEND, which FullCalendar draws from), so a picker
 * bound to the column would ask you for the 12th to mean "through the 11th".
 * Moving the start carries the end with it, as dragging on the calendar does.
 */
function WhenEditor() {
  const { row, save } = useFields(["started_at", "ended_at", "all_day"])
  const m = row as unknown as Moment
  if (!m.started_at) return null
  const start = m.started_at as Instant
  const end = (m.ended_at ?? null) as Instant | null

  const toggle = (
    <label className="flex items-center gap-1.5 text-xs text-slate-500">
      <input
        type="checkbox"
        className="h-3.5 w-3.5"
        checked={m.all_day}
        onChange={(e) => {
          const first = dayOf(start)
          if (e.target.checked) {
            const last = end ? dayOf(end) : first
            save({ all_day: true, ...daySpan(first, compareDays(last, first) < 0 ? first : last) })
          } else {
            save({
              all_day: false,
              started_at: localInputToInstant(`${first}T09:00`),
              ended_at: localInputToInstant(`${first}T10:00`),
            })
          }
        }}
      />
      all day
    </label>
  )

  if (m.all_day) {
    const first = dayOf(start)
    const last = lastDayOf(start, end)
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
            const l = e.target.value as CalendarDay
            save(daySpan(first, compareDays(l, first) < 0 ? first : l))
          }}
          className={WHEN_INPUT}
        />
        {toggle}
      </div>
    )
  }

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

/** The columns for an all-day span over these days, inclusive. One day has no
 *  end, as a single all-day drag has always been written. */
function daySpan(first: CalendarDay, last: CalendarDay) {
  return {
    started_at: startOfDay(first),
    ended_at: last === first ? null : startOfDay(addDays(last, 1)),
  }
}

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

/**
 * Where it is — and, until now, the one fact about an occasion you could read
 * and not write.
 *
 * **Two things are shown on one line because they are two different facts.** A
 * `place` link names a Location in this system — somewhere with a fence, a
 * history of visits, other moments (S25, S30). The string beside it is
 * iCalendar's `LOCATION`: a room name, an address, a join URL, the wire form the
 * organiser's software sent. Neither substitutes for the other, and this is the
 * same line `Who` already draws between a person and an attendee address.
 *
 * The string is read-only on a meeting somebody else convened, for the reason
 * `Description` gives: `calendar_mail` rewrites it from the wire on every newer
 * SEQUENCE, so an editor there invites you to type into a field their next
 * update erases. Linking a place is always yours to do — that link is ours.
 */
function Where({ momentId, record }: { momentId: string; record: CalendarRecord | null }) {
  const { row, save } = useFields(["links"])
  const resolve = useEntityResolver()
  const share = useShareMoment()
  const links = (row.links as MomentLink[] | null) ?? []
  const places = links.filter((l) => l.role === "place")
  const [picking, setPicking] = useState(false)
  const [draft, setDraft] = useState<string | null>(null)

  const location = record?.location ?? ""
  // Theirs to say, not ours — see the docstring.
  const theirs = !!record?.organizer

  const addPlace = (r: MentionResult) => {
    setPicking(false)
    if (links.some((l) => l.role === "place" && l.entity_type === r.type && l.entity_id === r.id))
      return
    save({ links: [...links, { role: "place", entity_type: r.type, entity_id: r.id }] })
  }
  const dropPlace = (l: MomentLink) =>
    save({
      links: links.filter(
        (x) => !(x.role === "place" && x.entity_type === l.entity_type && x.entity_id === l.entity_id),
      ),
    })

  const commit = () => {
    const next = (draft ?? "").trim()
    setDraft(null)
    if (next !== location) share.mutate({ id: momentId, location: next || null })
  }

  // Whether the row has anything to say yet. It is still drawn when it hasn't:
  // "nowhere to say where" is the defect being fixed, and a control that
  // appears only once the fact exists is a control that cannot record it.
  const empty = !location && places.length === 0

  return (
    <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-sm text-slate-600">
      <MapPin size={13} className="shrink-0 text-slate-400" />
      {places.map((l) => (
        <span key={`${l.entity_type}:${l.entity_id}`} className="flex items-center gap-1">
          <MentionChip
            type={l.entity_type}
            id={l.entity_id}
            label={resolve(l.entity_type, l.entity_id) ?? "…"}
          />
          <button
            type="button"
            className="text-slate-300 transition hover:text-red-600"
            title="Not there after all"
            onClick={() => dropPlace(l)}
          >
            <X size={11} />
          </button>
        </span>
      ))}

      {draft !== null && !theirs ? (
        <input
          autoFocus
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") commit()
            if (e.key === "Escape") setDraft(null)
          }}
          onBlur={commit}
          placeholder="Room, address, or a link…"
          aria-label="Where is it?"
          className="min-w-48 flex-1 rounded-lg border border-slate-200 bg-surface px-2 py-0.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
        />
      ) : location ? (
        <LocationText
          location={location}
          onEdit={theirs ? undefined : () => setDraft(location)}
        />
      ) : (
        // Empty, so the one affordance is spelled out rather than left as an
        // icon. On somebody else's meeting it opens the picker instead of the
        // text field: the string is theirs, the link is ours.
        empty && (
          <button
            type="button"
            onClick={() => (theirs ? setPicking(true) : setDraft(""))}
            className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500 transition hover:bg-slate-200"
          >
            where?
          </button>
        )
      )}

      {picking ? (
        <EntityCombobox
          intent="reference"
          type="location"
          allowCreate
          placeholder="One of your places…"
          onSelect={addPlace}
          onClose={() => setPicking(false)}
        />
      ) : (
        // Hidden only where the "where?" button above is already this button.
        (!theirs || !empty) && (
          <button
            type="button"
            onClick={() => setPicking(true)}
            title="Link one of your places"
            aria-label="Link one of your places"
            className="rounded-full p-0.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          >
            <MapPinPlus size={13} />
          </button>
        )
      )}
    </div>
  )
}

/** A URL in the string is the thing you are about to click, so it is a link;
 *  the rest is an address you are about to read off a phone. */
function LocationText({ location, onEdit }: { location: string; onEdit?: () => void }) {
  const url = location.match(/https?:\/\/\S+/)?.[0]
  const text = url ? location.replace(url, "").replace(/[\s:·|-]+$/, "").trim() : location
  return (
    <>
      {text &&
        (onEdit ? (
          <button
            type="button"
            onClick={onEdit}
            className="rounded text-left transition hover:text-slate-900 hover:underline"
          >
            {text}
          </button>
        ) : (
          <span>{text}</span>
        ))}
      {url && (
        <a
          href={url}
          target="_blank"
          rel="noreferrer"
          className="min-w-0 truncate text-indigo-600 hover:underline"
        >
          {url.replace(/^https?:\/\//, "").slice(0, 48)}
        </a>
      )}
    </>
  )
}

/**
 * Who is in it, and what it concerns.
 *
 * The add writes a **`participant`**, which is the link this surface could not
 * previously make: the picker wrote `subject` unconditionally, so the one role
 * an occasion actually carries — 118 of its 157 links — was displayable and
 * unenterable. S8 (an evening with a friend, recorded afterwards) and S25
 * (everything with someone) both turn on being able to say who was there.
 *
 * Attendee addresses are counted, never conflated: an address is a string the
 * organiser's software sent and a person is an object in this system, and 275
 * occasions carry the first with none of the second. Saying so is the honest
 * report — showing the emails as though they were people is what made S25
 * unanswerable before.
 */
function Who({ attendeeCount }: { attendeeCount: number }) {
  const { row, save } = useFields(["links"])
  const resolve = useEntityResolver()
  const [picking, setPicking] = useState(false)
  const links = (row.links as MomentLink[] | null) ?? []
  const people = links.filter((l) => l.role === "participant")
  const about = links.filter((l) => l.role === "subject")

  const set = (next: MomentLink[]) => save({ links: next })
  const drop = (l: MomentLink) =>
    set(
      links.filter(
        (x) => !(x.role === l.role && x.entity_type === l.entity_type && x.entity_id === l.entity_id),
      ),
    )
  const add = (role: MomentLink["role"]) => (r: MentionResult) => {
    setPicking(false)
    if (links.some((l) => l.role === role && l.entity_type === r.type && l.entity_id === r.id))
      return
    set([...links, { role, entity_type: r.type, entity_id: r.id }])
  }

  const chip = (l: MomentLink) => (
    <span key={`${l.role}:${l.entity_type}:${l.entity_id}`} className="flex items-center gap-1">
      <MentionChip
        type={l.entity_type}
        id={l.entity_id}
        label={resolve(l.entity_type, l.entity_id) ?? "…"}
      />
      <button
        type="button"
        className="text-slate-300 transition hover:text-red-600"
        title="Remove"
        onClick={() => drop(l)}
      >
        <X size={11} />
      </button>
    </span>
  )

  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-1.5 text-sm text-slate-600">
        <span className="text-slate-400">with</span>
        {people.map(chip)}
        {attendeeCount > people.length && (
          <span
            className="text-xs text-slate-400"
            title="Addresses the organiser's software sent. An address is not a person until someone says who it is."
          >
            {people.length > 0 ? "+" : ""}
            {attendeeCount - people.length} by email
          </span>
        )}
        {picking ? (
          <EntityCombobox
            intent="reference"
            type="person"
            placeholder="Who was there?"
            onSelect={add("participant")}
            onClose={() => setPicking(false)}
          />
        ) : (
          <button
            type="button"
            onClick={() => setPicking(true)}
            className="flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-500 transition hover:bg-slate-200"
          >
            <UserPlus size={11} /> add
          </button>
        )}
      </div>
      {about.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-sm text-slate-600">
          <span className="text-slate-400">about</span>
          {about.map(chip)}
        </div>
      )}
    </div>
  )
}

/** A cancelled occasion says so where you look first, not inside a fold. */
function Cancelled() {
  const { row } = useFields([])
  const m = row as unknown as Moment
  if (!m.withdrawn_at) return null
  return (
    <p className="text-sm font-medium text-red-600">
      Cancelled{m.withdrawal_reason ? ` — ${m.withdrawal_reason}` : ""}
    </p>
  )
}

/**
 * Calling it off, as an act rather than as a datetime.
 *
 * The instant is still the column and still editable beside it — the button is
 * a shortcut onto the same field, not a second writer. What it replaces is a
 * bare `withdrawn_at` picker, which asked a reader to record a decision by
 * typing the time they made it.
 */
function Cancel() {
  const { row, save } = useFields([])
  const m = row as unknown as Moment
  return (
    <RecordSection>
      <div className="sm:col-span-2 flex flex-wrap items-center gap-2">
        <Button
          size="sm"
          variant={m.withdrawn_at ? "secondary" : "primary"}
          onClick={() =>
            save({ withdrawn_at: m.withdrawn_at ? null : new Date().toISOString() })
          }
        >
          <CalendarClock size={14} />
          {m.withdrawn_at ? "It is happening after all" : "Call this off"}
        </Button>
      </div>
      <F.Text field="withdrawal_reason" label="Because" />
      <F.DateTime field="withdrawn_at" label="Called off at" />
    </RecordSection>
  )
}

/**
 * What is still open with other people — S35, S36.
 *
 * The unresolved thing leads and is the only thing given weight; a settled one
 * is a quiet line saying so. Both were previously the same grey block under a
 * heading reading "Shared", which is the shape of a form rather than of an
 * answer, and neither said whether anything was actually waiting on you.
 */
export function Settle({ momentId }: { momentId: string }) {
  const record = useCalendarRecord(momentId).data
  const guests = useMomentGuests(momentId).data ?? []
  const setRsvp = useSetRsvp()
  const send = useSendInvites()
  const share = useShareMoment()
  const [adding, setAdding] = useState("")

  const attendees = record?.attendees ?? []
  // Someone else convened it, so the question is what *I* am replying.
  const theirs = !!record?.organizer
  const replied = record?.rsvp_status && record.rsvp_status !== "needs-action"
  const pending = guests.filter((g) => !g.invited)

  const addGuest = () => {
    const email = adding.trim().toLowerCase()
    if (!email.includes("@")) return
    share.mutate({ id: momentId, attendees: [...attendees, email] })
    setAdding("")
  }

  const doSend = () =>
    send.mutate(momentId, {
      onSuccess: (res) =>
        showActionToast(
          res.disabled
            ? "Mail is off — invitations will send once it's enabled"
            : `Inviting ${pending.length} guest${pending.length === 1 ? "" : "s"}…`,
        ),
    })

  if (theirs) {
    return (
      <div className="space-y-2">
        {!replied ? (
          <div className="space-y-2 rounded-xl border border-amber-200 bg-amber-50 p-3">
            <p className="text-sm font-medium text-amber-900">You haven't replied.</p>
            <Segmented
              options={[
                { value: "accepted", label: "Accept" },
                { value: "tentative", label: "Maybe" },
                { value: "declined", label: "Decline" },
              ]}
              value={record?.rsvp_status ?? "needs-action"}
              onChange={(v) => setRsvp.mutate({ id: momentId, status: v })}
            />
            <p className="text-[11px] text-amber-700">
              From {record?.organizer?.replace(/^mailto:/i, "")}
            </p>
          </div>
        ) : (
          <p className="text-xs text-slate-500">
            You said {record!.rsvp_status === "accepted" ? "yes" : record!.rsvp_status}
            {record!.rsvp_sent_status === record!.rsvp_status
              ? " · the organizer has been told"
              : " · telling the organizer shortly"}
            {" · "}
            <button
              type="button"
              className="text-indigo-600 hover:underline"
              onClick={() => setRsvp.mutate({ id: momentId, status: "needs-action" })}
            >
              change
            </button>
          </p>
        )}
      </div>
    )
  }

  return (
    <div className="space-y-2">
      {pending.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3">
          <p className="text-sm font-medium text-amber-900">
            {pending.length} guest{pending.length === 1 ? " hasn't" : "s haven't"} been invited.
          </p>
          <Button size="sm" disabled={send.isPending} onClick={doSend}>
            <Send size={13} /> {send.isPending ? "Sending…" : "Send invitations"}
          </Button>
        </div>
      )}
      {attendees.length > 0 && pending.length === 0 && (
        <p className="text-xs text-slate-500">
          {attendees.length} guest{attendees.length === 1 ? "" : "s"} invited
        </p>
      )}
      <input
        value={adding}
        onChange={(e) => setAdding(e.target.value)}
        onKeyDown={(e) => e.key === "Enter" && addGuest()}
        onBlur={addGuest}
        placeholder="Invite by email…"
        className="w-full rounded-lg border border-slate-200 bg-surface px-3 py-1.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
      />
      {attendees.length > 0 && <GuestsPanel momentId={momentId} />}
    </div>
  )
}

/**
 * What came of it — S14 and S23, as one band rather than two headings.
 *
 * They were "What this finished" and "What came out of this": two titled
 * sections holding two grey affordances, above the composer, on a record where
 * **no occasion has ever carried either edge**. They are one job — you are
 * writing up a meeting and part of what happened is what you now owe — so they
 * sit under the composer, as two lines, and only after it has begun. Neither is
 * meaningful on a meeting next Thursday.
 */
function WhatCameOfThis({ momentId }: { momentId: string }) {
  return (
    <div className="space-y-2 border-t border-slate-100 pt-3">
      <MomentDischarges momentId={momentId} />
      <MomentGenerates momentId={momentId} />
    </div>
  )
}
