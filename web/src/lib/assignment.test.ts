import { describe, expect, it } from "vitest"
import type { Instant } from "@/lib/date"
import { conversationOf } from "./assignment"

const base = { last_move: null, last_move_at: null, asked_of: null, responsible_id: "me" }

describe("conversationOf", () => {
  it("is nothing when nobody was ever asked", () => {
    expect(conversationOf(base)).toBeNull()
  })

  it("names who was asked while an offer is open, and who holds it after", () => {
    const offered = conversationOf({ ...base, last_move: "offer", asked_of: "ann" })
    expect(offered).toMatchObject({ state: "offered", open: true, with: "ann" })
    const held = conversationOf({ ...base, last_move: "accept", responsible_id: "ann" })
    expect(held).toMatchObject({ state: "accepted", open: true, with: "ann" })
  })

  it("reads a delivery as open — the task is not done until you check it (S57)", () => {
    const c = conversationOf({ ...base, last_move: "deliver", responsible_id: "ann" })
    expect(c).toMatchObject({ state: "delivered", open: true })
  })

  it("puts a returned delivery back at accepted", () => {
    expect(conversationOf({ ...base, last_move: "return" })?.state).toBe("accepted")
  })

  it("reads a redirect awaiting its new person as an offer to them", () => {
    const c = conversationOf({ ...base, last_move: "redirect", asked_of: "bob" })
    expect(c).toMatchObject({ state: "offered", with: "bob" })
    expect(conversationOf({ ...base, last_move: "redirect" })?.state).toBe("redirected")
  })

  it("says how long it has been quiet", () => {
    const at = "2026-12-01T00:00:00Z" as Instant
    const now = Date.parse("2026-12-03T00:00:00Z")
    const c = conversationOf({ ...base, last_move: "accept", last_move_at: at }, now)
    expect(c?.quietFor).toBe(2 * 86_400)
  })

  it("closes on settle, decline and withdraw", () => {
    for (const m of ["settle", "decline", "withdraw"] as const)
      expect(conversationOf({ ...base, last_move: m })?.open).toBe(false)
  })
})
