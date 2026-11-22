import { useEffect } from "react"
import { useQueryClient, type QueryClient } from "@tanstack/react-query"
import { fetchEventSource } from "@microsoft/fetch-event-source"
import { clearStoredToken } from "@/auth/context"

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:9005"

interface Envelope {
  kind: string
  [k: string]: unknown
}

/**
 * Handlers for non-"change" app events (notifications, job progress, …). Empty
 * for now — the seam that lets the server push arbitrary events over the same
 * single SSE connection without adding another transport.
 */
export const appEventHandlers: Record<string, (e: Envelope) => void> = {}

/**
 * Reads that are computed from *another* table, and so go stale when it changes.
 *
 * A query key can only start with one resource, but an outcome's evaluation is
 * derived from its readings as much as from the claim itself — a new reading
 * changes the verdict without touching the `outcomes` row, so nothing would
 * invalidate it. Declaring the dependency here keeps every refresh on the one
 * SSE path instead of tempting a mutation to invalidate on its own behalf.
 */
export const DERIVED_FROM: Record<string, readonly string[]> = {
  // A reading also meets a measurement step, so it changes what Today says is
  // done and how the step stands, without touching a `routine_instances` row.
  "metric-entries": ["outcomes", "regimen", "routines"],
  // Hyphens, not underscores: the lookup happens *after* `entity_type` is
  // normalised (`replace(/_/g, "-")`), so a key written the table's way can
  // never match. `group_readings` sat here unreachable — its dependants were
  // rescued only accidentally, because recording a panel also writes the entry
  // rows through the ORM.
  "group-readings": ["metric-entries", "outcomes", "regimen", "routines"],
  // What is due today is computed from the rules and the protocols that own
  // them, so changing either changes the answer without touching a
  // `routine_instances` row. Nothing invalidated this at all: a protocol edited
  // on the phone left the laptop's Today saying the old thing until the tab was
  // hidden for a minute.
  //
  // The calendar is the same case: a series' occurrences are projected from its
  // rule but cached under `["moments", "occurrences", …]`, so renaming a series
  // left the old title on the grid and in its glance until a reload.
  routines: ["regimen", "moments"],
  // A course's ending moves what it expects and how the outcomes it serves
  // read their history (what was tried, S16).
  protocols: ["regimen", "outcomes"],
  // A pause changes what is expected — today's regimen, how a step stands,
  // adherence, whether an effort reads stalled — and each scope's own
  // `paused_since`, without touching any of their rows.
  pauses: [
    "efforts",
    "protocols",
    "routines",
    "regimen",
    "metric-entries",
    "review-dashboard",
  ],
  // An effort's `next_action` is the first available task in it or beneath it,
  // computed per read. Completing, ranking or deferring a task changes it
  // without touching the `efforts` row, so S45's "no available action" would
  // keep reporting an effort you just unstalled.
  //
  // A task moving also changes which efforts serve an outcome (`served_by` is
  // folded from the scopes of its contributing tasks).
  // The review dashboard is a read over all of it, and Today's tiles showed
  // yesterday's stalled count until something else refetched (S45).
  tasks: ["efforts", "outcomes", "review-dashboard"],
  efforts: ["review-dashboard"],
  // Writing about an effort is work in it, so a moment moves the effort's last
  // activity — and with it the launcher's order (S49) — without touching the
  // `efforts` row. Both tables, because a moment's subject lives in its links.
  moments: ["efforts"],
  "moment-links": ["efforts"],
}

/**
 * The app's single live connection. One SSE stream (`GET /stream`) carries every
 * server event; `kind:"change"` drives a debounced `invalidateQueries()` so the
 * whole UI stays live — your own edits and external changes travel the same path.
 */
export function useLiveUpdates(token: string | null): void {
  const qc: QueryClient = useQueryClient()

  useEffect(() => {
    if (!token) return
    const ctrl = new AbortController()
    let debounce: ReturnType<typeof setTimeout> | null = null
    let opened = false
    // How long to wait before reconnecting; doubles while the server keeps
    // refusing or dropping us, and resets once a stream opens.
    let retryMs = 1000
    // Resources changed since the last flush; coalesced over the debounce window.
    const pending = new Set<string>()

    const invalidateSoon = (resource: string) => {
      pending.add(resource)
      for (const derived of DERIVED_FROM[resource] ?? []) pending.add(derived)
      if (debounce) return
      debounce = setTimeout(() => {
        debounce = null
        const batch = new Set(pending)
        pending.clear()
        for (const r of batch) void qc.invalidateQueries({ queryKey: [r] })
      }, 200)
    }

    void fetchEventSource(`${BASE_URL}/stream`, {
      signal: ctrl.signal,
      headers: { Authorization: `Bearer ${token}` },
      openWhenHidden: true,
      async onopen(res) {
        if (res.status === 401) {
          clearStoredToken()
          window.location.reload()
          throw new Error("unauthorized")
        }
        // On any *re*connect, catch up on anything missed while disconnected.
        if (opened) void qc.invalidateQueries()
        opened = true
        retryMs = 1000
      },
      onmessage(ev) {
        if (!ev.data) return
        let env: Envelope
        try {
          env = JSON.parse(ev.data) as Envelope
        } catch {
          return
        }
        if (env.kind === "change") {
          // entity_type is the backend tablename (snake_plural); the frontend
          // resource is the same with hyphens. Scope invalidation to it so one
          // change doesn't refetch the whole app.
          const resource = String(env.entity_type ?? "").replace(/_/g, "-")
          if (resource) invalidateSoon(resource)
          else void qc.invalidateQueries() // unknown type → safe global fallback
        } else if (env.kind === "connected") return
        else appEventHandlers[env.kind]?.(env)
      },
      // A stream the server ends is a stream to reopen. Left alone, the library
      // treats the end as a normal finish and never reconnects, so a tab the
      // server refused (`too_many_streams`) or a restart dropped went without
      // live updates until it was reloaded (2026-10-28). Throwing routes the
      // end through `onerror`, which is where retrying lives.
      onclose() {
        throw new Error("stream closed")
      },
      onerror(err) {
        if (ctrl.signal.aborted) throw err // unmount → stop, don't retry
        const wait = retryMs
        retryMs = Math.min(retryMs * 2, 30_000)
        return wait
      },
    })

    return () => {
      ctrl.abort()
      if (debounce) clearTimeout(debounce)
    }
  }, [token, qc])
}
