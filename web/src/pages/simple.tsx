import { RootName } from "@/components/cells"
import { SimpleEntityPage, type Column } from "@/components/SimpleEntityPage"
import {
  METRIC_GROUP_FIELDS,
  RESOURCE_FIELDS,
} from "@/services/api/fields"
import { Badge } from "@/components/ui/primitives"
import { metricGroups, resources } from "@/services/api/hooks"
import type { MetricGroup, Resource } from "@/services/api/types"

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
