import { useState } from "react"
import { Segmented } from "@/components/detail/kit"
import { Wrap } from "@/components/record/fields"
import { useFields } from "@/components/record/context"
import { WEEKDAYS } from "@/lib/slots"

type Mode = "daily" | "weekly" | "monthly" | "yearly"

const CADENCE = ["days_of_week", "interval_days", "months", "day_of_month", "week_of_month"] as const

interface Cadence {
  days_of_week: string[]
  interval_days: number
  months: number[]
  day_of_month: number | null
  week_of_month: number | null
}

const MONTH_NAMES = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
]
const DAY_NAMES: Record<string, string> = {
  mon: "Monday", tue: "Tuesday", wed: "Wednesday", thu: "Thursday",
  fri: "Friday", sat: "Saturday", sun: "Sunday",
}
const NTH = [
  { value: 1, label: "first" },
  { value: 2, label: "second" },
  { value: 3, label: "third" },
  { value: 4, label: "fourth" },
  { value: -1, label: "last" },
]
/** February is allowed its 29th: a leap-day birthday is still a birthday. */
const DAYS_IN_MONTH = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

const SELECT = "rounded-lg border border-slate-300 bg-surface px-2 py-1 text-sm"

/**
 * Which of the four ways the columns say this series recurs — or null when they
 * say something the four cannot ("the 14th of October and December"), which is
 * shown as it stands until a choice here rewrites it.
 */
function modeOf(c: Cadence): Mode | null {
  const months = c.months.length
  const days = c.days_of_week.length
  const byDate = c.day_of_month != null && c.week_of_month == null && days === 0
  const byWeekday = c.day_of_month == null && c.week_of_month != null && days === 1
  if (months === 0 && c.day_of_month == null && c.week_of_month == null) {
    return days ? "weekly" : "daily"
  }
  if (byDate || byWeekday) {
    if (months === 0) return "monthly"
    if (months === 1) return "yearly"
  }
  return null
}

/**
 * How often a series recurs, asked the way `RepeatPicker` asks it when the
 * series is made — daily, weekly, monthly, yearly — rather than as the five
 * cadence columns it is stored in.
 *
 * The columns are filters (`rules.is_due`), so editing them one at a time let
 * a birthday become "the 14th of October and of December" by adding a month
 * rather than choosing one. Every choice here writes all five at once, and a
 * yearly series names exactly one month.
 */
