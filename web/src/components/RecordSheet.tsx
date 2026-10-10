import { useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { Sheet } from "@/components/Sheet"
import { Button, Input, Textarea } from "@/components/ui/primitives"
import { PanelSitting } from "@/entities/metricGroup/Extras"
import { instantToLocalInput, localInputToInstant, nowInstant } from "@/lib/date"
import { showActionToast } from "@/lib/toast"
import { metricEntries, metricGroups, metrics } from "@/services/api/hooks"
import type { Metric, MetricGroup } from "@/services/api/types"

/**
 * Record a reading, wherever you started: one metric's value, or a panel's
 * sitting when the reading comes from one.
 *
 * Today's measurement steps and an outcome's measures both open this, and the
 * panel's own page records through the same form, so a reading is one act
 * however it is reached — which is what lets a step be met by the reading
 * rather than by a tick beside it (`api/docs/domain.md` → Rule).
 */
export function RecordSheet({
  open,
  onClose,
  metricId,
  panelId,
  needs,
}: {
  open: boolean
  onClose: () => void
  /** One measure to record. With a panel too, this is the default and the
   *  panel is offered — one rating need not open the whole check-in. */
  metricId?: string | null
  /** The sitting this measure is read in, if any (a measurement step's). */
  panelId?: string | null
  /** The band an outcome asks for, said back after a single reading. */
  needs?: string
}) {
  // A measure is recorded on its own unless you ask for its sitting: "energy
  // 6 today" is a reading in its own right, and sending it to twelve
  // questions was the wrong default (2026-10-09). A panel with no single
  // measure named — Today's check-in step — is the sitting.
  const [whole, setWhole] = useState(false)
  const sitting = !!panelId && (!metricId || whole)
  const panel = metricGroups.useGet(panelId ?? undefined).data as MetricGroup | undefined
  const metric = metrics.useGet(metricId ?? undefined).data as Metric | undefined
  const close = () => {
    setWhole(false)
    onClose()
  }
  const title = sitting && panel ? panel.name : metric ? `Record ${metric.name}` : "Record"
  return (
    <Sheet open={open} title={title} onClose={close}>
      {sitting && panel ? (
        <>
          <PanelSitting group={panel} onDone={close} />
          {metricId && (
            <button
              type="button"
              className="text-xs text-indigo-700 hover:underline"
              onClick={() => setWhole(false)}
            >
              Just {metric?.name ?? "this measure"}
            </button>
          )}
        </>
      ) : metric ? (
        <>
          <MetricReading metric={metric} needs={needs} onDone={close} />
          {panel && (
            <button
              type="button"
              className="text-xs text-indigo-700 hover:underline"
              onClick={() => setWhole(true)}
            >
              Record the whole {panel.name} instead
            </button>
          )}
        </>
      ) : null}
    </Sheet>
  )
}

/** A reading, now unless you say otherwise, with a word about it if you like. */
function MetricReading({
  metric,
  needs,
  onDone,
}: {
  metric: Metric
  needs?: string
  onDone: () => void
}) {
  const create = metricEntries.useCreate()
  const remove = metricEntries.useRemove()
  const qc = useQueryClient()
  const [value, setValue] = useState("")
  const [when, setWhen] = useState(instantToLocalInput(nowInstant()))
  const [note, setNote] = useState("")
  const save = () => {
    const n = Number(value)
    if (value.trim() === "" || Number.isNaN(n)) return
    create.mutate(
      {
        metric_id: metric.id,
        value: n,
        recorded_at: localInputToInstant(when) ?? nowInstant(),
        context: note.trim() || null,
      },
      {
        onSuccess: (entry) => {
          setValue("")
          setNote("")
          onDone()
          // What reads the metric — an outcome's verdict, Today's step — is
          // refreshed now rather than on the stream: a 1 where a 2 was left
          // "out of range" saying "out of range", and the page looked as if
          // nothing had happened.
          for (const key of ["outcomes", "regimen", "routines"])
            void qc.invalidateQueries({ queryKey: [key] })
          showActionToast(`Recorded ${n}${needs ? ` — needs ${needs}` : ""}`, {
            label: "Undo",
            onClick: () => remove.mutate(entry.id),
          })
        },
      },
    )
  }
  return (
    <>
      {metric.scale && <p className="text-xs text-slate-500">{metric.scale}</p>}
      <div className="flex items-center gap-2">
        <Input
          type="number"
          inputMode="decimal"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && save()}
          placeholder="Value"
          className="w-32"
        />
        {metric.unit && <span className="text-sm text-slate-500">{metric.unit}</span>}
      </div>
      <Input
        type="datetime-local"
        value={when}
        max={instantToLocalInput(nowInstant())}
        onChange={(e) => setWhen(e.target.value)}
      />
      <Textarea
        value={note}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Note (optional)"
        rows={2}
      />
      <Button disabled={create.isPending || value.trim() === ""} onClick={save}>
        Record
      </Button>
    </>
  )
}
