import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { PROTOCOL } from "@/test/fixtures"
import type { Entity } from "@/services/api/types"

/**
 * A course ends by an act, in view while it is open (S54): Complete, or Stop
 * with a reason — not an end date edited to look finished.
 */

const { ended } = vi.hoisted(() => ({ ended: [] as Record<string, unknown>[] }))

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  useEndCourse: () => ({ mutate: (v: Record<string, unknown>) => ended.push(v) }),
}))

const { ProtocolDetail } = await import("@/entities/protocol/Detail")

function mount(over: Record<string, unknown> = {}) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ProtocolDetail entity={{ ...PROTOCOL, ...over } as unknown as Entity} onClose={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  ended.length = 0
})

describe("ending a course", () => {
  it("completes it in one act", async () => {
    const user = userEvent.setup()
    mount()
    await user.click(screen.getByRole("button", { name: /Complete/ }))
    expect(ended).toEqual([{ id: PROTOCOL.id, act: "complete" }])
  })

  it("stops it with a reason", async () => {
    const user = userEvent.setup()
    mount()
    await user.click(screen.getByRole("button", { name: /Stop…/ }))
    await user.type(screen.getByPlaceholderText(/side effects, no change/), "side effects")
    await user.click(screen.getAllByRole("button", { name: "Stop it" })[0])
    expect(ended).toEqual([{ id: PROTOCOL.id, act: "drop", cause: "abandoned", why: "side effects" }])
  })

  it("offers to reopen one that has ended, and says how it ended", () => {
    mount({ ending: "abandoned", ended_at: "2026-08-06T12:00:00Z" })
    expect(screen.getByRole("button", { name: "Reopen" })).toBeInTheDocument()
    expect(screen.getByText(/^Stopped \w{3}, Aug 6/)).toBeInTheDocument()
  })
})
