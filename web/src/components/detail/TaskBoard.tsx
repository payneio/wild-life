import { useCallback, useMemo, useState } from "react"
import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  closestCenter,
  pointerWithin,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type CollisionDetection,
  type DragStartEvent,
} from "@dnd-kit/core"
import { restrictToVerticalAxis } from "@dnd-kit/modifiers"
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable"
import { CSS } from "@dnd-kit/utilities"
import { Check, ChevronDown, Copy, GripVertical, Pause, Play } from "lucide-react"
import { EmptyState } from "@/components/ui/primitives"
import { TaskRow } from "@/pages/TasksPage"
import { cn } from "@/lib/utils"
import { usePersistentState } from "@/lib/persistentState"
import { showActionToast } from "@/lib/toast"
import { useMoveTask } from "@/services/api/hooks"
import type { Task, TaskStatus } from "@/services/api/types"

/**
 * The project's tasks, in the order you put them in.
 *
 * Rank is the only judgment this surface asks for, and it is deliberately
 * ordinal. Inside one project nothing is urgent — urgency arrives from outside,
 * as a due date — so the order you drag things into *is* your importance
 * ranking, without having to name an axis or keep two attributes current on
 * every row. Priority and due date still show, as badges on the row; neither
 * re-sorts what you arranged.
 *
 * Sections are status, and they are named honestly rather than computed as
 * "everything that isn't in progress" — which silently filed `waiting` and
 * `delegated` work under a heading claiming it was yours to do. Only the two
 * you act on are drop targets: you don't delegate something by dragging it, and
 * completing is a click on the checkbox, which beats a drag to a bin.
 */

/** Sections, in board order. `drop` is the status a drag into it sets; only
 *  the two open statuses take one. */
const SECTIONS: {
  key: string
  title: string
  holds: (t: Task) => boolean
  drop?: TaskStatus
  capped?: boolean
}[] = [
  {
    key: "in_progress",
    title: "In progress",
    holds: (t) => t.ending == null && t.unavailable_because == null && t.status === "in_progress",
    drop: "in_progress",
  },
  {
    key: "todo",
    title: "To do",
    holds: (t) => t.ending == null && t.unavailable_because == null && t.status === "planned",
    drop: "planned",
  },
  // Read, not set: an open task that is not yet, blocked, or held by someone
  // else. Not a drop target — you make a task wait by saying what it waits on.
  { key: "waiting", title: "Waiting", holds: (t) => t.ending == null && t.unavailable_because != null },
  // Ended — finished or let go. An act, not a status, so not a drop target
  // either: the checkbox finishes, and Drop on the task lets go.
  { key: "done", title: "Done", holds: (t) => t.ending != null, capped: true },
]

/**
 * Where the pointer is, not which rect is nearest.
 *
 * `closestCenter` compares the dragged rect against every droppable's centre,
 * so a tall "To do" list beats the short "In progress" strip sitting right under
 * the cursor — a drag aimed at the empty section landed back where it started.
 * Sections have wildly different heights here, which is exactly the case centre
 * distance gets wrong. The fallback matters for the keyboard sensor, which has
 * no pointer to be within anything.
 */
const collisionDetection: CollisionDetection = (args) => {
  const byPointer = pointerWithin(args)
  return byPointer.length > 0 ? byPointer : closestCenter(args)
}

/** Matches `ranking.GAP` — the client guesses the same number the server will. */
const GAP = 1024

type Pending = Record<string, { position: number; status: TaskStatus }>

/** Visible where there is no hover to reveal it — a phone — and on hover
 *  where there is. The reverse never resolves on a touch screen. */
const ROW_TOOL =
  "rounded p-1 text-slate-300 transition focus:opacity-100 [@media(hover:hover)]:opacity-0 [@media(hover:hover)]:group-hover/row:opacity-100"

