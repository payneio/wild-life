import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"

/**
 * A meeting's page before anything has happened to it.
 *
 * Opening it creates nothing — "computed, never materialised". The first words
 * of notes do, because writing about this Thursday is what happens to it; and
 * the page stays put while you keep typing, rather than swapping itself for
 * the stored record mid-sentence.
 */

const RULE = "83ced2b4-75e8-4fe6-8e84-dc9f8d74f58a"
const OCC_OFFSET = "2026-07-30T08:30:00-07:00"
const OCC_Z = "2026-07-30T15:30:00Z"

const { posted, materialised } = vi.hoisted(() => ({
  posted: [] as { path: string; body: Record<string, unknown> }[],
  materialised: [] as unknown[],
}))

vi.mock("@/services/api/client", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/services/api/client")>()
  return {
    ...real,
    apiClient: {
      ...real.apiClient,
      post: async (path: string, body: Record<string, unknown>) => {
        posted.push({ path, body })
        return { id: "notes-id" }
      },
      patch: async () => ({}),
    },
  }
})

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  useOccurrences: () => ({
    data: [
      {
        rule_id: RULE,
        moment_id: null,
        occurrence_at: OCC_OFFSET,
        start_at: OCC_OFFSET,
        end_at: "2026-07-30T13:00:00-07:00",
        title: "MADE: Explore team meeting",
      },
    ],
    isLoading: false,
  }),
  routines: {
    resource: "routines",
    useGet: () => ({ data: undefined }),
    useList: () => ({ data: [] }),
  },
  useEditOccurrence: () => ({
    mutateAsync: async (v: unknown) => {
      materialised.push(v)
      return { moment_id: "meeting-id" }
    },
  }),
}))

const { OccasionSlotPage } = await import("@/components/OccasionSlotPage")

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[`/moments/slot/${RULE}?occ=${encodeURIComponent(OCC_Z)}&notes`]}>
        <Routes>
          <Route path="/moments/slot/:ruleId" element={<OccasionSlotPage />} />
          <Route path="/moments/:id" element={<div>the stored record</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  posted.length = 0
  materialised.length = 0
})

describe("a meeting's page, while it is a projection", () => {
  it("creates nothing merely by being opened", () => {
    mount()
    expect(screen.getByText("MADE: Explore team meeting")).toBeInTheDocument()
    expect(materialised).toEqual([])
    expect(posted).toEqual([])
  })

  it("gives the meeting a row with the first words, files the notes there, and stays", async () => {
    mount()
    const user = userEvent.setup()
    await user.type(screen.getByRole("textbox"), "Shared progress on AO2.5")
    await waitFor(() => expect(posted).toHaveLength(1), { timeout: 3000 })
    expect(materialised).toEqual([
      { scope: "this", rule_id: RULE, occurrence_at: OCC_Z, changes: {} },
    ])
    const [{ path, body }] = posted
    expect(path).toBe("/moments")
    expect(body.kind).toBe("observation")
    // Notes are written at an instant — while the meeting runs — not on a day.
    expect(body.started_at).toBeTruthy()
    expect(body.start_day).toBeUndefined()
    expect(body.links).toContainEqual({ role: "subject", entity_type: "moment", entity_id: "meeting-id" })
    // Still the page you were typing on.
    expect(screen.queryByText("the stored record")).toBeNull()
    expect(screen.getByRole("textbox")).toHaveValue("Shared progress on AO2.5")
  })
})
