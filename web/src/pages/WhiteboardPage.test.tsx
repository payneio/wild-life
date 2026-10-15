import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider, onlineManager } from "@tanstack/react-query"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

/**
 * The whiteboard lost 2,755 bytes on 2026-08-01: opened offline, where the
 * paused query left `data` undefined, the page rendered that as an empty buffer
 * and saved three edits over the real one when the phone reconnected.
 *
 * Each test here is one link of that chain, held open.
 */

const SERVER_TEXT = "notes that took months to accumulate"

class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

let online = true
let version = 7
const put = vi.fn(async (_path: string, body: unknown) => {
  if (!online) throw new TypeError("Failed to fetch")
  const { content, base_version } = body as { content: string; base_version: number }
  if (base_version !== version) throw new ApiError(409, "moved on")
  version += 1
  return { content, version, updated_at: "2026-08-01T16:00:00Z" }
})
const get = vi.fn(async (path: string) => {
  if (!online) throw new TypeError("Failed to fetch")
  if (path === "/whiteboard/revisions") return []
  return { content: SERVER_TEXT, version, updated_at: "2026-08-01T15:00:00Z" }
})

vi.mock("@/services/api/client", () => ({
  apiClient: {
    get: (...a: unknown[]) => get(...(a as [string])),
    put: (...a: unknown[]) => put(...(a as [string, unknown])),
  },
  ApiError,
}))

const { WhiteboardPage } = await import("@/pages/WhiteboardPage")

/** The board renders at rest; clicking it is how you get into the text. */
async function openBoard() {
  fireEvent.click(await screen.findByRole("textbox"))
  return screen.findByPlaceholderText("Scratch…")
}

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <WhiteboardPage />
    </QueryClientProvider>,
  )
}

function setOnline(next: boolean) {
  online = next
  onlineManager.setOnline(next)
}

beforeEach(() => {
  version = 7
  setOnline(true)
  vi.clearAllMocks()
})

afterEach(() => setOnline(true))

