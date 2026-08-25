import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { CommandPalette } from "@/components/CommandPalette"
import { recordVisit } from "@/lib/recentRecords"

/**
 * The launcher's zero-query state is the part that has to be right.
 *
 * A palette that only answers "take me to X" leaves the morning question — what
 * could I start — to a 20-section index page ordered by area name. What makes
 * this one answer both is what it shows before you type, so these pin the two
 * bands: what is offered, in what order, and what is deliberately not.
 */

const PROJECTS = [
  {
    id: "p-stale",
    name: "Wild Directory",
    status: "active",
    next_action: "Draft the schema",
    last_activity_date: "2026-07-17",
  },
  {
    id: "p-fresh",
    name: "Wild PC",
    status: "active",
    next_action: "Write up the Castle post",
    last_activity_date: "2026-08-24",
  },
  {
    id: "p-stalled",
    name: "Condo",
    status: "active",
    next_action: null,
    last_activity_date: "2026-08-25",
  },
  {
    id: "p-done",
    name: "Old thing",
    status: "archived",
    next_action: "Should never show",
    last_activity_date: "2026-08-25",
  },
]

vi.mock("@/services/api/hooks", async () => {
  const actual = await vi.importActual<Record<string, unknown>>("@/services/api/hooks")
  return {
    ...actual,
    projects: { useList: () => ({ data: PROJECTS }) },
    useSearch: () => ({ data: [], isFetching: false }),
  }
})

function mount(route = "/today") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[route]}>
        <CommandPalette onClose={vi.fn()} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function bandRows(title: string): string[] {
  const heading = screen.getByText(title)
  const band = heading.parentElement as HTMLElement
  return within(band)
    .getAllByRole("button")
    .map((b) => b.textContent ?? "")
}

describe("the ⌘K launcher, before anything is typed", () => {
  beforeEach(() => localStorage.clear())

  it("offers live projects newest-worked first", () => {
    mount()
    const rows = bandRows("live work")
    expect(rows[0]).toContain("Wild PC")
    expect(rows[1]).toContain("Wild Directory")
  })

  it("shows each one's next action, which is why the band is worth reading", () => {
    mount()
    expect(screen.getByText(/Write up the Castle post/)).toBeInTheDocument()
  })

  it("withholds a project with no available action", () => {
    // Stalled is a real finding and this is not where it is reported: the band
    // answers "what could I start", and the answer for Condo is nothing.
    mount()
    expect(bandRows("live work").join(" ")).not.toContain("Condo")
  })

  it("withholds a finished project however recently it moved", () => {
    mount()
    expect(screen.queryByText("Old thing")).not.toBeInTheDocument()
  })

  it("lists where you have been, most recent first", () => {
    recordVisit("person", "per-1", "Melissa")
    recordVisit("metric", "met-1", "LDL")
    mount()
    const rows = bandRows("recent")
    expect(rows[0]).toContain("LDL")
    expect(rows[1]).toContain("Melissa")
  })

  it("does not offer the record you are already looking at", () => {
    recordVisit("project", "p-fresh", "Wild PC")
    mount("/projects/p-fresh")
    expect(screen.queryByText("recent")).not.toBeInTheDocument()
  })
})

describe("typing", () => {
  beforeEach(() => localStorage.clear())

  it("narrows the local bands from the first keystroke, with no request", async () => {
    // The server search does not fire under three characters, so without the
    // local filter "wi" would show everything — which is what the old header box
    // did, and why it went unused for navigation.
    mount()
    await userEvent.type(screen.getByRole("textbox"), "wild p")
    const rows = bandRows("live work")
    expect(rows).toHaveLength(1)
    expect(rows[0]).toContain("Wild PC")
  })

  it("says so plainly when nothing matches", async () => {
    mount()
    await userEvent.type(screen.getByRole("textbox"), "zzzz")
    expect(screen.getByText("No matches.")).toBeInTheDocument()
  })
})
