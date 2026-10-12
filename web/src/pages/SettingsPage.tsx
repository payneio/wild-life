import { useState } from "react"
import { Download } from "lucide-react"
import { Button, Field, Input } from "@/components/ui/primitives"
import { usePreference, useSetPreference } from "@/services/api/hooks"
import { apiClient, ApiError } from "@/services/api/client"
import { showActionToast } from "@/lib/toast"
import { cn } from "@/lib/utils"

interface CalendarPrefs {
  request_rsvp: boolean
  rsvp_options: string[]
  auto_send: boolean
  default_reminders: number[]
  organizer_from: string
  allow_propose_new_time: boolean
}

const ALL_RSVP_OPTIONS = ["accepted", "tentative", "declined"] as const

const DEFAULTS: CalendarPrefs = {
  request_rsvp: true,
  rsvp_options: ["accepted", "tentative", "declined"],
  auto_send: false,
  default_reminders: [1440, 60],
  organizer_from: "",
  allow_propose_new_time: false,
}

function Toggle({
  checked,
  onChange,
  label,
  hint,
}: {
  checked: boolean
  onChange: (v: boolean) => void
  label: string
  hint?: string
}) {
  return (
    <label className="flex items-start gap-3 py-2">
      <input
        type="checkbox"
        className="mt-0.5 h-4 w-4"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>
        <span className="text-sm font-medium text-slate-800">{label}</span>
        {hint && <span className="block text-xs text-slate-500">{hint}</span>}
      </span>
    </label>
  )
}

export function SettingsPage() {
  const { data } = usePreference<CalendarPrefs>("calendar")
  const setPref = useSetPreference("calendar")
  const [prefs, setPrefs] = useState<CalendarPrefs>(DEFAULTS)

  // Seed the editable form from the server value when it arrives (and if it
  // changes underneath us). "Adjust state during render" per React guidance —
  // the same pattern EditableRecord uses to re-sync from the server.
  const [syncedFrom, setSyncedFrom] = useState(data)
  if (data !== syncedFrom) {
    setSyncedFrom(data)
    if (data?.value) setPrefs({ ...DEFAULTS, ...data.value })
  }

  // Each setting saves as it changes, like every other field: a page-level
  // Save was the one place a change could be made and then lost by leaving
  // (S43 — set once, never asked again).
  const commit = (next: CalendarPrefs) => {
    setPrefs(next)
    setPref.mutate(next as unknown as Record<string, unknown>)
  }
  const set = <K extends keyof CalendarPrefs>(key: K, value: CalendarPrefs[K]) =>
    commit({ ...prefs, [key]: value })

  const toggleOption = (opt: string) =>
    set(
      "rsvp_options",
      prefs.rsvp_options.includes(opt)
        ? prefs.rsvp_options.filter((o) => o !== opt)
        : [...prefs.rsvp_options, opt],
    )

  const [exporting, setExporting] = useState(false)
  const exportData = async () => {
    setExporting(true)
    try {
      // Stream the whole store to a Blob and hand it to the browser as a
      // download — the file *is* the copy, so it never touches app state.
      const blob = await apiClient.getBlob("/export")
      // A wall-clock stamp for the filename only (the server also names the file
      // via Content-Disposition; this is the fallback for a.download).
      const d = new Date()
      const p = (n: number) => String(n).padStart(2, "0")
      const stamp = `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}`
      const url = URL.createObjectURL(blob)
      const a = document.createElement("a")
      a.href = url
      a.download = `wild-life-export-${stamp}.json`
      a.click()
      URL.revokeObjectURL(url)
      showActionToast("Export downloaded")
    } catch (e) {
      showActionToast(e instanceof ApiError ? `Export failed (${e.status})` : "Export failed")
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-8 p-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Settings</h1>
        <p className="text-sm text-slate-500" role="status">
          Calendar &amp; invitations
          {setPref.isPending ? " · saving…" : setPref.isError ? " · not saved" : setPref.isSuccess ? " · saved" : ""}
        </p>
      </div>

      <section className="space-y-1 rounded-2xl border border-slate-200 bg-surface p-5">
        <h2 className="mb-2 text-sm font-semibold text-slate-800">Invitations</h2>

        <Toggle
          label="Request RSVPs"
          hint="Ask guests to respond when you invite them."
          checked={prefs.request_rsvp}
          onChange={(v) => set("request_rsvp", v)}
        />
        <Toggle
          label="Send automatically"
          hint="Send invitations as soon as you add guests, without a confirmation."
          checked={prefs.auto_send}
          onChange={(v) => set("auto_send", v)}
        />

        <Field label="RSVP responses offered" className="pt-2">
          <div className="flex flex-wrap gap-1.5">
            {ALL_RSVP_OPTIONS.map((opt) => {
              const on = prefs.rsvp_options.includes(opt)
              return (
                <button
                  key={opt}
                  type="button"
                  onClick={() => toggleOption(opt)}
                  className={cn(
                    "rounded-full border px-2.5 py-1 text-xs capitalize transition-colors",
                    on
                      ? "border-indigo-600 bg-indigo-600 text-on-accent"
                      : "border-slate-300 text-slate-600 hover:border-slate-400",
                  )}
                >
                  {opt}
                </button>
              )
            })}
          </div>
        </Field>

        <Field label="Organizer address" className="pt-2">
          <Input
            value={prefs.organizer_from}
            placeholder="you@example.com (defaults to your Proton address)"
            onChange={(e) => setPrefs((p) => ({ ...p, organizer_from: e.target.value }))}
            onBlur={() => {
              if (prefs.organizer_from !== (data?.value?.organizer_from ?? DEFAULTS.organizer_from)) commit(prefs)
            }}
          />
        </Field>
      </section>

      <section className="space-y-3 rounded-2xl border border-slate-200 bg-surface p-5">
        <h2 className="text-sm font-semibold text-slate-800">Your data</h2>
        <p className="text-xs text-slate-500">
          Download everything — every area, task, moment, person, metric and
          note — as a single JSON file. Your own copy, portable and re-loadable.
        </p>
        <Button variant="secondary" onClick={exportData} disabled={exporting}>
          <Download size={14} /> {exporting ? "Preparing…" : "Export all data"}
        </Button>
      </section>
    </div>
  )
}
