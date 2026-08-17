import { describe, expect, it } from "vitest"

/**
 * No control may be hidden behind hover on a device that has no hover.
 *
 * `opacity-0 group-hover:opacity-100` is a desktop idiom, and Tailwind compiles
 * the `hover` variant inside `@media (hover: hover)` — which is false on a
 * phone. The element still occupies layout and still receives taps, because
 * `opacity: 0` does not remove hit-testing. So the control is *present,
 * tappable, and permanently invisible*: not expensive, impossible to find.
 *
 * It bit the surface least able to afford it. S26 ("kitchen, kids, phone in one
 * hand") logs a dose from Today's rhythms row, and the only control that records
 * a dose other than the prescribed one — along with the skip control S27 needs —
 * was hidden this way. The visible path went through the medication record,
 * which S26's *must work* clause names as the thing to avoid.
 *
 * The correct form inverts it: visible by default, hidden until hover only where
 * hover exists. `Log.tsx` already used it, which is why this was a class of bug
 * rather than a one-off — the codebase knew the answer and two surfaces had not
 * adopted it.
 *
 * A source scan rather than a rendered assertion, deliberately: jsdom applies no
 * Tailwind, so computed opacity says nothing, and the defect is in the class
 * string itself. Scanning is cheap enough to cover every surface rather than the
 * two that happened to get walked.
 */

// Read at build time by Vite, so this needs no filesystem access and no node
// types. Tests are filtered out below: what ships is the source, and a spec that
// *names* the bad pattern (this file does, in its failure message) is not an
// instance of it.
const SOURCES = import.meta.glob("../**/*.{ts,tsx}", {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>

const isComment = (line: string) => /^\s*(\/\/|\/?\*)/.test(line)

const INVERTED =
  "opacity-100 [@media(hover:hover)]:opacity-0 " +
  "[@media(hover:hover)]:group-hover:" +
  "opacity-100"

describe("controls are reachable on touch", () => {
  it("has sources to scan", () => {
    expect(Object.keys(SOURCES).length).toBeGreaterThan(50)
  })

  it("gates every hover-reveal behind a hover media query", () => {
    const offenders: string[] = []
    for (const [path, source] of Object.entries(SOURCES)) {
      if (/\.test\.tsx?$/.test(path)) continue
      source.split("\n").forEach((line, i) => {
        if (isComment(line)) return
        if (!line.includes("group-hover:" + "opacity-100")) return
        if (line.includes("[@media(hover:hover)]")) return
        offenders.push(`${path}:${i + 1}`)
      })
    }
    expect(
      offenders,
      `hover-revealed controls are invisible on touch — invert them:\n  ${INVERTED}`,
    ).toEqual([])
  })
})
