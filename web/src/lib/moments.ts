// The moment vocabulary, on the frontend side.
//
// `MomentKind` names **the act a moment is** — never its subject, never its
// target type, never its tense (see `api/docs/domain.md`). Every kind is
// written by the surface that creates the moment; no surface asks the user. So
// what lives here is what the *reader* needs: how to say a kind out loud, which
// kinds carry prose you wrote, and where a moment sits in time.

import {
  asDay,
  asInstant,
  dayLabel,
  firstDayOf,
  momentSpan,
  opensAt,
  type CalendarDay,
  type Instant,
} from "@/lib/date"
import { routeFor } from "@/services/api/routes"
import type { EntityType, Moment, MomentKind, MomentLink, MomentRole } from "@/services/api/types"

/**
 * The kinds whose content *is* writing — the ones a composer can create and an
 * editor can change.
 *
 * This is the line the Log draws between editable and read-only, and it is a
 * property of the act rather than of the row's provenance. A `dose` or an
 * `occasion` is a fact recorded by another surface (the dose logger, the
 * calendar) and still mirrored from it by `POST /moments/sync`; editing the
 * mirror would be overwritten the next time the tick read its source. Prose has
 * no other surface — the composer *is* where it lives — so it is always safe to
 * edit, including the 848 entries the backfill carried over from `notes`.
 */
export const PROSE_KINDS = ["reflection", "observation"] as const

export function isProse(kind: MomentKind): boolean {
  return (PROSE_KINDS as readonly string[]).includes(kind)
}

/** The act, in words. Present tense where the act has one, because a timeline
 *  reads as a list of things done rather than a list of record types. */
export const KIND_LABEL: Record<MomentKind, string> = {
  reflection: "Reflection",
  observation: "Note",
  occasion: "Occasion",
  exchange: "Exchange",
  visit: "Visit",
  measurement: "Measurement",
  dose: "Dose",
  activity: "Activity",
  completion: "Completed",
  withdrawal: "Withdrawn",
  pause: "Paused",
}

/** How to say a kind when there is more than one of it. English, not an `s`. */
export const KIND_PLURAL: Record<MomentKind, string> = {
  reflection: "reflections",
  observation: "notes",
  occasion: "occasions",
  exchange: "exchanges",
  visit: "visits",
  measurement: "measurements",
  dose: "doses",
  activity: "activities",
  completion: "completed",
  withdrawal: "withdrawn",
  pause: "pauses",
}

/** Badge colouring, grouped by what the act is about rather than per kind —
 *  thirteen distinct colours would be a legend nobody can hold. */
export const KIND_CLASS: Record<MomentKind, string> = {
  reflection: "bg-slate-100 text-slate-600",
  observation: "bg-slate-100 text-slate-600",
  occasion: "bg-indigo-100 text-indigo-700",
  exchange: "bg-indigo-100 text-indigo-700",
  visit: "bg-sky-100 text-sky-700",
  measurement: "bg-teal-100 text-teal-700",
  dose: "bg-teal-100 text-teal-700",
  activity: "bg-teal-100 text-teal-700",
  completion: "bg-emerald-100 text-emerald-700",
  withdrawal: "bg-slate-100 text-slate-400",
  pause: "bg-amber-50 text-amber-800",
}

/**
 * The four families a kind belongs to.
 *
 * Thirteen colours would be a legend nobody can hold; four is a sentence you can
 * read off a bar — what a stretch of life was *made of*. The grouping is by what
 * the act concerns rather than by anything structural, which is why `visit` sits
 * with `occasion` (both are being somewhere) and `decision` with `completion`
 * (both are work resolving).
 */
export type KindFamily = "writing" | "places" | "body" | "work"

export const FAMILY_OF: Record<MomentKind, KindFamily> = {
  reflection: "writing",
  observation: "writing",
  occasion: "places",
  exchange: "places",
  visit: "places",
  measurement: "body",
  dose: "body",
  activity: "body",
  completion: "work",
  withdrawal: "work",
  // A decision about what is expected, like an ending — work, not the body,
  // even when what it paused is a regimen.
  pause: "work",
}

/**
 * How much room a moment earns.
 *
 * A dose and a therapy appointment are not the same size of event in a life, and
 * rendering them as identical rows was the timeline's central untruth — it made
 * a day of six supplements look busier than a day with one long conversation in
 * it. Weight is a property of the *act*, which is why it can be a table:
 *
 * - **small** — a thing you did in a moment and would not describe. Dozens a
 *   day, individually unremarkable, collectively a pattern. Shown as a count you
 *   can open, never as dozens of rows.
 * - **medium** — a thing that closed. Worth a line, not a paragraph.
 * - **large** — a thing with content: time you spent somewhere, or words you
 *   wrote. The only kinds that carry a body worth reading in place.
 */
