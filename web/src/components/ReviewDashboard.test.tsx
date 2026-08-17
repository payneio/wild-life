import { render, screen } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it } from "vitest"
import { ReviewDashboardView } from "@/components/ReviewDashboard"
import type { ReviewDashboard } from "@/services/api/types"

/**
 * A flagged row has to reach the thing it flags.
 *
 * `Cat.type` was a single `EntityType` per category, and two categories hold
 * rows of mixed or unrelated type. "Unexamined" asks all three rungs the same
 * question and tags each row with its own `type` — which the sub-label read and
 * the link did not, so every program and project on that card pointed at
 * `/areas/<id>` and rendered "Not found." "Objectives nothing can evaluate" was
 * worse: its id is an *Outcome's* and its `type` is the scope the outcome hangs
 * on, so every row was a guaranteed 404.
 *
 * S17's whole second half is reaching a neglected scope, and `/review-dashboard`
 * is the only consumer of `Attention` in the API — there is no other surface
 * that says which program is late. A dead link there is a cannot, not a cost.
 */

const empty = Object.fromEntries(
  [
    "overdue_tasks",
    "due_today",
    "untouched_tasks",
    "stale_projects",
    "projects_missing_next_action",
    "unclear_ownership",
    "inactive_programs",
    "unexamined_scopes",
    "inert_objectives",
    "claims_awaiting_evaluation",
    "overdue_delegations",
    "delegation_followups",
    "unreviewed_deliverables",
    "my_inbox",
    "open_requests",
    "request_followups",
    "waiting_without_blocker",
    "delegated_without_owner",
    "completed_with_open_tasks",
    "conditions_without_protocol",
    "metrics_overdue",
    "outcomes_overdue",
    "low_adherence",
  ].map((k) => [k, []]),
)

const DASH = {
  ...empty,
  generated_for: "2026-08-17",
  unexamined_scopes: [
    { id: "a1", name: "ZZ-Health", type: "area", days_overdue: 40 },
    { id: "p1", name: "ZZ-Gut protocol", type: "program", days_overdue: 12 },
    { id: "j1", name: "ZZ-Deck", type: "project", days_overdue: 3 },
  ],
  inert_objectives: [{ id: "o1", name: "ZZ-No relationship neglected", type: "area" }],
} as unknown as ReviewDashboard

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ReviewDashboardView data={DASH} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const hrefOf = (label: string) =>
  screen.getByText(label).closest("a")?.getAttribute("href")

describe("a flagged row links to what it flags", () => {
  it("sends each unexamined scope to its own rung", () => {
    mount()
    expect(hrefOf("ZZ-Health")).toBe("/areas/a1")
    expect(hrefOf("ZZ-Gut protocol")).toBe("/programs/p1")
    expect(hrefOf("ZZ-Deck")).toBe("/projects/j1")
  })

  it("sends an inert objective to the objective, not to its scope", () => {
    mount()
    // The row's `type` is the scope it hangs on; the id is the Outcome's.
    expect(hrefOf("ZZ-No relationship neglected")).toBe("/outcomes/o1")
  })

  it("does not call an attention failure overdue", () => {
    mount()
    // `domain.md` → Attention: a scope unexamined past its cadence "is a
    // different failure from anything being overdue". S17's guard is about a
    // number averaging the two; borrowing the word is the same collapse.
    expect(screen.getByText(/program · 12d/).textContent).not.toMatch(/overdue/)
  })
})
