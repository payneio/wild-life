import type { Task } from "@/services/api/types"

export type Move = NonNullable<Task["last_move"]>

/** Where the conversation about who is doing a task stands. */
export type ConversationState =
  | "offered"
  | "countered"
  | "accepted"
  | "delivered"
  | "settled"
  | "declined"
  | "withdrawn"
  | "redirected"

export const OPEN_STATES: ReadonlySet<ConversationState> = new Set([
  "offered",
  "countered",
  "accepted",
  "delivered",
])

export type Conversation = {
  state: ConversationState
  open: boolean
  /** The other party: who was asked while it is offered, who holds it after. */
  with: string | null
  /** Seconds since the last move — how long it has been quiet (S21). */
  quietFor: number | null
}

/**
 * Read off the task, never off docket: `last_move`, `asked_of` and
 * `responsible_id` are written by every move whichever side it was made on
 * (`api/src/wild_life/assignment.py`), so this reads the same with docket or
 * without it. Null when nobody has ever been asked.
 *
 * `return` puts the work back at accepted — it names no state of its own. A
 * redirect still waiting on its new person is an offer to them; docket keeps it
 * the same way, as a fresh entry opened with an offer.
 */
export function conversationOf(
  task: Pick<Task, "last_move" | "last_move_at" | "asked_of" | "responsible_id">,
  now: number = Date.now(),
): Conversation | null {
  const move = task.last_move
  if (!move) return null
  const state: ConversationState = (
    {
      offer: "offered",
      counter: "countered",
      accept: "accepted",
      return: "accepted",
      deliver: "delivered",
      settle: "settled",
      decline: "declined",
      withdraw: "withdrawn",
      redirect: task.asked_of ? "offered" : "redirected",
    } as const
  )[move]
  const asking = state === "offered" || state === "countered"
  const quietFor = task.last_move_at
    ? Math.max(0, (now - new Date(task.last_move_at).getTime()) / 1000)
    : null
  return {
    state,
    open: OPEN_STATES.has(state),
    with: asking ? (task.asked_of ?? null) : OPEN_STATES.has(state) ? task.responsible_id : null,
    quietFor,
  }
}