export type Weight = "small" | "medium" | "large"

export const WEIGHT_OF: Record<MomentKind, Weight> = {
  dose: "small",
  measurement: "small",
  activity: "small",
  visit: "small",
  completion: "medium",
  withdrawal: "medium",
  pause: "medium",
  exchange: "medium",
  occasion: "large",
  reflection: "large",
  observation: "large",
}

export const FAMILIES: { key: KindFamily; label: string; color: string }[] = [
  { key: "writing", label: "writing", color: "var(--family-writing)" },
  { key: "places", label: "places", color: "var(--family-places)" },
  { key: "body", label: "body", color: "var(--family-body)" },
  { key: "work", label: "work", color: "var(--family-work)" },
]

/**
 * Where a moment sits in time: its instant, or the opening of its day.
 *
 * The same expression as `_WHEN` in `routers/moments.py` (`models.moments.AT`),
 * and it has to stay that way — the server sorts and buckets the rail by it, so
 * a client that grouped by a different column would draw day headings the
 * stream disagrees with. A moment on a day sorts first among that day's.
 */
export function whenOf(m: Moment): Instant | null {
  return opensAt(momentSpan(m))
}

/** The day a moment is on — its own, if it is on days, never one derived from
 *  an instant standing in for it. */
export function dayOfMoment(m: Moment): CalendarDay | null {
  return firstDayOf(momentSpan(m))
}

export function linksOf(m: Moment, role: MomentRole): MomentLink[] {
  return m.links.filter((l) => l.role === role)
}

/** The first thing a moment is *about*. The display parent is derived, never a
 *  privileged column — a moment may concern the program and the medication both. */
export function subjectOf(m: Moment): MomentLink | undefined {
  return m.links.find((l) => l.role === "subject")
}

/**
 * Where a moment opens, from anywhere but the calendar grid.
 *
 * - **An occasion opens as its own page.** The calendar grid keeps a glance
 *   over the canvas (`OccasionSummary`), because there you are scheduling; from
 *   the timeline, search or a journal entry you came for what the meeting held,
 *   not where it sits among other meetings (2026-10-09).
 * - **Prose about something opens that thing, at the note** (`#m-<id>`): a
 *   note on a meeting is read on the meeting, the way a comment's link opens
 *   its thread. Its page on its own — the text, and a Log of notes about the
 *   note — was the one view nobody wanted.
 * - Everything else opens as itself.
 *
 * This replaced a `sourceRoute` that read `source_ref` and sent occasions to
 * `/calendar/<event id>`, which became a 404 the moment `/calendar/:id` started
 * loading moments. A moment's route is a fact about the moment, not about the
 * row it was once derived from.
 */
export function routeForMoment(m: Moment): string {
  if (m.kind !== "occasion" && isProse(m.kind)) {
    const about = subjectOf(m)
    const home = about ? routeFor(about.entity_type, about.entity_id) : undefined
    if (home) return `${home}#m-${m.id}`
  }
  return `/moments/${m.id}`
}

/**
 * What a moment says, in one line.
 *
 * A title is the obvious answer and most moments have one — but the two kinds
 * that never do are the two whose content lives elsewhere. **Every dose and
 * every measurement in the archive is untitled**, because a dose's content is
 * the medication and the amount, and a measurement's *is the number*. Falling
 * back to the kind printed a column of the word "Dose", which is the shape of an
 * act with the act removed.
 *
 * So: the title when there is one; otherwise the thing it concerns, and what the
 * pairing produced. `resolve` is the shared entity index, since a link carries
 * an id and a reader wants a name.
 *
 * Named `describeMoment` rather than `describe`, which every test file already
 * has from vitest.
 */
