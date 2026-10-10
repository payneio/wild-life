import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { METRIC, PROTOCOL, ROUTINE } from "@/test/fixtures"
import type { MetricEntry } from "@/services/api/types"
import type { Instant } from "@/lib/date"

const update = vi.fn()
const create = vi.fn()
const remove = vi.fn()
const createEntry = vi.fn()

const entry = (id: string, recorded_at: string, value: number) =>
  ({ ...METRIC, id, metric_id: METRIC.id, recorded_at: recorded_at as Instant, value, notes: null }) as unknown as MetricEntry

// Two readings on the SAME local day. Under the old date-only column these were
// indistinguishable; the time is the only thing that separates them.
const entries = [
  entry("e1", "2026-03-04T15:12:00Z", 128), // 07:12 Pacific
  entry("e2", "2026-03-04T22:03:00Z", 141), // 14:03 Pacific
]
const steps = [
  { ...ROUTINE, id: "step-1", name: "Heel stretches", medication_id: null },
  {
    ...ROUTINE,
    id: "step-2",
    name: null,
    medication_id: "44444444-4444-4444-4444-444444444444",
    amount: 500,
    unit: "mg",
  },
  // What "Add dose" actually creates: a step that names neither yet.
  { ...ROUTINE, id: "step-3", name: null, medication_id: null, amount: null, unit: null },
  // A dose already logged.
  {
    ...ROUTINE,
    id: "step-4",
    name: null,
    kind: "dose",
    medication_id: "55555555-5555-5555-5555-555555555555",
    amount: 1,
    unit: null,
  },
]

// Override only the routines crud; everything else in the module stays real, so
// this doesn't quietly drift from the hooks the component actually uses.
vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  useMetricEntries: () => ({ data: entries }),
  metricEntries: {
    resource: "metric-entries",
    useList: () => ({ data: entries }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: createEntry }),
    useUpdate: () => ({ mutate: vi.fn() }),
    useRemove: () => ({ mutate: vi.fn() }),
  },
  // Which steps have logged occurrences — "step-4", a logged dose.
  routineInstances: {
    resource: "routine-instances",
    useList: (p?: Record<string, string>) => ({
      data: p?.routine_id__eq === "step-4" ? [{ id: "i1" }] : [],
    }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: vi.fn() }),
    useUpdate: () => ({ mutate: vi.fn() }),
    useRemove: () => ({ mutate: vi.fn() }),
  },
  routines: {
    resource: "routines",
    useList: () => ({ data: steps }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: create }),
    useUpdate: () => ({ mutate: update }),
    useRemove: () => ({ mutate: remove }),
  },
}))

const { MetricExtra, ProtocolExtra } = await import("@/components/detailExtras")

function mount(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  update.mockClear()
  create.mockClear()
  createEntry.mockClear()
})

