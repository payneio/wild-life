import { useRef, useState } from "react"
import { createPortal } from "react-dom"
import { ChevronDown, ChevronUp, GripHorizontal, NotebookPen, X } from "lucide-react"
import { AutoTextarea } from "@/components/AutoTextarea"
import { Button } from "@/components/ui/primitives"
import { cn } from "@/lib/utils"
import { usePersistentState } from "@/lib/persistentState"
import { useFloatingNote } from "@/notes/floatingNoteContext"
import { useAppendWhiteboard } from "@/services/api/hooks"

const isDesktop = () =>
  typeof window !== "undefined" && window.matchMedia("(min-width: 1024px)").matches

/**
 * The jot dock — S1's eight seconds.
 *
 * Portaled to `body` so it escapes page clipping and survives navigation,
 * draggable by its header on desktop, collapsible to a pill. It appends to the
 * whiteboard and nothing else: no kind, no subject, no record. A thought you
 * have not categorised is not an act that happened, and there is no inbox for it
 * to wait in — you re-read the buffer and rewrite what matters as a real object.
 *
 * The text is held in `localStorage` until the append succeeds, and cleared only
 * then. S39 is the scenario about losing what was in this buffer, and the jot
 * path is now the commonest way into it, so a failed write must leave the words
 * where you can see them rather than report success and drop them.
 */
export function FloatingNoteWindow() {
  const { open, minimized, close, setMinimized } = useFloatingNote()
  const append = useAppendWhiteboard()
  // Persisted, so a reload — or a failed save you walked away from — does not
  // take the thought with it.
  const [text, setText] = usePersistentState<string>("floating_note_draft", "")
  const [failed, setFailed] = useState(false)

  const [pos, setPos] = usePersistentState<{ left: number; top: number } | null>(
    "floating_note_pos",
    null,
  )
  const drag = useRef<{ dx: number; dy: number } | null>(null)

  function onPointerDown(e: React.PointerEvent<HTMLElement>) {
    // Don't start a drag (and grab the pointer) when a header control is
    // clicked — that capture would eat the button's click.
    if ((e.target as HTMLElement).closest("button")) return
    if (!isDesktop()) return
    const box = e.currentTarget.parentElement?.getBoundingClientRect()
    if (!box) return
    drag.current = { dx: e.clientX - box.left, dy: e.clientY - box.top }
    e.currentTarget.setPointerCapture?.(e.pointerId)
  }
  function onPointerMove(e: React.PointerEvent<HTMLElement>) {
    if (!drag.current) return
    const maxLeft = Math.max(8, window.innerWidth - 380 - 8)
    const maxTop = Math.max(8, window.innerHeight - 48) // keep the header on-screen
    setPos({
      left: Math.min(maxLeft, Math.max(8, e.clientX - drag.current.dx)),
      top: Math.min(maxTop, Math.max(8, e.clientY - drag.current.dy)),
    })
  }
  function onPointerUp(e: React.PointerEvent<HTMLElement>) {
    drag.current = null
    e.currentTarget.releasePointerCapture?.(e.pointerId)
  }

  if (!open) return null

  async function jot() {
    const body = text.trim()
    if (!body || append.isPending) return
    try {
      await append.mutateAsync(body)
    } catch {
      setFailed(true)
      return
    }
    setText("")
    setFailed(false)
    close()
  }

  return createPortal(
    <div
      className={cn(
        "fixed z-[55] flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-surface shadow-floating",
        // Mobile: a bottom sheet, lifted clear of the bottom nav. Desktop: docked bottom-right.
        "inset-x-2 bottom-16 lg:inset-x-auto lg:bottom-4 lg:right-4 lg:top-auto lg:w-[380px]",
      )}
      style={
        pos && isDesktop()
          ? { left: pos.left, top: pos.top, right: "auto", bottom: "auto" }
          : undefined
      }
    >
      <header
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        className="flex select-none items-center gap-2 border-b border-slate-100 bg-slate-50/70 px-3 py-2 lg:cursor-move"
      >
        <NotebookPen size={14} className="shrink-0 text-slate-400" />
        <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-700">
          Jot
        </span>
        <GripHorizontal size={14} className="hidden shrink-0 text-slate-300 lg:block" />
        <button
          type="button"
          title={minimized ? "Expand" : "Minimize"}
          onClick={() => setMinimized(!minimized)}
          className="rounded p-1 text-slate-400 transition hover:bg-slate-200/60 hover:text-slate-700"
        >
          {minimized ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </button>
        <button
          type="button"
          title="Close"
          onClick={close}
          className="rounded p-1 text-slate-400 transition hover:bg-slate-200/60 hover:text-red-600"
        >
          <X size={15} />
        </button>
      </header>
      {!minimized && (
        <div className="space-y-2 p-3">
          <AutoTextarea
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Jot it down…"
            rows={3}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                e.preventDefault()
                void jot()
              }
            }}
            className="w-full resize-none rounded-lg border border-slate-200 bg-surface p-2 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
          />
          {failed && (
            <p className="text-xs text-rose-600">
              Couldn’t save — your words are still here. Try again.
            </p>
          )}
          <div className="flex items-center justify-between">
            <span className="text-[11px] text-slate-400">to the whiteboard</span>
            <Button onClick={() => void jot()} disabled={!text.trim() || append.isPending}>
              Jot
            </Button>
          </div>
        </div>
      )}
    </div>,
    document.body,
  )
}
