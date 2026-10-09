import { useState } from "react"
import { Plus } from "lucide-react"
import { RelatedPanel } from "@/components/graph/RelatedPanel"
import { StandingBadge } from "@/components/StandingBadge"
import { useRoutineStanding, type RoutineStanding } from "@/services/api/standing"
import { REGISTRY_BY_TYPE, type EntityDef, type RelationSpec } from "@/services/api/registry"
import { StatusBadge } from "@/components/cells"
import { protocolState } from "@/lib/protocol"
import type { Entity, EntityType, Protocol } from "@/services/api/types"

/**
 * What a scope holds besides its work: routines, protocols, medications,
 * metrics, panels, and an area's efforts. In view, because they are what the
 * scope is *about* — not properties to be fetched from a panel.
 *
 * A list with nothing in it is not drawn; it is offered as "+ Routine" in one
 * line beneath, which reveals the list with its picker open. Outcomes are not
 * here: they sit under the purpose (`OutcomesHere`). A list the scope must
 * declare it deals with (`hideWhenEmpty`, medications on a clinical effort) is
 * offered only once it does (`involves`).
 */
export function ScopeContents({
  def,
  entity,
  type,
}: {
  def: EntityDef
  entity: Entity
  type: "area" | "effort"
}) {
  const [revealed, setRevealed] = useState<Set<string>>(new Set())
  const standing = useRoutineStanding(type, entity.id).data ?? []
  const involves = ((entity as unknown as { involves?: string[] }).involves ?? []) as string[]
  const specs = (def.relations ?? []).filter((s) => s.type !== "outcome")
  const reveal = (label: string) => setRevealed((prev) => new Set(prev).add(label))

  return (
    <div className="space-y-4">
      {specs.map((spec, i) => {
        const targetDef = REGISTRY_BY_TYPE[spec.type]
        if (!targetDef) return null
        return (
          <RelatedPanel
            key={`${spec.label}:${i}`}
            parent={entity}
            parentType={type as EntityType}
            spec={spec}
            targetDef={targetDef}
            hideEmpty
            startAdding={revealed.has(spec.label)}
            rowExtra={extraFor(spec.type, standing)}
          />
        )
      })}
      <div className="flex flex-wrap gap-1.5">
        {specs.map((spec, i) =>
          REGISTRY_BY_TYPE[spec.type] &&
          !revealed.has(spec.label) &&
          (!("hideWhenEmpty" in spec && spec.hideWhenEmpty) || involves.includes(spec.type)) ? (
            <AddChip
              key={`${spec.label}:${i}`}
              spec={spec}
              parent={entity}
              type={type}
              onAdd={() => reveal(spec.label)}
            />
          ) : null,
        )}
      </div>
    </div>
  )
}

/** "+ Routine", offered only while that list is empty. */
function AddChip({
  spec,
  parent,
  type,
  onAdd,
}: {
  spec: RelationSpec
  parent: Entity
  type: "area" | "effort"
  onAdd: () => void
}) {
  const targetDef = REGISTRY_BY_TYPE[spec.type]!
  const params =
    spec.mode === "fk-children"
      ? { [spec.fkField]: parent.id }
      : { entity_type: type, entity_id: parent.id }
  const listed = targetDef.crud.useList(params)
  if (listed.isLoading || (listed.data ?? []).length > 0) return null
  return (
    <button
      type="button"
      onClick={onAdd}
      className="inline-flex items-center gap-1 rounded-full border border-dashed border-slate-200 px-2.5 py-1 text-xs text-slate-500 hover:border-slate-300 hover:text-slate-700"
    >
      <Plus size={12} /> {targetDef.label}
    </button>
  )
}

/** The standing a row of this type speaks for, if any. */
function extraFor(type: EntityType, standing: RoutineStanding[]) {
  const key =
    type === "routine"
      ? "routine_id"
      : type === "protocol"
        ? "protocol_id"
        : type === "medication"
          ? "medication_id"
          : null
  if (!key) return undefined
  const ExtraForRow = (row: Entity) =>
    type === "protocol" && protocolState(row as Protocol) !== "active" ? (
      // A course ended, paused, ahead or run out says so; its practices'
      // standing is a question only while it runs.
      <StatusBadge status={protocolState(row as Protocol)} />
    ) : (
      <StandingBadge steps={standing.filter((s) => s[key] === row.id)} />
    )
  return ExtraForRow
}
