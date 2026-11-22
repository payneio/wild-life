import { useState } from "react"
import { useNavigate, useParams, useSearchParams } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { DetailDrawer } from "@/components/DetailDrawer"
import { OccasionSummary } from "@/components/calendar/OccasionSummary"
import { RecurrenceScopeDialog } from "@/components/RecurrenceScopeDialog"
import { EmptyState, Modal } from "@/components/ui/primitives"
import { useEditOccurrence, type OccurrenceChanges } from "@/services/api/hooks"
import { useOccurrenceSlot } from "@/services/api/slots"
import type { RecurrenceScope } from "@/services/api/types"
import { firstDayOf, localInputToInstant, occurrenceSpan } from "@/lib/date"
import { occurrenceHref, parseSlotKey, slotFields, slotKeyOf } from "@/lib/moments"
import { useIsDesktop } from "@/lib/viewport"

/**
 * A slot in a series that nothing has happened to yet, glanced at from the
 * calendar — `/calendar/slot/:ruleId?occ=…`.
 *
 * A recurring meeting is projected, never stored, so it has no id to address and
 * `/calendar/:id` cannot open it. It is addressed the way the model names it,
 * `(rule, occurrence_at)`, and looking at it creates nothing — "computed, never
 * materialised" forbids a row per glance, and a row per meeting you glanced at
 * would make every glance an exception immune to a later edit of the series.
 *
 * Writing is not done here. "Take notes" goes to the meeting's own page, which
 * gives the slot a row with the first word written — writing about this
 * Thursday is the thing that happens to it.
 */
export function CalendarSlotRoute() {
  const { ruleId } = useParams()
  const [sp] = useSearchParams()
  const occ = parseSlotKey(sp.get("occ"))
  const navigate = useNavigate()
  const qc = useQueryClient()
  const edit = useEditOccurrence()
  // The all-day switch asks which occurrences it means before it changes any.
  const [allDayTo, setAllDayTo] = useState<boolean | null>(null)
  const { slot, isLoading } = useOccurrenceSlot(ruleId, occ)

  const close = () => {
    const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0
    if (idx > 0) navigate(-1)
    else navigate("/calendar")
  }

  // All day is the one property of a slot worth changing from here: whether it
  // is on the day or at an hour. Everything else about a series is edited on
  // the grid, where the drag already says when. Turning all-day off needs an
  // hour, so it starts at 9:00 for an hour on that day, to be dragged after.
  const setAllDay = async (scope: RecurrenceScope) => {
    if (!ruleId || !occ || !slot || allDayTo === null) return
    const day = firstDayOf(occurrenceSpan(slot))
    if (!day) return
    const nine = localInputToInstant(`${day}T09:00`)
    const ten = localInputToInstant(`${day}T10:00`)
    const changes: OccurrenceChanges = allDayTo
      ? { start_day: day }
      : { start_at: nine ?? undefined, end_at: ten }
    setAllDayTo(null)
    const result = await edit.mutateAsync({ scope, rule_id: ruleId, ...slotFields(occ), changes })
    void qc.invalidateQueries()
    // Its slot has changed kind — a day, or an hour — so follow it: to the row
    // if this one became one, else to the slot as it now is.
    if (result.moment_id) navigate(`/calendar/${result.moment_id}`, { replace: true })
    else
      navigate(
        `/calendar/slot/${result.rule_id ?? ruleId}?occ=${encodeURIComponent(slotKeyOf(result) ?? "")}`,
        { replace: true },
      )
  }

  const allDay = !!slot?.start_day
  const content =
    isLoading && !slot ? (
      <EmptyState>Loading…</EmptyState>
    ) : !slot ? (
      <EmptyState>That occurrence is no longer on the calendar.</EmptyState>
    ) : (
      <OccasionSummary
        title={slot.title ?? null}
        span={occurrenceSpan(slot)}
        ruleId={ruleId ?? null}
        momentId={null}
        page={occurrenceHref({ rule_id: ruleId, ...slotFields(occ) })}
        extra={
          <label className="ml-auto inline-flex items-center gap-2 text-sm text-slate-600">
            <input
              type="checkbox"
              checked={allDay}
              onChange={(e) => setAllDayTo(e.target.checked)}
            />
            All day
          </label>
        }
      />
    )

  const Frame = useIsDesktop() ? Modal : DetailDrawer
  return (
    <>
      <Frame title="Occasion" onClose={close}>
        {content}
      </Frame>
      {allDayTo !== null && (
        <RecurrenceScopeDialog
          title={allDayTo ? "Make all day" : "Give it a time"}
          confirmLabel="Change"
          onChoose={setAllDay}
          onCancel={() => setAllDayTo(null)}
        />
      )}
    </>
  )
}
