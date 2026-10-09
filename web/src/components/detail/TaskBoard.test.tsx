import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { TaskBoard } from "@/components/detail/TaskBoard"
import { TASK } from "@/test/fixtures"
import type { Task } from "@/services/api/types"

const { moved } = vi.hoisted(() => ({ moved: [] as Record<string, unknown>[] }))
vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  useMoveTask: () => ({ mutate: (v: Record<string, unknown>) => moved.push(v) }),
}))

/**
 * Finished work folds to one line, and whether you keep it open is remembered
 * in this browser — for every board, because it is a habit rather than a fact
 * about one effort (2026-10-09). It also folds back: it once opened with no way
 * to close it short of reloading the page.
 */

const tasks = [
  { ...TASK, id: "first-1", title: "Ranked first", position: 1024 },
  { ...TASK, id: "open-1", title: "Still to do", position: 2048 },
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

beforeEach(() => {
  localStorage.clear()
  moved.length = 0
})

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

describe("picking the day's work", () => {
  // 2026-10-09: the section appeared only once a drag had begun, so there was
  // nowhere to aim — and dragging is the hard way on a phone.
  it("keeps In progress on the board as somewhere to drop, even when empty", () => {
    mount()
    expect(screen.getByText(/In progress · 0/)).toBeInTheDocument()
  })

  it("starts a task in one click, and stops one back to the top of To do", async () => {
    const user = userEvent.setup()
    mount()
    await user.click(screen.getByRole("button", { name: "Start Still to do" }))
    // Picked for today is the next thing: first in the whole scope, not last.
    expect(moved.at(-1)).toMatchObject({ id: "open-1", status: "in_progress", before_id: "first-1" })
    // The guess moves it at once; stopping sends it back.
    await user.click(screen.getByRole("button", { name: "Stop Still to do" }))
    expect(moved.at(-1)).toMatchObject({ id: "open-1", status: "planned" })
  })
})

describe("a task row", () => {
  it("copies the task's id", async () => {
    const user = userEvent.setup()
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true })
    mount()
    await user.click(screen.getAllByRole("button", { name: "Copy id" })[1])
    expect(writeText).toHaveBeenCalledWith("open-1")
  })

  it("has no Move to top: Start puts a task first", () => {
    mount()
    expect(screen.queryByTitle("Move to top")).toBeNull()
  })
})
