import { useCallback, useEffect, useRef, useState } from "react"
import { useNavigate } from "react-router-dom"
import { Bell } from "lucide-react"
import { PickerOverlay } from "@/components/graph/PickerOverlay"
import { agoLabel, type Instant } from "@/lib/date"
import { cn } from "@/lib/utils"
import { useMarkNotificationsRead, useNotifications } from "@/services/api/hooks"
import type { AppNotification } from "@/services/api/types"
import { disablePush, enablePush, getPushState, type PushState } from "@/services/push"

/**
 * The header bell — what the app told you, and whether it may tell this device
 * (S50).
 *
 * It used to be only the push toggle, so a notification that left the lock
 * screen was gone: on 2026-09-22 a work alert reached the phone and nothing in
 * the app could say what it had been. The list is the bell's job now; the push
 * switch moved to the foot of the list, one tap further away, because it is set
 * once per device (S43) while the list is read every day.
 */
export function NotificationsMenu() {
  const [open, setOpen] = useState(false)
  const anchor = useRef<HTMLButtonElement>(null)
  const getAnchor = useCallback(() => anchor.current, [])
  const close = useCallback(() => setOpen(false), [])
  const { data } = useNotifications()
  const unread = data?.unread ?? 0

  return (
    <>
      <button
        ref={anchor}
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        aria-expanded={open}
        title="Notifications"
        className={cn(
          "relative flex h-9 w-9 items-center justify-center rounded-lg transition",
          open
            ? "bg-slate-100 text-slate-800"
            : "text-slate-500 hover:bg-slate-100 hover:text-slate-800",
        )}
      >
        <Bell size={18} />
        {unread > 0 && (
          <span className="absolute right-0.5 top-0.5 min-w-4 rounded-full bg-indigo-600 px-1 text-center text-[10px] font-semibold leading-4 text-white">
            {unread > 9 ? "9+" : unread}
          </span>
        )}
      </button>
      {open && (
        <PickerOverlay getAnchor={getAnchor} onClose={close} minWidth={352}>
          <NotificationsPanel onNavigate={close} />
        </PickerOverlay>
      )}
    </>
  )
}

/** "now" / "12m" / "3h", then the chip-width day distance ("2d", "3w"). */
function whenLabel(at: string): string {
  const mins = Math.floor((Date.now() - Date.parse(at)) / 60_000)
  if (mins < 1) return "now"
  if (mins < 60) return `${mins}m`
  if (mins < 24 * 60) return `${Math.floor(mins / 60)}h`
  return agoLabel(at as Instant) ?? ""
}

function NotificationsPanel({ onNavigate }: { onNavigate: () => void }) {
  const { data, isLoading } = useNotifications()
  const markRead = useMarkNotificationsRead()
  const navigate = useNavigate()
  const items = data?.items ?? []
  const unread = data?.unread ?? 0

  const openOne = (n: AppNotification) => {
    if (!n.read_at) markRead.mutate([n.id])
    // "/" is "nowhere in particular" (a work alert has no page here): mark it
    // read and stay, rather than dropping you on Home.
    if (n.url && n.url !== "/") {
      navigate(n.url)
      onNavigate()
    }
  }

  return (
    <div className="flex max-h-[70vh] flex-col">
      <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-2.5">
        <h2 className="text-sm font-semibold text-slate-800">Notifications</h2>
        {unread > 0 && (
          <button
            type="button"
            onClick={() => markRead.mutate(undefined)}
            className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
          >
            Mark all read
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <p className="px-4 py-6 text-center text-sm text-slate-500">
          {isLoading
            ? "Loading…"
            : "Nothing yet. Reminders, the morning digest and work alerts land here."}
        </p>
      ) : (
        <ul className="min-h-0 flex-1 divide-y divide-slate-100 overflow-y-auto">
          {items.map((n) => (
            <li key={n.id}>
              <button
                type="button"
                onClick={() => openOne(n)}
                className="flex w-full gap-3 px-4 py-2.5 text-left transition hover:bg-slate-50"
              >
                <span
                  aria-hidden
                  className={cn(
                    "mt-1.5 h-2 w-2 shrink-0 rounded-full",
                    n.read_at ? "bg-transparent" : "bg-indigo-500",
                  )}
                />
                <span className="min-w-0 flex-1">
                  <span className="flex items-baseline gap-2">
                    <span
                      className={cn(
                        "min-w-0 flex-1 truncate text-sm",
                        n.read_at ? "text-slate-600" : "font-medium text-slate-900",
                      )}
                    >
                      {n.title}
                    </span>
                    <span className="shrink-0 text-xs text-slate-400">
                      {whenLabel(n.created_at)}
                    </span>
                  </span>
                  {n.body && (
                    <span className="line-clamp-2 block text-xs text-slate-500">
                      {n.body}
                    </span>
                  )}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}

      <div className="border-t border-slate-200 px-4 py-2.5">
        <PushSwitch />
      </div>
    </div>
  )
}

/** Whether *this device* receives push — the bell's old job, per browser. */
function PushSwitch() {
  const [state, setState] = useState<PushState>("default")
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    void getPushState().then(setState)
  }, [])

  if (state === "unsupported")
    return <p className="text-xs text-slate-500">This browser can't receive push notifications.</p>

  const on = state === "subscribed"
  const denied = state === "denied"

  const toggle = async () => {
    if (busy || denied) return
    setBusy(true)
    try {
      setState(on ? await disablePush() : await enablePush())
    } catch {
      setState(await getPushState())
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex items-center justify-between gap-3">
      <span className="min-w-0">
        <span className="block text-sm text-slate-700">Push on this device</span>
        {denied && (
          <span className="block text-xs text-slate-500">Blocked in browser settings</span>
        )}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label="Push on this device"
        onClick={toggle}
        disabled={busy || denied}
        className={cn(
          "relative h-5 w-9 shrink-0 rounded-full transition",
          on ? "bg-indigo-600" : "bg-slate-300",
          (busy || denied) && "opacity-50",
        )}
      >
        <span
          className={cn(
            "absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all",
            on ? "left-[18px]" : "left-0.5",
          )}
        />
      </button>
    </div>
  )
}