describe("whiteboard", () => {
  it("offers no editor at all until the buffer has loaded", async () => {
    setOnline(false)
    mount()

    // The failure was that this box existed, empty, over real content.
    expect(screen.queryByPlaceholderText("Scratch…")).toBeNull()
    expect(await screen.findByText(/Offline, so the whiteboard hasn't loaded/)).toBeTruthy()
    // And the old page said "Saved" while showing it.
    expect(screen.queryByText("Saved")).toBeNull()
    expect(put).not.toHaveBeenCalled()
  })

  it("says so, and still writes nothing, when the load fails outright", async () => {
    get.mockRejectedValueOnce(new ApiError(500, "boom"))
    mount()

    expect(await screen.findByText(/Couldn't load the whiteboard/)).toBeTruthy()
    expect(screen.queryByPlaceholderText("Scratch…")).toBeNull()
    expect(put).not.toHaveBeenCalled()
  })

  it("reads as markdown at rest, line breaks kept", async () => {
    get.mockResolvedValueOnce({ content: "todo\ncall Abby\n\n- milk", version, updated_at: "2026-08-01T15:00:00Z" })
    mount()
    expect((await screen.findByText("milk")).tagName).toBe("LI")
    expect(screen.getByText(/call Abby/).querySelector("br")).not.toBeNull()
    expect(screen.queryByPlaceholderText("Scratch…")).toBeNull()
  })

  it("sends what is waiting on leaving, once", async () => {
    const user = userEvent.setup()
    mount()
    const box = await openBoard()
    await user.type(box, "!")
    fireEvent.blur(box)
    await waitFor(() => expect(put).toHaveBeenCalledTimes(1))
    // The debounce it pre-empted does not send it again.
    await new Promise((r) => setTimeout(r, 1000))
    expect(put).toHaveBeenCalledTimes(1)
    expect(await screen.findByText(`${SERVER_TEXT}!`)).toBeTruthy()
  })

  it("does not resend a save already in flight when you leave", async () => {
    const user = userEvent.setup()
    mount()
    const box = await openBoard()
    await user.type(box, "!")
    await waitFor(() => expect(put).toHaveBeenCalledTimes(1))
    fireEvent.blur(box)
    await waitFor(() => expect(screen.getByText("Saved")).toBeTruthy())
    expect(put).toHaveBeenCalledTimes(1)
  })

  it("names the version it is replacing on every write", async () => {
    const user = userEvent.setup()
    mount()

    const box = await openBoard()
    expect((box as HTMLTextAreaElement).value).toBe(SERVER_TEXT)

    await user.type(box, "!")
    await waitFor(() => expect(put).toHaveBeenCalledTimes(1))
    expect(put.mock.calls[0][1]).toEqual({
      content: `${SERVER_TEXT}!`,
      base_version: 7,
    })
  })

  it("sends one write on reconnect, not the queue of everything typed offline", async () => {
    const user = userEvent.setup()
    mount()
    const box = await openBoard()

    setOnline(false)
    await user.type(box, " one")
    await waitFor(() => expect(screen.getByText(/Offline/)).toBeTruthy())
    await user.type(box, " two")
    await waitFor(() => expect(put.mock.calls.length).toBeGreaterThan(1))

    const attempts = put.mock.calls.length
    setOnline(true)

    await waitFor(() => expect(screen.getByText("Saved")).toBeTruthy())
    // Exactly one write since reconnecting, carrying the latest text — not one
    // per debounce, each claiming the same stale base version.
    expect(put.mock.calls.length).toBe(attempts + 1)
    expect(put.mock.calls.at(-1)?.[1]).toEqual({
      content: `${SERVER_TEXT} one two`,
      base_version: 7,
    })
  })

  it("refuses a write over a version it never read, and lets you choose", async () => {
    const user = userEvent.setup()
    mount()
    const box = await openBoard()

    // Somebody else writes while this page holds version 7.
    version = 9

    await user.type(box, "!")
    await waitFor(() => expect(screen.getByText(/Changed somewhere else/)).toBeTruthy())
    expect(screen.getByText("Keep mine")).toBeTruthy()
    expect(screen.getByText("Take theirs")).toBeTruthy()
    // The typing is still on screen — a conflict is not a reason to drop it.
    expect((box as HTMLTextAreaElement).value).toBe(`${SERVER_TEXT}!`)

    // "Keep mine" retries against the version the refetch brought back.
    await user.click(screen.getByText("Keep mine"))
    await waitFor(() => expect(screen.getByText("Saved")).toBeTruthy())
    expect(put.mock.calls.at(-1)?.[1]).toEqual({
      content: `${SERVER_TEXT}!`,
      base_version: 9,
    })
  })
})

describe("a draft is pinned to the version it forked from", () => {
  /**
   * The jot dock appends to the same row and seeds this query with the new
   * version on success — no refetch, no remount. `flush` used to read
   * `board.version` at debounce time, so a draft that never saw the jot was
   * written at a base version claiming it had. The server accepted it and the
   * jot was gone; `_snapshot` did not fire either, because the append had just
   * touched `updated_at` and the session gate suppressed the revision. Nothing
   * anywhere held it.
   *
   * `setQueryData` below is exactly what `useAppendWhiteboard.onSuccess` does.
   */
  function mountWithClient() {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const view = render(
      <QueryClientProvider client={qc}>
        <WhiteboardPage />
      </QueryClientProvider>,
    )
    return { qc, view }
  }

  /** A jot lands on the same row from the dock, while you are mid-draft. */
  function jotArrives(qc: QueryClient, text: string) {
    version += 1
    qc.setQueryData(["whiteboard"], {
      content: `${text}\n\n${SERVER_TEXT}`,
      version,
      updated_at: "2026-08-17T17:00:00Z",
    })
  }

  it("names the version it forked from, not the one a jot moved it to", async () => {
    const user = userEvent.setup()
    const { qc } = mountWithClient()

    const box = await openBoard()
    await user.type(box, "a")
    jotArrives(qc, "ZZ-a thought from the dock")
    // The keystroke after the jot is what rebuilt `flush` against the version
    // this draft never saw, and re-armed the debounce with it.
    await user.type(box, "b")

    await waitFor(() => expect(put).toHaveBeenCalled())
    expect(put.mock.calls.at(-1)?.[1]).toMatchObject({ base_version: 7 })
  })

  it("is refused rather than applied, so the jot survives", async () => {
    const user = userEvent.setup()
    const { qc } = mountWithClient()

    const box = await openBoard()
    await user.type(box, "a")
    jotArrives(qc, "ZZ-a thought from the dock")
    await user.type(box, "b")

    // The whole point: a write that would have destroyed the jot is a conflict.
    expect(await screen.findByText(/Changed somewhere else/)).toBeTruthy()
    expect(screen.queryByText("Saved")).toBeNull()
  })

  it("lets you overwrite deliberately, and only deliberately", async () => {
    const user = userEvent.setup()
    const { qc } = mountWithClient()

    const box = await openBoard()
    await user.type(box, "a")
    jotArrives(qc, "ZZ-a thought from the dock")
    await user.type(box, "b")
    expect(await screen.findByText(/Changed somewhere else/)).toBeTruthy()

    // "Keep mine" re-anchors on purpose, because the bar has just told you the
    // two differ and you answered. A plain retry must not.
    await user.click(screen.getByRole("button", { name: "Keep mine" }))
    await waitFor(() => expect(screen.getByText("Saved")).toBeTruthy())
  })
})
