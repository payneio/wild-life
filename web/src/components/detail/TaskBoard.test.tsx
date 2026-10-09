import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it } from "vitest"
import { TaskBoard } from "@/components/detail/TaskBoard"
import { TASK } from "@/test/fixtures"
import type { Task } from "@/services/api/types"

/**
 * Finished work folds to one line, and whether you keep it open is remembered
 * in this browser — for every board, because it is a habit rather than a fact
 * about one effort (2026-10-09). It also folds back: it once opened with no way
 * to close it short of reloading the page.
 */

const tasks = [
  { ...TASK, id: "open-1", title: "Still to do" },
  { ...TASK, id: "done-1", title: "Finished thing", ending: "discharged" },
] as Task[]

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TaskBoard tasks={tasks} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => localStorage.clear())

describe("the Done section", () => {
  it("opens, stays open across a reload, and folds back", async () => {
    const user = userEvent.setup()
    const first = mount()
    expect(screen.queryByText("Finished thing")).toBeNull()
    await user.click(screen.getByRole("button", { name: /1 done/ }))
    expect(screen.getByText("Finished thing")).toBeInTheDocument()
    first.unmount()

    // A new page load reads what you left it as.
    const second = mount()
    expect(screen.getByText("Finished thing")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: /Done · 1/ }))
    expect(screen.queryByText("Finished thing")).toBeNull()
    second.unmount()

    mount()
    expect(screen.queryByText("Finished thing")).toBeNull()
  })
})
