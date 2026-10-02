import { render, screen } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it } from "vitest"
import { REGISTRY_BY_TYPE } from "@/services/api/registry"
import { FIXTURES } from "@/test/fixtures"
import type { Entity, EntityType, Task } from "@/services/api/types"

/**
 * Every scope a task can be filed under shows its tasks, on its own page.
 *
 * The API accepted tasks on programs for months while the program page had no
 * way to hold one, so ongoing work went into stand-in projects — CSTF
 * Networking and Fundraising — and one concern spread across three pages (S51,
 * 2026-09-30). Nothing failed, because "can hold tasks" and "shows a task
 * board" were two facts with nothing checking they agreed.
 *
 * The list below is typed against the generated `scope_type`, so a scope the
 * API starts accepting fails to compile here until it is enrolled — and once
 * enrolled, its detail must render a place to add a task.
 */
type ScopeType = NonNullable<Task["scope_type"]>
const SCOPES = { area: true, effort: true } satisfies Record<ScopeType, true>

function mount(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

describe("a scope that can hold tasks shows them", () => {
  it.each(Object.keys(SCOPES))("%s's page offers to add a task", (type) => {
    const def = REGISTRY_BY_TYPE[type as EntityType]
    expect(def, `${type} is a task scope with no registered object`).toBeDefined()
    const Detail = def!.detail
    mount(<Detail entity={FIXTURES[def!.key] as Entity} onClose={() => {}} />)
    expect(screen.getAllByPlaceholderText(/^Add a task/).length).toBeGreaterThan(0)
  })
})
