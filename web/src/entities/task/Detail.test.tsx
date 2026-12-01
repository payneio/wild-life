import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it } from "vitest"
import { Record } from "@/components/record/Record"
import { recordFields } from "@/components/record/typed"
import { REGISTRY } from "@/services/api/registry"
import { TaskDetail } from "@/entities/task/Detail"
import { STATUS_MOVE } from "@/entities/task/status"
import { TASK } from "@/test/fixtures"
import type { Task } from "@/services/api/types"

function mount(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

describe("TaskDetail", () => {
  it("shows the task's own values", () => {
    mount(<TaskDetail entity={TASK} onClose={() => {}} />)
    expect(screen.getByDisplayValue("Renew the passport")).toBeInTheDocument()
    expect(screen.getByText("Photos, form DS-82, cheque")).toBeInTheDocument()
  })

  // 2026-10-12: a description's list showed as hyphens while the plan below it
  // rendered. Every prose field renders, and Enter is a line break.
  it("renders prose fields as markdown, and edits the source in place", async () => {
    const description = "Bring:\nthe cheque\n\n- photos\n- [the form](https://travel.state.gov)"
    mount(<TaskDetail entity={{ ...TASK, description } as typeof TASK} onClose={() => {}} />)
    expect(screen.getByText("photos").tagName).toBe("LI")
    expect(screen.getByRole("link", { name: "the form" })).toBeInTheDocument()
    expect(screen.getByText(/Bring:/).querySelector("br")).not.toBeNull()

    await userEvent.setup().click(screen.getByText(/Bring:/))
    expect(screen.getByDisplayValue(/- photos/)).toHaveFocus()
  })

  it("offers a move out of every status", () => {
    // `STATUS_MOVE` is total over the type; this checks each move is drawn.
    for (const [status, move] of Object.entries(STATUS_MOVE)) {
      const { unmount } = mount(
        <TaskDetail entity={{ ...TASK, status } as typeof TASK} onClose={() => {}} />,
      )
      expect(screen.getByRole("button", { name: move.label })).toBeInTheDocument()
      unmount()
    }
  })

  it("draws only the facts that are set", () => {
    mount(<TaskDetail entity={{ ...TASK, recurrence: null, estimated_minutes: null } as typeof TASK} onClose={() => {}} />)
    // Scoped to the facts line: the sheets are mounted, hidden, and carry the
    // same words as their labels.
    const facts = screen.queryByTestId("task-facts")
    expect(facts?.textContent ?? "").not.toMatch(/Repeats|~\d+ min/)
  })
  // The board's rows could copy a task's id and its page could not (2026-12-01).
  it("copies the task's id from its page", async () => {
    const user = userEvent.setup()
    mount(<TaskDetail entity={TASK} onClose={() => {}} />)
    await user.click(await screen.findByRole("button", { name: "Copy id" }))
    expect(await navigator.clipboard.readText()).toBe(TASK.id)
  })
})

describe("coverage detector", () => {
  it("reports fields a layout drops", () => {
    // Guards the guard: if this ever came back empty, the coverage suite would
    // pass vacuously for every entity.
    let missing: string[] = []
    const F = recordFields<Task>()
    mount(
      <Record
        def={REGISTRY.task}
        entity={TASK}
        onClose={() => {}}
        omit={["position"]}
        onCoverage={(m) => (missing = m)}
      >
        <F.Title field="title" />
      </Record>,
    )
    expect(missing).toContain("status")
    expect(missing).toContain("due_date")
    expect(missing).not.toContain("position")
    expect(missing).not.toContain("created_at")
  })
})