function SortableTaskRow({
  task,
  onStart,
  onStop,
  canMove,
  isNext,
}: {
  task: Task
  /** Into In progress, and first — picking it for today makes it the next
   *  thing, in one click (2026-10-09). */
  onStart?: () => void
  /** Back to the top of To do. */
  onStop?: () => void
  canMove: boolean
  isNext: boolean
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: task.id, disabled: !canMove })

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn(
        "group/row flex items-center border-b border-slate-50 bg-surface last:border-0",
        isDragging && "opacity-40",
      )}
    >
      {canMove && (
        // Always there, faint: a handle that appears only on hover is one you
        // have to know to look for, and a phone has no hover (2026-10-09).
        <button
          type="button"
          {...attributes}
          {...listeners}
          aria-label={`Reorder ${task.title}`}
          className="ml-1 shrink-0 cursor-grab touch-none rounded p-1 text-slate-200 transition group-hover/row:text-slate-400 focus:text-slate-500 focus:outline-none active:cursor-grabbing"
        >
          <GripVertical size={14} />
        </button>
      )}
      <div className="min-w-0 flex-1">
        <TaskRow task={task} hideProject />
      </div>
      {/* The reading, marked where it lives. Sections order the board by
          status, while the next action reads rank alone, so the top row of a
          section is not always the one on offer (S45). */}
      {isNext && (
        <span className="mr-2 shrink-0 rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-indigo-700">
          Next
        </span>
      )}
      <CopyId id={task.id} />
      {onStart && (
        <button
          type="button"
          onClick={onStart}
          title="Start — move to In progress"
          aria-label={`Start ${task.title}`}
          className={cn(ROW_TOOL, "mr-1 shrink-0 hover:text-indigo-600")}
        >
          <Play size={14} />
        </button>
      )}
      {onStop && (
        <button
          type="button"
          onClick={onStop}
          title="Stop — back to To do"
          aria-label={`Stop ${task.title}`}
          className={cn(ROW_TOOL, "mr-1 shrink-0 hover:text-amber-600")}
        >
          <Pause size={14} />
        </button>
      )}
    </div>
  )
}

/**
 * The task's id, onto the clipboard — for naming it to an agent, a CLI or a
 * URL without opening it (2026-10-09).
 */
function CopyId({ id }: { id: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      title="Copy the task's id"
      aria-label="Copy id"
      onClick={() => {
        void navigator.clipboard?.writeText(id).then(
          () => showActionToast("Copied the task's id"),
          () => showActionToast("Couldn't copy — the browser refused", undefined, "error"),
        )
        setCopied(true)
        setTimeout(() => setCopied(false), 1200)
      }}
      className={cn(ROW_TOOL, "mr-1 shrink-0 hover:text-slate-600")}
    >
      {copied ? <Check size={14} className="text-emerald-600" /> : <Copy size={14} />}
    </button>
  )
}

function SectionShell({
  id,
  title,
  count,
  droppable,
  capped,
  onFold,
  children,
}: {
  id: string
  title: string
  count: number
  droppable: boolean
  capped?: boolean
  /** Fold the section back to its one-line summary — the Done section's. */
  onFold?: () => void
  children: React.ReactNode
}) {
  const { setNodeRef, isOver } = useDroppable({ id, disabled: !droppable })
  // An empty section is its heading and nothing else until a drag reaches it.
  // A dashed "Drop a task here" box in every empty section was fine on one
  // board and became most of the page once an effort's board held a group per
  // child — eight empty "In progress" boxes on CSTF. The heading itself is the
  // drop target, so there is still somewhere to aim, and it opens under the
  // pointer.
  if (count === 0 && !isOver) {
    return (
      <div
        ref={setNodeRef}
        className={cn(
          "text-xs font-medium text-slate-400",
          droppable && "rounded border border-dashed border-transparent hover:border-slate-200",
        )}
      >
        {title} · 0
      </div>
    )
  }
  return (
    <div className="space-y-1" ref={count === 0 ? setNodeRef : undefined}>
      {onFold ? (
        <button
          type="button"
          onClick={onFold}
          aria-expanded
          className="flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-700"
        >
          {title} · {count} <ChevronDown size={12} />
        </button>
      ) : (
        <div className="text-xs font-medium text-slate-500">
          {title} · {count}
        </div>
      )}
      <div
        ref={count === 0 ? undefined : setNodeRef}
        className={cn(
          "rounded-lg border transition-colors",
          isOver ? "border-indigo-300 bg-indigo-50/40" : "border-slate-100",
          capped ? "max-h-64 overflow-y-auto" : "overflow-hidden",
          droppable && count === 0 && "border-dashed py-4",
        )}
      >
        {count === 0 ? (
          <p className="px-3 text-center text-xs text-slate-400">
            {droppable ? "Drop a task here" : "None"}
          </p>
        ) : (
          children
        )}
      </div>
    </div>
  )
}

