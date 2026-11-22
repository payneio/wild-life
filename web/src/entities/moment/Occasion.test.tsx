import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { MemoryRouter } from "react-router-dom"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { MOMENT } from "@/test/fixtures"
import type { Moment } from "@/services/api/types"

/**
 * The lead moves with the clock.
 *
 * An occasion affords two disjoint sets of things and the record used to offer
 * both at once, always: a meeting next Thursday was asked what it had finished,
 * and a meeting three weeks gone was offered an RSVP. Neither answers anything.
 * Which set applies is a fact `started_at` already carries, so this is the test
 * that it is actually read — the reordering is the point of the surface, and a
 * layout property nothing asserts is one a later edit silently flattens.
 */

const shared = { mutate: vi.fn() }
const saved = { mutate: vi.fn() }

const CALENDAR = {
  moment_id: MOMENT.id,
  attendees: ["ann@example.com", "dov@example.com"],
  organizer: "mailto:convener@example.com",
  // The server's answer to whose it is (`occasions.received`).
  received: true,
  rsvp_status: null,
  rsvp_sent_status: null,
  invites_enabled: false,
  location: "Bellevue College, 3000 Landerholm Cir SE",
  recurrence: null,
  recurrence_exdates: [],
  external_ref: null,
  sequence: null,
  cancelled_at: null,
  timezone: null,
}

/** The same occasion, convened by me: nobody else's software owns the fields. */
const MINE = { ...CALENDAR, organizer: null, received: false, attendees: [], location: null }

/** Mine, after I invited someone: sending stamps my own address as organizer. */
const MINE_INVITED = {
  ...CALENDAR,
  organizer: "mailto:paul@payne.io",
  received: false,
  invites_enabled: true,
}

/** Somebody else's, carrying no location — which is most of them: every
 *  imported appointment in the live data has an organizer and a null LOCATION. */
const THEIRS_BARE = { ...CALENDAR, location: null }

let calendar: Record<string, unknown> = CALENDAR

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  moments: {
    resource: "moments",
    useGet: () => ({ data: undefined }),
    useList: () => ({ data: [] }),
    useUpdate: () => saved,
    useRemove: () => ({ mutate: vi.fn() }),
    useCreate: () => ({ mutate: vi.fn(), mutateAsync: vi.fn() }),
  },
  useCreateMomentWithImages: () => async () => ({ id: "new" }),
  useMomentsCalendar: () => ({ data: [] }),
  useMomentYear: () => ({ data: [], isLoading: false }),
  useMomentCorpus: () => ({ data: [], isFetching: false }),
  useMomentsMentioning: () => ({ data: [] }),
  useCalendarRecord: () => ({ data: calendar }),
  useMomentGuests: () => ({ data: [] }),
  useSendInvites: () => ({ mutate: vi.fn(), isPending: false }),
  useSetRsvp: () => ({ mutate: vi.fn() }),
  useShareMoment: () => shared,
}))

const { MomentDetail } = await import("@/entities/moment/Detail")

const BASE = { ...MOMENT, kind: "occasion", title: "Orientation", all_day: false } as Moment
const TO_COME = { ...BASE, started_at: "2099-01-01T17:00:00Z" } as Moment
const HAPPENED = { ...BASE, started_at: "2020-01-01T17:00:00Z" } as Moment

beforeEach(() => {
  calendar = CALENDAR
  shared.mutate.mockClear()
  saved.mutate.mockClear()
})

function mount(entity: Moment) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <MomentDetail entity={entity} onClose={() => {}} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe("an occasion still to come", () => {
  it("leads with the reply it is waiting on", () => {
    mount(TO_COME)
    expect(screen.getByText("You haven't replied.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Accept" })).toBeInTheDocument()
  })

  it("does not ask you to reply to an event you invited people to", () => {
    // Read off the organizer, which sending invites sets to your own address,
    // an event you made asked you to RSVP to it (2026-11-22).
    calendar = MINE_INVITED
    mount(TO_COME)
    expect(screen.queryByText("You haven't replied.")).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Accept" })).not.toBeInTheDocument()
  })

  it("does not ask what it finished — it hasn't happened", () => {
    mount(TO_COME)
    expect(screen.queryByText("This finished…")).not.toBeInTheDocument()
  })
})

describe("an occasion that has happened", () => {
  it("asks what came of it", () => {
    mount(HAPPENED)
    expect(screen.getByText("This finished…")).toBeInTheDocument()
    expect(
      screen.getByPlaceholderText("A commitment that came out of this…"),
    ).toBeInTheDocument()
  })

  it("stops offering a reply, which would answer nothing", () => {
    mount(HAPPENED)
    expect(screen.queryByText("You haven't replied.")).not.toBeInTheDocument()
  })
})

describe("what an occasion already knew and never said", () => {
  /** 620 of 1,284 calendar records carry a location and nothing in `web/` read
   *  it — so "where is this?" was unanswerable on nearly half of them. */
  it("says where it is", () => {
    mount(TO_COME)
    expect(
      screen.getByText("Bellevue College, 3000 Landerholm Cir SE"),
    ).toBeInTheDocument()
  })

  /** An address is not a person. 275 occasions carry attendees with no
   *  participant link, and reporting the count is the honest form of that —
   *  drawing the emails as people is what made S25 unanswerable. */
  it("counts the addresses it cannot call people", () => {
    mount(TO_COME)
    expect(screen.getByText("2 by email")).toBeInTheDocument()
  })
})

/**
 * Where it is, which you could read and could not write — S30, S32.
 *
 * `calendar_records.location` had no editor anywhere in `web/`, and the `place`
 * role had no writer either: the moment record's picker wrote `subject`
 * unconditionally, so the one link that says where something happened was
 * displayable and unenterable. An occasion you created by dragging a range on
 * the calendar could therefore never be told where it was, by any route.
 */
describe("saying where an occasion is", () => {
  it("offers somewhere to say it, and saves what you type", async () => {
    const user = userEvent.setup()
    calendar = MINE
    mount(TO_COME)

    await user.click(screen.getByRole("button", { name: "where?" }))
    await user.type(screen.getByLabelText("Where is it?"), "Room 4{Enter}")

    expect(shared.mutate).toHaveBeenCalledWith({ id: MOMENT.id, location: "Room 4" })
  })

  it("can link one of my places, which is the fact this system keeps", async () => {
    calendar = MINE
    mount(TO_COME)
    expect(screen.getByTitle("Link one of your places")).toBeInTheDocument()
  })

  /** The string is theirs and the link is ours, so a meeting somebody else
   *  convened — with no LOCATION, which is every imported one in the live data —
   *  can still be told which of my places it is at. */
  it("still lets me link a place to somebody else's meeting", async () => {
    calendar = THEIRS_BARE
    mount(TO_COME)
    expect(screen.getByRole("button", { name: "where?" })).toBeInTheDocument()
  })

  /** Theirs is rewritten from the wire on every newer SEQUENCE, so an editor
   *  there invites notes into a field the organiser's next update erases. */
  it("does not offer to edit a location the organiser sent", () => {
    mount(TO_COME)
    expect(
      screen.getByText("Bellevue College, 3000 Landerholm Cir SE").tagName,
    ).toBe("SPAN")
  })
})
