import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { TodayRhythms } from "@/components/TodayRhythms"
import { METRIC } from "@/test/fixtures"
import type { RegimenEntry } from "@/services/api/types"

const { logStep, crud } = vi.hoisted(() => ({
  logStep: vi.fn(),
  crud: (resource: string) => ({
    resource,
    useList: () => ({ data: [] }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: () => {}, isPending: false }),
    useUpdate: () => ({ mutate: () => {} }),
    useRemove: () => ({ mutate: () => {} }),
  }),
}))

const step = (over: Partial<RegimenEntry>): RegimenEntry => ({
  routine_id: "r1",
  label: "Step",
  kind: "activity",
  slot: "",
  medication_id: null,
  amount: null,
  unit: null,
  source_protocol_id: null,
  source_protocol_name: null,
  metric_id: null,
  metric_group_id: null,
  measured_at: null,
  panel_size: null,
  due_by: null,
  ...over,
})

let regimen: RegimenEntry[] = []

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  useRegimen: () => ({ data: regimen }),
  useLogStep: () => ({ mutate: logStep }),
  useSkipRoutine: () => ({ mutate: vi.fn() }),
  routineInstances: crud("routine-instances"),
  metrics: {
    ...crud("metrics"),
    // Read at call time: the factory runs before the fixtures module is ready.
    useGet: (id?: string) => ({
      data: id ? { ...METRIC, name: "Energy (self-rating)", scale: "1 = drained · 10 = full" } : undefined,
    }),
  },
  metricEntries: crud("metric-entries"),
}))

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TodayRhythms />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe("measurement steps on Today", () => {
  beforeEach(() => logStep.mockReset())

  it("are met by a reading, not a tick", async () => {
    regimen = [step({ routine_id: "m1", label: "Energy (self-rating)", kind: "measurement", metric_id: METRIC.id })]
    const user = userEvent.setup()
    mount()
    expect(screen.getByText("Measurements")).toBeInTheDocument()
    const box = screen.getByTitle("Record")
    await user.click(box)
    // The box opens the reading — with the rating's anchors — and logs nothing.
    expect(logStep).not.toHaveBeenCalled()
    expect(screen.getAllByText("1 = drained · 10 = full").length).toBeGreaterThan(0)
    expect(screen.getByRole("link", { name: "Energy (self-rating)" })).toHaveAttribute(
      "href",
      `/metrics/${METRIC.id}`,
    )
  })

  it("read as done once today's reading exists", () => {
    regimen = [
      step({
        routine_id: "m1",
        label: "Weekly check-in",
        kind: "measurement",
        metric_group_id: "g1",
        panel_size: 12,
        measured_at: "2026-10-08T09:00:00Z" as RegimenEntry["measured_at"],
      }),
    ]
    mount()
    expect(screen.getByTitle("Record again")).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Weekly check-in · 12" })).toHaveAttribute("href", "/panels/g1")
  })
})
