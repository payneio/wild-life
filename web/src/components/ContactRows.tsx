import { asDay } from "@/lib/date"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { Plus, Trash2 } from "lucide-react"
import { Input } from "@/components/ui/primitives"
import type { ContactMethod, ImportantDate } from "@/services/api/types"

/**
 * A person's lists — phones, emails, websites, dates — and editing one in place.
 */

const LABELS = ["mobile", "home", "work", "main", "other", "company", "custom"]

function blank(): ContactMethod {
  return { value: "", label: "mobile" }
}

export function MethodRows({
  title,
  rows,
  onChange,
  placeholder,
  formatValue,
  commitValue,
}: {
  title: string
  rows: ContactMethod[]
  onChange: (rows: ContactMethod[]) => void
  placeholder: string
  /** Reformat under the caret as the user types (phones only). */
  formatValue?: (next: string, prev: string) => string
  /** Canonicalise on blur — what actually gets stored. */
  commitValue?: (v: string) => string
}) {
  const set = (i: number, patch: Partial<ContactMethod>) =>
    onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  return (
    <div className="col-span-2">
      <div className="mb-1 flex items-center justify-between">
        <span className="text-sm font-medium text-slate-600">{title}</span>
        <button
          type="button"
          className="flex items-center gap-1 text-xs text-indigo-600 hover:text-indigo-800"
          onClick={() => onChange([...rows, blank()])}
        >
          <Plus size={13} /> Add
        </button>
      </div>
      <div className="space-y-1.5">
        {rows.map((r, i) => (
          <div key={i} className="flex gap-1.5">
            <Input
              className="flex-1"
              type={formatValue ? "tel" : undefined}
              value={r.value}
              placeholder={placeholder}
              onChange={(e) =>
                set(i, {
                  value: formatValue ? formatValue(e.target.value, r.value) : e.target.value,
                })
              }
              onBlur={commitValue ? () => set(i, { value: commitValue(r.value) }) : undefined}
            />
            <Input
              className="w-28"
              list="cm-labels"
              value={r.label ?? ""}
              placeholder="label"
              onChange={(e) => set(i, { label: e.target.value })}
            />
            <button
              type="button"
              className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
              onClick={() => onChange(rows.filter((_, j) => j !== i))}
            >
              <Trash2 size={15} />
            </button>
          </div>
        ))}
      </div>
      <datalist id="cm-labels">
        {LABELS.map((l) => (
          <option key={l} value={l} />
        ))}
      </datalist>
    </div>
  )
}

export function StringRows({
  title,
  rows,
  onChange,
  placeholder,
}: {
  title: string
  rows: string[]
  onChange: (rows: string[]) => void
  placeholder: string
}) {
  return (
    <div className="col-span-2">
      <div className="mb-1 flex items-center justify-between">
        <span className="text-sm font-medium text-slate-600">{title}</span>
        <button
          type="button"
          className="flex items-center gap-1 text-xs text-indigo-600 hover:text-indigo-800"
          onClick={() => onChange([...rows, ""])}
        >
          <Plus size={13} /> Add
        </button>
      </div>
      <div className="space-y-1.5">
        {rows.map((r, i) => (
          <div key={i} className="flex gap-1.5">
            <Input
              className="flex-1"
              value={r}
              placeholder={placeholder}
              onChange={(e) => onChange(rows.map((x, j) => (j === i ? e.target.value : x)))}
            />
            <button
              type="button"
              className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
              onClick={() => onChange(rows.filter((_, j) => j !== i))}
            >
              <Trash2 size={15} />
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}

export function DateRows({
  rows,
  onChange,
}: {
  rows: ImportantDate[]
  onChange: (rows: ImportantDate[]) => void
}) {
  const set = (i: number, patch: Partial<ImportantDate>) =>
    onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  return (
    <div className="col-span-2">
      <div className="mb-1 flex items-center justify-between">
        <span className="text-sm font-medium text-slate-600">Important dates</span>
        <button
          type="button"
          className="flex items-center gap-1 text-xs text-indigo-600 hover:text-indigo-800"
          onClick={() => onChange([...rows, { label: "", date: asDay("") }])}
        >
          <Plus size={13} /> Add
        </button>
      </div>
      <div className="space-y-1.5">
        {rows.map((r, i) => (
          <div key={i} className="flex gap-1.5">
            <Input
              className="flex-1"
              value={r.label ?? ""}
              placeholder="e.g. anniversary"
              onChange={(e) => set(i, { label: e.target.value })}
            />
            <Input
              type="date"
              className="w-40"
              value={r.date}
              onChange={(e) => set(i, { date: asDay(e.target.value) })}
            />
            <button
              type="button"
              className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
              onClick={() => onChange(rows.filter((_, j) => j !== i))}
            >
              <Trash2 size={15} />
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}

/**
 * A list edited where it is read: the list at rest, with its links live; click
 * it (not a link) and its rows open; leave them and the list saves, once, with
 * the empty rows dropped. A list is one value, so it is written whole.
 */
export function ListInPlace<T>({
  value,
  onSave,
  clean,
  seed = (rows) => rows,
  view,
  empty,
  editor,
}: {
  value: T[]
  onSave: (rows: T[]) => void
  /** The rows worth keeping, in stored form. */
  clean: (rows: T[]) => T[]
  /** Stored form to the form you edit in (phones: E.164 to local). */
  seed?: (rows: T[]) => T[]
  view: ReactNode
  empty: string
  editor: (rows: T[], onChange: (rows: T[]) => void) => ReactNode
}) {
  const [draft, setDraft] = useState<T[] | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const editing = draft !== null
  // In the rows from the start, so that leaving them — the save — is a blur.
  useEffect(() => {
    if (editing) box.current?.querySelector<HTMLElement>("input,button")?.focus()
  }, [editing])
  if (draft)
    return (
      <div
        ref={box}
        className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 p-2.5"
        onBlur={(e) => {
          if (e.currentTarget.contains(e.relatedTarget as Node | null)) return
          const next = clean(draft)
          if (JSON.stringify(next) !== JSON.stringify(value)) onSave(next)
          setDraft(null)
        }}
      >
        {editor(draft, setDraft)}
      </div>
    )
  const begin = () => setDraft(seed(value.length ? value : []))
  return (
    <div
      role="button"
      tabIndex={0}
      className="cursor-text rounded-md border border-transparent px-2 py-1 hover:border-slate-200"
      onClick={(e) => !(e.target as HTMLElement).closest("a,button") && begin()}
      onKeyDown={(e) => e.key === "Enter" && e.target === e.currentTarget && begin()}
    >
      {value.length ? view : <span className="text-sm text-slate-400">{empty}</span>}
    </div>
  )
}
