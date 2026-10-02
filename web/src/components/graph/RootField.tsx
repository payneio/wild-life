import { useRef, useState } from "react"
import { ChevronDown, X } from "lucide-react"
import { EntityPicker } from "@/components/graph/EntityPicker"
import { EntityRef } from "@/components/graph/EntityRef"
import { typeLabel, useEntityResolver } from "@/services/api/mentions"
import type { EntityType } from "@/services/api/types"

/**
 * The one object a row is *filed under* — its scalar `entity_type`/`entity_id`
 * pair ("is about", singular), as opposed to anything it merely references.
 * Polymorphic: pick a type, then pick a row, writing both columns at once.
 *
 * Used by the eight objects that carry the pair — commitment, decision,
 * delegation, metric, metric group, outcome, request, resource. It was named
 * `NoteRootField` and documented as being for the note detail; notes have been
 * moments for a while and a moment files itself through `links`, so the name was
 * pointing at the one surface that no longer uses it.
 */
const ROOTABLE_TYPES: EntityType[] = [
  "area",
  "effort",
  "outcome",
  "task",
  "person",
  "review",
  "decision",
  "resource",
  "organization",
  "location",
  "metric",
  "medication",
  "protocol",
  "insurance_plan",
  "allergy",
  "routine",
]

export function RootField({
  entityType,
  entityId,
  onSave,
  required = false,
  types = ROOTABLE_TYPES,
}: {
  entityType: string | null
  entityId: string | null
  onSave: (body: { entity_type: string | null; entity_id: string | null }) => void
  /** The row cannot exist unfiled (an outcome's home is NOT NULL), so there is
   *  no "none" and no Clear to offer. */
  required?: boolean
  /** The types this pair may name, where narrower than everything rootable —
   *  a task's scope is an area or an effort and nothing else. */
  types?: readonly EntityType[]
}) {
  const resolve = useEntityResolver()
  const [open, setOpen] = useState(false)
  // A type chosen but not yet paired with a row. Held here rather than saved,
  // because saving a type with no id wrote `entity_id: null` — which a required
  // root refuses with a 409, so an outcome could never be moved to a different
  // kind of scope from its own page (S16, 2026-10-01). Both columns are written
  // together, once a row is picked.
  const [pendingType, setPendingType] = useState<EntityType | null>(null)
  const btnRef = useRef<HTMLButtonElement>(null)
  const type = pendingType ?? (entityType as EntityType | null) ?? null
  const shownId = pendingType ? null : entityId
  const label = type && entityId ? resolve(type, entityId) : undefined

  return (
    <div className="flex flex-col gap-2 sm:flex-row">
      <select
        value={type ?? ""}
        className="rounded-lg border border-slate-300 bg-surface px-2 py-1.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
        // Switching the type asks for a row; nothing is written until one is
        // picked. Choosing "none" unfiles at once, where unfiled is allowed.
        onChange={(e) => {
          const next = (e.target.value || null) as EntityType | null
          if (!next) {
            setPendingType(null)
            if (!required) onSave({ entity_type: null, entity_id: null })
            return
          }
          setPendingType(next === entityType ? null : next)
          if (next !== entityType) setOpen(true)
        }}
      >
        {(!required || !type) && <option value="">— none</option>}
        {types.map((t) => (
          <option key={t} value={t}>
            {typeLabel(t)}
          </option>
        ))}
      </select>

      {type && (
        <div className="flex flex-1 items-center gap-2">
          {shownId ? (
            <>
              {/* Current value is a real link you can click through to. */}
              <EntityRef type={type} id={shownId} className="min-w-0 flex-1 truncate text-sm text-slate-900">
                {label ?? "…"}
              </EntityRef>
              <button
                ref={btnRef}
                type="button"
                onClick={() => setOpen(true)}
                className="shrink-0 rounded-lg px-2 py-1 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
              >
                Change
              </button>
              {!required && (
                <button
                  type="button"
                  aria-label="Clear"
                  onClick={() => onSave({ entity_type: null, entity_id: null })}
                  className="shrink-0 rounded p-1 text-slate-400 transition hover:text-red-600"
                >
                  <X size={14} />
                </button>
              )}
            </>
          ) : (
            <button
              ref={btnRef}
              type="button"
              onClick={() => setOpen(true)}
              className="flex flex-1 items-center justify-between gap-2 rounded-lg border border-slate-300 bg-surface px-3 py-1.5 text-left text-sm outline-none transition hover:border-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
            >
              <span className="truncate text-slate-400">Pick a {typeLabel(type).toLowerCase()}…</span>
              <ChevronDown size={14} className="shrink-0 text-slate-400" />
            </button>
          )}
          {open && (
            <EntityPicker
              getAnchor={() => btnRef.current}
              type={type}
              // Rooting a record to the finished effort it's about is the
              // ordinary case, not an error.
              intent="reference"
              allowCreate={false}
              onClose={() => setOpen(false)}
              onSelect={(r) => {
                onSave({ entity_type: r.type, entity_id: r.id })
                setPendingType(null)
                setOpen(false)
              }}
            />
          )}
        </div>
      )}
    </div>
  )
}
