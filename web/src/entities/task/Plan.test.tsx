import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { TASK } from "@/test/fixtures"
import type { Entity } from "@/services/api/types"

/**
 * S56, S57: a task says what, when it is done, how, and how it went — all
 * always on its page (2026-10-13), finishing in one tap, and how it went
 * written into the completion it made.
 */

const { acts } = vi.hoisted(() => ({ acts: [] as Record<string, unknown>[] }))

const ENDED_BY = "99999999-9999-9999-9999-999999999999"
const update = vi.fn()

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  moments: {
    resource: "moments",
    useGet: (id?: string) => ({
      data:
        id === ENDED_BY
          ? { id, body: "Post office was closed; went Monday", links: [], source_ref: `task:${TASK.id}:done` }
          : undefined,
    }),
    useList: () => ({ data: [] }),
    useUpdate: () => ({ mutate: update }),
    useRemove: () => ({ mutate: vi.fn() }),
    useCreate: () => ({ mutate: vi.fn() }),
  },
  useTaskAct: () => ({ mutate: (v: Record<string, unknown>) => acts.push(v), isPending: false }),
}))

const { TaskDetail } = await import("@/entities/task/Detail")

function mount(over: Record<string, unknown>) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TaskDetail entity={{ ...TASK, ...over } as unknown as Entity} onClose={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  acts.length = 0
})

describe("a task's what, how and how it went", () => {
  it("shows all three on an open task, and completes in one tap even with a plan", async () => {
    const user = userEvent.setup()
    mount({ plan: "Photos at the pharmacy, then post the form" })
    expect(screen.getByText("Description")).toBeInTheDocument()
    expect(screen.getByText("Done when")).toBeInTheDocument()
    expect(screen.getByText("Plan")).toBeInTheDocument()
    expect(screen.getByText("How it went")).toBeInTheDocument()
    expect(screen.getByText(/Once it is done/)).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Complete" }))
    expect(acts).toEqual([{ act: "complete", id: TASK.id }])
  })

  it("shows the plan's place even when there is none", () => {
    mount({ plan: null })
    expect(screen.getByText("Plan")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "+ Plan" })).toBeNull()
  })

  it("writes how it went into the completion, in place", async () => {
    const user = userEvent.setup()
    mount({ ending: "discharged", ended_by: ENDED_BY, ended_at: "2026-10-12T17:00:00Z" })
    await user.click(screen.getByText("Post office was closed; went Monday"))
    await user.type(screen.getByDisplayValue("Post office was closed; went Monday"), " morning")
    await user.tab()
    expect(update).toHaveBeenCalledWith({
      id: ENDED_BY,
      body: { body: "Post office was closed; went Monday morning", links: [] },
    })
  })
})
