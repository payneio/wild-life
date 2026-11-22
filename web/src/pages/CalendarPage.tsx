import { useMemo, useRef, useState } from "react"
import { Outlet, useNavigate } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { ChevronLeft, ChevronRight, Plus } from "lucide-react"
import FullCalendar from "@fullcalendar/react"
import dayGridPlugin from "@fullcalendar/daygrid"
import timeGridPlugin from "@fullcalendar/timegrid"
import interactionPlugin from "@fullcalendar/interaction"
import listPlugin from "@fullcalendar/list"
import type {
  DateSelectArg,
  DatesSetArg,
  EventClickArg,
  EventDropArg,
  EventInput,
} from "@fullcalendar/core"
import type { DateClickArg, EventResizeDoneArg } from "@fullcalendar/interaction"
import { Button, Modal } from "@/components/ui/primitives"
import { Segmented } from "@/components/detail/kit"
import { QuickCreate } from "@/components/QuickCreate"
import { RecurrenceScopeDialog } from "@/components/RecurrenceScopeDialog"
import { UnscheduledTray } from "@/components/UnscheduledTray"
import { usePersistentState } from "@/lib/persistentState"
import { RepeatPicker } from "@/components/RepeatPicker"
import { cadenceFor, NO_REPEAT, type Repeat } from "@/lib/repeat"
import {
  moments,
  occurrenceKey,
  routines,
  tasks,
  useEditOccurrence,
  useOccurrences,
  type OccurrenceChanges,
} from "@/services/api/hooks"
import {
  SOURCES,
  useCalendarSources,
  type CalendarItem,
} from "@/services/calendar/sources"
import { AGENDA_VIEW, asView, VIEWS, type ViewType } from "@/services/calendar/views"
import { cn } from "@/lib/utils"
import {
  addDays,
  compareDays,
  dayOfDate,
  dayOfDate as ymd,
  daySpan,
  instantOfDate,
  momentSpan,
  spanLabel,
  timeOfDate,
  today,
  type CalendarDay,
  type Instant,
} from "@/lib/date"
import { parseSlotKey, slotFields, slotKeyOf, type SlotKey } from "@/lib/moments"
import type { Occurrence, RecurrenceScope } from "@/services/api/types"


/**
 * One occurrence, already expanded.
 *
 * There is no `rrule` here and no rrule plugin any more: the server expands
 * every series (`GET /occurrences`), so this component stopped being the only
 * thing in the app that knew when a recurring meeting actually happens. A row
 * carries a `moment_id` when something has happened to it and a `rule_id` when
 * it is a projection — both, when it is an exception to a series — and the drag
 * handlers below need exactly that pair to say what they are editing.
 */
function rsvpClass(o: Occurrence): string[] | undefined {
  if (o.rsvp_pending) return ["wl-rsvp-pending"]
  // Only an invitation from someone else has an answer of yours to show —
  // and whose it is is the server's call (`received`), not the organizer's.
  if (!o.calendar?.received) return undefined
  if (o.calendar.rsvp_status === "declined") return ["wl-rsvp-declined"]
  if (o.calendar.rsvp_status === "tentative") return ["wl-rsvp-tentative"]
  return undefined
}

function occurrenceToInput(o: Occurrence): EventInput {
  // A day goes to FullCalendar as the day — `YYYY-MM-DD`, which it never
  // converts. Given the instant a day opens at, it converted it into the
  // reader's zone and cut it to a day, and Julefest, Saturday the 5th by
  // invitation, was drawn on the Friday (2026-11-22). Its end is exclusive,
  // as FullCalendar's and iCalendar's are.
  const when: Pick<EventInput, "start" | "end" | "allDay"> = o.start_day
    ? { start: o.start_day, end: o.end_day ?? addDays(o.start_day, 1), allDay: true }
    : { start: o.start_at ?? undefined, end: o.end_at ?? undefined, allDay: false }
  return {
    id: occurrenceKey(o),
    title: o.title ?? "(untitled)",
    ...when,
    editable: true,
    // How you answered someone else's invitation, drawn the way every calendar
    // draws it: hollow while they wait to hear, hatched for maybe, faded and
    // struck through once you have said no. Filled means it is in your day.
    classNames: rsvpClass(o),
    extendedProps: {
      kind: "occurrence",
      momentId: o.moment_id,
      ruleId: o.rule_id,
      slot: slotKeyOf(o),
      recurring: !!o.rule_id,
    },
  }
}

