import type { MouseEvent } from "react"
import { Forward } from "lucide-react"
import { RefName } from "@/components/cells"
import { cn } from "@/lib/utils"
import { useDeputy, useOffer, useVia } from "@/services/api/deputy"
import { useSelfPersonId } from "@/services/api/identity"
import { usePeopleLookup } from "@/services/api/lookups"
import type { Task } from "@/services/api/types"

type Held = Pick<Task, "id" | "responsible_id"> & { asked_of?: string | null }

/**
 * "with cos · via coder" — who answers to you for this, and who is doing it.
 *
 * Nothing when it is yours. The first name is the task's own `responsible_id`;
 * the second is read from docket and absent without it (`useVia`).
 */
export function HeldBy({ task, className }: { task: Held; className?: string }) {
  const self = useSelfPersonId()
  const via = useVia()(task)
  if (self === undefined || !task.responsible_id) return null
  if (task.responsible_id === self) {
    // Asked and not yet answered: the hand-off you just made, said where you
    // made it, so you need not open the task to see it took.
    return task.asked_of ? (
      <span className={cn("text-xs text-slate-400", className)}>
        asked <RefName kind="people" id={task.asked_of} />
      </span>
    ) : null
  }
  return (
    <span className={cn("text-xs text-slate-500", className)}>
      with <RefName kind="people" id={task.responsible_id} />
      {via && (
        <>
          {" · via "}
          <RefName kind="people" id={via} />
        </>
      )}
    </span>
  )
}

/**
 * Hand it to your deputy in one gesture (S58): an offer from you, which the
 * deputy accepts in docket and so comes to answer to you for it.
 *
 * Offered only where it means something: the task is open, the deputy is not
 * already holding it, and has not already been asked.
 */
export function GiveToDeputy({
  task,
  compact = false,
}: {
  task: Pick<Task, "id" | "responsible_id" | "asked_of" | "ending">
  compact?: boolean
}) {
  const deputy = useDeputy()
  const offer = useOffer()
  const { nameOf } = usePeopleLookup()
  if (
    !deputy ||
    task.ending != null ||
    task.responsible_id === deputy ||
    task.asked_of === deputy
  )
    return null
  const give = (e: MouseEvent) => {
    e.stopPropagation()
    offer.mutate({ taskId: task.id, personId: deputy })
  }
  if (compact)
    return (
      <button
        type="button"
        onClick={give}
        disabled={offer.isPending}
        aria-label={`Give to ${nameOf(deputy)}`}
        title={`Give to ${nameOf(deputy)}`}
        className="shrink-0 rounded p-1 text-slate-300 transition hover:bg-slate-100 hover:text-indigo-600 disabled:opacity-40 opacity-100 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover:opacity-100"
      >
        <Forward size={14} />
      </button>
    )
  return (
    <button
      type="button"
      onClick={give}
      disabled={offer.isPending}
      className="flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 transition hover:bg-indigo-100 disabled:opacity-40"
    >
      <Forward size={12} />
      Give to {nameOf(deputy)}
    </button>
  )
}
