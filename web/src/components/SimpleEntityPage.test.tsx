import { render, screen } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it } from "vitest"
import { SimpleEntityPage } from "@/components/SimpleEntityPage"
import { REGISTRY, defForResource } from "@/services/api/registry"

/**
 * A capture line the server will always refuse is worse than no capture line.
 *
 * `/metrics` and `/metric-groups` rendered one for months: it accepted text,
 * cleared on Enter, and posted `{name}` to a Create schema that also demands
 * `entity_type` and `entity_id` — 422, every time, with no other way to create
 * on the page. All 81 metrics were made elsewhere. The registry already knew
 * (`createRequires`, honoured by `PickerBody`); the list page read its display
 * columns instead of the object model, so it could not know.
 *
 * These assertions are about the *class*, not those two pages. Any type that
 * gains a required field is caught here the moment its registry entry says so.
 */

function mount(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

const registered = Object.values(REGISTRY)

describe("inline capture is only offered when it can succeed", () => {
  it("resolves every registered resource back to its def", () => {
    expect(registered.length).toBeGreaterThan(0)
    for (const def of registered) {
      expect(defForResource(def.crud.resource)).toBe(def)
    }
  })

  it("names a title field for every type that offers quick-create", () => {
    // Without one the payload key would fall back to a display column, which is
    // the conflation this whole test exists to prevent.
    for (const def of registered.filter((d) => d.quickCreate)) {
      expect(def.titleField, `${def.key} declares quickCreate`).toBeTruthy()
    }
  })

  it.each(registered.filter((d) => (d.createRequires ?? []).length > 0).map((d) => [d.key, d]))(
    "withholds the capture line for %s, which is rooted at birth",
    (_key, def) => {
      mount(
        <SimpleEntityPage
          title={def.label}
          crud={def.crud}
          fields={def.fields}
          columns={[{ key: def.titleField ?? "name", label: "Name" }]}
          newLabel="New"
        />,
      )
      expect(screen.queryByPlaceholderText("New…")).toBeNull()
    },
  )

  it("offers it once the required context is supplied", () => {
    const def = registered.find((d) => (d.createRequires ?? []).length > 0)
    expect(def, "expected at least one type with createRequires").toBeTruthy()
    if (!def) return
    const defaults = Object.fromEntries(
      // For an any-of requirement, supplying its first field is enough.
      (def.createRequires ?? [])
        .map((r) => (typeof r === "string" ? r : r[0]))
        .map((f) => [f, f.endsWith("_id") ? crypto.randomUUID() : "area"]),
    )
    mount(
      <SimpleEntityPage
        title={def.label}
        crud={def.crud}
        fields={def.fields}
        columns={[{ key: def.titleField ?? "name", label: "Name" }]}
        newLabel="New"
        createDefaults={defaults}
      />,
    )
    expect(screen.getByPlaceholderText("New…")).toBeTruthy()
  })

  it("offers it for a type that needs nothing but a name", () => {
    const def = registered.find(
      (d) => (d.createRequires ?? []).length === 0 && d.titleField,
    )
    expect(def, "expected at least one type with no createRequires").toBeTruthy()
    if (!def) return
    mount(
      <SimpleEntityPage
        title={def.label}
        crud={def.crud}
        fields={def.fields}
        columns={[{ key: def.titleField ?? "name", label: "Name" }]}
        newLabel="New"
      />,
    )
    expect(screen.getByPlaceholderText("New…")).toBeTruthy()
  })
})

describe("every type that cannot be captured from its list has a door", () => {
  /**
   * Withholding a capture line that would always 422 is right, and on its own it
   * left `metric_group` with no way in at all: all nine in the database were
   * made by a backfill on the day the feature landed. Metrics recovered a path
   * because a program declares a Metrics panel; groups declared nothing.
   *
   * So the class-level rule is not "don't offer a broken control" but "a type
   * you cannot create here is creatable somewhere that has the context". A
   * `soft-backref` panel supplies `entity_type`/`entity_id` from the record it
   * sits on; `fk-children` supplies its `fkField` plus whatever it inherits; and
   * both can carry literal `defaults`. This asserts the supply covers the demand.
   */
  const supplied = (r: NonNullable<(typeof registered)[number]["relations"]>[number]) =>
    new Set(
      r.mode === "soft-backref"
        ? ["entity_type", "entity_id", ...Object.keys(r.defaults ?? {})]
        : [r.fkField, ...(r.inherit ?? []), ...Object.keys(r.defaults ?? {})],
    )

  it.each(
    registered
      .filter((d) => (d.createRequires ?? []).length > 0)
      .map((d) => [d.key, d] as const),
  )("%s is creatable from a panel that can satisfy it", (_key, def) => {
    const doors = registered.flatMap((host) =>
      (host.relations ?? [])
        .filter((r) => r.type === def.entityType && !("readOnly" in r && r.readOnly))
        .map((r) => ({ host: host.key, has: supplied(r) })),
    )
    const usable = doors.filter((d) =>
      (def.createRequires ?? []).every((r) =>
        typeof r === "string" ? d.has.has(r) : r.some((f) => d.has.has(f)),
      ),
    )
    expect(
      usable.map((d) => d.host),
      `${def.key} needs ${(def.createRequires ?? []).join(", ")} and no panel supplies them — ` +
        `its own list withholds the capture line, so there is no way to create one`,
    ).not.toEqual([])
  })
})
