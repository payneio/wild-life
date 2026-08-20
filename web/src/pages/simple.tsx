import { DateText, RootName } from "@/components/cells"
import { SimpleEntityPage, type Column } from "@/components/SimpleEntityPage"
import {
  DECISION_FIELDS,
  METRIC_GROUP_FIELDS,
  RESOURCE_FIELDS,
} from "@/services/api/fields"
import { Badge } from "@/components/ui/primitives"
import { decisions, metricGroups, resources } from "@/services/api/hooks"
import type { Decision, MetricGroup, Resource } from "@/services/api/types"

export function MetricGroupsPage() {
  const columns: Column<MetricGroup>[] = [
    { key: "name", label: "Group", render: (r) => <span className="font-medium">{r.name}</span> },
    { key: "root", label: "Measures", render: (r) => <RootName type={r.entity_type} id={r.entity_id} /> },
  ]
  return (
    <SimpleEntityPage
      title="Metric groups"
      subtitle="Numbers you read together — a panel, a cuff, a monthly look at every balance"
      crud={metricGroups}
      fields={METRIC_GROUP_FIELDS}
      columns={columns}
      newLabel="New group"
      emptyText="No groups yet."
    />
  )
}

export function ResourcesPage() {
  const fields = RESOURCE_FIELDS
  const columns: Column<Resource>[] = [
    { key: "title", label: "Title", render: (r) => <span className="font-medium">{r.title}</span> },
    { key: "resource_type", label: "Type", render: (r) => (r.resource_type ? <Badge>{r.resource_type}</Badge> : "—") },
    {
      key: "url",
      label: "URL",
      render: (r) =>
        r.url ? (
          <a className="text-indigo-600 hover:underline" href={r.url} target="_blank" rel="noreferrer">
            open
          </a>
        ) : (
          "—"
        ),
    },
  ]
  return (
    <SimpleEntityPage
      title="Resources"
      subtitle="Links, docs, tools, references"
      crud={resources}
      fields={fields}
      columns={columns}
    />
  )
}

export function DecisionsPage() {
  const fields = DECISION_FIELDS
  const columns: Column<Decision>[] = [
    { key: "question", label: "Question", render: (r) => <span className="font-medium">{r.question}</span> },
    { key: "decision", label: "Decision", render: (r) => r.decision || "—" },
    { key: "decided_on", label: "Decided", render: (r) => <DateText value={r.decided_on} /> },
  ]
  return (
    <SimpleEntityPage
      title="Decisions"
      subtitle="Recorded choices and rationale"
      crud={decisions}
      fields={fields}
      columns={columns}
    />
  )
}

