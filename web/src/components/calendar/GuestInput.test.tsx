import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

/**
 * Inviting someone by name. When occasions got their own page the guest box
 * came along as a plain text field and the People lookup did not, so inviting
 * someone meant remembering their address (2026-11-22).
 */

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  people: {
    resource: "people",
    useList: () => ({
      data: [
        {
          id: "m",
          name: "Melissa DeCapua",
          emails: [
            { value: "melissadecapua@gmail.com", label: "home" },
            { value: "mdecapua@microsoft.com", label: "work" },
          ],
        },
        { id: "p", name: "Pamela Smith", emails: [{ value: "pam@example.com", label: "" }] },
        { id: "n", name: "No Address", emails: [] },
      ],
    }),
  },
}))

const { GuestInput } = await import("@/components/calendar/GuestInput")

function mount(invited: string[] = []) {
  const onAdd = vi.fn()
  render(<GuestInput invited={invited} onAdd={onAdd} />)
  return { onAdd, box: screen.getByRole("combobox") }
}

describe("inviting a guest", () => {
  it("offers the people who match a name, one row per address", async () => {
    const { box } = mount()
    await userEvent.type(box, "mel")
    const rows = screen.getAllByRole("option")
    expect(rows.map((r) => r.textContent)).toEqual([
      "Melissa DeCapuamelissadecapua@gmail.com",
      "Melissa DeCapuamdecapua@microsoft.com",
      // Pamela matches inside her name, so she comes after the name that
      // starts with what was typed.
      "Pamela Smithpam@example.com",
    ])
  })

  it("adds the highlighted person's address on Enter", async () => {
    const { box, onAdd } = mount()
    await userEvent.type(box, "mel{ArrowDown}{Enter}")
    expect(onAdd).toHaveBeenCalledWith("mdecapua@microsoft.com")
  })

  it("takes an address nobody in People has, as typed", async () => {
    const { box, onAdd } = mount()
    await userEvent.type(box, "stranger@example.org{Enter}")
    expect(onAdd).toHaveBeenCalledWith("stranger@example.org")
  })

  it("does not offer someone already invited", async () => {
    const { box } = mount(["MelissaDeCapua@gmail.com"])
    await userEvent.type(box, "melissa")
    expect(screen.getAllByRole("option").map((r) => r.textContent)).toEqual([
      "Melissa DeCapuamdecapua@microsoft.com",
    ])
  })

  it("says so when a name has no address to invite", async () => {
    const { box, onAdd } = mount()
    await userEvent.type(box, "No Addr{Enter}")
    expect(onAdd).not.toHaveBeenCalled()
    expect(screen.getByText(/type one to invite them/)).toBeInTheDocument()
  })
})
