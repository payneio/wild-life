import { render, screen } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { beforeEach, describe, expect, it, vi } from "vitest"
import type { JobStanding } from "@/services/api/types"

const standings: JobStanding[] = []

vi.mock("@/services/api/hooks", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/services/api/hooks")>()),
  useJobStandings: () => ({ data: standings }),
}))

const { JobHealthBanner } = await import("@/components/JobHealthBanner")

function job(over: Partial<JobStanding>): JobStanding {
  return {
    job: "calendar-reminders",
    state: "ok",
    last_run_at: null,
    last_ok_at: null,
    last_error: null,
    consecutive_failures: 0,
    expect_within_seconds: 900,
    silent_for_seconds: 0,
    ...over,
  } as JobStanding
}

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <JobHealthBanner />
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  standings.length = 0
})

describe("the banner that says the machinery stopped", () => {
  it("says nothing while everything runs", () => {
    // A banner that is always there is furniture, and furniture is not read.
    standings.push(job({}), job({ job: "backup-data" }))
    const { container } = mount()
    expect(container).toBeEmptyDOMElement()
  })

  it("carries the failure's own words, not just that it failed", () => {
    // `curl -f` discarded the response body, so the reminder tick's 500 read as
    // "error 22" and the cause was only ever in the API log.
    standings.push(
      job({
        state: "failing",
        consecutive_failures: 7,
        last_error: "HTTP 500: column sent_reminders.moment_id does not exist",
      }),
    )
    mount()
    expect(screen.getByText("calendar-reminders")).toBeInTheDocument()
    expect(screen.getByText(/moment_id does not exist/)).toBeInTheDocument()
    expect(screen.getByText(/7 runs/)).toBeInTheDocument()
  })

  it("reports a job that simply stopped firing", () => {
    // Nothing fails when a timer is disabled; there is only silence, and silence
    // reads as health unless something asks how long it has been.
    standings.push(
      job({ job: "backup-data", state: "stale", silent_for_seconds: 3 * 24 * 3600 }),
    )
    mount()
    expect(screen.getByText("backup-data")).toBeInTheDocument()
    expect(screen.getByText(/has not run in 3 days/)).toBeInTheDocument()
  })

  it("says minutes for a job whose silence is under an hour", () => {
    // `calendar-reminders` ticks every 15 minutes and is the job S44's guard is
    // about. Flooring to hours made its first hour of silence read "has not run
    // in 0 hours" — a sentence that reports the failure and denies it at once.
    standings.push(
      job({ job: "calendar-reminders", state: "stale", silent_for_seconds: 20 * 60 }),
    )
    mount()
    expect(screen.getByText(/has not run in 20 minutes/)).toBeInTheDocument()
    expect(screen.queryByText(/0 hours/)).toBeNull()
  })

  it("does not say '1 hours'", () => {
    standings.push(job({ job: "calendar-digest", state: "stale", silent_for_seconds: 3600 }))
    mount()
    expect(screen.getByText(/has not run in 1 hour\b/)).toBeInTheDocument()
  })
})
