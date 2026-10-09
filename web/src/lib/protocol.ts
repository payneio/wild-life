import { today } from "@/lib/date"
import type { Protocol, ProtocolState } from "@/services/api/types"

/**
 * Where a course stands (`api/docs/domain.md` → Protocol), read, never set:
 *
 * - ended by an act — **completed** (ran as planned), **stopped**, **voided**;
 * - **paused** — a dated pause covers today;
 * - **planned** — Day 1 ahead; **active** — under way;
 * - **ran out** — past its planned end with nothing said, which the record
 *   cannot read either way and the review asks about (S54).
 */
export function protocolState(p: Protocol): ProtocolState {
  if (p.ending === "discharged") return "completed"
  if (p.ending === "abandoned") return "stopped"
  if (p.ending === "voided") return "voided"
  if (p.paused_since) return "paused"
  const t = today()
  if (p.start_date && p.start_date > t) return "planned"
  if (p.end_date && p.end_date < t) return "ran out"
  return "active"
}

/** Is the course still something you are doing? */
export const isOpenCourse = (p: Protocol): boolean => p.ending == null
