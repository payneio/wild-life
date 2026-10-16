import { useEffect } from "react"
import { useNavigate, useParams } from "react-router-dom"
import { ChevronLeft } from "lucide-react"
import { EmptyState } from "@/components/ui/primitives"
import { useGoBack } from "@/lib/goBack"
import { recordVisit } from "@/lib/recentRecords"
import { REGISTRY } from "@/services/api/registry"
import type { Entity } from "@/services/api/types"

/**
 * Full-page ("workbench") frame for a single record. The item gets the whole
 * screen to work in — the same `detail` layout as the pane/modal, just framed
 * standalone. Used for entities you go *into* to do work (Tasks, Projects, …)
 * rather than peek at beside a list.
 */
export function RecordPage({
  entityKey,
  backTo,
  backLabel,
  backByHistory = false,
}: {
  entityKey: string
  backTo: string
  backLabel: string
  /** Back returns where you came from, and `backTo` only on a cold open — for
   *  a record reached from many places rather than from one list. */
  backByHistory?: boolean
}) {
  const { id } = useParams()
  const navigate = useNavigate()
  const def = REGISTRY[entityKey]
  const { data, isLoading, isError } = def.crud.useGet(id)
  const goBack = useGoBack(backTo)
  const close = backByHistory ? goBack : () => navigate(backTo)

  // Every full-page record is a place you have been, which is the second band of
  // the ⌘K launcher. Recorded here rather than at each call site because this is
  // the one frame every registered object opens in — a per-page call is a call a
  // new object silently forgets to make.
  // `def.entityType`, not `entityKey`: the registry key is a camelCase handle
  // (`metricGroup`) and the type is the API's own name (`metric_group`), which
  // is what `routeFor` reads to turn the entry back into a link.
  const type = def.entityType
  const title = data ? def.title(data as Entity) : undefined
  useEffect(() => {
    if (type && id && title) recordVisit(type, id, title)
  }, [type, id, title])

  return (
    // A reading column for a single-column record; the full width for one with
    // a properties panel beside its work, which is what that frame is for.
    <div className="mx-auto max-w-3xl space-y-4 has-[[data-record-wide]]:max-w-7xl">
      <button
        onClick={close}
        className="inline-flex items-center gap-1 text-sm text-slate-500 transition hover:text-slate-800"
      >
        <ChevronLeft size={16} /> {backLabel}
      </button>
      {isLoading ? (
        <EmptyState>Loading…</EmptyState>
      ) : isError || !data ? (
        <EmptyState>Not found.</EmptyState>
      ) : (
        // The detail closes itself only once its record is gone, and then the
        // list the Back button names is not where you were: a task deleted
        // from its effort's page belongs back on that page.
        <def.detail entity={data as Entity} onClose={goBack} />
      )}
    </div>
  )
}
