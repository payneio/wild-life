// The one date/time module. Two ideas make the UTC-vs-local bug unrepresentable:
//
//  1. Branded types. A CalendarDay ("2026-07-16") and an Instant (a timestamp) are
//     different things the app kept conflating because both were `string`. Branding
//     them means a plain string — or `.slice(0,10)` off a timestamp — no longer
//     satisfies a CalendarDay parameter, so the mistake stops compiling.
//  2. Temporal under the hood. Converting an Instant to a day *requires* naming a
//     timezone (the device zone), so you can never accidentally get the UTC day.
//
// Everything that turns a moment into a day, compares days, formats, or does date
// math goes through here. Brands are plain strings at runtime (zero cost); they're
// asserted for free at the API boundary (apiClient casts JSON to typed interfaces).

import { Temporal } from "temporal-polyfill"

export type CalendarDay = string & { readonly __brand: "CalendarDay" } // "2026-07-16"
export type Instant = string & { readonly __brand: "Instant" } // ISO with offset/Z
export type WallTime = string & { readonly __brand: "WallTime" } // "14:30"

const asDayBrand = (s: string) => s as CalendarDay
const asInstantBrand = (s: string) => s as Instant
const asWallBrand = (s: string) => s as WallTime

/** The device's IANA timezone — what the user means by "my local day". */
const tz = () => Temporal.Now.timeZoneId()

// --- construct --------------------------------------------------------------
export const today = (): CalendarDay => asDayBrand(Temporal.Now.plainDateISO().toString())
export const nowInstant = (): Instant => asInstantBrand(Temporal.Now.instant().toString())
export const nowTime = (): WallTime =>
  asWallBrand(Temporal.Now.plainTimeISO().toString({ smallestUnit: "minute" }))

// --- convert ----------------------------------------------------------------
/** The LOCAL calendar day an instant falls on. This is the whole point: the
 *  conversion goes through the device timezone, never UTC. */
export const dayOf = (i: Instant): CalendarDay =>
  asDayBrand(Temporal.Instant.from(i).toZonedDateTimeISO(tz()).toPlainDate().toString())

/** Coerce an arbitrary date-or-datetime string to a local CalendarDay (bare date
 *  as-is; timestamp via dayOf). For display/diff helpers and migration edges. */
export const asDay = (s: string): CalendarDay =>
  asDayBrand(s.length > 10 ? dayOf(asInstantBrand(s)) : s)

/** Assert that a string arriving from outside the type system really is an
 *  instant — a URL query param, or an untyped calendar library's `extendedProps`
 *  bag, where a branded value goes in and a bare `string` comes out. It parses
 *  to prove it and answers null when it can't, so the boundary is both checked
 *  and greppable rather than a silent cast. */
export const asInstant = (s: string | null | undefined): Instant | null => {
  if (!s) return null
  try {
    return asInstantBrand(Temporal.Instant.from(s).toString())
  } catch {
    return null
  }
}

/** The instants a local day opens and closes on — the bounds of a query window
 *  over "that day" as the reader means it.
 *
 *  These exist because their absence was the shape of a recurring bug: with no
 *  primitive for it, four call sites wrote `${day}T00:00:00Z` by hand, which
 *  pins a *local* day to a *UTC* midnight. West of Greenwich that window opens
 *  the previous afternoon and shuts mid-evening, so "today" lost its own
 *  evening and inherited last night's. `endOfDay` is the day's last instant,
 *  not the next day's first, because the API's `until` is inclusive. */
export const startOfDay = (d: CalendarDay): Instant =>
  asInstantBrand(
    Temporal.PlainDate.from(d).toZonedDateTime(tz()).toInstant().toString(),
  )

export const endOfDay = (d: CalendarDay): Instant =>
  asInstantBrand(
    Temporal.PlainDate.from(d)
      .toZonedDateTime({ timeZone: tz(), plainTime: "23:59:59.999" })
      .toInstant()
      .toString(),
  )

