import { render } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { afterEach, describe, expect, it } from "vitest"
import { setCoverageListener } from "@/components/record/context"
import { REGISTRY } from "@/services/api/registry"
import { FIXTURES, VARIANTS } from "@/test/fixtures"
import type { Entity } from "@/services/api/types"

/**
 * The completeness guarantee for hand-composed layouts.
 *
 * The generic renderer these replace was exhaustive by construction — it walked
 * every FieldSpec — so it could not drop a field. A written layout can, and an
 * unrendered field is data you can neither see nor edit: a worse failure than
 * the duplicate controls this refactor removes.
 *
 * So: mount each converted entity's *real* detail component against a complete
 * fixture and assert that every key either rendered or was explicitly excused.
 * Nothing here restates the layout, so this cannot drift from it. Converting an
 * entity automatically enrols it.
 */

function mount(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

const converted = Object.values(REGISTRY).filter((d) => d.detail)

afterEach(() => setCoverageListener(null))

describe("record layout coverage", () => {
  it("has at least one converted entity", () => {
    expect(converted.length).toBeGreaterThan(0)
  })

  it.each(converted.map((d) => d.key))("%s: every field renders or is excused", (key) => {
    const def = REGISTRY[key]
    const fixture = FIXTURES[key]
    expect(fixture, `no fixture for converted entity "${key}" — add one to test/fixtures.ts`).toBeDefined()

    // A layout may render different fields for different shapes of the same
    // object, so a field counts as covered if *some* shape renders it — the
    // failure this guards against is one no shape renders at all.
    const shapes = VARIANTS[key] ?? [fixture]
    const perShape: string[][] = []
    const Detail = def.detail!
    for (const shape of shapes) {
      const seen: Record<string, string[]> = {}
      setCoverageListener((k, missing) => (seen[k] = missing))
      mount(<Detail entity={shape as Entity} onClose={() => {}} />)
      expect(seen[key], `"${key}" reported no coverage — is it wrapped in <Record>?`).toBeDefined()
      perShape.push(seen[key])
    }
    const neverRendered = perShape[0].filter((f) => perShape.every((m) => m.includes(f)))
    expect(neverRendered).toEqual([])
  })

  /**
   * Every record can be written into, however it places the band.
   *
   * `<Record>` used to render the Log itself for everyone, so this was true by
   * construction. `ownsLog` gave an entity the *position* — an occasion that has
   * started leads with the composer, which a trailing band cannot do — and a
   * position an entity chooses is a band an entity can forget. Being forgettable
   * is exactly how nine objects ended up growing a `notes` column.
   */
  // Only what a moment can be about: a recipe is not — nothing happens to a
  // recipe; things happen to the courses run from it.
  it.each(converted.filter((d) => d.entityType).map((d) => d.key))("%s: can be written into", (key) => {
    const def = REGISTRY[key]
    const shapes = VARIANTS[key] ?? [FIXTURES[key]]
    for (const shape of shapes) {
      const Detail = def.detail!
      const { container, unmount } = mount(<Detail entity={shape as Entity} onClose={() => {}} />)
      expect(
        container.querySelector('[data-testid="log"]'),
        `"${key}" renders no Log — every object that can be a moment's subject has somewhere to write`,
      ).not.toBeNull()
      unmount()
    }
  })
})
