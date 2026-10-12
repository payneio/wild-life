// Run with `pnpm test` (pins TZ=America/Los_Angeles), so "evening" below really
// is an evening west of Greenwich and the assertions are deterministic.
import { describe, it, expect } from "vitest"
import { describeMoment, firstLine, groupMomentsByDay, routeForMoment } from "./moments"
import type { Instant } from "@/lib/date"
import type { Moment } from "@/services/api/types"

const at = (started: string): Moment =>
  ({
    id: started,
    kind: "dose",
    started_at: started as Instant,
    created_at: started as Instant,
    links: [],
  }) as unknown as Moment

describe("groupMomentsByDay", () => {
  // The timeline sliced the day off the timestamp instead, which is the UTC
  // day: every dose taken after 5pm Pacific jumped to the following morning.
  it("buckets by the local day, not the UTC one", () => {
    const evening = at("2026-07-29T22:30:00-07:00") // 05:30Z on the 30th
    const [group, ...rest] = groupMomentsByDay([evening])
    expect(group.key).toBe("2026-07-29")
    expect(rest).toEqual([])
  })

  it("keeps a local day together across the UTC midnight inside it", () => {
    const groups = groupMomentsByDay([
      at("2026-07-29T23:00:00-07:00"),
      at("2026-07-29T09:00:00-07:00"),
    ])
    expect(groups.map((g) => g.key)).toEqual(["2026-07-29"])
    expect(groups[0].moments).toHaveLength(2)
  })
})

describe("describeMoment", () => {
  const task = { role: "subject", entity_type: "task", entity_id: "t1" }
  const m = (over: Partial<Moment>): Moment =>
    ({ id: "m", kind: "observation", title: null, body: "", links: [task], ...over }) as unknown as Moment
  const resolve = () => "Get projector screen"

  it("names an untitled note by its own words, with what it is about", () => {
    expect(describeMoment(m({ body: "ceiling mount for projector: [link](https://x.y)" }), resolve)).toBe(
      "ceiling mount for projector: link · on Get projector screen",
    )
  })

  it("keeps a title the author gave", () => {
    expect(describeMoment(m({ title: "Mounts", body: "anything" }), resolve)).toBe("Mounts")
  })

  it("names a dose by what it concerns, not by prose", () => {
    const dose = m({ kind: "dose", links: [{ ...task, amount: 10, unit: "mg" }] as never })
    expect(describeMoment(dose, () => "Ezetimibe")).toBe("Ezetimibe · 10 mg")
  })

  it("says how an ending went, on the line it already has", () => {
    const done = m({ kind: "completion", title: "Fix the gate", body: "Hinge was loose; tightened it" })
    expect(describeMoment(done, resolve)).toBe("Fix the gate — Hinge was loose; tightened it")
    expect(describeMoment(m({ kind: "completion", title: "Fix the gate" }), resolve)).toBe("Fix the gate")
  })

  it("says what was paused, and why", () => {
    const pause = m({ kind: "pause", body: "travelling" })
    expect(describeMoment(pause, () => "Gut motility protocol")).toBe(
      "Paused Gut motility protocol — travelling",
    )
    expect(describeMoment(m({ kind: "pause" }), () => "IMO")).toBe("Paused IMO")
  })
})

describe("firstLine", () => {
  it("flattens markdown and mentions to plain text", () => {
    expect(firstLine("\n- **Met** [@Brian Krabach](person:0e0e0e0e-0e0e-0e0e-0e0e-0e0e0e0e0e0e) today")).toBe(
      "Met @Brian Krabach today",
    )
    expect(firstLine("## What's done:\n- more")).toBe("What's done:")
  })

  it("clips long lines at a word", () => {
    const out = firstLine("word ".repeat(30))
    expect(out.endsWith("…")).toBe(true)
    expect(out.length).toBeLessThanOrEqual(81)
  })
})

describe("routeForMoment", () => {
  const mk = (over: Partial<Moment>): Moment =>
    ({ id: "n1", kind: "observation", title: null, body: "", links: [], ...over }) as unknown as Moment
  const about = (entity_type: string, entity_id: string) =>
    [{ role: "subject", entity_type, entity_id }] as never

  // 2026-10-09: a note taken in a meeting opened as a page of the note alone,
  // its text under "Description". It is read on the meeting, at the note.
  it("opens a note on what it is about, at the note", () => {
    expect(routeForMoment(mk({ links: about("moment", "meet1") }))).toBe("/moments/meet1#m-n1")
    expect(routeForMoment(mk({ links: about("task", "t1") }))).toBe("/tasks/t1#m-n1")
  })

  it("opens a meeting as its page, not the calendar's glance", () => {
    expect(routeForMoment(mk({ id: "meet1", kind: "occasion" }))).toBe("/moments/meet1")
  })

  it("opens writing about nothing, and every other act, as itself", () => {
    expect(routeForMoment(mk({ kind: "reflection" }))).toBe("/moments/n1")
    expect(routeForMoment(mk({ kind: "dose", links: about("medication", "d1") }))).toBe("/moments/n1")
  })
})
