// Change-history API. Kept self-contained (not in types.ts/hooks.ts) to stay
// out of the way of concurrent edits to those shared modules.
import { useQuery } from "@tanstack/react-query"
import { apiClient } from "@/services/api/client"

export type ChangeAction = "insert" | "update" | "delete"

/** One recorded change from the audit log (source: change_log). */
export interface ChangeLog {
  id: string
  entity_type: string // source table name, e.g. "tasks"
  entity_id: string | null
  entity_label: string | null
  action: ChangeAction
  // update -> { field: { old, new } }; insert/delete -> { field: value }
  changes: Record<string, unknown>
  created_at: string
}

/** Most-recent-first change feed. */
export function useHistory(limit = 200) {
  return useQuery({
    queryKey: ["history", limit],
    queryFn: () =>
      apiClient.get<ChangeLog[]>("/history", { limit: String(limit) }),
  })
}

/** One record's changes, oldest first — what a field said before it said what
 *  it says now (a task's plan, rewritten as the work went; S56). */
export function useEntityHistory(entityId: string | null | undefined) {
  return useQuery({
    queryKey: ["history", "entity", entityId],
    queryFn: async () =>
      (
        await apiClient.get<ChangeLog[]>("/history", {
          entity_id: String(entityId),
          limit: "200",
        })
      ).reverse(),
    enabled: !!entityId,
  })
}

/** Every value a field has held, oldest first, from a record's history. */
export function versionsOf(log: ChangeLog[], field: string): string[] {
  const out: string[] = []
  for (const c of log) {
    const v = c.changes?.[field]
    if (c.action === "insert" && typeof v === "string" && v.trim()) out.push(v)
    else if (c.action === "update" && v && typeof v === "object" && "new" in v) {
      const next = (v as { new: unknown }).new
      if (typeof next === "string" && next.trim()) out.push(next)
    }
  }
  return out
}
