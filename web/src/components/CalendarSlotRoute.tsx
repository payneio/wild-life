import { useState } from "react"
import { useNavigate, useParams, useSearchParams } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { DetailDrawer } from "@/components/DetailDrawer"
import { OccasionSummary } from "@/components/calendar/OccasionSummary"
import { RecurrenceScopeDialog } from "@/components/RecurrenceScopeDialog"
import { EmptyState, Modal } from "@/components/ui/primitives"
import { useEditOccurrence } from "@/services/api/hooks"
import { useOccurrenceSlot } from "@/services/api/slots"
import type { RecurrenceScope } from "@/services/api/types"
import { asInstant, dayOf } from "@/lib/date"
import { occurrenceHref } from "@/lib/moments"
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
  const occ = asInstant(sp.get("occ"))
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
    if (!ruleId || !occ || allDayTo === null) return
    const day0 = new Date(dayOf(occ) + "T09:00:00")
    const changes = allDayTo
      ? { all_day: true }
      : {
          all_day: false,
          start_at: asInstant(day0.toISOString()) ?? undefined,
          end_at: asInstant(new Date(day0.getTime() + 3600_000).toISOString()) ?? undefined,
        }
    setAllDayTo(null)
    const result = await edit.mutateAsync({ scope, rule_id: ruleId, occurrence_at: occ, changes })
    void qc.invalidateQueries()
    // Its slot has moved (an all-day occurrence starts at midnight), so follow
    // it: to the row if this one became one, else to the slot as it now is.
    if (result.moment_id) navigate(`/calendar/${result.moment_id}`, { replace: true })
    else
      navigate(
        `/calendar/slot/${result.rule_id ?? ruleId}?occ=${encodeURIComponent(result.occurrence_at)}`,
        { replace: true },
      )
  }

  const content =
    isLoading && !slot ? (
      <EmptyState>Loading…</EmptyState>
    ) : !slot ? (
      <EmptyState>That occurrence is no longer on the calendar.</EmptyState>
    ) : (
      <OccasionSummary
        title={slot.title ?? null}
        start={slot.start_at}
        end={slot.end_at ?? null}
        allDay={slot.all_day}
        ruleId={ruleId ?? null}
        momentId={null}
        page={occurrenceHref({ rule_id: ruleId, occurrence_at: occ })}
        extra={
          <label className="ml-auto inline-flex items-center gap-2 text-sm text-slate-600">
            <input
              type="checkbox"
              checked={slot.all_day}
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
