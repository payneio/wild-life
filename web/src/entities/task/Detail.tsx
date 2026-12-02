import { Record, RecordSection } from "@/components/record/Record"
import { recordFields } from "@/components/record/typed"
import { TaskEndingLine } from "@/components/TaskEnding"
import { TaskPlan, TaskResult } from "@/components/TaskPlan"
import { Serves } from "@/components/Serves"
import { TaskHistory } from "@/entities/task/History"
import { TaskWork } from "@/entities/task/Work"
import { REGISTRY } from "@/services/api/registry"
import type { Entity, Task } from "@/services/api/types"

const F = recordFields<Task>()

/**
 * A task's page is where you work on it: read the brief, write as you go,
 * finish it. One column, the same on a phone and a desk — the name, how it
 * ended if it has, what is true of it and the acts that change it
 * (`entities/task/Work.tsx`), what it serves, the description and the Log.
 *
 * No properties panel. It held fifteen fields behind two folds on a phone, and
 * on any visit you are doing one thing — finishing, deferring, handing off —
 * which touches two or three of them. So each change is an act you name, and a
 * field appears only once it says something.
 */
export function TaskDetail({ entity, onClose }: { entity: Entity; onClose: () => void }) {
  const task = entity as unknown as Task
  return (
    <Record
      def={REGISTRY.task}
      entity={entity}
      onClose={onClose}
      omit={[
        // Rank among siblings. It has no meaning on its own — a number you
        // could type here would say nothing without the list beside it — so it
        // is expressed by dragging on the board and nowhere else.
        "position",
      ]}
      tabs={false}
      head={
        <>
          <RecordSection>
            <F.Title field="title" placeholder="What needs doing?" />
          </RecordSection>
          {/* How it ended, once it has — the act, linked. */}
          <TaskEndingLine />
          <TaskWork task={task} />
          {/* What this is for, under what it is. Optional, and deliberately
              says nothing about whether the objective holds — completing every
              contributing task does not make a claim true. */}
          <RecordSection title="Serves" columns={false}>
            <Serves of={{ type: "task", id: entity.id }} />
          </RecordSection>
        </>
      }
    >
      {/* What, when it is done, how, and how it went (S56, S57) — all four
          always here, so the end is read against the criteria and the plan. */}
      <RecordSection>
        <F.Textarea field="description" label="Description" minRows={3} placeholder="What is to be accomplished" />
      </RecordSection>
      <RecordSection>
        <F.Textarea field="done_when" label="Done when" minRows={2} placeholder="What the result is checked against before it ends" />
      </RecordSection>
      <TaskPlan taskId={entity.id} />
      <TaskResult />
      <TaskHistory task={task} />
    </Record>
  )
}
