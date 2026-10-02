import { useCallback } from "react"
import { REGISTRY_BY_TYPE } from "@/services/api/registry"
import { useEntityResolver, useEntityRow } from "@/services/api/mentions"
import { subjectOf, type Theme } from "@/lib/moments"
import type { EntityType, Moment } from "@/services/api/types"

/**
 * Resolve a moment to the standing thing it belongs to: the outermost effort
 * above its subject, or its area when no effort is (see `lib/moments` → Theme).
 *
 * Walks the subject's declared ancestry, because almost no moment names a
 * standing concern itself. Nothing here is fetched: the mention resolver
 * already holds every list, so this is a lookup over data the page has, and the
 * chain is the `parent` each object declares rather than anything this module
 * knows about the domain.
 *
 * Bounded at sixteen hops — the same cap as the breadcrumb. A cycle in declared
 * ancestry would otherwise hang the render.
 */
export function useThemeOf(): (m: Moment) => Theme | undefined {
  const rowOf = useEntityRow()
  const resolve = useEntityResolver()

  return useCallback(
    (moment: Moment) => {
      const subject = subjectOf(moment)
      if (!subject) return undefined
      let type: EntityType = subject.entity_type
      let id: string = subject.entity_id
      let outermost: { type: EntityType; id: string } | undefined

      const themeOf = (ref: { type: EntityType; id: string }): Theme | undefined => {
        const label = resolve(ref.type, ref.id)
        return label ? { ...ref, label } : undefined
      }

      for (let hop = 0; hop < 16; hop++) {
        if (type === "area") return themeOf(outermost ?? { type, id })
        if (type === "effort") outermost = { type, id }
        const def = REGISTRY_BY_TYPE[type]
        const row = rowOf(type, id)
        const up = def?.parent && row ? def.parent(row) : undefined
        if (!up) break
        type = up.type
        id = up.id
      }
      return outermost ? themeOf(outermost) : undefined
    },
    [rowOf, resolve],
  )
}
