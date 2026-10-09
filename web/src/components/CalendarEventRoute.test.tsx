import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter, Route, Routes } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { MOMENT } from "@/test/fixtures"

/**
 * One frame, mounted — not both with one hidden by a class.
 *
 * The route rendered its content into a desktop `Modal` *and* a mobile
 * `DetailDrawer`, hiding one with `hidden lg:block` / `lg:hidden`. CSS hides an
 * element; it does not unmount a component, so both were live: two of every
 * hook in the record, two composers holding two drafts, and — the visible part —
 * two `Escape` listeners on `window`, both calling `navigate(-1)`. Opening an
 * event from the calendar and pressing Escape went back two entries and landed
 * on whatever you were looking at before the calendar.
 */

const navigate = vi.fn()
vi.mock("react-router-dom", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-router-dom")>()),
  useNavigate: () => navigate,
}))

vi.mock("@/entities/moment/Detail", () => ({
  MomentDetail: () => <div>the record</div>,
}))

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  moments: {
    resource: "moments",
    useGet: () => ({ data: { ...MOMENT, kind: "occasion" }, isLoading: false, isError: false }),
    useList: () => ({ data: [] }),
    useCreate: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
    useUpdate: () => ({ mutate: vi.fn() }),
    useRemove: () => ({ mutate: vi.fn() }),
  },
  useDeleteOccurrence: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
}))

const { CalendarEventRoute } = await import("@/components/CalendarEventRoute")

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[`/calendar/${MOMENT.id}`]}>
        <Routes>
          <Route path="/calendar/:id" element={<CalendarEventRoute />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const realMatchMedia = window.matchMedia
/** Report a viewport to `useIsDesktop`, which reads `matchMedia` at render. */
const viewport = (wide: boolean) => {
  window.matchMedia = ((q: string) => ({
    matches: wide,
    media: q,
    onchange: null,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })) as unknown as typeof window.matchMedia
}

beforeEach(() => {
  navigate.mockClear()
  window.matchMedia = realMatchMedia
})

describe("an event opened from the calendar", () => {
  it("closes once when you press Escape, not twice", async () => {
    const user = userEvent.setup()
    mount()
    await user.keyboard("{Escape}")
    expect(navigate).toHaveBeenCalledTimes(1)
  })

  /** The same defect, said structurally: two frames means two of everything
   *  inside them, and a draft you typed lives in only one of the two. */
  it("mounts the meeting once", () => {
    mount()
    expect(screen.getAllByRole("button", { name: /Take notes/ })).toHaveLength(1)
  })

  // The calendar is for scheduling: a meeting there is a glance with the way
  // to its page, and writing happens on the page, not in the dialog.
  it("is a glance that leads to the meeting's page", () => {
    mount()
    const take = screen.getByRole("button", { name: /Take notes/ }).closest("a")
    expect(take?.getAttribute("href")).toBe(`/moments/${MOMENT.id}?notes`)
    expect(screen.queryByPlaceholderText("What's on your mind?")).toBeNull()
  })
})

/**
 * Which frame, though — because the two exist for a reason.
 *
 * The canvas pattern wants a centered modal over the grid on a desktop and the
 * full-screen drawer every other page uses on a phone. Choosing one instead of
 * hiding one must not quietly become choosing the same one twice, so the choice
 * is asserted rather than left to the class names that used to make it. The
 * drawer titles its close button; the modal does not.
 */
describe("the frame it opens in", () => {
  it("is a centered modal on a desktop", () => {
    viewport(true)
    mount()
    expect(screen.queryByTitle("Close (Esc)")).not.toBeInTheDocument()
  })

  it("is the full-screen drawer on a phone", () => {
    viewport(false)
    mount()
    expect(screen.getByTitle("Close (Esc)")).toBeInTheDocument()
  })
})
