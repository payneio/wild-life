import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Check, Hand, HelpCircle, PackageCheck, Undo2, UserPlus } from "lucide-react"
import { EntityCombobox } from "@/components/EntityCombobox"
import { RefName } from "@/components/cells"
import { apiClient } from "@/services/api/client"
import { useSelfPersonId } from "@/services/api/identity"
import type { MentionResult } from "@/services/api/mentions"
import type { Task } from "@/services/api/types"

type Move =
  | "offer" | "counter" | "accept" | "decline"
  | "withdraw" | "deliver" | "settle" | "return" | "redirect"

type Entry = {
  id: string
  state: string
  delegate: string | null
  is_open: boolean
  quiet_for_seconds: number | null
}
type Assignment = { configured: boolean; reachable: boolean; entry: Entry | null }

/**
 * Who is holding this, and the moves that change it — S21.
 *
 * The commitment lives here; the conversation about discharging it lives in
 * docket, and this reads one and writes both through `/tasks/{id}/assignment`.
 * The browser never calls docket directly — one token, no CORS.
 *
 * **Delegation moves Responsible and never Accountable**, so no move here ends
 * the commitment. A decline returns responsibility and leaves the task owed,
 * which is why these are not statuses: a "declined" among a task's statuses
 * would say the opposite.
 *
 * Half of these are the *other* party's moves. You press them to write down what
 * they did, because someone with no account here cannot press anything — so they
 * are labelled "They…" and docket records them as unattested. Pretending you and
 * they are the same hand is the thing S47 is about.
 */
const OURS = "bg-slate-100 text-slate-600 hover:bg-slate-200"
const THEIRS = "bg-white text-slate-500 ring-1 ring-slate-200 hover:bg-slate-50"

// Keyed by the conversation's state. Deliberately a table: the server enforces
// the same transitions, and a UI that improvises them comes to disagree.
const BY_STATE: Record<string, readonly (readonly [string, Move, typeof Check, string])[]> = {
  offered: [
    ["They accepted", "accept", Check, THEIRS],
    ["They countered", "counter", HelpCircle, THEIRS],
    ["They declined", "decline", Hand, THEIRS],
    ["Withdraw", "withdraw", Undo2, OURS],
  ],
  countered: [
    ["Accept their terms", "accept", Check, OURS],
    ["They declined", "decline", Hand, THEIRS],
    ["Withdraw", "withdraw", Undo2, OURS],
  ],
  accepted: [
    ["They delivered", "deliver", PackageCheck, THEIRS],
    ["They declined", "decline", Hand, THEIRS],
    ["Withdraw", "withdraw", Undo2, OURS],
  ],
  delivered: [
    ["Settle", "settle", Check, OURS],
    ["Send it back", "return", Undo2, OURS],
  ],
}

// Where an open conversation stands, said before the moves that change it. The
// moves alone — "They delivered · They declined · Withdraw" — read as a state:
// on 2026-08-22 a task cos had accepted was reported as "declined".
const OPEN: Record<string, readonly [string, string]> = {
  offered: ["offered to", ""],
  countered: ["", "countered"],
  accepted: ["", "accepted"],
  delivered: ["", "delivered"],
}

const PERSON = "wild-life:person:"

const ENDED: Record<string, string> = {
  settled: "settled",
  declined: "they declined — still yours",
  withdrawn: "withdrawn — still yours",
  redirected: "they passed it on",
}

export function AssignmentBar({ task }: { task: Task }) {
  const qc = useQueryClient()
  const [offering, setOffering] = useState(false)
  const [busy, setBusy] = useState(false)

  const { data, isLoading } = useQuery<Assignment>({
    queryKey: ["assignment", task.id],
    queryFn: () => apiClient.get<Assignment>(`/tasks/${task.id}/assignment`),
  })

  const entry = data?.entry ?? null
  // Held means someone *else* is responsible. Responsible is never empty — it
  // is you unless someone took it on — so the test is against you, and until
  // you are known nothing reads as held.
  const self = useSelfPersonId()
  const held = self !== undefined && task.responsible_id !== self ? task.responsible_id : null

  const send = async (event: Move, personId?: string) => {
    setBusy(true)
    try {
      await apiClient.post(`/tasks/${task.id}/assignment`, {
        event,
        person_id: personId ?? null,
      })
      void qc.invalidateQueries()
    } finally {
      setBusy(false)
      setOffering(false)
    }
  }

  // Docket being unreachable must never render as "unoffered". Silence is not a
  // fact, and an empty bar would assert one — S39's rule, applied to a service
  // rather than to a save.
  if (data?.configured && !data.reachable) {
    return (
      <span className="text-xs text-amber-600">
        can’t reach the register — who is holding this is unknown, not nobody
      </span>
    )
  }

  const moves = entry?.is_open ? (BY_STATE[entry.state] ?? []) : []

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {entry?.is_open && (
        <OpenState state={entry.state} delegate={entry.delegate} />
      )}
      {offering ? (
        <EntityCombobox
          intent="reference"
          type="person"
          placeholder="Offer it to…"
          onSelect={(r: MentionResult) => send("offer", r.id)}
          onClose={() => setOffering(false)}
        />
      ) : (
        <>
          <button
            type="button"
            disabled={busy || isLoading}
            onClick={() => setOffering(true)}
            className="flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200 disabled:opacity-40"
          >
            <UserPlus size={12} />
            {held || entry?.is_open ? "Offer to someone else" : "Offer"}
          </button>
          {moves.map(([label, move, Icon, tone]) => (
            <button
              key={move}
              type="button"
              disabled={busy}
              onClick={() => send(move)}
              className={`flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium transition disabled:opacity-40 ${tone}`}
            >
              <Icon size={12} />
              {label}
            </button>
          ))}
        </>
      )}

      {entry && !entry.is_open && (
        <span className="text-xs text-slate-400">{ENDED[entry.state] ?? entry.state}</span>
      )}
      {entry?.is_open && entry.quiet_for_seconds != null && entry.quiet_for_seconds > 86_400 && (
        // Three weeks of nothing is the failure S21 names, and it is only
        // visible if something says how long nothing has happened.
        <span className="text-xs text-amber-600">
          quiet {Math.floor(entry.quiet_for_seconds / 86_400)}d
        </span>
      )}
      {/* The commitment is yours whoever is holding it, and the bar says so
          rather than leaving the reader to infer it from an empty field. */}
      {!held && !entry && !offering && !isLoading && (
        <span className="text-xs text-slate-400">yours, unoffered</span>
      )}
    </div>
  )
}

function OpenState({ state, delegate }: { state: string; delegate: string | null }) {
  const [before, after] = OPEN[state] ?? ["", state]
  const who = delegate?.startsWith(PERSON) ? (
    <RefName kind="people" id={delegate.slice(PERSON.length)} />
  ) : (
    (delegate ?? "someone")
  )
  return (
    <span className="text-xs text-slate-500">
      {before && `${before} `}
      {who}
      {after && ` ${after}`}
    </span>
  )
}
