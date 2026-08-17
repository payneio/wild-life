import { useCallback, useMemo, type ReactNode } from "react"
import { usePersistentState } from "@/lib/persistentState"
import { FloatingNoteContext, type FloatingNoteState } from "@/notes/floatingNoteContext"

/**
 * Holds the jot dock's open state across route changes. Mounted above the router
 * (in App.tsx) so it never resets on navigation; the window itself is rendered by
 * the always-mounted shell (`Layout`) so it lives inside the router.
 *
 * Open and minimized persist to localStorage, so a dock left open with unsent
 * text is still there after a reload — which matters more now that the dock is
 * where an uncategorised thought lives.
 */
export function FloatingNoteProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = usePersistentState<boolean>("floating_note_open", false)
  const [minimized, setMinimizedState] = usePersistentState<boolean>(
    "floating_note_min",
    false,
  )

  const openNote = useCallback(() => {
    setOpen(true)
    setMinimizedState(false)
  }, [setOpen, setMinimizedState])

  const close = useCallback(() => setOpen(false), [setOpen])
  const setMinimized = useCallback(
    (v: boolean) => setMinimizedState(v),
    [setMinimizedState],
  )

  const value = useMemo<FloatingNoteState>(
    () => ({ open, minimized, openNote, close, setMinimized }),
    [open, minimized, openNote, close, setMinimized],
  )

  return <FloatingNoteContext value={value}>{children}</FloatingNoteContext>
}
