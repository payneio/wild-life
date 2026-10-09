import { RefName, StatusBadge } from "@/components/cells"
import { SimpleEntityPage, type Column } from "@/components/SimpleEntityPage"
import {
  MEDICATION_FIELDS,
  PROTOCOL_FIELDS,
  RECIPE_FIELDS,
  INSURANCE_FIELDS,
  ALLERGY_FIELDS,
} from "@/services/api/fields"
import { Badge } from "@/components/ui/primitives"
import { humanize } from "@/lib/format"
import { protocolState } from "@/lib/protocol"
import {
  allergies,
  insurancePlans,
  medications,
  protocols,
  recipes,
} from "@/services/api/hooks"
import type {
  Allergy,
  InsurancePlan,
  Medication,
  Protocol,
  Recipe,
} from "@/services/api/types"

// --- Medications ------------------------------------------------------------
export function MedicationsPage() {
  const fields = MEDICATION_FIELDS
  const columns: Column<Medication>[] = [
    {
      key: "name",
      label: "Medication",
      render: (r) => (
        <span className="font-medium">
          {r.name}
          {r.brand ? <span className="text-slate-400"> · {r.brand}</span> : null}
        </span>
      ),
    },
    { key: "med_type", label: "Type", render: (r) => <Badge>{humanize(r.med_type)}</Badge> },
    { key: "effort_id", label: "Treats", render: (r) => <RefName kind="effort" id={r.effort_id} /> },
  ]
  return (
    <SimpleEntityPage
      title="Medications"
      subtitle="Drugs and supplements — dose, schedule, and why"
      crud={medications}
      fields={fields}
      columns={columns}
      emptyText="No medications yet."
    />
  )
}

// --- Protocols --------------------------------------------------------------
// Courses: practices and tasks run together from a Day 1, toward outcomes
// (`api/docs/domain.md` → Protocol) — a regimen, a trial, a training block.
export function ProtocolsPage() {
  const columns: Column<Protocol>[] = [
    { key: "name", label: "Course", render: (r) => <span className="font-medium">{r.name}</span> },
    { key: "state", label: "State", render: (r) => <StatusBadge status={protocolState(r)} /> },
    { key: "start_date", label: "Day 1", render: (r) => r.start_date ?? "—" },
    { key: "effort_id", label: "Effort", render: (r) => <RefName kind="effort" id={r.effort_id} /> },
  ]
  return (
    <SimpleEntityPage
      title="Protocols"
      subtitle="Courses you run — a regimen, a trial, a training block — each from a Day 1"
      crud={protocols}
      fields={PROTOCOL_FIELDS}
      columns={columns}
    />
  )
}

// --- Recipes ----------------------------------------------------------------
// Protocols not yet applied: run one in an effort from a day (S55).
export function RecipesPage() {
  const columns: Column<Recipe>[] = [
    { key: "name", label: "Recipe", render: (r) => <span className="font-medium">{r.name}</span> },
    { key: "length_days", label: "Runs", render: (r) => (r.length_days != null ? `${r.length_days} days` : "open-ended") },
  ]
  return (
    <SimpleEntityPage
      title="Recipes"
      subtitle="Courses to run again — saved from one you ran, or written fresh"
      crud={recipes}
      fields={RECIPE_FIELDS}
      columns={columns}
      newLabel="New recipe"
      emptyText="No recipes yet. Save one from a course with ⋯ → Save as recipe."
    />
  )
}

// --- Insurance --------------------------------------------------------------
export function InsurancePage() {
  const fields = INSURANCE_FIELDS
  const columns: Column<InsurancePlan>[] = [
    { key: "name", label: "Plan", render: (r) => <span className="font-medium">{r.name}</span> },
    { key: "plan_type", label: "Type", render: (r) => (r.plan_type ? <Badge>{humanize(r.plan_type)}</Badge> : "—") },
    { key: "member_id", label: "Member ID", render: (r) => r.member_id || "—" },
    { key: "group_number", label: "Group", render: (r) => r.group_number || "—" },
  ]
  return (
    <SimpleEntityPage
      title="Insurance"
      subtitle="Coverage and the IDs you need to use it"
      crud={insurancePlans}
      fields={fields}
      columns={columns}
      newLabel="New plan"
      emptyText="No insurance plans yet."
    />
  )
}

// --- Allergies --------------------------------------------------------------
export function AllergiesPage() {
  const fields = ALLERGY_FIELDS
  const columns: Column<Allergy>[] = [
    { key: "substance", label: "Substance", render: (r) => <span className="font-medium">{r.substance}</span> },
    { key: "allergy_type", label: "Type", render: (r) => (r.allergy_type ? <Badge>{humanize(r.allergy_type)}</Badge> : "—") },
    { key: "reaction", label: "Reaction", render: (r) => r.reaction || "—" },
    { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
  ]
  return (
    <SimpleEntityPage
      title="Allergies"
      subtitle="Allergies and intolerances"
      crud={allergies}
      fields={fields}
      columns={columns}
      emptyText="No allergies recorded."
    />
  )
}
