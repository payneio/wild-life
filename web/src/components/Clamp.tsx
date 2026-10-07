import { useEffect, useRef, useState, type ReactNode } from "react"

/**
 * Show the first few lines of something long, and the rest on request.
 *
 * A Log entry was always drawn in full, so one 13-point meeting summary filled
 * screens and the Log of a busy effort ran to seventeen (2026-10-07). Clipped,
 * the page reads as a list of entries again; the whole entry is one click away,
 * and the permalink still opens it whole. Only offers "more" when there is more:
 * a short entry is measured and left alone.
 */
export function Clamp({
  children,
  maxHeight = 160,
  open = false,
}: {
  children: ReactNode
  /** Pixels shown before clipping — about six lines of body text. */
  maxHeight?: number
  /** Start expanded (a focused or permalinked entry). */
  open?: boolean
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [overflows, setOverflows] = useState(false)
  const [expanded, setExpanded] = useState(open)
  // Observed, not measured once: an entry mounted in a hidden tab is 0px tall
  // until the tab shows, and an image grows it when it loads.
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const measure = () => {
      if (el.offsetHeight > 0) setOverflows(el.offsetHeight > maxHeight + 24)
    }
    measure()
    if (typeof ResizeObserver === "undefined") return
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [maxHeight])
  const clipped = overflows && !expanded
  return (
    <div>
      <div className="relative overflow-hidden" style={clipped ? { maxHeight } : undefined}>
        {/* The content's own height, which the clip above does not change. */}
        <div ref={ref}>{children}</div>
        {clipped && (
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-10 bg-gradient-to-t from-surface to-transparent" />
        )}
      </div>
      {overflows && (
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="mt-1 text-xs font-medium text-indigo-600 hover:underline"
        >
          {expanded ? "Show less" : "Show more"}
        </button>
      )}
    </div>
  )
}
