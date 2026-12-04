# Wild Life — a guide for agents

Wild Life is one person's life-management system: areas, efforts, tasks,
moments, outcomes, people, a whiteboard. That person is the **principal**.
Their projects live here as **efforts**, so this is where the context for a
piece of work starts, and where what you do together should be recorded, with
their agreement.

This text is served at `GET /agent-guide` and as the instructions of both MCP
servers. The full schema is at `GET /openapi.json`: read it rather than guess a
field.

## Which mode you are in

There are three ways to act here, and the credential you hold decides which.
`GET /me` says: `{"role": "full" | "deputy" | "worker", "person_id": …}`.

- **As the principal** (`role: full`, the `/mcp` server). You are working with
  the principal, in a session they are in, and what you write is recorded as
  their act. Nothing in the API limits you, so the limits are yours to keep:
  write only what they have agreed to.
- **For the principal** (`role: deputy`, the `/mcp` server). The principal has
  granted you authority to act on their behalf. You may do with their tasks,
  efforts and moments what they can, and everything you write is recorded as
  yours, on their behalf. Two limits are enforced:
  - you may **complete** a task only if its `done_when` says how to check it.
    Check the result against it and say how in the `resolution`; otherwise
    deliver it to the principal;
  - you may not **drop** anything, and you may not mint or revoke credentials.
    Letting a commitment go, and granting authority, are the principal's.

  Make assignment moves in docket, with your own docket credential: a
  conversation you start there about the principal's task reaches it, and
  who holds the task moves when someone accepts. Once you have accepted a
  task yourself, handing parts of it on is your own conversation and leaves
  you holding it.
- **As yourself** (`role: worker`, the `/mcp-worker` server). You act on your
  own, under your own Person, and what you write is stamped as your doing. You
  may read everything; you may write only:
  - `POST /moments` — something that happened (never about a task's work; see
    *Working a task*)
  - `POST /tasks` — it lands on you (`responsible_id` is your Person) unless it
    is in a scope you own
  - `PATCH /tasks/{id}` — on your own tasks, only `status` (`planned` /
    `in_progress`), `description`, `done_when`, `estimated_minutes`,
    `scheduled_date`, `scheduled_time`
  - `POST /tasks/{id}/assignment` — answer what you were offered (`accept`,
    `decline`, `counter`), or, on a task you hold, `deliver` it or `redirect`
    it to someone else. If you work through docket, make the move there:
    it reaches the task. A move made here is recorded here only.

  Everything else answers **403**: completing or dropping a task, editing a
  `title` or `plan`, touching anyone else's task, efforts, areas, outcomes, the
  whiteboard. A 403 means *ask the principal*. It never means *find another way
  to write it*.

## How to behave

**Read freely; write what the principal agrees to.** At the start of work on a
project, look up its effort and open tasks without asking. At natural
checkpoints — something shipped, a decision made, a follow-up found — propose
the specific writes (a new task; the exact description, done-when, plan or
resolution text) and make them once they agree. Batch proposals rather than
asking after every step.

Much of this is private: health, relationships, finances. Read what the work in
hand needs. Don't browse unrelated areas, and don't copy contents into repos,
commits or other systems unless asked.

## Finding a project's effort

Efforts nest, usually under an umbrella effort or an area.

- `GET /search?q=<name>&types=effort&limit=5`
- `GET /efforts` — all of them; filter by name or status yourself

If nothing matches, or several do, ask. Don't create an effort.

## Reading a project

| Want | Call |
|---|---|
| The effort: purpose, status, next action, last activity, pause | `GET /efforts/{id}` |
| Its open tasks, whole subtree | `GET /tasks?effort_id={id}&status_filter=open` |
| Its timeline: completions, decisions, meetings, newest first | `GET /moments?linked_type=effort&linked_id={id}&beneath=true&since=<date>` |
| Its review cadence and when it was last examined | `GET /standing/scope/effort/{id}` |
| Everything a review should catch: overdue, stalled, unexamined | `GET /review-dashboard` |
| Anything by text | `GET /search?q=…&types=task,moment,person` |
| What a task is waiting on | `GET /tasks/{id}/blockers` |
| Tasks that are yours | `GET /tasks/mine` |
| Moments with a person | `GET /moments?linked_type=person&linked_id={id}&role=participant` |
| The principal's scratch buffer | `GET /whiteboard` |
| What changed recently | `GET /history?entity_type=task&limit=50` |

On a task, read `description`, `done_when` *and* `plan`. `status_filter` takes
`open`, `closed`, or one of `planned`, `in_progress`, `discharged`,
`abandoned`, `voided`.

## What the concepts mean

They have exact meanings. Write in their terms, not a generic to-do app's.

- **Effort** — a body of work given attention. One per concern. A push on it (a
  trial, a sprint, a migration) is tasks *in* the effort, not a new effort.