describe("protocol steps", () => {
  it("lists steps without opening an editor", () => {
    mount(<ProtocolExtra entity={PROTOCOL} />)
    expect(screen.getByText("Heel stretches")).toBeInTheDocument()
    // Modeless: no Save button anywhere, because nothing is staged.
    expect(screen.queryByRole("button", { name: /^save$/i })).toBeNull()
  })

  it("edits a step in place, saving on change", async () => {
    const user = userEvent.setup()
    mount(<ProtocolExtra entity={PROTOCOL} />)
    await user.click(screen.getByText("Heel stretches"))

    const activity = screen.getByDisplayValue("Heel stretches")
    await user.clear(activity)
    await user.type(activity, "Calf raises")
    await user.tab() // blur commits

    expect(update).toHaveBeenCalledWith({
      id: "step-1",
      body: { name: "Calf raises" },
    })
  })

  it("times a step one way, clearing the others in one write", async () => {
    const user = userEvent.setup()
    mount(<ProtocolExtra entity={PROTOCOL} />)
    await user.click(screen.getByText("Heel stretches"))
    await user.click(screen.getByRole("button", { name: "After last" }))
    // The API refuses a rule on the calendar *and* owed in a window, so the
    // calendar cadence and the other window go in the same PATCH.
    expect(update).toHaveBeenCalledWith({
      id: "step-1",
      body: {
        timing: [],
        days_of_week: [],
        interval_days: 1,
        from_start_days: null,
        from_start_window_days: null,
      },
    })
  })

  it("switches kind by writing both columns at once", async () => {
    const user = userEvent.setup()
    mount(<ProtocolExtra entity={PROTOCOL} />)
    await user.click(screen.getByText("Heel stretches"))
    await user.click(screen.getByRole("button", { name: "Dose" }))

    // One PATCH, not two: a half-applied switch would leave a step that is both
    // a dose and an activity.
    expect(update).toHaveBeenCalledWith({
      id: "step-1",
      body: { name: null, metric_id: null, metric_group_id: null },
    })
  })

  it("opens a just-added step as a dose, and lets the toggle move", async () => {
    const user = userEvent.setup()
    mount(<ProtocolExtra entity={PROTOCOL} />)
    await user.click(screen.getByText("(step)"))

    // "Add dose" writes no columns — there's nothing to name yet — so the kind
    // has to come from what you pressed. It used to be read off `medication_id`,
    // which meant a new dose opened claiming to be an activity and the toggle
    // sat there refusing every press.
    expect(screen.getByPlaceholderText("500")).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: "Activity" }))
    expect(screen.getByPlaceholderText("e.g. Walk after dinner")).toBeInTheDocument()
    expect(screen.queryByPlaceholderText("500")).toBeNull()

    await user.click(screen.getByRole("button", { name: "Dose" }))
    expect(screen.getByPlaceholderText("500")).toBeInTheDocument()
  })

  it("won't let the toggle hide a column that's filled in", async () => {
    const user = userEvent.setup()
    mount(<ProtocolExtra entity={PROTOCOL} />)
    // The step that names a medication is the second summary line.
    await user.click(screen.getAllByRole("button", { expanded: false })[1])
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true)
    await user.click(screen.getByRole("button", { name: "Activity" }))
    expect(confirm).toHaveBeenCalledWith("Make this an activity? That clears its medication.")
    confirm.mockRestore()

    // The clearing PATCH is out; until it lands the row still holds a
    // medication, and a step's kind follows its data whenever the data can say.
    // Rendering activity fields over a live `medication_id` would make it
    // invisible and uneditable — the failure `coverage.test.tsx` exists for.
    expect(update).toHaveBeenCalledWith({
      id: "step-2",
      body: {
        medication_id: null,
        amount: null,
        unit: null,
        metric_id: null,
        metric_group_id: null,
      },
    })
    expect(screen.getByPlaceholderText("500")).toBeInTheDocument()
  })

  it("asks before clearing a medication, and keeps it when told no", async () => {
    const user = userEvent.setup()
    mount(<ProtocolExtra entity={PROTOCOL} />)
    await user.click(screen.getAllByRole("button", { expanded: false })[1])
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false)
    await user.click(screen.getByRole("button", { name: "Activity" }))
    expect(update).not.toHaveBeenCalled()
    confirm.mockRestore()
  })

  // 2026-10-09: one click cleared the neomycin step's medication under 17
  // logged doses. A logged practice keeps what it is.
  it("locks what a logged practice is, and offers to change it from a day", async () => {
    const user = userEvent.setup()
    mount(<ProtocolExtra entity={PROTOCOL} />)
    await user.click(screen.getAllByRole("button", { expanded: false })[3])
    expect(screen.queryByRole("button", { name: "Activity" })).toBeNull()
    expect(screen.getByText(/A logged dose — it keeps what it is/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Change it from a day" })).toBeInTheDocument()
  })

  it("adds a step by creating the row, not by staging a form", async () => {
    const user = userEvent.setup()
    mount(<ProtocolExtra entity={PROTOCOL} />)
    await user.click(screen.getByRole("button", { name: "Add practice" }))

    expect(create).toHaveBeenCalled()
    const [body] = create.mock.calls[0]
    expect(body.protocol_id).toBe(PROTOCOL.id)
    // The row names nothing: the kind is chosen on the toggle in the row that
    // opens, and a placeholder written into `activity` would be indistinguishable
    // from a name the user typed.
    expect(body.activity).toBeUndefined()
    expect(body.medication_id).toBeUndefined()
  })
})

describe("metric entries", () => {
  it("shows the time, so two readings on one day are tellable apart", () => {
    mount(<MetricExtra entity={METRIC} />)
    // Same day label twice — which is exactly why the time has to be there.
    expect(screen.getAllByText("Wed, Mar 4")).toHaveLength(2)
    expect(screen.getByText("7:12 AM")).toBeInTheDocument()
    expect(screen.getByText("2:03 PM")).toBeInTheDocument()
  })

  it("orders newest first", () => {
    mount(<MetricExtra entity={METRIC} />)
    const times = screen.getAllByText(/^\d{1,2}:\d{2} (AM|PM)$/).map((n) => n.textContent)
    expect(times).toEqual(["2:03 PM", "7:12 AM"])
  })

  it("captures a reading as an instant, defaulting to now", async () => {
    const user = userEvent.setup()
    mount(<MetricExtra entity={METRIC} />)
    await user.type(screen.getByPlaceholderText("bpm"), "62")
    await user.click(screen.getByRole("button", { name: "Add" }))

    expect(createEntry).toHaveBeenCalledTimes(1)
    const [body] = createEntry.mock.calls[0]
    expect(body.metric_id).toBe(METRIC.id)
    expect(body.value).toBe(62)
    // An instant, not a bare day: the whole point of the column change.
    expect(body.recorded_at).toMatch(/T\d{2}:\d{2}/)
    expect(Math.abs(Date.parse(body.recorded_at) - Date.now())).toBeLessThan(60_000)
  })

  it("does not create anything from an empty value", async () => {
    const user = userEvent.setup()
    mount(<MetricExtra entity={METRIC} />)
    await user.click(screen.getByRole("button", { name: "Add" }))
    expect(createEntry).not.toHaveBeenCalled()
  })
})
