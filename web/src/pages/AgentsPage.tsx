import { useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Bot, RotateCcw } from "lucide-react"
import { Card } from "@/components/ui/primitives"
import { RefName, StatusBadge } from "@/components/cells"
import { conversationOf, type Conversation } from "@/lib/assignment"
import { apiClient } from "@/services/api/client"
import { useAdminTokens, useDeputy } from "@/services/api/deputy"
import { tasks, useTaskAct } from "@/services/api/hooks"
import type { Task } from "@/services/api/types"

type DocketEntry = {
  id: string
  requester: string
  terms: string | null
  subject_label: string | null
  quiet_for_seconds: number | null
}

type Inbox = { configured: boolean; reachable: boolean; entries: DocketEntry[] }

type Row = { task: Task; conv: Conversation | null }

/**
 * What each agent is holding and what it has been asked, read off the tasks.
 *
 * Who holds a task is `responsible_id`, and who has been asked is `asked_of`;
 * every move writes both, whether it was made here or in docket and followed
 * back (`api/src/wild_life/assignment.py`). So this page reads the same with
 * docket or without it. It used to filter on `responsible_id` while moves made
 * in docket never reached the task, and every agent read as idle while
 * working (2026-12-03).
 *
 * The one docket-only read is what an agent has asked *you* about something
 * that is not a task here — that conversation has no home but the register.
 *
 * Your deputy's card also says what it closed on your behalf (S59). That
 * readout lives here rather than on Today or in the deputy's own app: it is a
 * review of one actor's acts, made from the record those acts wrote — each
 * completion stamped with the credential that made it — and the reopen it
 * offers is an act on your task, which only this system can take.
 */
