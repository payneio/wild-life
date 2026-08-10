import { History } from "lucide-react"
import { useRebuildVisits } from "@/services/api/hooks"

/**
 * Replay the ping log against this fence — S31.
 *
 * "Promote it to a real location once, after which everything past and future
 * refers to it." Future came free; past needs the pings re-read, because a visit
 * is a fold over them and the fold has already run without this fence in it.
 *
 * The result is stated rather than implied. A rebuild that silently found zero
 * looks identical to one that failed, and the honest zero — a fence with no
 * pings anywhere near it — is a real answer that saves you drawing it again.
 */
export function RebuildVisits({ id }: { id: string }) {
  const rebuild = useRebuildVisits()
  const result = rebuild.data

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        disabled={rebuild.isPending}
        onClick={() => rebuild.mutate(id)}
        className="flex items-center gap-1.5 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200 disabled:opacity-40"
      >
        <History size={12} />
        {rebuild.isPending ? "Replaying…" : "Rebuild visit history"}
      </button>
      {result && (
        <span className="text-xs text-slate-400">
          {result.detail
            ? result.detail
            : result.visits === 0
              ? "No pings fall inside this fence."
              : `${result.visits} visit${result.visits === 1 ? "" : "s"} derived.`}
        </span>
      )}
      {rebuild.isError && (
        <span className="text-xs text-red-600">Rebuild failed.</span>
      )}
    </div>
  )
}