export function TaskBoard({ tasks: rows, nextId }: { tasks: Task[]; nextId?: string | null }) {
  const move = useMoveTask()
  const [pending, setPending] = useState<Pending>({})
  const [dragging, setDragging] = useState<Task | null>(null)
  // Remembered in this browser, for every board: whether you keep finished
  // work in view is a habit, not a property of one effort (2026-10-09).
  const [showDone, setShowDone] = usePersistentState("taskboard:showDone", false)

  // A guess applies only while the server still disagrees with it — derived at
  // render rather than cleared in an effect, so there's no window where the row
  // is drawn from a guess the data has already superseded. Anything the server
  // computed differently (a respace) replaces the guess when the move returns.
  const unsettled = useMemo(() => {
    const out: Pending = {}
    for (const t of rows) {
      const guess = pending[t.id]
      if (guess && (t.position !== guess.position || t.status !== guess.status)) {
        out[t.id] = guess
      }
    }
    return out
  }, [rows, pending])

  const tasks: Task[] = useMemo(
    () => rows.map((t) => (unsettled[t.id] ? { ...t, ...unsettled[t.id] } : t)),
    [rows, unsettled],
  )

  const bySection = useMemo(() => {
    const out: Record<string, Task[]> = {}
    for (const s of SECTIONS) {
      out[s.key] = tasks.filter(s.holds).sort((a, b) => a.position - b.position)
    }
    return out
  }, [tasks])

  const sectionOf = useCallback(
    (id: string) =>
      SECTIONS.find((s) => bySection[s.key].some((t) => t.id === id))?.key,
    [bySection],
  )

  const sensors = useSensors(
    // A few pixels of travel before a drag begins, so the handle can still be
    // focused and the row still clicked.
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  )

  /** Send a task to a slot, guessing the position the server will compute. */
  const commit = useCallback(
    (task: Task, sectionKey: string, index: number) => {
      const section = SECTIONS.find((s) => s.key === sectionKey)
      if (!section) return
      const siblings = bySection[sectionKey].filter((t) => t.id !== task.id)
      const after = siblings[index - 1]
      const before = siblings[index]
      const status = section.drop ?? task.status

      const all = tasks.filter((t) => t.id !== task.id).map((t) => t.position)
      const guess =
        after && before
          ? (after.position + before.position) / 2
          : after
            ? after.position + GAP
            : before
              ? before.position - GAP
              : Math.max(0, ...all) + GAP

      // Rebuilt from `unsettled`, so guesses the server has already confirmed
      // drop out instead of accumulating for the life of the page.
      setPending({ ...unsettled, [task.id]: { position: guess, status } })
      move.mutate(
        {
          id: task.id,
          after_id: after?.id ?? null,
          before_id: before?.id ?? null,
          status: status === task.status ? null : status,
        },
        {
          onSuccess: (updated) =>
            setPending((p) => ({
              ...p,
              [task.id]: { position: updated.position, status: updated.status },
            })),
          onError: () =>
            setPending((p) => {
              const next = { ...p }
              delete next[task.id]
              return next
            }),
        },
      )
    },
    [bySection, tasks, move, unsettled],
  )

  // Start: into In progress, and first in the whole scope — picking a task
  // for today is saying it is the next thing. First in the scope rather than
  // in its section, because the next action reads rank across sections (S45):
  // anchoring inside In progress alone sent a task started into an empty
  // section to the *end* of everything (no anchors falls through to append).
  const start = useCallback(
    (task: Task) => {
      const others = [...tasks]
        .filter((t) => t.id !== task.id)
        .sort((a, b) => a.position - b.position)
      const first = others[0]
      const position = first ? Math.min(task.position, first.position - GAP) : task.position
      setPending({ ...unsettled, [task.id]: { position, status: "in_progress" } })
      move.mutate(
        {
          id: task.id,
          after_id: null,
          // Ahead of every other task — which also keeps one already first there.
          before_id: first?.id ?? null,
          status: "in_progress",
        },
        {
          onSuccess: (updated) =>
            setPending((p) => ({
              ...p,
              [task.id]: { position: updated.position, status: updated.status },
            })),
          onError: () =>
            setPending((p) => {
              const next = { ...p }
              delete next[task.id]
              return next
            }),
        },
      )
    },
    [tasks, move, unsettled],
  )

  const onDragStart = (e: DragStartEvent) =>
    setDragging(tasks.find((t) => t.id === e.active.id) ?? null)

  // Deliberately no `onDragOver`: reparenting the row mid-drag moved the list
  // out from under the cursor, which put the pointer back over the section it
  // came from, which moved it back — a loop that fired dozens of times per drag
  // and always dropped the task where it started. The section highlights under
  // the pointer instead, and the move resolves once, on drop.

  const onDragEnd = (e: DragEndEvent) => {
    const { active, over: target } = e
    setDragging(null)
    const task = tasks.find((t) => t.id === active.id)
    if (!task || !target) return

    const to = SECTIONS.some((s) => s.key === target.id)
      ? String(target.id)
      : sectionOf(String(target.id))
    if (!to || !SECTIONS.find((s) => s.key === to)?.drop) return

    const siblings = bySection[to].filter((t) => t.id !== task.id)
    const index =
      target.id === to
        ? siblings.length
        : Math.max(0, siblings.findIndex((t) => t.id === target.id))
    commit(task, to, index)
  }

  if (rows.length === 0) return <EmptyState>No tasks yet.</EmptyState>

  return (
    <DndContext
      sensors={sensors}
      collisionDetection={collisionDetection}
      modifiers={[restrictToVerticalAxis]}
      onDragStart={onDragStart}
      onDragEnd={onDragEnd}
      onDragCancel={() => setDragging(null)}
    >
      <div className="space-y-3">
        {SECTIONS.map((s) => {
          const list = bySection[s.key]
          // An empty section is not drawn — until a drag is under way, when the
          // two drop targets appear so there is somewhere to drop. A heading per
          // empty status was most of a child group's height on a busy effort.
          // In progress is the exception, as one line: it is where you drop
          // the day's work, and a target that only appears once you are
          // already dragging is one you cannot aim for (2026-10-09).
          if (list.length === 0 && s.key !== "in_progress" && !(s.drop && dragging))
            return null
          // Finished work folds to one line: it is the record, not the work.
          // 169 done tasks drew a scrolling box on every visit (2026-10-07).
          if (s.key === "done" && !showDone) {
            const dropped = list.filter((t) => t.ending !== "discharged").length
            const done = list.length - dropped
            return (
              <button
                key={s.key}
                type="button"
                onClick={() => setShowDone(true)}
                className="text-xs font-medium text-slate-400 hover:text-slate-600"
              >
                {[done && `${done} done`, dropped && `${dropped} dropped`]
                  .filter(Boolean)
                  .join(" · ")}{" "}
                ›
              </button>
            )
          }
          return (
            <SectionShell
              key={s.key}
              id={s.key}
              title={s.title}
              count={list.length}
              droppable={!!s.drop}
              capped={s.capped}
              onFold={s.key === "done" ? () => setShowDone(false) : undefined}
            >
              <SortableContext
                items={list.map((t) => t.id)}
                strategy={verticalListSortingStrategy}
              >
                {list.map((t) => (
                  <SortableTaskRow
                    key={t.id}
                    task={t}
                    canMove={!!s.drop}
                    onStart={s.key === "todo" ? () => start(t) : undefined}
                    onStop={s.key === "in_progress" ? () => commit(t, "todo", 0) : undefined}
                    isNext={t.id === nextId}
                  />
                ))}
              </SortableContext>
            </SectionShell>
          )
        })}
      </div>
      <DragOverlay>
        {dragging && (
          <div className="rounded-lg border border-indigo-200 bg-surface shadow-lg">
            <TaskRow task={dragging} hideProject />
          </div>
        )}
      </DragOverlay>
    </DndContext>
  )
}
