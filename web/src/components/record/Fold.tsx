import { useState, type ReactNode } from "react"
import { ChevronRight } from "lucide-react"

/**
 * The fields a record holds but you rarely set, behind one disclosure.
 *
 * On a moment: the raw instants and the withdrawal, since `When` states the
 * answer in words. On a task: the estimate, the recurrence, where it is filed
 * and who holds it — each set about once, and read rather than worked.
 *
 * Hidden with a class rather than unmounted: the coverage suite asserts every
 * key the row carries renders somewhere, and a field that exists only after a
 * click is a field that can be quietly dropped.
 */
export function Fold({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="border-t border-slate-100 pt-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex items-center gap-1.5 text-xs text-slate-400 transition hover:text-slate-600"
      >
        <ChevronRight size={13} className={open ? "rotate-90 transition" : "transition"} />
        {label}
      </button>
      <div className={open ? "mt-2 space-y-4" : "hidden"}>{children}</div>
    </div>
  )
}
