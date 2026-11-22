import { Link } from "react-router-dom"
import { MomentComposer } from "@/components/MomentComposer"
import { ReviewDashboardView } from "@/components/ReviewDashboard"
import { TodayRhythms } from "@/components/TodayRhythms"
import { ComingUp } from "@/components/ComingUp"
import { TaskRow } from "@/pages/TasksPage"
import { Card, EmptyState } from "@/components/ui/primitives"
import { PRIORITY_RANK, todayISO } from "@/lib/format"
import { endOfDay, startOfDay } from "@/lib/date"
import { formatDateTime } from "@/lib/utils"
import {
  occurrenceKey,
  tasks,
  useCreateMomentWithImages,
  useOccurrences,
  useReviewDashboard,
} from "@/services/api/hooks"
import type { Task } from "@/services/api/types"
import { occurrenceHref } from "@/lib/moments"

function SectionTitle({ children, to }: { children: string; to?: string }) {
  return (
    <div className="mb-2 flex items-center justify-between">
      <h2 className="text-sm font-semibold text-slate-700">{children}</h2>
      {to && (
        <Link to={to} className="text-xs text-indigo-600 hover:underline">
          view all
        </Link>
      )}
    </div>
  )
}

/**
 * A slipped task, with the two moves that end the slip.
 *
 * Re-allocating and dropping the allocation are the only honest answers to "you
 * said today and it wasn't" — the third, doing nothing, is what the old
 * unbounded list did on your behalf. Neither touches the commitment: a
 * `scheduled_date` is an attention claim, so clearing it says "not a day I am
 * spending on this", never "no longer owed".
 */
function SlippedRow({ task, today }: { task: Task; today: string }) {
  const update = tasks.useUpdate()
  const move = (scheduled_date: string | null) =>
    update.mutate({ id: task.id, body: { scheduled_date } })

  return (
    // The buttons wrap below the row rather than take the title's width: the
    // row's own chips and dates are already `shrink-0`, so beside two more
    // fixed controls the title — `min-w-0 break-words` — was left a few pixels
    // and broke one character per line.
    <div className="flex flex-wrap items-center justify-end gap-x-2 gap-y-1 border-b border-slate-50 pr-3 last:border-0">
      <div className="min-w-[min(20rem,100%)] flex-1">
        <TaskRow task={task} />
      </div>
      <button
        type="button"
        onClick={() => move(today)}
        disabled={update.isPending}
        className="shrink-0 rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 transition hover:bg-indigo-100 disabled:opacity-40"
      >
        Today
      </button>
      <button
        type="button"
        onClick={() => move(null)}
        disabled={update.isPending}
        title="Drop the allocation — the commitment is untouched"
        className="shrink-0 rounded-full px-2.5 py-1 text-xs font-medium text-slate-500 transition hover:bg-slate-100 disabled:opacity-40"
      >
        Not today
      </button>
    </div>
  )
}

