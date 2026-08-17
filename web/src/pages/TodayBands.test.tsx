import { render, screen, within } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import { shiftDays, todayISO } from "@/lib/date"

/**
 * "Today" must mean today.
 *
 * The list was `scheduled_date <= today || due_date <= today` with no floor, so
 * it grew monotonically with the backlog: every task ever allocated and never
 * completed accumulated under a heading that said Today. Live, all four
 * scheduled tasks were in the past and none was scheduled for today — the
 * heading was wrong about every row under it.
 *
 * Attention is finite *per day*, which is what makes it finite at all
 * (`api/docs/domain.md` → Attention), so an allocation to a past day is spent
 * rather than pending, and it is a *third* failure: not overdue (nothing is
 * owed) and not untouched (allocating bumps `updated_at`, which is precisely
 * what hides it from `untouched_tasks`).
 */

const today = todayISO()
// `shiftDays`, not arithmetic on an ISO string: deriving a day from
// `toISOString()` is UTC, which is the S7 defect, and the repo lints for it.
const daysAgo = (n: number) => shiftDays(-n)

const task = (id: string, title: string, extra: Record<string, unknown>) => ({
  id,
  title,
  status: "planned",
  priority: "medium",
  scheduled_date: null,
  due_date: null,
  scope_id: null,
  scope_type: null,
  ...extra,
})

const ROWS = [
  task("t1", "ZZ-scheduled today", { scheduled_date: today }),
  task("t2", "ZZ-due today", { due_date: today }),
  task("t3", "ZZ-overdue", { due_date: daysAgo(4) }),
  task("t4", "ZZ-slipped", { scheduled_date: daysAgo(17) }),
]

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  tasks: {
    resource: "tasks",
    useList: () => ({ data: ROWS }),
    useGet: () => ({ data: undefined }),
    useCreate: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
    useUpdate: () => ({ mutate: vi.fn(), isPending: false }),
    useRemove: () => ({ mutate: vi.fn() }),
  },
  useOccurrences: () => ({ data: [] }),
  useReviewDashboard: () => ({ data: undefined }),
}))

const { TodayPage } = await import("@/pages/TodayPage")

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <TodayPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

/** The section under a given band heading. Level 2, because the page's own
 *  `<h1>` is also called "Today". */
function band(heading: string): HTMLElement {
  const h = screen.getByRole("heading", { name: heading, level: 2 })
  const section = h.closest("section")
  if (!section) throw new Error(`no section for ${heading}`)
  return section
}

describe("Today is three questions, not one list", () => {
  it("puts only today's allocations and today's deadlines under Today", () => {
    mount()
    const today_ = band("Today")
    expect(within(today_).getByText("ZZ-scheduled today")).toBeTruthy()
    expect(within(today_).getByText("ZZ-due today")).toBeTruthy()
    // The two failures the heading used to absorb.
    expect(within(today_).queryByText("ZZ-overdue")).toBeNull()
    expect(within(today_).queryByText("ZZ-slipped")).toBeNull()
  })

  it("shows an overdue commitment as overdue", () => {
    mount()
    expect(within(band("Overdue")).getByText("ZZ-overdue")).toBeTruthy()
  })

  it("shows a spent allocation as slipped, with a way to answer it", () => {
    mount()
    const slipped = band("Slipped")
    expect(within(slipped).getByText("ZZ-slipped")).toBeTruthy()
    // Doing nothing is what the unbounded list did on your behalf; the band is
    // only worth splitting out if it can be answered from here.
    expect(within(slipped).getByRole("button", { name: "Today" })).toBeTruthy()
    expect(within(slipped).getByRole("button", { name: "Not today" })).toBeTruthy()
  })

  it("renders each task exactly once across the bands", () => {
    mount()
    // Scoped to the bands: `ComingUp` reads the same task list in this mock and
    // legitimately draws its own rows from it.
    const bands = ["Overdue", "Today", "Slipped"].map(band)
    for (const t of ROWS) {
      const hits = bands.reduce(
        (n, b) => n + within(b).queryAllByText(t.title).length,
        0,
      )
      expect(hits, `${t.title} should appear in exactly one band`).toBe(1)
    }
  })

  it("renders the scheduled date, so today's is distinguishable from a past one", () => {
    mount()
    // Previously only `due_date` was drawn, so a task scheduled today and one
    // scheduled seventeen days ago both rendered with no date at all.
    const slipped = band("Slipped")
    expect(within(slipped).getByText(/^for$/)).toBeTruthy()
  })
})