export function SeriesCadence() {
  const { row, save } = useFields(CADENCE)
  const c: Cadence = {
    days_of_week: (row.days_of_week as string[] | null) ?? [],
    interval_days: (row.interval_days as number | null) ?? 1,
    months: ((row.months as (number | string)[] | null) ?? []).map(Number),
    day_of_month: (row.day_of_month as number | null) ?? null,
    week_of_month: (row.week_of_month as number | null) ?? null,
  }
  const mode = modeOf(c)

  // What a fresh choice starts from: what the columns already say, else the
  // day the series began — as a bare FREQ=YEARLY takes its date from DTSTART.
  const start = row.start_date ? new Date(`${row.start_date as string}T00:00:00`) : new Date()
  const startWeekday = WEEKDAYS[(start.getDay() + 6) % 7]
  const month = c.months[0] ?? start.getMonth() + 1
  const weekday = c.days_of_week[0] ?? startWeekday
  const position = {
    day_of_month: c.week_of_month == null ? (c.day_of_month ?? start.getDate()) : null,
    week_of_month: c.week_of_month,
    days_of_week: c.week_of_month == null ? [] : [weekday],
  }

  const write = (next: Partial<Cadence>) =>
    save({
      days_of_week: [],
      interval_days: 1,
      months: [],
      day_of_month: null,
      week_of_month: null,
      ...next,
    })

  const choose = (m: Mode) => {
    if (m === mode) return
    if (m === "daily") write({})
    else if (m === "weekly") write({ days_of_week: c.days_of_week.length ? c.days_of_week : [startWeekday] })
    else if (m === "monthly") write(position)
    else write({ ...position, months: [month] })
  }

  return (
    <Wrap label="Repeats" full>
      <div className="space-y-2">
      <Segmented
        options={[
          { value: "daily", label: "Daily" },
          { value: "weekly", label: "Weekly" },
          { value: "monthly", label: "Monthly" },
          { value: "yearly", label: "Yearly" },
        ]}
        value={mode}
        onChange={choose}
      />

      {mode === null && (
        <p className="text-xs text-amber-700">
          This cadence doesn't fit one of these — pick one to replace it.
        </p>
      )}

      {mode === "daily" && (
        <div className="flex items-center gap-2 text-sm text-slate-600">
          every
          <EveryN key={c.interval_days} value={c.interval_days} onCommit={(n) => write({ interval_days: n })} />
          {c.interval_days === 1 ? "day" : "days"}
        </div>
      )}

      {mode === "weekly" && (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-1">
            {WEEKDAYS.map((d) => {
              const picked = c.days_of_week.includes(d)
              return (
                <button
                  key={d}
                  type="button"
                  aria-pressed={picked}
                  onClick={() => {
                    const days = picked ? c.days_of_week.filter((x) => x !== d) : [...c.days_of_week, d]
                    // A weekly series with no day is a daily one; keep the last.
                    if (days.length) write({ days_of_week: days, interval_days: c.interval_days })
                  }}
                  className={`w-10 rounded px-1 py-1 text-xs capitalize transition ${
                    picked ? "bg-indigo-600 text-on-accent" : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {d.slice(0, 2)}
                </button>
              )
            })}
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            every
            <select
              value={Math.max(1, Math.round(c.interval_days / 7))}
              onChange={(e) => {
                const weeks = Number(e.target.value)
                write({ days_of_week: c.days_of_week, interval_days: weeks <= 1 ? 1 : weeks * 7 })
              }}
              className={SELECT}
            >
              <option value={1}>week</option>
              <option value={2}>other week</option>
              <option value={3}>3 weeks</option>
              <option value={4}>4 weeks</option>
            </select>
          </label>
        </div>
      )}

      {(mode === "monthly" || mode === "yearly") && (
        <div className="flex flex-wrap items-center gap-2 text-sm text-slate-600">
          {mode === "yearly" && (
            <select
              aria-label="Month"
              value={month}
              onChange={(e) => {
                const m = Number(e.target.value)
                const day = c.day_of_month == null ? null : Math.min(c.day_of_month, DAYS_IN_MONTH[m - 1])
                write({ ...position, day_of_month: day, months: [m] })
              }}
              className={SELECT}
            >
              {MONTH_NAMES.map((name, i) => (
                <option key={name} value={i + 1}>
                  {name}
                </option>
              ))}
            </select>
          )}
          <select
            aria-label="Which"
            value={c.week_of_month == null ? "date" : String(c.week_of_month)}
            onChange={(e) => {
              const months = mode === "yearly" ? [month] : []
              write(
                e.target.value === "date"
                  ? { months, day_of_month: c.day_of_month ?? start.getDate() }
                  : { months, week_of_month: Number(e.target.value), days_of_week: [weekday] },
              )
            }}
            className={SELECT}
          >
            <option value="date">on day</option>
            {NTH.map((n) => (
              <option key={n.value} value={n.value}>
                the {n.label}
              </option>
            ))}
          </select>
          {c.week_of_month == null ? (
            <select
              aria-label="Day"
              value={c.day_of_month ?? start.getDate()}
              onChange={(e) =>
                write({ months: mode === "yearly" ? [month] : [], day_of_month: Number(e.target.value) })
              }
              className={SELECT}
            >
              {Array.from({ length: mode === "yearly" ? DAYS_IN_MONTH[month - 1] : 31 }, (_, i) => (
                <option key={i + 1} value={i + 1}>
                  {i + 1}
                </option>
              ))}
            </select>
          ) : (
            <select
              aria-label="Weekday"
              value={weekday}
              onChange={(e) =>
                write({
                  months: mode === "yearly" ? [month] : [],
                  week_of_month: c.week_of_month,
                  days_of_week: [e.target.value],
                })
              }
              className={SELECT}
            >
              {WEEKDAYS.map((d) => (
                <option key={d} value={d}>
                  {DAY_NAMES[d]}
                </option>
              ))}
            </select>
          )}
          {mode === "monthly" && "of each month"}
          {mode === "yearly" && c.week_of_month != null && `of ${MONTH_NAMES[month - 1]}`}
        </div>
      )}
      </div>
    </Wrap>
  )
}

/** A stride typed as a number, written when you leave it rather than per keystroke. */
function EveryN({ value, onCommit }: { value: number; onCommit: (n: number) => void }) {
  const [draft, setDraft] = useState(String(value))
  const commit = () => {
    const n = Math.max(1, Math.min(365, Math.round(Number(draft)) || 1))
    setDraft(String(n))
    if (n !== value) onCommit(n)
  }
  return (
    <input
      type="number"
      min={1}
      max={365}
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && commit()}
      className="w-16 rounded-lg border border-slate-300 bg-surface px-2 py-1 text-sm"
    />
  )
}
