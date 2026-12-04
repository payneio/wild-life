import { describe, expect, it } from "vitest"
import { viaReader, type OutboxEntry } from "./deputy"

const P = (id: string) => `wild-life:person:${id}`
const T = (id: string) => `wild-life:task:${id}`
const PAUL = "paul"
const COS = "cos"
const CODER = "coder"

describe("who is doing the work on a task someone else holds (S58)", () => {
  const entries: OutboxEntry[] = [
    // You gave it to cos; cos handed it to coder.
    { subject: T("t1"), requester: P(PAUL), delegate: P(COS) },
    { subject: T("t1"), requester: P(COS), delegate: P(CODER) },
    // You asked coder directly: no one in between.
    { subject: T("t2"), requester: P(PAUL), delegate: P(CODER) },
    { subject: "elsewhere:thing:1", requester: P(COS), delegate: P(CODER) },
  ]
  const via = viaReader(entries)

  it("names the specialist the holder handed it to", () => {
    expect(via({ id: "t1", responsible_id: COS })).toBe(CODER)
  })

  it("is absent when the holder is doing it, or nothing says otherwise", () => {
    expect(via({ id: "t2", responsible_id: CODER })).toBeNull()
    expect(via({ id: "t3", responsible_id: COS })).toBeNull()
    expect(viaReader([])({ id: "t1", responsible_id: COS })).toBeNull()
  })
})