export function TodayPage() {
  const today = todayISO()
  const { data: taskData } = tasks.useList({ queue: "personal", include_closed: "false" })
  // Through the same expansion the calendar draws: a recurring meeting today is
  // computed, not stored, so listing rows would report an empty day.
  const { data: todaysEvents } = useOccurrences({
    start: startOfDay(today),
    end: endOfDay(today),
  })
  const { data: dash } = useReviewDashboard()
  const submitReflection = useCreateMomentWithImages()

  // Three questions, not one list. `scheduled_date <= today || due_date <= today`
  // had no floor, so "Today's tasks" grew monotonically with the backlog and a
  // task allocated seventeen days ago sat under a heading that said Today.
  //
  // Attention is finite *per day*, which is what makes it finite at all
  // (`api/docs/domain.md` → Attention). An allocation to a past day is therefore
  // spent, honoured or not — it is not still today's work, and saying so is the
  // whole of the split. Overdue is the other failure, and S17 exists because
  // averaging the two produces a number that means nothing.
  const byPriority = (a: Task, b: Task) =>
    PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority]

  const open = taskData ?? []
  // Most urgent band wins, so nothing renders twice; the row still carries both
  // dates, so the fact that put it in the other band is not lost.
  const overdue = open.filter((t) => t.due_date && t.due_date < today).sort(byPriority)
  const todays = open
    .filter(
      (t) =>
        !overdue.includes(t) && (t.scheduled_date === today || t.due_date === today),
    )
    .sort(byPriority)
  // A third failure, and the one nothing else can see: not overdue (nothing is
  // owed) and not untouched (you *did* return to it — allocating bumps
  // `updated_at`, which is exactly what hides it from `untouched_tasks`). You
  // gave it a day and did not give it the day.
  const slipped = open
    .filter(
      (t) =>
        t.scheduled_date &&
        t.scheduled_date < today &&
        !overdue.includes(t) &&
        !todays.includes(t),
    )
    .sort(byPriority)


  return (
    <div className="space-y-6">
      <header className="border-b border-slate-200 pb-4">
        <p className="text-[11px] font-medium uppercase tracking-[0.18em] text-slate-400">
          {new Date().toLocaleDateString(undefined, {
            weekday: "long",
            month: "long",
            day: "numeric",
          })}
        </p>
        <h1 className="mt-1 text-3xl font-medium text-slate-900">Today</h1>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="min-w-0 space-y-6 lg:col-span-2">
          <section>
            <SectionTitle to="/notes">Journal</SectionTitle>
            <Card className="p-3">
              {/* The Journal's own act: a reflection, and you said so by being
                  here. Writing you have not categorised is not a moment at all —
                  it goes in the whiteboard (⌘⇧N) until you rewrite it. */}
              <MomentComposer
                kind="reflection"
                compact
                placeholder="Jot an entry for today…"
                onSubmit={(b, pending) => submitReflection(b, pending)}
              />
            </Card>
          </section>

          {overdue.length > 0 && (
            <section>
              <SectionTitle to="/tasks">Overdue</SectionTitle>
              <Card>
                {overdue.map((t) => (
                  <TaskRow key={t.id} task={t} />
                ))}
              </Card>
            </section>
          )}

          <section>
            <SectionTitle to="/tasks">Today</SectionTitle>
            {todays.length === 0 ? (
              <EmptyState>Nothing scheduled or due. Clear runway.</EmptyState>
            ) : (
              <Card>
                {todays.map((t) => (
                  <TaskRow key={t.id} task={t} />
                ))}
              </Card>
            )}
          </section>

          {slipped.length > 0 && (
            <section>
              <SectionTitle to="/tasks">Slipped</SectionTitle>
              {/* Actionable, because the point is that a spent allocation asks
                  for a decision rather than rolling forward on its own. Without
                  somewhere to say "today" or "not this", this band is one more
                  list to scroll past — which is the thing it was split out of. */}
              <p className="mb-2 text-xs text-slate-400">
                You gave these a day and didn't give them the day.
              </p>
              <Card>
                {slipped.map((t) => (
                  <SlippedRow key={t.id} task={t} today={today} />
                ))}
              </Card>
            </section>
          )}

          <TodayRhythms />

          {(todaysEvents ?? []).length > 0 && (
            <section>
              <SectionTitle to="/calendar">Today's events</SectionTitle>
              <Card className="divide-y divide-slate-50">
                {(todaysEvents ?? []).map((e) => (
                  <Link
                    key={occurrenceKey(e)}
                    to={occurrenceHref(e)}
                    className="flex items-center justify-between px-4 py-2 text-sm transition hover:bg-slate-50"
                  >
                    <span className="font-medium">{e.title ?? "Untitled"}</span>
                    <span className="text-xs text-slate-400">
                      {e.start_at ? formatDateTime(e.start_at) : "All day"}
                    </span>
                  </Link>
                ))}
              </Card>
            </section>
          )}
        </div>

        <div className="min-w-0 space-y-5">
          <div>
            <SectionTitle to="/reviews">Needs attention</SectionTitle>
            {dash ? (
              <ReviewDashboardView data={dash} compact />
            ) : (
              <EmptyState>Loading…</EmptyState>
            )}
          </div>
          <ComingUp />
        </div>
      </div>
    </div>
  )
}
