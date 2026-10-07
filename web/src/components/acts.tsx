import { useState, type ReactNode } from "react"
import { MoreHorizontal } from "lucide-react"
import { Button } from "@/components/ui/primitives"
import { cn } from "@/lib/utils"

/**
 * The parts of a record that says what is true and offers acts — task, effort
 * and area pages alike. A fact appears only once it says something; tapping it
 * opens what changes it. Rare acts go behind one "⋯", each named by what you are
 * doing. See `entities/task/Work.tsx` for the reasoning and the evidence.
 */

export type Tone = "plain" | "accent" | "warn" | "late"

const TONES: Record<Tone, string> = {
  plain: "bg-slate-100 text-slate-700",
  accent: "bg-indigo-50 text-indigo-700",
  warn: "bg-amber-50 text-amber-800",
  late: "bg-red-50 text-red-700",
}

/** One fact. With `onOpen` it is the way into what changes it. */
export function Fact({
  children,
  tone = "plain",
  onOpen,
}: {
  children: ReactNode
  tone?: Tone
  onOpen?: () => void
}) {
  const cls = cn("rounded-full px-2.5 py-1 text-xs", TONES[tone])
  return onOpen ? (
    <button type="button" onClick={onOpen} className={cn(cls, "hover:brightness-95")}>
      {children}
    </button>
  ) : (
    <span className={cls}>{children}</span>
  )
}

/** The line of facts; nothing at all when none is set. */
export function Facts({ children, testId }: { children: ReactNode[]; testId?: string }) {
  const shown = children.filter(Boolean)
  if (shown.length === 0) return null
  return (
    <div data-testid={testId} className="flex flex-wrap gap-1.5">
      {shown}
    </div>
  )
}

/** "⋯": the rare acts, by name. Anchored right so it stays on a phone's screen. */
export function MoreActs({ items }: { items: [string, () => void][] }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="relative">
      <Button variant="ghost" size="sm" aria-label="More actions" onClick={() => setOpen((v) => !v)}>
        <MoreHorizontal size={16} />
      </Button>
      {open && (
        <>
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="absolute right-0 z-20 mt-1 w-56 rounded-xl border border-slate-200 bg-surface p-1 shadow-lg">
            {items.map(([label, act]) => (
              <button
                key={label}
                type="button"
                onClick={() => {
                  setOpen(false)
                  act()
                }}
                className="block w-full rounded-lg px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-50"
              >
                {label}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
