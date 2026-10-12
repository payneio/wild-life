import { fireEvent, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { MemoryRouter } from "react-router-dom"
import { describe, expect, it, vi } from "vitest"
import { relinkMentions } from "@/services/api/mentions"

// The picker is its own component with its own tests; here it only has to
// hand back a choice.
vi.mock("@/components/EntityCombobox", () => ({
  EntityCombobox: ({ onSelect }: { onSelect: (r: unknown) => void }) => (
    <button
      type="button"
      onClick={() => onSelect({ type: "person", id: "11111111-1111-1111-1111-111111111111", label: "Abby" })}
    >
      pick Abby
    </button>
  ),
}))

const { ProseEditor } = await import("@/components/ProseEditor")

const mount = (ui: React.ReactNode) => render(<MemoryRouter>{ui}</MemoryRouter>)

describe("ProseEditor", () => {
  it("reads as markdown, edits as source, and saves on leaving only if changed", async () => {
    const user = userEvent.setup()
    const onSave = vi.fn()
    mount(<ProseEditor value={"- one\n- two"} onSave={onSave} />)
    expect(screen.getByText("one").tagName).toBe("LI")

    await user.click(screen.getByText("one"))
    const box = screen.getByRole("textbox") as HTMLTextAreaElement
    expect(box.value).toBe("- one\n- two")
    fireEvent.blur(box)
    expect(onSave).not.toHaveBeenCalled()

    await user.click(screen.getByText("one"))
    await user.type(screen.getByRole("textbox"), "\n- three")
    fireEvent.blur(screen.getByRole("textbox"))
    expect(onSave).toHaveBeenCalledWith("- one\n- two\n- three")
    expect(screen.getByText("three").tagName).toBe("LI")
  })

  it("follows a link instead of editing", async () => {
    mount(<ProseEditor value="see [the form](https://example.com)" onSave={() => {}} />)
    await userEvent.setup().click(screen.getByRole("link", { name: "the form" }))
    expect(document.querySelector("textarea")).toBeNull()
  })

  // 2026-10-12: "Show more" on a long Log entry opened the editor instead of
  // the rest of the entry.
  it("lets a control around the text be pressed without editing", async () => {
    const more = vi.fn()
    mount(
      <ProseEditor
        value="a long entry"
        onSave={() => {}}
        atRest={(r) => (
          <>
            {r}
            <button type="button" onClick={more}>
              Show more
            </button>
          </>
        )}
      />,
    )
    await userEvent.setup().click(screen.getByRole("button", { name: "Show more" }))
    expect(more).toHaveBeenCalled()
    expect(document.querySelector("textarea")).toBeNull()
  })

  it("completes @ where asked, and stays in the text while you choose", async () => {
    const user = userEvent.setup()
    const onSave = vi.fn()
    mount(<ProseEditor value="" onSave={onSave} placeholder="Write…" mentions />)
    await user.click(screen.getByText("Write…"))
    await user.type(screen.getByRole("textbox"), "met @")
    await user.click(screen.getByRole("button", { name: "pick Abby" }))
    const box = screen.getByRole("textbox") as HTMLTextAreaElement
    expect(box.value).toBe("met [@Abby](person:11111111-1111-1111-1111-111111111111) ")
  })

  it("offers no @ completion in a plain field", async () => {
    const user = userEvent.setup()
    mount(<ProseEditor value="" onSave={() => {}} placeholder="Write…" />)
    await user.click(screen.getByText("Write…"))
    await user.type(screen.getByRole("textbox"), "mail @")
    expect(screen.queryByRole("button", { name: "pick Abby" })).toBeNull()
  })
})

describe("relinkMentions", () => {
  const abby = "11111111-1111-1111-1111-111111111111"
  const ben = "22222222-2222-2222-2222-222222222222"
  const cal = "33333333-3333-3333-3333-333333333333"
  const task = "44444444-4444-4444-4444-444444444444"
  const links = [
    { role: "subject", entity_type: "task" as const, entity_id: task },
    { role: "mention", entity_type: "person" as const, entity_id: abby },
    // A chip, with nothing in the text to delete.
    { role: "mention", entity_type: "person" as const, entity_id: cal },
  ]

  it("follows the text: a deleted mention unlinks, a typed one links, the rest stay", () => {
    const before = `with [@Abby](person:${abby})`
    const after = `with [@Ben](person:${ben})`
    expect(relinkMentions(links, before, after)).toEqual([
      { role: "subject", entity_type: "task", entity_id: task },
      { role: "mention", entity_type: "person", entity_id: cal },
      { role: "mention", entity_type: "person", entity_id: ben },
    ])
  })
})
