import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import { TASK } from "@/test/fixtures"
import type { ChangeLog } from "@/services/api/history"
import type { Task } from "@/services/api/types"

/** S40, on the task: what changed and when — including a finish taken back,
 *  which the Log forgets when a task is reopened. */

const at = (n: number) => `2026-11-0${n}T15:00:00Z`
const change = (n: number, action: ChangeLog["action"], changes: ChangeLog["changes"]): ChangeLog => ({
  id: `c${n}`,
  entity_type: "tasks",
  entity_id: TASK.id,
  entity_label: null,
  action,
  changes,
  created_at: at(n),
})

const LOG: ChangeLog[] = [
  change(1, "insert", { title: "Renew the passport" }),
  change(2, "update", { due_date: { old: null, new: "2026-11-20" }, updated_at: { old: "x", new: "y" } }),
  change(3, "update", { plan: { old: "Post it", new: "Photos first, then post it" } }),
  change(4, "update", { ending: { old: null, new: "discharged" } }),
  change(5, "update", { ending: { old: "discharged", new: null } }),
  change(6, "update", { position: { old: 1024, new: -512 } }),
]

vi.mock("@/services/api/history", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/history")>()),
  useEntityHistory: () => ({ data: LOG }),
}))

const { TaskHistory } = await import("@/entities/task/History")

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TaskHistory task={TASK as unknown as Task} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe("a task's history", () => {
  it("is folded to a count, and says each change in words, newest first", async () => {
    const user = userEvent.setup()
    mount()
    expect(screen.queryByText("Created")).toBeNull()
    await user.click(screen.getByRole("button", { name: "6 changes" }))

    const rows = screen.getAllByRole("listitem").map((li) => li.textContent ?? "")
    expect(rows).toHaveLength(6)
    expect(rows[0]).toMatch(/Reranked/)
    expect(rows[1]).toMatch(/Opened again/)
    expect(rows[2]).toMatch(/Completed/)
    expect(rows[3]).toMatch(/Plan rewritten/)
    expect(rows[4]).toMatch(/Due: none → /)
    expect(rows[4]).not.toMatch(/Updated/)
    expect(rows[5]).toMatch(/Created/)
  })

  it("shows what a rewritten field said before", async () => {
    const user = userEvent.setup()
    mount()
    await user.click(screen.getByRole("button", { name: "6 changes" }))
    await user.click(screen.getByRole("button", { name: /see what it said/ }))
    expect(screen.getByText("Post it")).toBeInTheDocument()
  })
})
