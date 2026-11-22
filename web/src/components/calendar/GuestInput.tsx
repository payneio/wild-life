import { useMemo, useState } from "react"
import { people } from "@/services/api/hooks"
import { cn } from "@/lib/utils"

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** One address someone can be invited at, and whose it is. */
interface Suggestion {
  email: string
  name: string
}

/**
 * The box you invite someone from: type a name or an address, and the people
 * you know who match are offered, one row per address they have.
 *
 * A guest list is addresses — iCalendar's ATTENDEE is a mailto, and that is
 * what the record stores — so choosing a person adds their address, and an
 * address nobody in People has is taken as typed. The two used to be separate
 * controls, a text box and a "Person" button, and when occasions got their own
 * page only the text box came along, so inviting someone meant remembering
 * their address (2026-11-22).
 */
export function GuestInput({
  invited,
  onAdd,
}: {
  /** Addresses already on the list, which are not offered again. */
  invited: string[]
  onAdd: (email: string) => void
}) {
  const all = people.useList().data
  const [text, setText] = useState("")
  const [active, setActive] = useState(0)
  const [hint, setHint] = useState<string | null>(null)

  const addresses = useMemo<Suggestion[]>(
    () =>
      (all ?? []).flatMap((p) =>
        (p.emails ?? [])
          .map((e) => e.value?.trim())
          .filter((v): v is string => !!v)
          .map((email) => ({ email, name: p.name })),
      ),
    [all],
  )

  const q = text.trim().toLowerCase()
  const taken = new Set(invited.map((a) => a.toLowerCase()))
  const matches = q
    ? addresses
        .filter(
          (s) =>
            !taken.has(s.email.toLowerCase()) &&
            (s.name.toLowerCase().includes(q) || s.email.toLowerCase().includes(q)),
        )
        // Names that start with what you typed first: "mel" means Melissa
        // before it means Pamela.
        .sort(
          (a, b) =>
            Number(!a.name.toLowerCase().startsWith(q)) -
              Number(!b.name.toLowerCase().startsWith(q)) || a.name.localeCompare(b.name),
        )
        .slice(0, 8)
    : []

  const add = (email: string) => {
    if (!taken.has(email.toLowerCase())) onAdd(email)
    setText("")
    setActive(0)
    setHint(null)
  }

  // Enter takes the highlighted person if there is one, else what was typed —
  // which has to be an address, since a name alone cannot be invited.
  const commit = () => {
    if (matches[active]) return add(matches[active].email)
    if (!q) return
    if (!EMAIL_RE.test(text.trim())) {
      setHint("No one by that name has an address on file — type one to invite them.")
      return
    }
    add(text.trim())
  }

  return (
    <div className="relative">
      <input
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setActive(0)
          setHint(null)
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault()
            setActive((i) => Math.min(i + 1, matches.length - 1))
          } else if (e.key === "ArrowUp") {
            e.preventDefault()
            setActive((i) => Math.max(i - 1, 0))
          } else if (e.key === "Enter" || e.key === ",") {
            e.preventDefault()
            commit()
          } else if (e.key === "Escape") {
            setText("")
          }
        }}
        // A typed address is kept when you leave the box, as before; a partial
        // name is not, because it names no one yet.
        onBlur={() => EMAIL_RE.test(text.trim()) && add(text.trim())}
        placeholder="Invite someone — a name or an email…"
        role="combobox"
        aria-expanded={matches.length > 0}
        aria-controls="guest-suggestions"
        aria-autocomplete="list"
        className="w-full rounded-lg border border-slate-200 bg-surface px-3 py-1.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
      />
      {matches.length > 0 && (
        <ul
          id="guest-suggestions"
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-y-auto rounded-lg border border-slate-200 bg-surface py-1 shadow-lg"
        >
          {matches.map((s, i) => (
            <li
              key={s.email}
              role="option"
              aria-selected={i === active}
              // Before the input's blur, so the click is not lost to it.
              onMouseDown={(e) => {
                e.preventDefault()
                add(s.email)
              }}
              onMouseEnter={() => setActive(i)}
              className={cn(
                "flex cursor-pointer items-baseline justify-between gap-3 px-3 py-1.5 text-sm",
                i === active && "bg-slate-50",
              )}
            >
              <span className="font-medium text-slate-800">{s.name}</span>
              <span className="truncate text-xs text-slate-400">{s.email}</span>
            </li>
          ))}
        </ul>
      )}
      {hint && <p className="mt-1 text-[11px] text-amber-600">{hint}</p>}
    </div>
  )
}
