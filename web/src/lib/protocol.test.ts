import { describe, expect, it } from "vitest"
import { protocolState } from "@/lib/protocol"
import { PROTOCOL } from "@/test/fixtures"
import type { Protocol } from "@/services/api/types"

const p = (over: Partial<Record<keyof Protocol, unknown>>) => ({ ...PROTOCOL, ...over }) as Protocol

/** S54: how a course ended is read off its act, and a course that ran past its
 *  end with nothing said is neither finished nor stopped. */
describe("protocolState", () => {
  it("reads an ending act before anything else", () => {
    expect(protocolState(p({ ending: "discharged", end_date: "2020-01-01" }))).toBe("completed")
    expect(protocolState(p({ ending: "abandoned" }))).toBe("stopped")
    expect(protocolState(p({ ending: "voided" }))).toBe("voided")
  })

  it("says a course past its end with no act ran out", () => {
    expect(protocolState(p({ start_date: "2020-01-01", end_date: "2020-01-14" }))).toBe("ran out")
  })

  it("is paused, planned or active otherwise", () => {
    expect(protocolState(p({ paused_since: "2026-01-01" }))).toBe("paused")
    expect(protocolState(p({ start_date: "2999-01-01" }))).toBe("planned")
    expect(protocolState(p({ start_date: "2020-01-01", end_date: null }))).toBe("active")
  })
})