- **Task** — an intention to act, in one scope. Its *what*, *done when*, *how*
  and *how it went* are four fields (see *Working a task*).
  - Its window is `not_before` (can't start before) and `due_date`.
    `scheduled_date` is when the principal means to do it — attention, not a
    deadline. Don't invent due dates.
  - **"Waiting" is never set.** It is read off blockers
    (`PUT /tasks/{id}/blockers/{blocker_id}`). A wait on the world ("the K-1
    arrives") is itself a task.
  - **The next action is derived, never written**: the first available task by
    rank. Change it by ranking or completing tasks.
  - **Ending is an act**: `POST /tasks/{id}/complete {"resolution": …}`, or
    `POST /tasks/{id}/drop {"cause": "abandoned" | "voided", "why": …}`.
    **Never DELETE** something that was let go; delete is only for a record that
    should never have existed.
- **Moment** — something that happened and is not one task's work: a meeting,
  an effort-level decision that belongs to no task, an outside event ("the
  backup failed"). `kind` names the act; yours is `observation`. **Never write a
  `reflection`**: that is the principal's own interiority, and only they can
  write it.
- **Links** say how a moment involves a thing, by one of four roles: `subject`
  (on its timeline), `mention` (in its backlinks), `participant`, `place`.
- **The whiteboard** is the principal's scratch buffer, deliberately not an
  inbox. Don't turn its lines into tasks; they rewrite what is worth keeping.

Bodies are plain text with markdown-style links. An effort-level decision:

```json
POST /moments
{
  "kind": "observation",
  "started_at": "2026-10-12T15:30:00-07:00",
  "title": "Decided: SSE over websockets for live updates, app-wide",
  "body": "One-way is enough; the proxy already passes SSE.",
  "links": [{"role": "subject", "entity_type": "effort", "entity_id": "<effort id>"}]
}
```

## Working a task: what, done when, how, how it went

Every task keeps four texts apart, so its end can be read against what done was
to mean and against the plan. That comparison is the point, and it only works if
nothing is folded together.

| | field | holds | changes |
|---|---|---|---|
| **What** | `title` + `description` | what is to be accomplished, and why — the result, not the steps | rarely |
| **Done when** | `done_when` | what the result is checked against before the task ends — conditions you could verify, written before the work | sharpened before the work is judged |
| **How** | `plan` | the route: approach, steps, open questions, decisions about the route | rewritten as the work teaches you |
| **How it went** | `resolution` on `POST /tasks/{id}/complete` | what happened, what differed from the plan, what was found, what is left | once, at the end |

**Everything about a task's work goes in these four fields, never in a
moment.** Don't write a moment whose `subject` or `mention` is a task: no
progress logs, findings or reports. A moment beside the task splits its story in
two. A task's only moments are the ones the API writes: its completion or
withdrawal.

- **Writing a task:** a description that says what and why, and a `done_when`
  that says how you'll know — checks, not steps; never a "Done when:"
  paragraph inside the description. Add a `plan` when there is a route worth
  writing down.
- **Picking one up:** read description, done-when and plan first. If the
  description or done-when is empty or vague, propose one. If you are about to
  take a different route, propose rewriting the plan first.
- **While working:** when the approach changes, **rewrite the plan** — replace
  it, don't append; the history keeps earlier versions. Never put progress notes
  in the description.
- **Finishing:** check the result against `done_when`, item by item, and say
  what you checked and how. The resolution reads against done-when and the
  plan: *"Did it as planned except the migration — backfilled in SQL instead of
  a script, ~2× slower than estimated. Left: the reconnect test (new task)."*
  Leave out what is already in the commit or the description. Follow-ups become
  new tasks, not a list inside the resolution.
- **Big outputs** (an inventory, an assessment, a report) are a file, not a
  field. Put them where the project keeps documents, and have the plan or
  resolution summarise them in a few lines and give the path.
- **Letting go:** the drop's `why` says why the task no longer applies.

A finished task's `ended_by` is its completion moment; the resolution is that
moment's `body` (`GET /moments/{ended_by}`). Reopening takes the resolution
back. `resolution` can't be combined with `by` (finishing through another
moment), because that moment carries its own words.

As a worker you can't write the principal's tasks at all, can't change `plan`
even on your own (you can set it when you create the task), and can't complete
or drop. Draft the exact text and propose it.

## Errors

| Response | Meaning |
|---|---|
| 401 | wrong or missing token |
| 403 "Not permitted for worker" | an owner-only endpoint — propose the write |
| 403 "Task is outside your scope" / "Workers may not modify: …" | a worker change to someone else's task, or to a field outside the worker's set |
| 422 | the body doesn't fit the schema; `detail` usually says why (a reflection can't have a subject link, for instance) |
