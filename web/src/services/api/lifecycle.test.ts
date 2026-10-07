import { describe, expect, it } from "vitest"
import { LIFECYCLE } from "@/services/api/lifecycle.gen"
import { byLifecycle, isTerminal, rowIsTerminal } from "@/services/api/lifecycle"
import { REGISTRY } from "@/services/api/registry"
import { FIXTURES } from "@/test/fixtures"

/**
 * The completeness guarantee for the lifecycle table, in the same spirit as
 * `entities/coverage.test.tsx`: driven from the registry and the fixtures rather
 * than a hand-kept list, so adding a status-bearing entity enrols it here
 * automatically.
 *
 * The compile-time `Record<XStatus, LifecyclePhase>` assertion in `lifecycle.ts`
 * catches a *new status* on a type the table already knows. This catches the case
 * it can't see: a brand-new entity type that has a status column and no entry at
 * all — which would silently report "open" for every row and leak finished
 * records back into every picker.
 */
const statusBearing = Object.values(REGISTRY).filter(
  (d) => d.entityType && FIXTURES[d.key] && "status" in FIXTURES[d.key],
)

describe("lifecycle coverage", () => {
  it("finds status-bearing entities to check", () => {
    expect(statusBearing.length).toBeGreaterThan(0)
  })

  it.each(statusBearing.map((d) => [d.key, d.entityType!] as const))(
    "%s is classified in the lifecycle table",
    (key, entityType) => {
      expect(
        LIFECYCLE[entityType as keyof typeof LIFECYCLE],
        `"${key}" has a status column but no lifecycle entry. Add one to ` +
          `api/src/wild_life/lifecycle.py and re-run \`pnpm gen:api\`.`,
      ).toBeDefined()
    },
  )
})

describe("isTerminal", () => {
  it("reads the generated table", () => {
    expect(isTerminal("effort", "completed")).toBe(true)
    expect(isTerminal("effort", "cancelled")).toBe(true)
    expect(isTerminal("effort", "active")).toBe(false)
    expect(isTerminal("effort", "someday")).toBe(false)
    // Held without expecting work is still live.
    expect(isTerminal("effort", "monitoring")).toBe(false)
    // Paused/waiting are blocked, not finished — still assignable.
    expect(isTerminal("effort", "paused")).toBe(false)
    expect(isTerminal("outcome", "dropped")).toBe(true)
  })

  it("reads a task's end from the act, never its status", () => {
    // No status of a task is terminal: finishing and letting go are acts.
    expect(isTerminal("task", "in_progress")).toBe(false)
    expect(rowIsTerminal("task", { status: "planned", ending: "discharged" })).toBe(true)
    expect(rowIsTerminal("task", { status: "in_progress", ending: "voided" })).toBe(true)
    expect(rowIsTerminal("task", { status: "in_progress", ending: null })).toBe(false)
  })

  it("treats dormant as open", () => {
    // You still file work under a quiet area or an inactive org.
    expect(isTerminal("area", "inactive")).toBe(false)
    expect(isTerminal("area", "archived")).toBe(true)
    expect(isTerminal("organization", "inactive")).toBe(false)
  })

  it("reports open for types with no status, and for unknown statuses", () => {
    // Absence of a terminal status is not evidence of one.
    expect(isTerminal("person", undefined)).toBe(false)
    // Types with no status column at all. `note` and `event` used to stand here
    // and are gone — an entity type that cannot be constructed should not be
    // nameable, which is why removing them from the union broke this line.
    expect(isTerminal("moment", undefined)).toBe(false)
    expect(isTerminal("location", "cancelled")).toBe(false)
    expect(isTerminal("effort", "bogus")).toBe(false)
    expect(isTerminal("effort", null)).toBe(false)
  })

  it("reads a whole row", () => {
    expect(rowIsTerminal("effort", { status: "completed" })).toBe(true)
    expect(rowIsTerminal("effort", { status: "active" })).toBe(false)
    expect(rowIsTerminal("effort", null)).toBe(false)
  })
})

describe("byLifecycle", () => {
  const order = (type: Parameters<typeof byLifecycle>[0], statuses: string[]) =>
    byLifecycle(
      type,
      statuses.map((status, i) => ({ status, i })),
    ).map((r) => r.status)

  it("puts live work first and finished work last", () => {
    expect(order("effort", ["completed", "someday", "active"])).toEqual([
      "active",
      "someday",
      "completed",
    ])
    expect(order("effort", ["cancelled", "completed", "someday", "monitoring"])).toEqual([
      "monitoring",
      "someday",
      "completed",
      "cancelled",
    ])
  })

  it("keeps stalled work with the living, ahead of what hasn't started", () => {
    expect(order("effort", ["someday", "paused", "waiting"])).toEqual([
      "paused",
      "waiting",
      "someday",
    ])
  })

  it("is stable, so the caller's order survives inside a phase", () => {
    const rows = [
      { status: "active", i: 0 },
      { status: "completed", i: 1 },
      { status: "active", i: 2 },
    ]
    expect(byLifecycle("effort", rows).map((r) => r.i)).toEqual([0, 2, 1])
    expect(rows.map((r) => r.i)).toEqual([0, 1, 2]) // copies rather than sorting in place
  })

  it("leaves rows with no status alone", () => {
    expect(byLifecycle("moment", [{ id: "b" }, { id: "a" }]).map((r) => r.id)).toEqual(["b", "a"])
  })
})
