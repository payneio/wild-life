import { useMemo } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/services/api/client"
import type { Task } from "@/services/api/types"

/**
 * Your deputy, and the two readings S58 needs around it.
 *
 * A deputy is whoever holds an unrevoked `deputy` credential: an actor you
 * granted authority to act on your behalf (`api/docs/domain.md` → *Acting for
 * the principal*). Who it is is read off the credentials you minted, never
 * configured beside them, so revoking the credential is also what takes
 * "Give to …" away.
 */
export interface AdminToken {
  id: string
  person_id: string | null
  role: string
  label: string
  revoked_at: string | null
}

export function useAdminTokens() {
  return useQuery<AdminToken[]>({
    queryKey: ["admin-tokens"],
    queryFn: () => apiClient.get<AdminToken[]>("/admin/tokens"),
    staleTime: 5 * 60_000,
  })
}

/** The deputy's person, or undefined when there is none. */
export function useDeputy(): string | undefined {
  const { data } = useAdminTokens()
  return data?.find((t) => t.role === "deputy" && !t.revoked_at && t.person_id)
    ?.person_id ?? undefined
}

/** Offer a task to someone, as you: the one gesture of S58. */
export function useOffer() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ taskId, personId }: { taskId: string; personId: string }) =>
      apiClient.post<{ docket_error: string | null }>(`/tasks/${taskId}/assignment`, {
        event: "offer",
        person_id: personId,
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["tasks"] }),
  })
}

export type OutboxEntry = { subject: string; requester: string; delegate: string | null }
type Outbox = { configured: boolean; reachable: boolean; entries: OutboxEntry[] }

const PERSON = "wild-life:person:"
const TASK = "wild-life:task:"

/**
 * Who is doing the work on a task someone else holds: "with cos, via coder".
 *
 * Responsible names whoever answers to you, and stays on cos however it splits
 * the work; who cos handed it to is cos's own conversation, and that is in
 * docket. So this is read from docket — the open entry about the task that its
 * holder started — and is simply absent when docket is not there or not
 * reachable. Nothing here is written back to the task.
 */
export function useVia(): (task: Pick<Task, "id" | "responsible_id">) => string | null {
  const { data } = useQuery<Outbox>({
    queryKey: ["docket-outbox"],
    queryFn: () => apiClient.get<Outbox>("/docket/outbox"),
    staleTime: 60_000,
  })
  return useMemo(() => viaReader(data?.entries ?? []), [data])
}

/** `useVia`, without the fetch: the delegate of the open entry about a task
 *  that the task's holder started, or null. */
export function viaReader(
  entries: OutboxEntry[],
): (task: Pick<Task, "id" | "responsible_id">) => string | null {
  const byTask = new Map<string, OutboxEntry[]>()
  for (const e of entries) {
    if (!e.subject.startsWith(TASK)) continue
    const id = e.subject.slice(TASK.length)
    byTask.set(id, [...(byTask.get(id) ?? []), e])
  }
  return (task) => {
    if (!task.responsible_id) return null
    const holder = PERSON + task.responsible_id
    const handOn = byTask.get(task.id)?.find((e) => e.requester === holder)
    return handOn?.delegate?.startsWith(PERSON) ? handOn.delegate.slice(PERSON.length) : null
  }
}
