import { useEffect, useMemo, useRef, useState } from "react"
import { useLocation, useNavigate } from "react-router-dom"
import { Search } from "lucide-react"
import { Highlight } from "@/components/Highlight"
import { agoLabel, type Instant } from "@/lib/date"
import { readRecents } from "@/lib/recentRecords"
import { efforts, useSearch } from "@/services/api/hooks"
import { phaseOf } from "@/services/api/lifecycle"
import { routeFor, typeLabel } from "@/services/api/mentions"
import type { Effort, EntityType } from "@/services/api/types"

/**
 * ⌘K — the launcher.
 *
 * It exists because two questions were sharing one page and losing. "Take me to
 * a thing I can name" is a lookup and wants no page at all; "what could I start
 * this morning" is a browse and wants about ten ranked lines. The Projects index
 * is the Area → Program → Project hierarchy and is the right shape for neither:
 * with 20 open projects across 20 programs it rendered 20 headings ordered by
 * area *name*, 13 of which held nothing but a create box.
 *
 * So the lookup moves here, and the browse rides along as the zero-query state —
 * which is the part a palette usually cannot do. Opening on your live work makes
 * the answer to the morning question the thing that is already on screen before
 * you type, reachable from wherever you are rather than by navigating to a list
 * and scanning it.
 *
 * Two bands, because they are two different claims and they drift apart:
 * **live work** is what happened (an effort with an available next action,
 * ordered by the day work last happened in it) and **recent** is where you have
 * been. Visiting is not working — an effort you read and closed ranks in the
 * second and not the first.
 */

interface Row {
  key: string
  type: EntityType
  id: string
  label: string
  /** The second line — a next action, or a snippet. */
  detail?: string
  /** The right-hand annotation — "2d", or the type. */
  meta?: string
}

/** How many of each band, chosen so both fit above the fold without scrolling. */
const LIVE_LIMIT = 6
const RECENT_LIMIT = 6
/**
 * Below this the server is not asked. The local bands filter from the first
 * keystroke, so "wi" already narrows to the three Wild efforts with no request
 * at all; the endpoint's substring scan over every entity is only worth a round
 * trip once the query is specific enough to rank.
 */
const SERVER_QUERY_MIN = 3

/** The phase an effort can be picked up in. Someday, waiting and finished
 *  efforts are not, and neither is one paused today, itself or above — the
 *  same line the API draws when it prunes a parent's reading (`models.core` →
 *  `_NOT_LIVE`, `effort_subtree`), so the two surfaces cannot disagree about
 *  what "somewhere you could pick work up" means. */
const LIVE_PHASES = new Set(["active"])

function useLiveWork(): { rows: Row[]; loading: boolean } {
  const { data, isLoading } = efforts.useList()
  const rows = useMemo(() => {
    const all = (data ?? []) as Effort[]
    const byId = new Map(all.map((e) => [e.id, e]))
    const paused = (e: Effort | undefined): boolean => {
      for (let at = e, hops = 0; at && hops < 50; at = byId.get(at.parent_id ?? ""), hops++)
        if (at.paused_since) return true
      return false
    }
    const offerable = all.filter(
      (e) =>
        LIVE_PHASES.has(phaseOf("effort", e.status) ?? "") && e.next_action_task_id && !paused(e),
    )
    // A parent's next action is often its child's task, read up the tree. The
    // same task offered twice is one choice shown as two, so the effort it
    // actually lives in is the one offered — that is where you will work it.
    // Compared by task, not title: two efforts can each have a "Weekly update".
    const taskOf = new Map(offerable.map((e) => [e.id, e.next_action_task_id]))
    const suppressed = new Set(
      offerable
        .filter((e) => e.parent_id && taskOf.get(e.parent_id) === e.next_action_task_id)
        .map((e) => e.parent_id as string),
    )
    // The offered child ranks by when work last happened in it *or* in any
    // ancestor it stands in for. A parent's activity is what made it live —
    // writing on CSTF this morning is work in CSTF — and ranking the stand-in
    // by its own older date would sink the work you are actually in.
    const lastAt = (e: Effort): string => {
      let at = e.last_activity_at ?? ""
      let parent = e.parent_id ? byId.get(e.parent_id) : undefined
      while (parent && suppressed.has(parent.id)) {
        if ((parent.last_activity_at ?? "") > at) at = parent.last_activity_at ?? ""
        parent = parent.parent_id ? byId.get(parent.parent_id) : undefined
      }
      return at
    }
    return offerable
      .filter((e) => !suppressed.has(e.id))
      // An effort with nothing you could start is not work you can pick up, so
      // it is not offered here. That it is *stalled* is a different finding and
      // the Efforts page and review dashboard are where it is reported.
      .map((e) => ({ e, at: lastAt(e) }))
      // By the instant, not the day: every effort touched today ties on the day.
      .sort((a, b) => b.at.localeCompare(a.at))
      .slice(0, LIVE_LIMIT)
      .map(({ e, at }) => ({
        key: `effort:${e.id}`,
        type: "effort" as EntityType,
        id: e.id,
        label: e.name,
        detail: e.next_action ?? undefined,
        meta: at ? agoLabel(at as Instant) : undefined,
      }))
  }, [data])
  return { rows, loading: isLoading }
}

