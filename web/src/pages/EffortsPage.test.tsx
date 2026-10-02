import { render, screen } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { EFFORT } from "@/test/fixtures"

/**
 * S45 on the index: which efforts have nothing you could pick up, plainly.
 *
 * A stalled child under a parent whose own row reads healthy was folded away —
 * three of the six stalled efforts on the day it was walked — so the finding
 * the page exists to show needed a click per parent to find.
 */
const ROWS = [
  { ...EFFORT, id: "cstf", name: "CSTF", area_id: "a1", parent_id: null, status: "active", next_action: "Write the brief", next_action_task_id: "t1" },
  { ...EFFORT, id: "dir", name: "Wild Directory", area_id: null, parent_id: "cstf", status: "active", next_action: null, next_action_task_id: null },
  { ...EFFORT, id: "net", name: "Networking", area_id: null, parent_id: "cstf", status: "proposed", next_action: "Reach out", next_action_task_id: "t2" },
  { ...EFFORT, id: "home", name: "Home", area_id: "a1", parent_id: null, status: "active", next_action: "Fix the gate", next_action_task_id: "t3" },
  { ...EFFORT, id: "shed", name: "Shed", area_id: null, parent_id: "home", status: "active", next_action: "Order wood", next_action_task_id: "t4" },
]

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  efforts: {
    resource: "efforts",
    useList: () => ({ data: ROWS, isLoading: false }),
    useCreate: () => ({ mutate: vi.fn() }),
  },
  areas: {
    resource: "areas",
    useList: () => ({ data: [{ id: "a1", name: "Society", status: "active" }] }),
  },
}))

const { EffortsPage } = await import("@/pages/EffortsPage")

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <EffortsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe("the Efforts index", () => {
  beforeEach(() => localStorage.clear())

  it("opens a parent that holds a stalled effort, with no click", () => {
    mount()
    expect(screen.getByText("Wild Directory")).toBeInTheDocument()
    expect(screen.getByText("— no available action")).toBeInTheDocument()
  })

  it("keeps a parent whose children are all fine folded", () => {
    mount()
    expect(screen.queryByText("Shed")).not.toBeInTheDocument()
  })

  it("links a next action to its task", () => {
    mount()
    expect(screen.getByText("→ Write the brief").closest("a")?.getAttribute("href")).toBe("/tasks/t1")
  })
})
