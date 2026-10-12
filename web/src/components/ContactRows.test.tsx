import { fireEvent, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import { ListInPlace, StringRows } from "@/components/ContactRows"

function mount(value: string[], onSave = vi.fn()) {
  render(
    <>
      <ListInPlace
        value={value}
        onSave={onSave}
        clean={(rows) => rows.filter((w) => w.trim())}
        empty="Add a website"
        view={<a href={`https://${value[0]}`}>{value[0]}</a>}
        editor={(rows, onChange) => (
          <StringRows title="Websites" rows={rows} onChange={onChange} placeholder="https://…" />
        )}
      />
      <button type="button">elsewhere</button>
    </>,
  )
  return onSave
}

describe("ListInPlace", () => {
  it("follows a link at rest instead of opening", async () => {
    const onSave = mount(["a.example"])
    await userEvent.setup().click(screen.getByRole("link", { name: "a.example" }))
    expect(screen.queryByDisplayValue("a.example")).toBeNull()
    expect(onSave).not.toHaveBeenCalled()
  })

  it("adds a row, drops a blank one, and writes the list whole", async () => {
    const user = userEvent.setup()
    const onSave = mount([])
    await user.click(screen.getByText("Add a website"))
    await user.click(screen.getByRole("button", { name: /Add/ }))
    await user.click(screen.getByRole("button", { name: /Add/ }))
    const [first] = screen.getAllByPlaceholderText("https://…")
    await user.type(first, "b.example")
    fireEvent.blur(first, { relatedTarget: screen.getByRole("button", { name: "elsewhere" }) })
    expect(onSave).toHaveBeenCalledTimes(1)
    expect(onSave).toHaveBeenCalledWith(["b.example"])
    expect(screen.queryByPlaceholderText("https://…")).toBeNull()
  })
})