export function CommandPalette({ onClose }: { onClose: () => void }) {
  const [q, setQ] = useState("")
  const [active, setActive] = useState(0)
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const inputRef = useRef<HTMLInputElement>(null)
  const query = q.trim()

  const { rows: live, loading: liveLoading } = useLiveWork()
  const recents = useMemo(
    () =>
      readRecents()
        .map((r) => ({
          key: `${r.type}:${r.id}`,
          type: r.type,
          id: r.id,
          label: r.label,
          meta: typeLabel(r.type),
        }))
        // Not the record you are looking at: offering the page you are already
        // on as the first thing to jump to costs a row and answers nothing.
        .filter((r) => routeFor(r.type, r.id) !== pathname),
    [pathname],
  )

  // `useSearch` gates on the same three characters, so this is one condition
  // expressed twice rather than two that can drift.
  const { data: hits, isFetching } = useSearch(query)

  const sections = useMemo(() => {
    const ql = query.toLowerCase()
    const match = (rows: Row[]) =>
      ql ? rows.filter((r) => r.label.toLowerCase().includes(ql)) : rows

    const liveRows = match(live)
    const recentRows = match(recents).slice(0, RECENT_LIMIT)
    const seen = new Set([...liveRows, ...recentRows].map((r) => r.key))
    const searchRows: Row[] =
      query.length >= SERVER_QUERY_MIN
        ? (hits ?? [])
            .map((h) => ({
              key: `${h.type}:${h.id}`,
              type: h.type as EntityType,
              id: h.id,
              label: h.label,
              detail: h.snippet ?? undefined,
              meta: typeLabel(h.type as EntityType),
            }))
            .filter((r) => !seen.has(r.key) && routeFor(r.type, r.id))
            .slice(0, 12)
        : []

    return [
      { title: "live work", rows: liveRows },
      { title: "recent", rows: recentRows },
      { title: "everything", rows: searchRows },
    ].filter((s) => s.rows.length > 0)
  }, [live, recents, hits, query])

  const flat = useMemo(() => sections.flatMap((s) => s.rows), [sections])

  useEffect(() => inputRef.current?.focus(), [])

  // Clamped rather than reset from an effect: the bands shrink as you type,
  // so the stored index can outrun the list between renders and highlight
  // nothing while Enter still fires on it.
  const activeIndex = Math.min(active, Math.max(0, flat.length - 1))

  function go(row: Row) {
    const to = routeFor(row.type, row.id)
    if (!to) return
    onClose()
    navigate(to)
  }

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") {
      e.preventDefault()
      setActive((a) => Math.min(a + 1, flat.length - 1))
    } else if (e.key === "ArrowUp") {
      e.preventDefault()
      setActive((a) => Math.max(a - 1, 0))
    } else if (e.key === "Enter") {
      e.preventDefault()
      const row = flat[activeIndex]
      if (row) go(row)
    } else if (e.key === "Escape") {
      e.preventDefault()
      onClose()
    }
  }

  let index = -1

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-slate-950/50 p-4 pt-[12vh] backdrop-blur-sm motion-safe:animate-[fadeIn_120ms_ease-out]"
      onClick={onClose}
    >
      <div
        className="w-full max-w-xl overflow-hidden rounded-2xl border border-slate-200/80 bg-surface shadow-floating motion-safe:animate-[popIn_140ms_ease-out]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 border-b border-slate-100 px-4 py-3">
          <Search size={16} className="shrink-0 text-slate-400" />
          <input
            ref={inputRef}
            className="w-full bg-transparent text-sm outline-none placeholder:text-slate-400"
            placeholder="Go to anything — or pick up where you left off"
            value={q}
            onChange={(e) => {
              setQ(e.target.value)
              setActive(0)
            }}
            onKeyDown={onKey}
          />
          {isFetching && <span className="shrink-0 text-xs text-slate-400">…</span>}
        </div>

        <div className="max-h-[60vh] overflow-y-auto py-1">
          {flat.length === 0 ? (
            <p className="px-4 py-6 text-center text-sm text-slate-400">
              {query
                ? "No matches."
                : liveLoading
                  ? "Loading…"
                  : "Nothing to pick up — no open effort has an available next action."}
            </p>
          ) : (
            sections.map((section) => (
              <div key={section.title}>
                <div className="px-4 pt-2 pb-1 text-[11px] font-medium tracking-wide text-slate-400 uppercase">
                  {section.title}
                </div>
                {section.rows.map((row) => {
                  index += 1
                  const i = index
                  return (
                    <button
                      key={row.key}
                      type="button"
                      onMouseEnter={() => setActive(i)}
                      onClick={() => go(row)}
                      className={`flex w-full items-baseline gap-3 px-4 py-2 text-left ${
                        i === activeIndex ? "bg-indigo-50" : "hover:bg-slate-50"
                      }`}
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-slate-800">
                          <Highlight text={row.label} q={query} />
                        </span>
                        {row.detail && (
                          <span className="mt-0.5 block truncate text-xs text-slate-500">
                            → {row.detail}
                          </span>
                        )}
                      </span>
                      {row.meta && (
                        <span className="shrink-0 text-xs text-slate-400">{row.meta}</span>
                      )}
                    </button>
                  )
                })}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
