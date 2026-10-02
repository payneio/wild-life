import type { EntityType } from "@/services/api/types"

/**
 * Where you have been, most recent first.
 *
 * Client-side and deliberately so: which records you opened is a fact about this
 * browser, not about the domain, and the API has no concept that would hold it.
 * Nothing derives from it — it only orders a launcher.
 *
 * Kept apart from `Project.last_activity_date`, which is the other half of the
 * palette and is not the same claim: visiting is not working. A project you read
 * and closed ranks here and does not move there, which is the distinction that
 * makes showing both worth the two bands.
 */
export interface RecentRecord {
  type: EntityType
  id: string
  label: string
  /** ms since epoch — ordering only, never displayed. */
  at: number
}

const KEY = "wild_life_recent_records"
/** Enough to cover a fortnight's rotation without the list becoming an archive. */
const CAP = 30

export function readRecents(): RecentRecord[] {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return []
    return (parsed as RecentRecord[])
      .filter((r) => r && typeof r.id === "string" && typeof r.label === "string")
      // Visits stored before efforts replaced programs and projects. The ids
      // were kept, so the place is still there under its new type.
      .map((r) =>
        (r.type as string) === "program" || (r.type as string) === "project"
          ? { ...r, type: "effort" as EntityType }
          : r,
      )
  } catch {
    // ignore — private mode / disabled storage / bad JSON
    return []
  }
}

/**
 * Record a visit. Idempotent per record: revisiting moves it to the front rather
 * than adding a second entry, so the list is *places*, not page views.
 *
 * An untitled record is skipped rather than listed as "Untitled": a launcher row
 * you cannot read is a row you cannot choose, and it would push a readable one
 * off the end.
 */
export function recordVisit(type: EntityType, id: string, label: string): void {
  const trimmed = label.trim()
  if (!trimmed) return
  const next: RecentRecord[] = [
    { type, id, label: trimmed, at: Date.now() },
    ...readRecents().filter((r) => !(r.type === type && r.id === id)),
  ].slice(0, CAP)
  try {
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    // ignore — private mode / disabled storage
  }
}