// --- JS Date bridge (FullCalendar / DOM hand us Date objects) ---------------
export const instantOfDate = (d: Date): Instant => asInstantBrand(d.toISOString())
export const dayOfDate = (d: Date): CalendarDay => dayOf(instantOfDate(d))
export const timeOfDate = (d: Date): WallTime =>
  asWallBrand(
    Temporal.Instant.from(d.toISOString())
      .toZonedDateTimeISO(tz())
      .toPlainTime()
      .toString({ smallestUnit: "minute" }),
  )

// --- compare (logic — precise types) ---------------------------------------
export const isToday = (d: CalendarDay): boolean => d === today()
export const isPast = (d: CalendarDay): boolean => Temporal.PlainDate.compare(d, today()) < 0
export const compareDays = (a: CalendarDay, b: CalendarDay): number =>
  Temporal.PlainDate.compare(a, b)

/** Chronological order for two instants. Not `localeCompare`: two ISO stamps for
 *  the same moment can carry different offsets, and those don't sort as text. */
export const compareInstants = (a: Instant, b: Instant): number =>
  Temporal.Instant.compare(a, b)

// --- arithmetic -------------------------------------------------------------
export const addDays = (d: CalendarDay, n: number): CalendarDay =>
  asDayBrand(Temporal.PlainDate.from(d).add({ days: n }).toString())

export const dayRange = (start: CalendarDay, count: number): CalendarDay[] => {
  const out: CalendarDay[] = []
  let p = Temporal.PlainDate.from(start)
  for (let i = 0; i < count; i++) {
    out.push(asDayBrand(p.toString()))
    p = p.add({ days: 1 })
  }
  return out
}

/** Signed whole days between two calendar days (negative if `to` is earlier). */
export const daysBetween = (from: CalendarDay, to: CalendarDay): number =>
  Temporal.PlainDate.from(from).until(to, { largestUnit: "day" }).days

/** Whole days from today to `d` (negative = past). Accepts a day or an instant. */
export const daysFromToday = (d: CalendarDay | Instant | null | undefined): number | null =>
  d == null ? null : daysBetween(today(), asDay(d))

/** Shift `anchor` by the same signed duration as (`from` → `to`). Used to keep an
 *  event's duration fixed when its start moves: move the end by the start's delta.
 *  Returns null on unparseable input. */
export const shiftInstantBy = (anchor: Instant, from: Instant, to: Instant): Instant | null => {
  try {
    const delta = Temporal.Instant.from(from).until(Temporal.Instant.from(to))
    return asInstantBrand(Temporal.Instant.from(anchor).add(delta).toString())
  } catch {
    return null
  }
}

// --- format (display — accepts day or instant) ------------------------------
const DAY_OPTS: Intl.DateTimeFormatOptions = { year: "numeric", month: "short", day: "numeric" }

export const formatDay = (
  d: CalendarDay | Instant | null | undefined,
  opts: Intl.DateTimeFormatOptions = DAY_OPTS,
): string => {
  if (!d) return ""
  try {
    return Temporal.PlainDate.from(asDay(d)).toLocaleString(undefined, opts)
  } catch {
    return String(d)
  }
}

/** Format a person's important date. The API types this field as a plain string
 *  because it may be a *yearless* "--MM-DD" (a birthday with no year on record)
 *  as well as a full ISO day — so it can't go through `formatDay`, which would
 *  fall through to printing the raw "--03-14". */
export const formatImportantDate = (d: string | null | undefined): string => {
  if (!d) return ""
  const yearless = /^--(\d{2})-(\d{2})$/.exec(d)
  if (!yearless) return formatDay(asDay(d))
  // Any leap year works as a carrier so Feb 29 survives; only month/day print.
  return Temporal.PlainDate.from({
    year: 2000,
    month: Number(yearless[1]),
    day: Number(yearless[2]),
  }).toLocaleString(undefined, { month: "short", day: "numeric" })
}

