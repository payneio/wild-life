import { render } from "@testing-library/react"
import { describe, expect, it } from "vitest"
import { MentionText } from "@/components/MentionText"

/** A blank line between list items, in a field you type into, ends the list. */
const lists = (text: string, keepBreaks = true) => {
  const { container } = render(<MentionText keepBreaks={keepBreaks}>{text}</MentionText>)
  return Array.from(container.querySelectorAll("ul,ol")).map((l) => ({
    tag: l.tagName.toLowerCase(),
    start: l.getAttribute("start"),
    items: Array.from(l.querySelectorAll(":scope > li")).map((li) => li.textContent?.trim()),
  }))
}

describe("remarkSplitLists", () => {
  it("splits two lists separated by a blank line", () => {
    expect(lists("- a\n- b\n\n- c\n- d")).toEqual([
      { tag: "ul", start: null, items: ["a", "b"] },
      { tag: "ul", start: null, items: ["c", "d"] },
    ])
  })

  it("keeps an ordered list's numbering across the split", () => {
    expect(lists("1. a\n2. b\n\n3. c")).toEqual([
      { tag: "ol", start: null, items: ["a", "b"] },
      { tag: "ol", start: "3", items: ["c"] },
    ])
  })

  it("leaves a continuation paragraph inside its item", () => {
    expect(lists("- a\n\n  more about a\n- b")).toHaveLength(1)
  })

  it("leaves imported prose to standard markdown", () => {
    expect(lists("- a\n- b\n\n- c", false)).toHaveLength(1)
  })
})
