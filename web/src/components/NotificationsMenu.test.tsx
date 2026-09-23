import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { nowInstant } from "@/lib/date"
import type { AppNotification, NotificationList } from "@/services/api/types"

const list: NotificationList = { items: [], unread: 0 }
const markRead = vi.fn()

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  useNotifications: () => ({ data: list, isLoading: false }),
  useMarkNotificationsRead: () => ({ mutate: markRead }),
}))

const push = { state: "default" as string }
vi.mock("@/services/push", () => ({
  getPushState: vi.fn(async () => push.state),
  enablePush: vi.fn(async () => "subscribed"),
  disablePush: vi.fn(async () => "default"),
}))

const { NotificationsMenu } = await import("@/components/NotificationsMenu")

function note(over: Partial<AppNotification>): AppNotification {
  return {
    id: "n1",
    kind: "reminder",
    title: "Dentist",
    body: "in 10 minutes",
    url: "/calendar/abc",
    tag: null,
    read_at: null,
    created_at: new Date(Date.now() - 5 * 60_000).toISOString(),
    ...over,
  } as AppNotification
}

function Where() {
  return <span data-testid="where">{useLocation().pathname}</span>
}

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/today"]}>
        <NotificationsMenu />
        <Routes>
          <Route path="*" element={<Where />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  list.items = []
  list.unread = 0
  push.state = "default"
  markRead.mockReset()
})

describe("NotificationsMenu", () => {
  it("badges the bell with the unread count", () => {
    list.items = [note({}), note({ id: "n2" })]
    list.unread = 2
    mount()
    expect(screen.getByRole("button", { name: "Notifications, 2 unread" })).toHaveTextContent(
      "2",
    )
  })

  it("lists what the app told you, newest first as served", () => {
    list.items = [
      note({ title: "Dentist" }),
      note({ id: "n2", title: "Teams: Alice", body: "Can you review?" }),
    ]
    mount()
    fireEvent.click(screen.getByRole("button", { name: "Notifications" }))
    const titles = screen.getAllByText(/Dentist|Teams: Alice/).map((el) => el.textContent)
    expect(titles).toEqual(["Dentist", "Teams: Alice"])
    expect(screen.getByText("in 10 minutes")).toBeInTheDocument()
    expect(screen.getAllByText("5m")).toHaveLength(2)
  })

  it("opening one marks it read and goes where it points", () => {
    list.items = [note({})]
    list.unread = 1
    mount()
    fireEvent.click(screen.getByRole("button", { name: "Notifications, 1 unread" }))
    fireEvent.click(screen.getByText("Dentist"))
    expect(markRead).toHaveBeenCalledWith(["n1"])
    expect(screen.getByTestId("where")).toHaveTextContent("/calendar/abc")
  })

  it("one that points nowhere is marked read without leaving the page", () => {
    list.items = [note({ url: "/", title: "Teams: Alice", kind: "work" })]
    list.unread = 1
    mount()
    fireEvent.click(screen.getByRole("button", { name: "Notifications, 1 unread" }))
    fireEvent.click(screen.getByText("Teams: Alice"))
    expect(markRead).toHaveBeenCalledWith(["n1"])
    expect(screen.getByTestId("where")).toHaveTextContent("/today")
  })

  it("does not re-mark one already read", () => {
    list.items = [note({ read_at: nowInstant() })]
    mount()
    fireEvent.click(screen.getByRole("button", { name: "Notifications" }))
    fireEvent.click(screen.getByText("Dentist"))
    expect(markRead).not.toHaveBeenCalled()
  })

  it("marks all read", () => {
    list.items = [note({})]
    list.unread = 1
    mount()
    fireEvent.click(screen.getByRole("button", { name: "Notifications, 1 unread" }))
    fireEvent.click(screen.getByRole("button", { name: "Mark all read" }))
    expect(markRead).toHaveBeenCalledWith(undefined)
  })

  it("says so when there is nothing", () => {
    mount()
    fireEvent.click(screen.getByRole("button", { name: "Notifications" }))
    expect(screen.getByText(/Nothing yet/)).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Mark all read" })).not.toBeInTheDocument()
  })

  it("keeps the per-device push switch at the foot", async () => {
    mount()
    fireEvent.click(screen.getByRole("button", { name: "Notifications" }))
    const sw = await screen.findByRole("switch", { name: "Push on this device" })
    expect(sw).toHaveAttribute("aria-checked", "false")
    fireEvent.click(sw)
    await waitFor(() => expect(sw).toHaveAttribute("aria-checked", "true"))
  })

  it("explains a push switch the browser has blocked", async () => {
    push.state = "denied"
    mount()
    fireEvent.click(screen.getByRole("button", { name: "Notifications" }))
    expect(await screen.findByText("Blocked in browser settings")).toBeInTheDocument()
    expect(screen.getByRole("switch", { name: "Push on this device" })).toBeDisabled()
  })
})
