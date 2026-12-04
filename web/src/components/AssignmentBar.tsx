import { useState } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { Check, Hand, HelpCircle, PackageCheck, Undo2, UserPlus } from "lucide-react"
import { EntityCombobox } from "@/components/EntityCombobox"
import { RefName } from "@/components/cells"
import { GiveToDeputy, HeldBy } from "@/components/Holder"
import { useFields } from "@/components/record/context"
import { conversationOf, type Move } from "@/lib/assignment"
import { apiClient } from "@/services/api/client"
import { useVia } from "@/services/api/deputy"
import { useSelfPersonId } from "@/services/api/identity"
import type { MentionResult } from "@/services/api/mentions"
import type { Task } from "@/services/api/types"

/**
 * Who is holding this, and the moves that change it — S21.
 *
 * Read off the task itself — the latest move, who was asked, who holds it —
 * which every move writes whether it was made here or in docket, so the bar
 * reads the same with docket or without it (`lib/assignment.ts`). Moves go
 * through `/tasks/{id}/assignment`, which records them here and mirrors them
 * to docket when there is one.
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
  const [mirrorError, setMirrorError] = useState<string | null>(null)
  const { row } = useFields([
    "last_move",
    "last_move_at",
    "asked_of",
    "responsible_id",
    "ending",
  ])
  const conv = conversationOf(row as Task)
  const via = useVia()({ id: task.id, responsible_id: (row as Task).responsible_id })

  // Held means someone *else* is responsible. Responsible is never empty — it
  // is you unless someone took it on — so the test is against you, and until
  // you are known nothing reads as held.
  const self = useSelfPersonId()
  const held = self !== undefined && task.responsible_id !== self ? task.responsible_id : null

  const send = async (event: Move, personId?: string) => {
    setBusy(true)
    try {
      // No person for an answer: the server knows who was asked.
      const r = await apiClient.post<{ docket_error: string | null }>(
        `/tasks/${task.id}/assignment`,
        { event, person_id: personId ?? null },
      )
      setMirrorError(r.docket_error)
      void qc.invalidateQueries()
    } finally {
      setBusy(false)
      setOffering(false)
    }
  }

  const moves = conv?.open ? (BY_STATE[conv.state] ?? []) : []

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {conv?.open && <OpenState state={conv.state} who={conv.with} />}
      {/* Who is doing it, when the holder handed it on (S58). Read from docket;
          absent without it. */}
      {held && conv?.open && via && (
        <span className="text-xs text-slate-500">
          via <RefName kind="people" id={via} />
        </span>
      )}
      {held && !conv?.open && (
        <HeldBy task={{ id: task.id, responsible_id: held }} />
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
            disabled={busy}
            onClick={() => setOffering(true)}
            className="flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-200 disabled:opacity-40"
          >
            <UserPlus size={12} />
            {held || conv?.open ? "Offer to someone else" : "Offer"}
          </button>
          <GiveToDeputy task={{ ...(row as Task), id: task.id }} />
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

      {conv && !conv.open && (
        <span className="text-xs text-slate-400">{ENDED[conv.state] ?? conv.state}</span>
      )}
      {conv?.open && conv.quietFor != null && conv.quietFor > 86_400 && (
        // Three weeks of nothing is the failure S21 names, and it is only
        // visible if something says how long nothing has happened.
        <span className="text-xs text-amber-600">
          quiet {Math.floor(conv.quietFor / 86_400)}d
        </span>
      )}
      {/* The commitment is yours whoever is holding it, and the bar says so
          rather than leaving the reader to infer it from an empty field. */}
      {!held && !conv && !offering && (
        <span className="text-xs text-slate-400">yours, unoffered</span>
      )}
      {/* Recorded here either way; the register not taking it is said, not
          swallowed (S44). */}
      {mirrorError && (
        <span className="text-xs text-amber-600">
          recorded here; docket didn’t take it — {mirrorError}
        </span>
      )}
    </div>
  )
}

function OpenState({ state, who }: { state: string; who: string | null }) {
  const [before, after] = OPEN[state] ?? ["", state]
  return (
    <span className="text-xs text-slate-500">
      {before && `${before} `}
      {who ? <RefName kind="people" id={who} /> : "someone"}
      {after && ` ${after}`}
    </span>
  )
}
