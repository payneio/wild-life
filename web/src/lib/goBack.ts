import { useNavigate } from "react-router-dom"

/**
 * Return to where you came from, or to `fallback` on a cold open.
 *
 * `idx` is react-router's own count of entries it pushed in this tab, so above
 * zero means the previous entry is a page of this app — `navigate(-1)` cannot
 * leave it.
 */
export function useGoBack(fallback: string): () => void {
  const navigate = useNavigate()
  return () => {
    const idx = (window.history.state as { idx?: number } | null)?.idx ?? 0
    if (idx > 0) navigate(-1)
    else navigate(fallback)
  }
}
