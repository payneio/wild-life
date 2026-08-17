import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"

/**
 * A failed capture must not destroy the thought.
 *
 * The composer used to clear itself synchronously, the instant it handed the
 * body to `onSubmit` — before the write resolved. So a rejected save emptied the
 * box and then toasted "Couldn't save — the change was undone", describing an
 * undo of writing that no longer existed anywhere: no draft, no local copy,
 * nothing to retry. S39's guard (2,755 bytes lost, recovered out of dead tuples)
 * arriving on S1's path, which is the path with an eight-second budget and the
 * least tolerance for retyping.
 *
 * The composer now awaits `onSubmit` and clears only on success. That only works
 * if the caller *returns* its promise, so the second test pins the two halves
 * together — a caller that swallows it silently reverts the fix.
 */

// Partial: the registry builds a crud for every entity at module scope, so a
// total mock cannot load. Mirrors `MomentComposer.test.tsx`.
vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  moments: {
    resource: "moments",
    useGet: () => ({ data: undefined }),
    useList: () => ({ data: [] }),
    useUpdate: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
    useRemove: () => ({ mutate: vi.fn() }),
    useCreate: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
  },
}))

const { MomentComposer } = await import("@/components/MomentComposer")

function mount(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

describe("a capture that fails to save stays in the box", () => {
  it("keeps the body when the write rejects", async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn(() => Promise.reject(new Error("offline")))

    mount(
      <MomentComposer
        mode="create"
        kind="capture"
        placeholder="Take notes…"
        createLabel="Save"
        onSubmit={onSubmit}
      />,
    )

    const box = screen.getByPlaceholderText("Take notes…")
    await user.type(box, "the thought with nowhere to go")
    await user.click(screen.getByRole("button", { name: "Save" }))

    expect(onSubmit).toHaveBeenCalled()
    expect(box).toHaveValue("the thought with nowhere to go")
  })

  it("clears once the write resolves", async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn(() => Promise.resolve({ id: "m1" }))

    mount(
      <MomentComposer
        mode="create"
        kind="capture"
        placeholder="Take notes…"
        createLabel="Save"
        onSubmit={onSubmit}
      />,
    )

    const box = screen.getByPlaceholderText("Take notes…")
    await user.type(box, "sort the gut problem")
    await user.click(screen.getByRole("button", { name: "Save" }))

    expect(onSubmit).toHaveBeenCalled()
    expect(box).toHaveValue("")
  })

  it("does not post twice while the first write is in flight", async () => {
    const user = userEvent.setup()
    let release: (v: unknown) => void = () => {}
    const onSubmit = vi.fn(() => new Promise((r) => (release = r)))

    mount(
      <MomentComposer
        mode="create"
        kind="capture"
        placeholder="Take notes…"
        createLabel="Save"
        onSubmit={onSubmit}
      />,
    )

    await user.type(screen.getByPlaceholderText("Take notes…"), "one thought")
    const save = screen.getByRole("button", { name: "Save" })
    await user.click(save)
    await user.click(save)

    // The text no longer clears on submit, so without a guard the second click
    // would send the same body again.
    expect(onSubmit).toHaveBeenCalledTimes(1)
    release({ id: "m1" })
  })
})