export const formatInstant = (
  i: Instant | null | undefined,
  opts?: Intl.DateTimeFormatOptions,
): string => {
  if (!i) return ""
  try {
    return Temporal.Instant.from(i)
      .toZonedDateTimeISO(tz())
      .toLocaleString(undefined, {
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
        ...opts,
      })
  } catch {
    return String(i)
  }
}

/** Just the clock time an instant falls at, in the device zone ("8:12 AM").
 *  Pairs with `dayLabel` when a list groups by day and only needs the time. */
export const formatClock = (i: Instant | null | undefined): string => {
  if (!i) return ""
  try {
    return Temporal.Instant.from(i).toZonedDateTimeISO(tz()).toLocaleString(undefined, {
      hour: "numeric",
      minute: "2-digit",
    })
  } catch {
    return ""
  }
}

export const formatTime = (t: WallTime | null | undefined): string => {
  if (!t) return ""
  try {
    return Temporal.PlainTime.from(t).toLocaleString(undefined, {
      hour: "numeric",
      minute: "2-digit",
    })
  } catch {
    return String(t)
  }
}

/** "Today" | "Yesterday" | "Mon, Jul 14" (year shown only if not this year). */
export const dayLabel = (d: CalendarDay | Instant | null | undefined): string => {
  if (!d) return "Undated"
  const cd = asDay(d)
  const t = today()
  if (cd === t) return "Today"
  if (cd === addDays(t, -1)) return "Yesterday"
  const opts: Intl.DateTimeFormatOptions = { weekday: "short", month: "short", day: "numeric" }
  if (cd.slice(0, 4) !== t.slice(0, 4)) opts.year = "numeric"
  return formatDay(cd, opts)
}

/** How long ago, compressed to the width of a chip: "today" / "2d" / "3w".
 *  For reading a column of dates at a glance, where the date itself is noise and
 *  the distance is the signal. Future days read as "today" — nothing that has not
 *  happened is older than now. */
export const agoLabel = (d: CalendarDay | Instant | null | undefined): string | undefined => {
  const delta = daysFromToday(d)
  if (delta == null) return undefined
  const past = Math.max(0, -delta)
  if (past === 0) return "today"
  if (past < 7) return `${past}d`
  if (past < 70) return `${Math.round(past / 7)}w`
  return `${Math.round(past / 30)}mo`
}

// --- spans ------------------------------------------------------------------
/**
 * When something happens: at an instant, or on days — one pair or the other,
 * never both, as the API stores it (`api/src/wild_life/days.py`).
 *
 * A day is not an instant standing in for one. "The 5th" is the 5th for every
 * reader; read through `dayOf` from a stored midnight it was the 4th anywhere
 * west of the writer, which is how Julefest, on a Saturday, was drawn on the
 * Friday (2026-11-22). So a day is never converted here: it is displayed and
 * compared as the `CalendarDay` it already is.
 *
 * `endDay` is exclusive, as iCalendar's DTEND is, and null for a single day.
 */
export interface Span {
  start: Instant | null
  end: Instant | null
  startDay: CalendarDay | null
  endDay: CalendarDay | null
}

/** A moment's span (`started_at`/`start_day`). */
export const momentSpan = (m: {
  started_at?: Instant | null
  ended_at?: Instant | null
  start_day?: CalendarDay | null
  end_day?: CalendarDay | null
}): Span => ({
  start: m.started_at ?? null,
  end: m.ended_at ?? null,
  startDay: m.start_day ?? null,
  endDay: m.end_day ?? null,
})

/** An occurrence's span (`start_at`/`start_day` — the calendar's vocabulary). */
export const occurrenceSpan = (o: {
  start_at?: Instant | null
  end_at?: Instant | null
  start_day?: CalendarDay | null
  end_day?: CalendarDay | null
}): Span => ({
  start: o.start_at ?? null,
  end: o.end_at ?? null,
  startDay: o.start_day ?? null,
  endDay: o.end_day ?? null,
})

