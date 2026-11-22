import { useState } from "react"
import { Navigate, useNavigate, useParams, useSearchParams } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { DetailDrawer } from "@/components/DetailDrawer"
import { RecurrenceScopeDialog } from "@/components/RecurrenceScopeDialog"
import { EmptyState, Modal } from "@/components/ui/primitives"
import { moments, useDeleteOccurrence } from "@/services/api/hooks"
import { REGISTRY } from "@/services/api/registry"
import { KIND_LABEL, parseSlotKey, routeForMoment, slotFields, slotKeyOf } from "@/lib/moments"
import { OccasionSummary } from "@/components/calendar/OccasionSummary"
import { momentSpan } from "@/lib/date"
import { useIsDesktop } from "@/lib/viewport"
import type { RecurrenceScope } from "@/services/api/types"

/**
 * Deep-linkable occurrence on the calendar: `/calendar/:id`, where `:id` is a
 * **moment**. Unlike a generic record (which always opens full-page), it opens
 * over the grid so the calendar stays put — and for a meeting it is a glance,
 * not the record: writing is the meeting's own page (`OccasionSummary`).
 *
 * Only a stored occurrence reaches here. A projection has no row to address, and
 * creating one just because someone clicked it is what "computed, never
 * materialised" forbids — so the grid sends those to the series instead.
 *
 * `?occ=<iso>` carries the slot that was clicked, which is what a scoped delete
 * names: an exception belonging to a series is withdrawn at its slot, not
 * deleted as a row.
 */
export function CalendarEventRoute() {
  const { id } = useParams()
  const [sp] = useSearchParams()
  // A query param is a bare string until something proves otherwise:
  // `parseSlotKey` reads a day or an instant, and answers null when the URL
  // was edited or truncated.
  const occ = parseSlotKey(sp.get("occ"))
  const navigate = useNavigate()
  const qc = useQueryClient()
  const def = REGISTRY.moment
  const { data: event, isLoading, isError } = moments.useGet(id)
  const remove = moments.useRemove()
  const removeOcc = useDeleteOccurrence()
  const [deleting, setDeleting] = useState(false)

  // Return to wherever the event was opened from (a person/condition timeline,
  // the calendar grid, …) rather than always dumping onto /calendar. Cold
  // deep-links (idx 0 — push/permalink) fall back to the calendar.
  const close = () => {
    const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0
    if (idx > 0) navigate(-1)
    else navigate("..", { relative: "path" })
  }
  // The drawer header names the *kind* of thing, not the thing: the title is
  // the first editable field inside, and printing it twice in a 380px drawer
  // spends the most valuable line on a repeat.
  const title = event ? KIND_LABEL[event.kind] : def.label
  const Frame = useIsDesktop() ? Modal : DetailDrawer

  const onDelete = () => {
    if (!event) return
    // Part of a series: ask how far the deletion reaches before doing anything.
    if (event.rule_id) {
      setDeleting(true)
      return
    }
    if (confirm("Delete this?")) {
      remove.mutate(event.id)
      close()
    }
  }

  const applyDelete = async (scope: RecurrenceScope) => {
    if (!event) return
    await removeOcc.mutateAsync({
      scope,
      rule_id: event.rule_id,
      moment_id: event.id,
      ...slotFields(occ ?? slotKeyOf(event) ?? event.started_at ?? event.start_day),
    })
    qc.invalidateQueries()
    setDeleting(false)
    close()
  }

  // An occasion gets the calendar's glance — when, where, am I going — with the
  // way to its page; anything else on the grid (rare) opens its record here.
  const content = isLoading ? (
    <EmptyState>Loading…</EmptyState>
  ) : isError || !event ? (
    <EmptyState>Not found.</EmptyState>
  ) : event.kind === "occasion" ? (
    <OccasionSummary
      title={event.title}
      span={momentSpan(event)}
      ruleId={event.rule_id}
      momentId={event.id}
      page={routeForMoment(event)}
      description={event.body}
      extra={
        <button
          type="button"
          onClick={onDelete}
          className="ml-auto text-sm text-slate-400 hover:text-red-600"
        >
          Delete
        </button>
      }
    />
  ) : (
    <def.detail entity={event} onClose={close} onDelete={onDelete} />
  )

  return (
    <>
      {/* Canvas pattern: the calendar is a spatial surface, so detail floats on
          top rather than displacing the grid. Desktop = centered modal; mobile
          collapses to a full-screen drawer (as every other page does on a
          phone). **One of the two, mounted** — rendering both and hiding one
          with a class gave the record two of every hook and `Escape` two
          listeners, so closing went back twice (`lib/viewport.ts`). */}
      <Frame title={title} onClose={close}>
        {content}
      </Frame>

      {deleting && (
        <RecurrenceScopeDialog
          title="Delete recurring occurrence"
          confirmLabel="Delete"
          danger
          onChoose={applyDelete}
          onCancel={() => setDeleting(false)}
        />
      )}
    </>
  )
}

/** Redirect retired `/events` and `/events/:id` deep links onto the calendar. */
export function EventsRedirect() {
  const { id } = useParams()
  return <Navigate to={id ? `/calendar/${id}` : "/calendar"} replace />
}
