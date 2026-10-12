import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { TASK } from "@/test/fixtures"
import type { Entity } from "@/services/api/types"

/**
 * S56: a task says what, how, and how it went. With a plan, finishing opens
 * the plan beside "how did it actually go?"; without one it stays one tap.
 */

const { acts } = vi.hoisted(() => ({ acts: [] as Record<string, unknown>[] }))

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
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
  it("offers a plan quietly when there is none, and completes in one tap", async () => {
    const user = userEvent.setup()
    mount({ plan: null })
    expect(screen.getByRole("button", { name: "+ Plan" })).toBeInTheDocument()
    // The action bar's — the "Complete with a note" sheet stays mounted too.
    await user.click(screen.getAllByRole("button", { name: "Complete" })[0])
    expect(acts).toEqual([{ act: "complete", id: TASK.id }])
  })

  it("finishes a planned task with the plan in view and how it went", async () => {
    const user = userEvent.setup()
    mount({ plan: "Photos at the pharmacy, then post the form" })
    await user.click(screen.getByRole("button", { name: "Complete…" }))
    expect(screen.getAllByText("Photos at the pharmacy, then post the form").length).toBeGreaterThan(1)
    await user.type(screen.getByPlaceholderText("How did it actually go? (optional)"), "Post office was closed; went Monday")
    await user.click(screen.getAllByRole("button", { name: "Complete" }).at(-1)!)
    expect(acts).toEqual([
      { act: "complete", id: TASK.id, resolution: "Post office was closed; went Monday" },
    ])
  })
})