function itemToInput(it: CalendarItem): EventInput {
  const common = {
    id: it.id,
    title: it.title,
    editable: it.editable,
    backgroundColor: it.color,
    borderColor: it.color,
    extendedProps: { kind: "source", url: it.url },
  }
  if (!it.allDay) {
    return { ...common, start: it.start, end: it.end, allDay: false }
  }
  return { ...common, start: it.start, end: it.end ? addDays(it.end as CalendarDay, 1) : undefined, allDay: true }
}

const LAYERS_KEY = "wild_life_calendar_layers"

/** A drag on a recurring occurrence, held until the user says how far it reaches. */
interface PendingMove {
  ruleId: string
  momentId: string | null
  slot: SlotKey | null
  changes: OccurrenceChanges
  revert: () => void
}

/**
 * The range a single tap proposes.
 *
 * **A tap has to reach this, not only a drag.** FullCalendar's `select` needs a
 * pointer drag, and on touch a *long press* — `longPressDelay` is 1000ms — so on
 * a phone the only gesture for "put something here" was to hold a cell for a
 * second and hope. Nothing said so, and there was no other way in: `select` was
 * the sole route to the create modal, and the agenda is a list with no cell to
 * press at all.
 *
 * It agrees with what `select` produces for a click deliberately: on a desktop
 * both fire for the same click, and two paths from one gesture that proposed
 * different events would be a coin toss over how long the thing you made is.
 * One slot, which is what clicking a timed cell selects; a whole day in a grid
 * that has no times.
 */
const SLOT_MINUTES = 30

function slotFor(date: Date, allDay: boolean) {
  const end = new Date(date)
  if (allDay) end.setDate(end.getDate() + 1)
  else end.setMinutes(end.getMinutes() + SLOT_MINUTES)
  return { start: date.toISOString(), end: end.toISOString(), allDay }
}

/**
 * What a selection says, as the API stores it. An all-day selection is the days
 * it covers — its bounds are local midnights, so `dayOfDate` reads each as the
 * day it opens, and its end is the day after the last, as the API's is.
 */
function selectionSpan({ start, end, allDay }: { start: string; end: string; allDay: boolean }) {
  if (allDay) {
    const first = dayOfDate(new Date(start))
    return daySpan(first, addDays(dayOfDate(new Date(end)), -1))
  }
  return { started_at: start as Instant, ended_at: end as Instant }
}

/** The range the drag selected, shown back as the dialog's title. */
function rangeLabel(sel: { start: string; end: string; allDay: boolean }): string {
  return `New event · ${spanLabel(momentSpan(selectionSpan(sel)), "short")}`
}

