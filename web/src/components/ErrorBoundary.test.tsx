import { render, screen } from "@testing-library/react"
import { afterAll, beforeAll, describe, expect, it, vi } from "vitest"
import { ErrorBoundary } from "@/components/ErrorBoundary"

/**
 * A render error must leave something on the screen.
 *
 * There was no boundary at all: one throw anywhere unmounted the tree and left a
 * blank page that said nothing and offered no way back. React reports a caught
 * error to `console.error` regardless, so these silence it — the assertion is
 * about what the *user* is left with, not what the console holds.
 */
const noise = vi.spyOn(console, "error")
beforeAll(() => noise.mockImplementation(() => {}))
afterAll(() => noise.mockRestore())

function Boom(): never {
  throw new Error("the deck rained off")
}

describe("the boundary between a throw and a white screen", () => {
  it("keeps the failure on screen instead of unmounting the tree", () => {
    render(
      <ErrorBoundary>
        <Boom />
      </ErrorBoundary>,
    )
    expect(screen.getByText(/stopped working/)).toBeInTheDocument()
    // The message itself, not a generic apology: "something went wrong" is the
    // same amount of information as a blank page.
    expect(screen.getByText(/the deck rained off/)).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /Copy details/ })).toBeInTheDocument()
  })

  it("renders its children untouched when nothing throws", () => {
    render(
      <ErrorBoundary>
        <p>Slept badly, but the week turned</p>
      </ErrorBoundary>,
    )
    expect(screen.getByText("Slept badly, but the week turned")).toBeInTheDocument()
    expect(screen.queryByText(/stopped working/)).not.toBeInTheDocument()
  })

  it("clears itself when the reset key changes", () => {
    // Navigating away is the ordinary way out: one bad record must not poison
    // the session until a reload.
    const { rerender } = render(
      <ErrorBoundary resetKey="/tasks/1">
        <Boom />
      </ErrorBoundary>,
    )
    expect(screen.getByText(/stopped working/)).toBeInTheDocument()

    rerender(
      <ErrorBoundary resetKey="/today">
        <p>Today</p>
      </ErrorBoundary>,
    )
    expect(screen.getByText("Today")).toBeInTheDocument()
    expect(screen.queryByText(/stopped working/)).not.toBeInTheDocument()
  })
})
