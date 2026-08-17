import { createContext, useContext } from "react"

/**
 * The jot dock: open or closed, and nothing else.
 *
 * It writes to the whiteboard, not to a moment. A thought you have not
 * categorised is not an act that happened — it is text you have not dealt with
 * yet — so it goes in the one scratch buffer you re-read, and becomes a real
 * object only when you rewrite it as one (`api/docs/domain.md` → *Occurrence*;
 * S1, S2). There was once a `capture` kind and an inbox behind this dock; the
 * rewrite is the filter now, and it is deliberate.
 *
 * Writing *about* something still has exactly one place — the Log band on that
 * thing's record — which is why nothing here names a subject.
 */
export interface FloatingNoteState {
  open: boolean
  minimized: boolean
  openNote: () => void
  close: () => void
  setMinimized: (v: boolean) => void
}

export const FloatingNoteContext = createContext<FloatingNoteState | null>(null)

export function useFloatingNote(): FloatingNoteState {
  const ctx = useContext(FloatingNoteContext)
  if (!ctx) throw new Error("useFloatingNote must be used within FloatingNoteProvider")
  return ctx
}
