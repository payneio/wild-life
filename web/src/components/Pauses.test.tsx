import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { Pauses } from "@/components/Pauses"
import { RecordContext } from "@/components/record/context"
import { today } from "@/lib/date"
import type { Pause } from "@/services/api/types"

const { create, resume, state } = vi.hoisted(() => ({
  create: vi.fn(),
  resume: vi.fn(),
  state: { list: [] as unknown[] },
}))

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  pauses: {
    resource: "pauses",
    useList: () => ({ data: state.list }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: create, isPending: false }),
    useUpdate: () => ({ mutate: () => {} }),
    useRemove: () => ({ mutate: () => {} }),
  },
  useResumePause: () => ({ mutate: resume, isPending: false }),
}))

const span = (over: Record<string, unknown>): Pause =>
  ({
    id: "p1",
    effort_id: "e1",
    protocol_id: null,
    routine_id: null,
    starts_on: "2026-09-01",
    ends_on: null,
    reason: null,
    created_at: "2026-09-01T00:00:00Z",
    updated_at: "2026-09-01T00:00:00Z",
    ...over,
  }) as Pause

function mount() {
  const ctx = { row: {}, save: () => {}, saveMany: () => {}, register: () => {} }
  return render(
    <RecordContext.Provider value={ctx}>
      <Pauses scope="effort" id="e1" folded={false} />
    </RecordContext.Provider>,
  )
}

describe("a pause is a dated span", () => {
  beforeEach(() => {
    create.mockReset()
    resume.mockReset()
  })

  it("pauses from today, with a reason", async () => {
    state.list = []
    const user = userEvent.setup()
    mount()
    await user.type(screen.getByPlaceholderText(/Why/), "travelling")
    await user.click(screen.getByRole("button", { name: "Pause" }))
    expect(create).toHaveBeenCalledWith(
      { effort_id: "e1", starts_on: today(), ends_on: null, reason: "travelling" },
      expect.anything(),
    )
  })

  it("resumes the pause covering today, and keeps the ones before it", async () => {
    state.list = [
      span({ id: "now", reason: "a flare" }),
      span({ id: "old", starts_on: "2026-03-01", ends_on: "2026-03-10", reason: "away" }),
    ]
    const user = userEvent.setup()
    mount()
    expect(screen.getByText(/Paused since .* — a flare/)).toBeInTheDocument()
    expect(screen.getByText(/· away/)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Resume today" }))
    expect(resume).toHaveBeenCalledWith("now")
  })
})
