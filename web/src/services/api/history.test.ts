import { describe, expect, it } from "vitest"
import { versionsOf, type ChangeLog } from "@/services/api/history"

const c = (action: ChangeLog["action"], changes: Record<string, unknown>): ChangeLog =>
  ({ id: "x", entity_type: "tasks", entity_id: "t", entity_label: null, action, changes, created_at: "" }) as ChangeLog

/** A plan is rewritten as the work goes; the end is best read against what it
 *  first said (S56), so every version is read back off the history. */
describe("versionsOf", () => {
  it("reads each value a field held, oldest first, skipping blanks and other fields", () => {
    const log = [
      c("insert", { title: "Fix the gate", plan: "Plane it" }),
      c("update", { description: { old: null, new: "Sticks" } }),
      c("update", { plan: { old: "Plane it", new: "Check the hinge" } }),
      c("update", { plan: { old: "Check the hinge", new: "" } }),
      c("update", { plan: { old: "", new: "Tighten the hinge" } }),
    ]
    expect(versionsOf(log, "plan")).toEqual(["Plane it", "Check the hinge", "Tighten the hinge"])
  })
})
