import { RootName } from "@/components/cells"
import { SimpleEntityPage, type Column } from "@/components/SimpleEntityPage"
import { METRIC_GROUP_FIELDS } from "@/services/api/fields"
import { metricGroups } from "@/services/api/hooks"
import type { MetricGroup } from "@/services/api/types"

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