export function describeMoment(
  m: Moment,
  resolve: (type: EntityType, id: string) => string | undefined,
): string {
  // An ending says what ended and, when there is something to say, how it
  // went — the completion's words on the line the finishing already has (S56).
  if (m.title && (m.kind === "completion" || m.kind === "withdrawal")) {
    const said = firstLine(m.body)
    return said ? `${m.title} — ${said}` : m.title
  }
  if (m.title) return m.title
  const subject = subjectOf(m)
  const name = subject ? resolve(subject.entity_type, subject.entity_id) : undefined
  // What was paused, and why — the reason is the decision's own words.
  if (m.kind === "pause")
    return [`Paused${name ? ` ${name}` : ""}`, firstLine(m.body)].filter(Boolean).join(" — ")
  // Prose is named by its own words. Named by its subject, a note on a task
  // read as the task — "Get projector screen" on the timeline was a link to a
  // mount someone had found, not the screen.
  if (isProse(m.kind)) {
    const line = firstLine(m.body)
    if (line) return name ? `${line} · on ${name}` : line
  }
  const payload = subject
    ? subject.amount != null
      ? `${subject.amount}${subject.unit ? ` ${subject.unit}` : ""}`
      : subject.value != null
        ? String(subject.value)
        : null
    : null
  const parts = [name, payload].filter(Boolean)
  if (parts.length) return parts.join(" · ")
  // A body is a last resort: prose kinds normally have one, and a first line
  // beats a category name.
  const body = (m.body || "").trim().split("\n")[0]
  return body ? body.slice(0, 80) : KIND_LABEL[m.kind]
}

/**
 * The first non-empty line of a markdown body, as plain text: mentions become
 * `@Name`, links their text, and list, heading and emphasis marks go. Clipped
 * at a word near 80 characters.
 */
