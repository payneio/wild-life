import { useQuery } from "@tanstack/react-query"
import { apiClient } from "@/services/api/client"
import type { components } from "@/services/api/schema.gen"

export type ScopeAttention = components["schemas"]["ScopeAttention"]
export type RoutineStanding = components["schemas"]["RoutineStanding"]
export type OutcomeAround = components["schemas"]["OutcomeAround"]

/** How far back the API counts silence (`routers/standing.LOOKBACK_DAYS`). */
export const LOOKBACK_DAYS = 60

/** How often a scope expects examining, when it last was, and whether overdue. */
export function useScopeAttention(type: "area" | "effort", id: string) {
  return useQuery({
    // Under "reviews", so finishing a review refreshes it.
    queryKey: ["reviews", "attention", type, id],
    queryFn: () => apiClient.get<ScopeAttention>(`/standing/scope/${type}/${id}`),
  })
}

/** Every routine a scope holds — directly or through a protocol — and how it stands. */
export function useRoutineStanding(type: "area" | "effort", id: string | null | undefined) {
  return useQuery({
    // Under "routines" so logging a step refreshes it.
    queryKey: ["routines", "standing", type, id],
    queryFn: () => apiClient.get<RoutineStanding[]>(`/standing/routines?${type}_id=${id}`),
    enabled: !!id,
  })
}

/** Outcomes of what a scope is part of, and of the efforts inside it — nearest first. */
export function useOutcomesAround(type: "area" | "effort", id: string) {
  return useQuery({
    // Under "outcomes", so adding or judging one refreshes it.
    queryKey: ["outcomes", "around", type, id],
    queryFn: () => apiClient.get<OutcomeAround[]>(`/standing/outcomes-around/${type}/${id}`),
  })
}
