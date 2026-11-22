import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi, beforeEach } from "vitest"
import type { CalendarOptions } from "@fullcalendar/core"

/**
 * There has to be a way in that is not a drag.
 *
 * Creating an event went through exactly one gesture — FullCalendar's `select`,
 * which on touch needs a *long press* (`longPressDelay` is 1000ms). So on a
 * phone, tapping an empty cell did nothing, tapping a time on the day view did
 * nothing, and the agenda — a list, with no cell to press at all — had no route
 * whatsoever. Nothing on the page said so, because a gesture that does nothing
 * looks the same as a surface that is broken.
 *
 * S32 is the drag ("the drag has already said when"), and it still works. This
 * is the case S32 does not cover: you have not dragged anything, and you still
 * need to put something on the calendar.
 */

const created: unknown[] = []

// FullCalendar itself is a canvas we cannot press in jsdom. What is under test
// is the *wiring* — which handlers exist and what they propose — so the stub
// hands the options back and the test invokes them as the library would.
let opts: CalendarOptions | null = null
vi.mock("@fullcalendar/react", () => ({
  default: (props: CalendarOptions) => {
    opts = props
    return <div data-testid="fc" />
  },
}))
vi.mock("@fullcalendar/daygrid", () => ({ default: {} }))
vi.mock("@fullcalendar/timegrid", () => ({ default: {} }))
vi.mock("@fullcalendar/interaction", () => ({ default: {} }))
vi.mock("@fullcalendar/list", () => ({ default: {} }))

vi.mock("@/components/UnscheduledTray", () => ({ UnscheduledTray: () => null }))

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  moments: {
    resource: "moments",
    useList: () => ({ data: [] }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: (b: unknown) => created.push(b), mutateAsync: vi.fn() }),
    useUpdate: () => ({ mutate: vi.fn() }),
    useRemove: () => ({ mutate: vi.fn() }),
  },
  routines: {
    resource: "routines",
    useList: () => ({ data: [] }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
    useUpdate: () => ({ mutate: vi.fn() }),
    useRemove: () => ({ mutate: vi.fn() }),
  },
  useOccurrences: () => ({ data: [] }),
  useEditOccurrence: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
}))

vi.mock("@/services/calendar/sources", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/calendar/sources")>()),
  useCalendarSources: () => ({ items: [], reschedule: vi.fn() }),
}))

const { CalendarPage } = await import("@/pages/CalendarPage")

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <CalendarPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  created.length = 0
  opts = null
})

describe("putting something on the calendar without dragging", () => {
  it("a tap on a cell opens the create modal for that slot", async () => {
    const user = userEvent.setup()
    mount()
    expect(opts?.dateClick).toBeTypeOf("function")

    opts!.dateClick!({ date: new Date("2026-08-20T14:00:00"), allDay: false } as never)

    const field = await screen.findByPlaceholderText("What's happening?")
    await user.type(field, "Coffee with Ann{Enter}")

    expect(created).toEqual([
      {
        kind: "occasion",
        title: "Coffee with Ann",
        started_at: new Date("2026-08-20T14:00:00").toISOString(),
        // One slot, which is what a click selects on a desktop. The two paths
        // fire together there, so they have to agree.
        ended_at: new Date("2026-08-20T14:30:00").toISOString(),
      },
    ])
  })

  it("a tap on the all-day row makes something on that day, not at midnight", async () => {
    // A day stored as the instant it opens is a different day for anyone
    // west of the writer: Julefest, on a Saturday, drew on the Friday.
    const user = userEvent.setup()
    mount()
    opts!.dateClick!({ date: new Date("2026-12-05T00:00:00"), allDay: true } as never)
    const field = await screen.findByPlaceholderText("What's happening?")
    await user.type(field, "Julefest{Enter}")
    expect(created).toEqual([
      { kind: "occasion", title: "Julefest", start_day: "2026-12-05", end_day: null },
    ])
  })

  it("a tap in a grid with no times proposes the whole day", async () => {
    mount()
    opts!.dateClick!({ date: new Date("2026-08-20T00:00:00"), allDay: true } as never)
    expect(await screen.findByText(/^New event · /)).toBeInTheDocument()
  })

  /** The agenda is a list: no cell, no tap, and before this no way in at all. */
  it("offers a button, which is the only route the agenda has", async () => {
    const user = userEvent.setup()
    mount()
    await user.click(screen.getByRole("button", { name: /New/ }))
    expect(await screen.findByPlaceholderText("What's happening?")).toBeInTheDocument()
  })

  /** Holding to drag a range still works, and waits half as long. */
  it("does not leave touch selection at a full second", () => {
    mount()
    expect(opts?.selectLongPressDelay).toBe(500)
  })
})
