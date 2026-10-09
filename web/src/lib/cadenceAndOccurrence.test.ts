import { describe, expect, it } from "vitest"
import { occurrenceHref, summarizeCadence } from "@/lib/moments"

const rule = (o: Partial<Parameters<typeof summarizeCadence>[0]>) =>
  summarizeCadence({
    days_of_week: [],
    interval_days: 1,
    timing: [],
    end_date: null,
    ...o,
  })

describe("a rule says what it actually does", () => {
  /**
   * `summarizeCadence` read `days_of_week`/`interval_days` and nothing from the
   * calendar family, so a yearly birthday — `months:[6], day_of_month:17` — has
   * no weekday and an interval of 1, which is indistinguishable from daily. It
   * printed "Every day" on the Series line and as the series page's heading,
   * which is the one line whose job is to say what the series does.
   */
  it("does not call a yearly date daily", () => {
    const s = rule({ months: [6], day_of_month: 17, timing: ["07:00"] })
    expect(s).not.toMatch(/Every day/)
    expect(s).toContain("June")
    expect(s).toContain("17")
  })

  it("reads a nth-weekday-of-the-month rule", () => {
    expect(rule({ days_of_week: ["tue"], week_of_month: 2 })).toMatch(
      /second Tuesday/i,
    )
  })

  it("still reads the plain weekly case", () => {
    expect(rule({ days_of_week: ["thu"], timing: ["15:00"] })).toBe(
      "Every Thursday at 15:00",
    )
  })

  it("still reads the plain daily case", () => {
    expect(rule({})).toBe("Every day")
  })
})

describe("an occurrence links to the occurrence", () => {
  /**
   * A projected occurrence has no row; it is addressed by `(rule,
   * occurrence_at)`. Sending it to `/routines/:id` opens the *series*, which is
   * where a Thursday meeting's notes ended up filed on all fifty-two — the
   * 2026-07-30 defect, which survived on Today and Coming-up because the fix
   * landed on the calendar grid only.
   */
  // Its page, not the calendar's glance: from Today or Coming-up you came for
  // the meeting, not for where it sits among others (2026-10-09).
  it("sends a projected occurrence to its page, carrying the day", () => {
    expect(
      occurrenceHref({ rule_id: "r1", occurrence_at: "2026-08-20T15:00:00Z" }),
    ).toBe("/moments/slot/r1?occ=2026-08-20T15%3A00%3A00Z")
  })

  it("sends a stored occurrence to its own page", () => {
    expect(
      occurrenceHref({ moment_id: "m1", occurrence_at: "2026-08-20T15:00:00Z" }),
    ).toBe("/moments/m1")
  })

  it("never links an occurrence to the rule that generates it", () => {
    for (const o of [
      { rule_id: "r1", occurrence_at: "2026-08-20T15:00:00Z" },
      { moment_id: "m1", rule_id: "r1", occurrence_at: null },
      { rule_id: null, moment_id: null, occurrence_at: null },
    ]) {
      expect(occurrenceHref(o)).not.toMatch(/^\/routines\//)
    }
  })
})