export function firstLine(body: string | null | undefined): string {
  const raw = (body || "").split("\n").map((l) => l.trim()).find(Boolean) ?? ""
  const text = raw
    .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
    .replace(/\[(@?[^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/^(#{1,6}\s+|[-*+]\s+|>\s*|\d+[.)]\s+|\[[ xX]\]\s+)+/, "")
    .replace(/(\*\*|__|`)/g, "")
    .trim()
  if (text.length <= 80) return text
  const cut = text.slice(0, 80)
  const space = cut.lastIndexOf(" ")
  return `${space > 50 ? cut.slice(0, space) : cut}…`
}

/** Bucket moments into day groups by `whenOf`, preserving the incoming
 *  (newest-first) order. Falls back to `created_at`: a moment with neither
 *  occurrence nor window still has to land somewhere in a stream. */
export function groupMomentsByDay(
  moments: Moment[],
): { key: CalendarDay; label: string; moments: Moment[] }[] {
  const groups: { key: CalendarDay; label: string; moments: Moment[] }[] = []
  const byKey = new Map<string, { key: CalendarDay; label: string; moments: Moment[] }>()
  for (const m of moments) {
    const key = dayOfMoment(m) ?? asDay(m.created_at)
    let g = byKey.get(key)
    if (!g) {
      g = { key, label: dayLabel(key), moments: [] }
      byKey.set(key, g)
      groups.push(g)
    }
    g.moments.push(m)
  }
  return groups
}

/**
 * The standing thing a moment belongs to — the outermost effort it sits in, or
 * failing that its area.
 *
 * Almost nothing says so directly: of 1,554 subject links, 61 pointed at a
 * program and 88 at an area, while **1,211 pointed at a task**. So a theme is
 * *derived* the way a breadcrumb is, by walking the subject's ancestry — task →
 * effort → … → area — using the `parent` each object already declares. That is
 * not inventing a claim: it is what the hierarchy means, and `refOf` has always
 * resolved a display parent this way rather than storing a second copy.
 *
 * Outermost, not nearest: a thread is a standing concern, and the effort
 * directly under an area is the one that names it. Stopping at the nearest
 * would split one concern into a thread per sub-effort — the granularity the
 * program rung gave themes before efforts nested.
 *
 * A moment can therefore show a thread it never named, which is the point: the
 * threads running through a life are mostly implicit, and drawing them is the
 * difference between a list of events and a shape.
 */
export interface Theme {
  type: EntityType
  id: string
  label: string
}

/** A stable colour per theme, so a thread keeps its identity down the page. */
const THEME_COLORS = [
  "#0f766e",
  "#9b4d3f",
  "#4c4a7d",
  "#57534e",
  "#7a6a2f",
  "#6d3a5d",
  "#2f5d7a",
  "#3f6b3a",
]

export function themeColor(id: string): string {
  let h = 0
  for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0
  return THEME_COLORS[h % THEME_COLORS.length]
}

/** A rule's cadence, said out loud.
 *
 *  The calendar's own vocabulary, not iCal's: nobody reading their week wants
 *  `FREQ=WEEKLY;BYDAY=TU;UNTIL=…`. Deliberately says "until" as a date, because
 *  an end you cannot see is an end you will be surprised by. */
function ordinalSuffix(n: number): string {
  if (n % 100 >= 11 && n % 100 <= 13) return "th"
  return ["th", "st", "nd", "rd"][n % 10] ?? "th"
}

/**
 * Where a click on an occurrence goes — its page, from anywhere but the grid.
 *
 * Written three times with three different answers, and two of them sent a
 * *projected* occurrence to the rule that generates it — which is the 2026-07-30
 * defect the calendar grid was fixed for, surviving on the surfaces that were
 * not part of that fix. Landing on the series means notes taken during one
 * Thursday meeting are filed on all fifty-two, and the day you clicked is lost.
 *
 * A stored occurrence has its own page; a projected one is addressed by
 * `(rule, slot)`, which is what `/moments/slot` exists to accept.
 */
export function occurrenceHref(o: {
  moment_id?: string | null
  rule_id?: string | null
  occurrence_at?: string | null
  occurrence_day?: string | null
}): string {
  if (o.moment_id) return `/moments/${o.moment_id}`
  const key = slotKeyOf(o)
  const occ = key ? `?occ=${encodeURIComponent(key)}` : ""
  return o.rule_id ? `/moments/slot/${o.rule_id}${occ}` : "/calendar"
}

/**
 * Which occurrence of a series: the instant a timed series' slot stands at, or
 * the day an all-day series' is on. One string so it can ride in a URL — a day
 * is told apart by its shape — and never a day written as an instant, which is
 * what drew the synced birthdays a day early (`api/src/wild_life/days.py`).
 */
export type SlotKey = Instant | CalendarDay

export const isDayKey = (k: string): k is CalendarDay => /^\d{4}-\d{2}-\d{2}$/.test(k)

export const slotKeyOf = (o: {
  occurrence_at?: string | null
  occurrence_day?: string | null
}): SlotKey | null =>
  (o.occurrence_day as CalendarDay | null | undefined) ??
  (o.occurrence_at as Instant | null | undefined) ??
  null

/** A slot from a URL's `occ`, checked: a day, an instant, or nothing. */
export const parseSlotKey = (s: string | null): SlotKey | null =>
  !s ? null : isDayKey(s) ? s : asInstant(s)

/** The fields the API names a slot by. */
export const slotFields = (
  k: SlotKey | null,
): { occurrence_at?: Instant; occurrence_day?: CalendarDay } =>
  k == null ? {} : isDayKey(k) ? { occurrence_day: k } : { occurrence_at: k }

export function summarizeCadence(rule: {
  days_of_week: string[]
  interval_days: number
  timing: string[]
  end_date: string | null
  // The calendar family. Read by `rules.is_due` and, until now, by nothing that
  // described a rule — so an annual birthday summarised as "Every day", on the
  // one line whose whole job is to say what the series does.
  months?: number[] | null
  day_of_month?: number | null
  week_of_month?: number | null
}): string {
  const DAY_NAMES: Record<string, string> = {
    mon: "Monday",
    tue: "Tuesday",
    wed: "Wednesday",
    thu: "Thursday",
    fri: "Friday",
    sat: "Saturday",
    sun: "Sunday",
  }
  const MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ]
  const ORDINALS: Record<number, string> = { 1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", [-1]: "last" }
  const days = (rule.days_of_week ?? []).map((d) => DAY_NAMES[d] ?? d)
  const every = rule.interval_days > 1 ? rule.interval_days : 1
  const months = (rule.months ?? []).map((m) => MONTH_NAMES[m - 1]).filter(Boolean)
  let when: string
  // A month-anchored cadence first: it is the one the day/interval reading gets
  // most wrong, because "no weekday, interval 1" is indistinguishable from daily.
  if (rule.week_of_month && days.length) {
    when = `The ${ORDINALS[rule.week_of_month] ?? rule.week_of_month} ${days.join(", ")} of ${months.length ? months.join(", ") : "the month"}`
  } else if (rule.day_of_month) {
    when = months.length
      ? `${rule.day_of_month} ${months.join(", ")}`
      : `The ${rule.day_of_month}${ordinalSuffix(rule.day_of_month)} of the month`
  } else if (months.length && days.length) {
    when = `Every ${days.join(", ")} in ${months.join(", ")}`
  } else if (days.length === 0) {
    when = every === 1 ? "Every day" : `Every ${every} days`
  } else if (every > 7 && every % 7 === 0) {
    const weeks = every / 7
    when = `Every ${weeks === 2 ? "other" : `${weeks}`} week on ${days.join(", ")}`
  } else {
    when = `Every ${days.join(", ")}`
  }
  const at = (rule.timing ?? []).filter((t) => /^\d{1,2}:\d{2}$/.test(t))
  if (at.length) when += ` at ${at.join(", ")}`
  if (rule.end_date) {
    const d = new Date(`${rule.end_date}T12:00:00Z`)
    when += ` until ${d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}`
  }
  return when
}
