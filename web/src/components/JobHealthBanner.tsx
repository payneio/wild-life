import { AlertTriangle, Clock } from "lucide-react"
import { useJobStandings } from "@/services/api/hooks"
import type { JobStanding } from "@/services/api/types"

/**
 * What the machinery is doing when it has stopped — S44.
 *
 * On 2026-08-05 the reminder tick returned 500 on every run for 45 minutes and
 * said so only to `journalctl`; push reminders were dead the whole time and the
 * app looked perfectly healthy. The nightly backup had been failing for days on
 * the same terms.
 *
 * So it appears in the chrome rather than on a page: an ops screen you have to
 * remember to open is the same as no ops screen, because the moment you need it
 * is the moment you have no reason to suspect anything. Silent when everything
 * is fine, which is nearly always — a banner that is always there is furniture.
 */
function describe(job: JobStanding): string {
  if (job.state === "stale") {
    // Minutes below an hour, or the tightest-cadence job reads "has not run in
    // 0 hours" for the whole first hour of exactly the silence this exists to
    // announce — `calendar-reminders` ticks every 15 minutes, and S44's guard is
    // about that job.
    const secs = job.silent_for_seconds ?? 0
    const mins = Math.floor(secs / 60)
    const hours = Math.floor(secs / 3600)
    const since =
      hours >= 48
        ? `${Math.floor(hours / 24)} days`
        : hours >= 1
          ? `${hours} hour${hours === 1 ? "" : "s"}`
          : `${mins} minute${mins === 1 ? "" : "s"}`
    return `has not run in ${since}`
  }
  if (job.state === "never_run") return "has never succeeded"
  const n = job.consecutive_failures
  const runs = `${n} run${n === 1 ? "" : "s"}`
  // The detail is the half that was missing: `curl -f` threw the response body
  // away, so a 500 read as "error 22" and the cause lived only in the API log.
  return job.last_error
    ? `failing for ${runs} — ${job.last_error}`
    : `failing for ${runs}`
}

export function JobHealthBanner() {
  const { data } = useJobStandings()
  const broken = (data ?? []).filter((j) => j.state !== "ok")
  if (!broken.length) return null

  const anyFailing = broken.some((j) => j.state === "failing")
  return (
    <div
      role="status"
      className={`border-b px-4 py-2 text-sm sm:px-6 lg:px-8 ${
        anyFailing
          ? "border-red-200 bg-red-50 text-red-900"
          : "border-amber-200 bg-amber-50 text-amber-900"
      }`}
    >
      {broken.map((job) => (
        <div key={job.job} className="flex items-start gap-2 py-0.5">
          {job.state === "failing" ? (
            <AlertTriangle size={15} className="mt-0.5 shrink-0" />
          ) : (
            <Clock size={15} className="mt-0.5 shrink-0" />
          )}
          <span className="min-w-0">
            <span className="font-semibold">{job.job}</span>{" "}
            <span className="break-words opacity-90">{describe(job)}</span>
          </span>
        </div>
      ))}
    </div>
  )
}