export function AgentsPage() {
  const { data: tokens } = useAdminTokens()
  const deputy = useDeputy()
  const { data: open } = tasks.useList({ status_filter: "open" })
  const { data: inbox } = useQuery<Inbox>({
    queryKey: ["docket-inbox"],
    queryFn: () => apiClient.get<Inbox>("/docket/inbox"),
  })

  const agentIds = useMemo(() => {
    const ids = new Set<string>()
    for (const t of tokens ?? [])
      if (t.role !== "full" && t.person_id && !t.revoked_at) ids.add(t.person_id)
    return ids
  }, [tokens])

  if (agentIds.size === 0) {
    return (
      <div className="p-6 text-sm text-slate-500">
        No worker credentials yet. Mint one from a person's detail page to enrol an
        agent.
      </div>
    )
  }

  const rows: Row[] = (open ?? []).map((task) => ({ task, conv: conversationOf(task) }))
  // Most recently moved first: what is happening now before what went quiet.
  const byRecent = (a: Row, b: Row) =>
    (a.conv?.quietFor ?? Infinity) - (b.conv?.quietFor ?? Infinity)

  const byAgent = [...agentIds].map((pid) => {
    const holding = rows.filter((r) => r.task.responsible_id === pid).sort(byRecent)
    const asked = rows.filter((r) => r.task.asked_of === pid).sort(byRecent)
    const raised = (inbox?.entries ?? []).filter(
      (e) => e.requester === `wild-life:person:${pid}`,
    )
    return { pid, holding, asked, raised }
  })
  // Agents with something in hand first.
  byAgent.sort(
    (a, b) => b.holding.length + b.asked.length - (a.holding.length + a.asked.length),
  )

  const totalHeld = byAgent.reduce((n, a) => n + a.holding.length, 0)
  const toCheck = byAgent.reduce(
    (n, a) => n + a.holding.filter((r) => r.conv?.state === "delivered").length,
    0,
  )

  return (
    <div className="mx-auto max-w-4xl space-y-4 p-4">
      <div className="flex items-center gap-2">
        <Bot size={18} className="text-slate-500" />
        <h1 className="text-lg font-semibold text-slate-900">Agents</h1>
        <span className="text-sm text-slate-400">
          {agentIds.size} agents · {totalHeld} held
          {toCheck > 0 && ` · ${toCheck} delivered, awaiting your check`}
        </span>
      </div>
      {inbox?.configured && !inbox.reachable && (
        <p className="text-xs text-amber-600">
          Can’t reach docket — what agents have asked you outside a task is unknown,
          not nothing. Who holds each task is still current.
        </p>
      )}

      {byAgent.map(({ pid, holding, asked, raised }) => (
        <Card key={pid} className="space-y-3 p-4">
          <div className="flex items-center justify-between">
            <div className="font-medium text-slate-900">
              <RefName kind="people" id={pid} />
            </div>
            <span className="text-xs text-slate-400">
              {holding.length} held · {asked.length} offered
              {raised.length > 0 && ` · ${raised.length} asking you`}
            </span>
          </div>

          {pid === deputy && <ClosedForYou deputy={pid} />}

          {holding.length + asked.length === 0 ? (
            <p className="text-xs text-slate-400">Holding nothing; nothing offered.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {holding.map((r) => (
                <TaskLine key={r.task.id} row={r} />
              ))}
              {asked.map((r) => (
                <TaskLine key={r.task.id} row={r} offered />
              ))}
            </ul>
          )}

          {raised.length > 0 && (
            <div className="rounded-md bg-amber-50 p-2">
              <div className="mb-1 text-xs font-medium text-amber-800">
                Waiting on an answer from you:
              </div>
              <ul className="space-y-1">
                {raised.map((r) => (
                  <li key={r.id} className="flex items-center gap-2 text-xs">
                    <span className="min-w-0 flex-1 truncate text-amber-900">
                      {r.terms || r.subject_label}
                    </span>
                    <span className="text-amber-600">
                      quiet {ago(r.quiet_for_seconds)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </Card>
      ))}
    </div>
  )
}

/** Most recent first; a week is what a morning's review looks back over. */
const CLOSED_WINDOW_MS = 7 * 86_400_000

/**
 * What the deputy finished on your behalf, apart from what you finished: each
 * beside the *done when* it was checked against, and reopenable in one act
 * (S59). Reopening takes the completion back, its resolution with it.
 */
function ClosedForYou({ deputy }: { deputy: string }) {
  // Read once on mount: "this week" does not need to tick while you look.
  const [now] = useState(Date.now)
  const { data } = tasks.useList({ status_filter: "closed", ended_by_person_id: deputy })
  const act = useTaskAct()
  const recent = (data ?? [])
    .filter((t) => t.ended_at && now - Date.parse(t.ended_at) < CLOSED_WINDOW_MS)
    .sort((a, b) => Date.parse(b.ended_at ?? "") - Date.parse(a.ended_at ?? ""))
  if (recent.length === 0) return null
  return (
    <div className="rounded-md bg-emerald-50/60 p-2">
      <div className="mb-1 text-xs font-medium text-emerald-800">
        Closed for you this week — {recent.length}
      </div>
      <ul className="divide-y divide-emerald-100">
        {recent.map((t) => (
          <li key={t.id} className="flex items-start gap-2 py-1.5 text-sm">
            <div className="min-w-0 flex-1">
              <Link
                to={`/tasks/${t.id}`}
                className="block truncate text-slate-700 hover:text-indigo-600"
              >
                {t.title}
              </Link>
              <p className="line-clamp-2 whitespace-pre-line text-xs text-slate-500">
                <span className="text-slate-400">done when: </span>
                {t.done_when}
              </p>
            </div>
            <span className="shrink-0 pt-0.5 text-xs text-slate-400">
              {ago(t.ended_at ? (now - Date.parse(t.ended_at)) / 1000 : null)}
            </span>
            <button
              type="button"
              disabled={act.isPending}
              onClick={() => act.mutate({ act: "reopen", id: t.id })}
              className="flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-xs text-slate-500 ring-1 ring-slate-200 hover:bg-white disabled:opacity-40"
            >
              <RotateCcw size={11} />
              Reopen
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

const LABEL: Record<string, string> = {
  offered: "offered — no answer yet",
  countered: "countered — your move",
  accepted: "accepted",
  delivered: "delivered — check it",
}

function TaskLine({ row, offered = false }: { row: Row; offered?: boolean }) {
  const { task, conv } = row
  const state = offered ? (conv?.state === "countered" ? "countered" : "offered") : conv?.state
  const tone =
    state === "delivered" || state === "countered"
      ? "text-amber-700"
      : state === "offered"
        ? "text-slate-500"
        : "text-emerald-700"
  return (
    <li className="flex items-center gap-2 py-1.5 text-sm">
      <Link
        to={`/tasks/${task.id}`}
        className="min-w-0 flex-1 truncate text-slate-700 hover:text-indigo-600"
      >
        {task.title}
      </Link>
      {/* Held with no move recorded: assigned directly, not through an offer. */}
      <span className={`shrink-0 text-xs ${tone}`}>
        {state ? (LABEL[state] ?? state) : "held"}
      </span>
      {conv?.quietFor != null && (
        <span className="w-14 shrink-0 text-right text-xs text-slate-400">
          {ago(conv.quietFor)}
        </span>
      )}
      <StatusBadge status={task.status} />
    </li>
  )
}

function ago(seconds: number | null): string {
  if (seconds == null) return "—"
  if (seconds < 3600) return `${Math.max(1, Math.floor(seconds / 60))}m`
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)}h`
  return `${Math.floor(seconds / 86_400)}d`
}
