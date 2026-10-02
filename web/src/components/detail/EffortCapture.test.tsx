import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"

/**
 * A task can be added to an effort from a phone.
 *
 * The board used to carry a bare `<Input>` whose commit hung off
 * `e.key === "Enter"`, with no form and no button. Phone keyboards with
 * autocorrect on deliver the return key as a composition keydown
 * (`key: "Unidentified"`, `keyCode: 229`), so the handler never fired and there
 * was no other control — adding a task to a project from a phone was not slow,
 * it was impossible. `QuickCreate` exists precisely for this and documents the
 * reasoning; the board had opted out of it.
 *
 * The assertion is deliberately about *native form submission* rather than about
 * which component is used: it is the behaviour a phone actually produces, and it
 * stays true of any future rewrite that keeps the guarantee.
 */

const createTask = vi.fn()

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  tasks: {
    resource: "tasks",
    useList: () => ({ data: [] }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: createTask, mutateAsync: vi.fn() }),
    useUpdate: () => ({ mutate: vi.fn() }),
    useRemove: () => ({ mutate: vi.fn() }),
  },
  efforts: {
    resource: "efforts",
    useList: () => ({ data: [] }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
    useUpdate: () => ({ mutate: vi.fn() }),
    useRemove: () => ({ mutate: vi.fn() }),
  },
}))

const { EffortBoard } = await import("@/components/detail/planning")

function mount(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

const effort = { id: "p1", name: "Deck", status: "active", next_action: null, target_date: null } as never

describe("adding a task to an effort", () => {
  it("commits when the keyboard submits instead of sending Enter", async () => {
    const user = userEvent.setup()
    createTask.mockClear()
    mount(<EffortBoard entity={effort} />)

    const input = screen.getByPlaceholderText("Add a task to Deck…")
    await user.type(input, "Order the boards")

    // What a phone keyboard's return key actually drives: native form
    // submission. No Enter keydown is sent anywhere in this test.
    const form = input.closest("form")
    expect(form, "the capture line must submit through a form").toBeTruthy()
    form?.requestSubmit()

    expect(createTask).toHaveBeenCalledWith(
      expect.objectContaining({ title: "Order the boards", effort_id: "p1" }),
    )
  })

  it("keeps the field focused so the next task can be typed straight away", async () => {
    const user = userEvent.setup()
    createTask.mockClear()
    mount(<EffortBoard entity={effort} />)

    const input = screen.getByPlaceholderText("Add a task to Deck…")
    await user.type(input, "Order the boards{Enter}")
    expect(createTask).toHaveBeenCalledTimes(1)
    expect(input).toHaveValue("")
    expect(input).toHaveFocus()
  })
})