/** The last day a span of days covers, inclusive. */
export const lastDay = (startDay: CalendarDay, endDay: CalendarDay | null): CalendarDay =>
  endDay ? addDays(endDay, -1) : startDay

/** The columns for a span of days, first to last inclusive. One day has no end
 *  — the API keeps a single encoding for it and refuses the other. */
export const daySpan = (first: CalendarDay, last: CalendarDay) => ({
  start_day: first,
  end_day: compareDays(last, first) <= 0 ? null : addDays(last, 1),
})

/** The first day a span touches, in the reader's zone only if it is an instant. */
export const firstDayOf = (span: Span): CalendarDay | null =>
  span.startDay ?? (span.start ? dayOf(span.start) : null)

/** Where a span sorts among instants: its instant, or the opening of its day.
 *  The same reading as the server's `models.moments.AT`. */
export const opensAt = (span: Span): Instant | null =>
  span.start ?? (span.startDay ? startOfDay(span.startDay) : null)

/** When an occasion runs, as one line: a day, a range of days, or a day and
 *  its times. One formatter, because three each said "the start day" and a
 *  week-long all-day span read as its first day everywhere it was shown. */
export const spanLabel = (span: Span, style: "long" | "short" = "long"): string => {
  const day = (d: Date) =>
    d.toLocaleDateString(
      undefined,
      style === "short"
        ? { weekday: "short", month: "short", day: "numeric" }
        : {
            weekday: "long",
            day: "numeric",
            month: "long",
            year: d.getFullYear() === new Date().getFullYear() ? undefined : "numeric",
          },
    )
  // A day is shown as itself: local noon is only somewhere for `Date` to stand.
  const onDay = (d: CalendarDay) => day(new Date(`${d}T12:00:00`))
  if (span.startDay) {
    const last = lastDay(span.startDay, span.endDay)
    return last === span.startDay ? onDay(span.startDay) : `${onDay(span.startDay)} – ${onDay(last)}`
  }
  if (!span.start) return ""
  const from = new Date(span.start)
  const clock = (d: Date) => d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })
  if (!span.end) return `${day(from)} · ${clock(from)}`
  const to = new Date(span.end)
  return dayOf(span.start) === dayOf(span.end)
    ? `${day(from)} · ${clock(from)}–${clock(to)}`
    : `${day(from)} ${clock(from)} – ${day(to)} ${clock(to)}`
}

// --- form round-trip --------------------------------------------------------
/** Instant → "YYYY-MM-DDTHH:MM" for a <input type=datetime-local> (in local tz). */
export const instantToLocalInput = (i: Instant | null | undefined): string => {
  if (!i) return ""
  try {
    return Temporal.Instant.from(i)
      .toZonedDateTimeISO(tz())
      .toPlainDateTime()
      .toString({ smallestUnit: "minute" })
  } catch {
    return ""
  }
}

/** Local "YYYY-MM-DDTHH:MM" (from datetime-local) → Instant. */
export const localInputToInstant = (s: string): Instant | null => {
  if (!s) return null
  try {
    return asInstantBrand(Temporal.PlainDateTime.from(s).toZonedDateTime(tz()).toInstant().toString())
  } catch {
    return null
  }
}

// --- calendar / RRULE -------------------------------------------------------
/** Instant → RFC-5545 basic-UTC stamp "20260716T140000Z" for an RRULE DTSTART. */
export const rruleDtstart = (i: Instant): string =>
  Temporal.Instant.from(i).toString({ smallestUnit: "second" }).replace(/[-:]/g, "")

// --- back-compat aliases (so correct call sites don't churn) ----------------
export const todayISO = today
export const ymd = (d: Date = new Date()): CalendarDay => dayOfDate(d)
export const localDay = asDay
export const isOverdue = (d: CalendarDay | null | undefined): boolean => !!d && isPast(d)
export const formatDate = formatDay
export const formatDateTime = formatInstant
export const shiftDays = (n: number, from?: CalendarDay | null): CalendarDay =>
  addDays(from ?? today(), n)
