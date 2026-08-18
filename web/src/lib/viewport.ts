import { useSyncExternalStore } from "react"

/** Tailwind's `lg`. Kept as one string so the JS test and the CSS agree. */
const DESKTOP = "(min-width: 1024px)"

/**
 * Is the viewport at Tailwind's `lg` breakpoint or wider?
 *
 * **For picking *which* frame to mount, never for hiding one.** Four surfaces
 * used to render both frames and hide one with `hidden lg:block` / `lg:hidden`.
 * CSS hides an element; it does not unmount a component — so both were live,
 * with two of every hook, two composers holding two drafts, and two `Escape`
 * listeners on `window`. Both fired: pressing Escape on a calendar event called
 * `navigate(-1)` twice and went back *two* entries, so closing an event you had
 * opened from the grid landed you on Today.
 *
 * `useSyncExternalStore` rather than an effect: the first paint has to already
 * know, or the wrong frame mounts and the right one replaces it — and for a
 * frame holding a text field that is a remount, which is the draft gone.
 */
export function useIsDesktop(): boolean {
  return useSyncExternalStore(subscribe, snapshot, serverSnapshot)
}

const query = () => window.matchMedia(DESKTOP)

function subscribe(onChange: () => void) {
  const mql = query()
  mql.addEventListener("change", onChange)
  return () => mql.removeEventListener("change", onChange)
}

const snapshot = () => query().matches
// No SSR here; this exists only for the hydration signature.
const serverSnapshot = () => true