export function CalendarPage() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [range, setRange] = useState<{ start?: Instant; end?: Instant }>({})
  const [pendingMove, setPendingMove] = useState<PendingMove | null>(null)
  const [creating, setCreating] = useState<{ start: string; end: string; allDay: boolean } | null>(null)
  const [repeat, setRepeat] = useState<Repeat>(NO_REPEAT)
  // Remember where you left the calendar (view + focused date) across visits.
  const [calView, setCalView] = usePersistentState("calendar:view", "dayGridMonth")
  const [calDate, setCalDate] = usePersistentState<string | null>("calendar:date", null)
  const initialView = asView(calView)
  // Where you left it, honoured — except an agenda left behind, which is a
  // forward-looking list and would open in the past. Then today is where you
  // left off. Read once; FullCalendar owns the date from mount on.
  const [initialDate] = useState<string | undefined>(() =>
    calDate &&
    !(initialView === "agenda" && compareDays(dayOfDate(new Date(calDate)), today()) < 0)
      ? calDate
      : undefined,
  )

  // Drive FullCalendar from our own header/gestures instead of its toolbar.
  const calRef = useRef<FullCalendar>(null)
  const cal = () => calRef.current?.getApi()
  const [title, setTitle] = useState("")
  const [viewType, setViewType] = useState<ViewType>(initialView)
  const [showsToday, setShowsToday] = useState(true)

  /**
   * The day a view switch should land on.
   *
   * FullCalendar carries `currentStart` across a switch, which for a month is
   * the 1st — so Month → Agenda on the 27th opened three weeks back. If the view
   * you're leaving is showing today, today is the day you meant.
   */
  const focusDate = (): Date | undefined => {
    const view = cal()?.view
    if (!view) return undefined
    const now = new Date()
    return now >= view.activeStart && now < view.activeEnd ? now : view.currentStart
  }
  /**
   * What "New" proposes: the next half hour if today is on screen, otherwise
   * nine in the morning on the day you are looking at.
   *
   * A button rather than only a gesture, because the agenda has no cell to tap
   * and a month cell is a poor way to say a time — and because a surface whose
   * only route to creating something is a gesture you have to already know
   * about has, for anyone who does not, no route at all.
   */
  const proposedSlot = () => {
    // A copy: `focusDate` hands back FullCalendar's own `currentStart`.
    const start = new Date(focusDate() ?? new Date())
    if (start.toDateString() === new Date().toDateString()) {
      start.setSeconds(0, 0)
      start.setMinutes(start.getMinutes() + (SLOT_MINUTES - (start.getMinutes() % SLOT_MINUTES)))
    } else {
      start.setHours(9, 0, 0, 0)
    }
    return slotFor(start, false)
  }

  const swipe = useRef<{ x: number; y: number } | null>(null)
  const gridRef = useRef<HTMLDivElement>(null)

  // Page the calendar with a subtle directional slide (dir 1 = next / from the
  // right, -1 = prev / from the left). Respects reduced-motion.
  const paginate = (dir: 1 | -1) => {
    const api = cal()
    if (!api) return
    if (dir > 0) api.next()
    else api.prev()
    const el = gridRef.current?.querySelector<HTMLElement>(".fc-view-harness")
    if (el && !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      el.animate(
        [
          { transform: `translateX(${dir * 20}px)`, opacity: 0 },
          { transform: "translateX(0)", opacity: 1 },
        ],
        { duration: 200, easing: "cubic-bezier(0.32, 0.72, 0, 1)" },
      )
    }
  }

  const [enabled, setEnabled] = useState<Set<string>>(() => {
    try {
      const raw = localStorage.getItem(LAYERS_KEY)
      if (raw) return new Set(JSON.parse(raw) as string[])
    } catch {
      /* default below */
    }
    return new Set(["event", "task", "outcome"])
  })
  const toggle = (key: string) =>
    setEnabled((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      localStorage.setItem(LAYERS_KEY, JSON.stringify([...next]))
      return next
    })

  const showEvents = enabled.has("event")
  const occurrences = useOccurrences(range, showEvents)
  const editOcc = useEditOccurrence()
  const create = moments.useCreate()
  const createSeries = routines.useCreate()
  const taskUpd = tasks.useUpdate()
  const { items, reschedule } = useCalendarSources(range, enabled)

  const invalidate = () => qc.invalidateQueries()

  const fcEvents = useMemo<EventInput[]>(() => {
    const out: EventInput[] = []
    if (showEvents) for (const o of occurrences.data ?? []) out.push(occurrenceToInput(o))
    for (const it of items) out.push(itemToInput(it))
    return out
  }, [showEvents, occurrences.data, items])

  const onDrop = (arg: EventDropArg | EventResizeDoneArg) => {
    const start = arg.event.start
    if (!start) return arg.revert()
    if (arg.event.extendedProps.kind === "source") {
      const item = items.find((i) => i.id === arg.event.id)
      if (!item) return arg.revert()
      reschedule(item, ymd(start), arg.event.allDay ? null : timeOfDate(start))
      invalidate()
      return
    }
    const end = arg.event.end
    const props = arg.event.extendedProps
    // Dropped on the all-day row it is on days now; on the grid, at an hour.
    // Either way the server clears the other pair.
    const changes: OccurrenceChanges = arg.event.allDay
      ? { start_day: dayOfDate(start), end_day: end ? dayOfDate(end) : null }
      : { start_at: instantOfDate(start), ...(end ? { end_at: instantOfDate(end) } : {}) }
    // A row belonging to a series has to say how far the change reaches; a
    // one-off has only itself, so there is nothing to ask.
    if (props.ruleId) {
      setPendingMove({
        ruleId: String(props.ruleId),
        momentId: props.momentId ? String(props.momentId) : null,
        slot: parseSlotKey(props.slot ? String(props.slot) : null),
        changes,
        revert: arg.revert,
      })
      return
    }
    editOcc.mutate({ scope: "this", moment_id: String(props.momentId), changes })
  }

  const onClick = (arg: EventClickArg) => {
    const props = arg.event.extendedProps
    if (props.kind === "source") {
      navigate(String(props.url))
      return
    }
    // A stored occurrence opens itself. A projection has no row to open — and
    // creating one just because you looked at it is exactly what "computed,
    // never materialised" forbids — so it opens the *slot*, addressed by the
    // pair that names it. It used to open the series instead, which is how a
    // Thursday meeting's notes came to be filed on the rule that generates
    // every Thursday; the reader had not chosen that, the routing had.
    const occ = encodeURIComponent(String(props.slot ?? ""))
    if (props.momentId) {
      navigate(`/calendar/${props.momentId}?occ=${occ}`)
    } else if (props.ruleId) {
      navigate(`/calendar/slot/${props.ruleId}?occ=${occ}`)
    }
  }

  const applyMove = async (scope: RecurrenceScope) => {
    if (!pendingMove) return
    const { ruleId, momentId, slot, changes } = pendingMove
    pendingMove.revert()
    setPendingMove(null)
    await editOcc.mutateAsync({
      scope,
      rule_id: ruleId,
      moment_id: momentId,
      ...slotFields(slot),
      changes,
    })
    invalidate()
  }

  return (
    <div className="space-y-3">
      {/* Layer legend — one scrollable row on mobile, wraps on desktop */}
      <div className="flex gap-1.5 overflow-x-auto pb-1 [scrollbar-width:none] sm:flex-wrap sm:overflow-visible sm:pb-0 [&::-webkit-scrollbar]:hidden">
        {[{ key: "event", label: "Events", color: "#4f46e5" }, ...SOURCES].map((s) => {
          const on = enabled.has(s.key)
          return (
            <button
              key={s.key}
              onClick={() => toggle(s.key)}
              className={cn(
                "flex shrink-0 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition",
                on
                  ? "border-slate-300 bg-surface text-slate-700"
                  : "border-slate-200 bg-transparent text-slate-400",
              )}
            >
              <span
                className="h-2.5 w-2.5 rounded-full"
                style={{ backgroundColor: on ? s.color : "transparent", border: `1px solid ${s.color}` }}
              />
              {s.label}
            </button>
          )
        })}
      </div>

      <div className="flex flex-col gap-3 sm:flex-row-reverse">
        <UnscheduledTray />
        <div className="min-w-0 flex-1 rounded-2xl border border-slate-200/80 bg-surface p-3 shadow-soft sm:p-5">
          {/* Custom header: title + Today (+ desktop prev/next) on one line, view
              switcher on its own row on mobile so nothing collides or wraps. */}
          <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex min-w-0 items-center gap-1.5">
              <div className="hidden items-center gap-0.5 sm:flex">
                <button
                  type="button"
                  aria-label="Previous"
                  onClick={() => paginate(-1)}
                  className="rounded-lg p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
                >
                  <ChevronLeft size={18} />
                </button>
                <button
                  type="button"
                  aria-label="Next"
                  onClick={() => paginate(1)}
                  className="rounded-lg p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
                >
                  <ChevronRight size={18} />
                </button>
              </div>
              <h2 className="truncate text-lg font-semibold text-slate-900">{title}</h2>
              {/* Disabled while today is already on screen: a control that
                  can't change anything shouldn't look like it might. */}
              <Button
                variant="secondary"
                size="sm"
                className="ml-1 shrink-0"
                disabled={showsToday}
                title={showsToday ? "Already showing today" : "Jump to today"}
                onClick={() => cal()?.today()}
              >
                Today
              </Button>
              <Button
                size="sm"
                className="shrink-0"
                title="New event"
                onClick={() => setCreating(proposedSlot())}
              >
                <Plus size={14} />
                New
              </Button>
            </div>
            <Segmented
              options={VIEWS}
              value={viewType}
              onChange={(v) => cal()?.changeView(v, focusDate())}
            />
          </div>

          {/* Swipe horizontally to page the calendar; guards skip event drags,
              multi-touch, and vertical scrolls. */}
          <div
            ref={gridRef}
            onTouchStart={(e) => {
              if (e.touches.length !== 1 || (e.target as HTMLElement).closest?.(".fc-event")) {
                swipe.current = null
                return
              }
              swipe.current = { x: e.touches[0].clientX, y: e.touches[0].clientY }
            }}
            onTouchEnd={(e) => {
              const start = swipe.current
              swipe.current = null
              if (!start) return
              const t = e.changedTouches[0]
              const dx = t.clientX - start.x
              const dy = t.clientY - start.y
              if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) {
                paginate(dx < 0 ? 1 : -1)
              }
            }}
          >
          <FullCalendar
            ref={calRef}
            plugins={[dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin]}
            initialView={initialView}
            initialDate={initialDate}
            headerToolbar={false}
            views={{ agenda: AGENDA_VIEW }}
            noEventsText="Nothing scheduled in these 30 days."
            // Fill the viewport and let weeks share the height evenly, instead of
            // sizing to content (which left short/tall rows and dead space).
            height="calc(100vh - 12rem)"
            expandRows
            nowIndicator
            selectable
            editable
            droppable
            dayMaxEvents
            events={fcEvents}
            datesSet={(arg: DatesSetArg) => {
              setRange({ start: instantOfDate(arg.start), end: instantOfDate(arg.end) })
              setCalView(arg.view.type)
              setCalDate(arg.view.currentStart.toISOString())
              setTitle(arg.view.title)
              setViewType(arg.view.type as ViewType)
              const now = new Date()
              setShowsToday(now >= arg.view.activeStart && now < arg.view.activeEnd)
            }}
            eventClick={onClick}
            // A tap on a cell, which `select` does not answer on touch.
            dateClick={(arg: DateClickArg) => setCreating(slotFor(arg.date, arg.allDay))}
            // Still reachable by holding to drag a range out — at half the wait,
            // since the tap now carries the common case and a full second of
            // holding a phone reads as nothing happening.
            selectLongPressDelay={500}
            select={(arg: DateSelectArg) =>
              setCreating({
                start: arg.start.toISOString(),
                end: arg.end.toISOString(),
                allDay: arg.allDay,
              })
            }
            eventDrop={onDrop}
            eventResize={onDrop}
            drop={(arg) => {
              const id = arg.draggedEl.getAttribute("data-task-id")
              if (!id) return
              taskUpd.mutate({
                id,
                body: arg.allDay
                  ? { scheduled_date: ymd(arg.date), scheduled_time: null }
                  : { scheduled_date: ymd(arg.date), scheduled_time: timeOfDate(arg.date) },
              })
            }}
            eventReceive={(arg) => arg.event.remove()}
          />
          </div>
        </div>
      </div>

      {/* The drag already said when. Asking for the time again — inside a
          nine-field form — is asking the user to repeat their own gesture, so
          this only takes the title and shows the range back as context. */}
      {creating && (
        <Modal title={rangeLabel(creating)} onClose={() => setCreating(null)}>
          <QuickCreate
            placeholder="What's happening?"
            onCreate={(title) => {
              const start = new Date(creating.start)
              const cadence = cadenceFor(repeat, start)
              if (cadence) {
                // A series is a **rule**, not a row: its occurrences are
                // computed, and one becomes a moment only when something
                // happens to it. Repeating does not create fifty-two meetings —
                // it creates the reason there are fifty-two.
                const minutes = creating.allDay
                  ? null
                  : Math.round(
                      (new Date(creating.end).getTime() - start.getTime()) / 60000,
                    )
                createSeries.mutate({
                  kind: "occasion",
                  activity: title,
                  // An all-day series has no time of day — not midnight, which
                  // is a meeting at 00:00 (`rules.project`).
                  timing: creating.allDay
                    ? []
                    : [
                        `${String(start.getHours()).padStart(2, "0")}:${String(
                          start.getMinutes(),
                        ).padStart(2, "0")}`,
                      ],
                  ...cadence,
                  start_date: dayOfDate(start),
                  end_date: repeat.until || null,
                  expected_minutes: minutes,
                  // The zone the wall-clock slot is in. Without it a 9am series
                  // drifts an hour across a daylight-saving boundary.
                  timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
                })
              } else {
                // The kind is the surface's to declare, never the user's:
                // dragging a range on a calendar says "I had somewhere to be".
                create.mutate({
                  kind: "occasion",
                  title,
                  // A drag over the 4th–11th is those days: the 4th, and an
                  // end on the 12th, as iCalendar's DTEND says it.
                  ...selectionSpan(creating),
                })
              }
              setRepeat(NO_REPEAT)
              setCreating(null)
            }}
          />
          {/* Below rather than beside: `extra` is an inline slot for one small
              control, and a block in it squeezed the title field to nothing. */}
          <div className="mt-3">
            <RepeatPicker
              value={repeat}
              onChange={setRepeat}
              start={new Date(creating.start)}
            />
          </div>
        </Modal>
      )}

      {pendingMove && (
        <RecurrenceScopeDialog
          title="Change recurring event"
          confirmLabel="Save"
          onChoose={applyMove}
          onCancel={() => {
            pendingMove.revert()
            setPendingMove(null)
          }}
        />
      )}

      {/* Clicking an event deep-links to /calendar/:id, mounting the detail drawer here. */}
      <Outlet />
    </div>
  )
}
