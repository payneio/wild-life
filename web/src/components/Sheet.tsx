import { useEffect, type ReactNode } from "react"
import { X } from "lucide-react"

/**
 * One act's controls, summoned by naming the act.
 *
 * A bottom sheet on a phone, where the thumb is; a small centred dialog on a
 * wide screen. Its content stays mounted while hidden — `entities/coverage.test`
 * asserts every field a record carries is rendered somewhere, and a field that
 * exists only after a tap is one that can be dropped without anything noticing
 * (the reason `Fold` does the same).
 */
export function Sheet({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean
  title: string
  onClose: () => void
  children: ReactNode
}) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose()
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [open, onClose])

  return (
    <div className={open ? undefined : "hidden"}>
      <div className="fixed inset-0 z-40 bg-slate-900/30" onClick={onClose} />
      <div
        role="dialog"
        aria-label={title}
        className="fixed inset-x-0 bottom-0 z-50 max-h-[85vh] space-y-4 overflow-y-auto rounded-t-2xl bg-surface p-4 pb-8 shadow-xl sm:inset-x-auto sm:bottom-auto sm:left-1/2 sm:top-24 sm:w-[28rem] sm:-translate-x-1/2 sm:rounded-2xl sm:pb-4"
      >
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-800">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded p-1 text-slate-400 hover:text-slate-700"
          >
            <X size={16} />
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}
