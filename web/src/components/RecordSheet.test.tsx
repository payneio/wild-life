import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import { METRIC, METRIC_GROUP } from "@/test/fixtures"

/**
 * One rating is a reading in its own right (2026-10-09): recording Energy from
 * its outcome opened the whole weekly check-in. A measure records on its own,
 * with its sitting offered; a panel with no measure named — Today's step — is
 * the sitting.
 */

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  metrics: {
    resource: "metrics",
    useGet: (id?: string) => ({ data: id ? { ...METRIC, name: "Energy (self-rating)" } : undefined }),
    useList: () => ({ data: [] }),
  },
  metricGroups: {
    resource: "metric-groups",
    useGet: (id?: string) => ({ data: id ? { ...METRIC_GROUP, name: "Weekly check-in" } : undefined }),
    useList: () => ({ data: [] }),
  },
  useGroupMembers: () => ({ data: [] }),
}))

const { RecordSheet } = await import("@/components/RecordSheet")

function mount(props: { metricId?: string; panelId?: string }) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false, enabled: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <RecordSheet open onClose={() => {}} {...props} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe("recording a measure that belongs to a panel", () => {
  it("records the measure on its own, with the sitting offered", async () => {
    const user = userEvent.setup()
    mount({ metricId: "m1", panelId: "g1" })
    expect(screen.getAllByText("Record Energy (self-rating)").length).toBeGreaterThan(0)
    expect(screen.getAllByPlaceholderText("Value").length).toBeGreaterThan(0)
    await user.click(screen.getAllByRole("button", { name: /Record the whole Weekly check-in/ })[0])
    expect(screen.getAllByText("Weekly check-in").length).toBeGreaterThan(0)
  })

  it("opens the sitting when no measure is named", () => {
    mount({ panelId: "g1" })
    expect(screen.queryByPlaceholderText("Value")).toBeNull()
    expect(screen.getAllByText("Weekly check-in").length).toBeGreaterThan(0)
  })
})
