import { useState } from "react"
import { Plus, Star, Trash2 } from "lucide-react"
import { Badge, Field, Input } from "@/components/ui/primitives"
import { RefName } from "@/components/cells"
import { EntityCombobox } from "@/components/EntityCombobox"
import { formatDate } from "@/lib/utils"
import type { Body } from "@/services/api/crud"
import {
  useDeleteAffiliation,
  useOrganizationAffiliations,
  usePersonAffiliations,
  useSaveAffiliation,
} from "@/services/api/hooks"

// Editable from either side: pass the id of the person OR the organization
// whose affiliations you're managing; the other side becomes the picker.
type Props = { personId: string } | { organizationId: string }

/**
 * Affiliations, edited in place: pick who or what to add and the row exists;
 * open a row and each field saves as you leave it. A staged form with Save and
 * Cancel was the odd one out among rows that all edit this way (2026-10-12).
 */
export function AffiliationsEditor(props: Props) {
  const byPerson = "personId" in props
  const personId = byPerson ? props.personId : null
  const orgId = byPerson ? null : props.organizationId

  const personAff = usePersonAffiliations(personId)
  const orgAff = useOrganizationAffiliations(orgId)
  const list = (byPerson ? personAff.data : orgAff.data) ?? []

  const otherKind = byPerson ? "organization" : "people"

  const save = useSaveAffiliation()
  const del = useDeleteAffiliation()
  const [open, setOpen] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)

  const patch = (id: string, body: Body) => save.mutate({ id, body })
  const add = (otherId: string) => {
    setAdding(false)
    save.mutate(
      {
        body: {
          person_id: byPerson ? personId : otherId,
          organization_id: byPerson ? otherId : orgId,
        },
      },
      { onSuccess: (made) => setOpen(made.id) },
    )
  }

  return (
    <div className="space-y-2">
      {list.length === 0 && !adding && <p className="text-sm text-slate-400">No affiliations yet.</p>}
      <ul className="space-y-1.5">
        {list.map((a) => {
          const otherId = byPerson ? a.organization_id : a.person_id
          const isOpen = open === a.id
          return (
            <li key={a.id} className="rounded-lg border border-slate-100 text-sm">
              <div className="flex items-center gap-2 px-2.5 py-1.5">
                <button
                  type="button"
                  aria-expanded={isOpen}
                  onClick={() => setOpen(isOpen ? null : a.id)}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                >
                  <span className="font-medium text-slate-700">
                    <RefName kind={otherKind} id={otherId} />
                  </span>
                  {a.role && <span className="text-slate-500">· {a.role}</span>}
                  {a.is_primary && (
                    <Badge className="bg-amber-100 text-amber-700">
                      <Star size={11} /> primary
                    </Badge>
                  )}
                  <span className="ml-auto text-xs text-slate-400">
                    {a.start_date ? formatDate(a.start_date) : "—"} –{" "}
                    {a.end_date ? formatDate(a.end_date) : "present"}
                  </span>
                </button>
                <button
                  className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                  title="Remove"
                  onClick={() => del.mutate(a.id)}
                >
                  <Trash2 size={14} />
                </button>
              </div>
              {isOpen && (
                <div className="space-y-2 border-t border-slate-100 p-2.5">
                  <div className="grid grid-cols-2 gap-2">
                    <Field label="Role">
                      <Input
                        defaultValue={a.role ?? ""}
                        placeholder="e.g. Board Member"
                        onBlur={(e) => {
                          const role = e.target.value.trim() || null
                          if (role !== a.role) patch(a.id, { role })
                        }}
                      />
                    </Field>
                    <label className="flex items-end gap-2 pb-2 text-sm text-slate-600">
                      <input
                        type="checkbox"
                        className="h-4 w-4"
                        checked={a.is_primary}
                        onChange={(e) => patch(a.id, { is_primary: e.target.checked })}
                      />
                      Primary affiliation
                    </label>
                    <Field label="Start">
                      <Input
                        type="date"
                        defaultValue={a.start_date ?? ""}
                        onChange={(e) => patch(a.id, { start_date: e.target.value || null })}
                      />
                    </Field>
                    <Field label="End (blank = current)">
                      <Input
                        type="date"
                        defaultValue={a.end_date ?? ""}
                        onChange={(e) => patch(a.id, { end_date: e.target.value || null })}
                      />
                    </Field>
                  </div>
                </div>
              )}
            </li>
          )
        })}
      </ul>

      {adding ? (
        <EntityCombobox
          intent="assign"
          type={byPerson ? "organization" : "person"}
          onSelect={(r) => add(r.id)}
          onClose={() => setAdding(false)}
        />
      ) : (
        <button
          className="flex items-center gap-1 text-sm text-indigo-600 hover:text-indigo-800"
          onClick={() => setAdding(true)}
        >
          <Plus size={14} /> Add affiliation
        </button>
      )}
    </div>
  )
}
