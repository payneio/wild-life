import { useRef, useState, type ReactNode } from "react"
import { AutoTextarea } from "@/components/AutoTextarea"
import { EntityCombobox } from "@/components/EntityCombobox"
import { MentionText } from "@/components/MentionText"
import { GHOST } from "@/components/record/styles"
import { cn } from "@/lib/utils"
import { mentionStartAt, mentionToken, type MentionResult } from "@/services/api/mentions"

/**
 * Prose, edited where it is read: rendered as markdown at rest, its source while
 * you are in it, saved when you leave.
 *
 * The one way text is edited in place — record fields, a Log entry, a task's
 * resolution — so none of them carries an Edit button and a Save the others
 * lack (2026-10-12: the resolution had both, the description above it neither).
 * Not the read/edit toggle the architecture rejects: that gates a whole record;
 * here clicking the words puts you in them.
 *
 * `mentions` offers `@` completion. Only a moment's text asks for it, because
 * only there does a mention become a link that the named thing's backlinks read
 * (S4, S25); in a field it would draw a chip that its target never hears of.
 * `onAttach` takes a pasted or dropped image and returns its markdown token.
 */
export function ProseEditor({
  value,
  onSave,
  placeholder = "—",
  minRows = 4,
  joinLines = false,
  mentions = false,
  onAttach,
  atRest = (r) => r,
  className,
}: {
  value: string
  onSave: (text: string) => void
  placeholder?: string
  minRows?: number
  /** Standard markdown's reading of a single newline (joined), for text
   *  imported wrapped at a fixed width; otherwise Enter is a line break. */
  joinLines?: boolean
  mentions?: boolean
  onAttach?: (file: File) => Promise<string>
  /** Wraps the rendered form — a Log entry clamps it; the editor is never
   *  clamped, since text you are writing must all be in view. */
  atRest?: (rendered: ReactNode) => ReactNode
  className?: string
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(value)
  const [mentionAt, setMentionAt] = useState<number | null>(null)
  const ta = useRef<HTMLTextAreaElement>(null)
  // The draft follows the server while you are not in it.
  const [synced, setSynced] = useState(value)
  if (!editing && value !== synced) {
    setSynced(value)
    setDraft(value)
  }

  const begin = () => {
    // A drag that selected text to copy is reading, not a request to edit.
    if (window.getSelection()?.toString()) return
    setEditing(true)
  }
  const commit = (text: string) => {
    if (text !== value) onSave(text)
  }

  const insertMention = (r: MentionResult) => {
    if (mentionAt == null) return
    const next = `${draft.slice(0, mentionAt)}${mentionToken(r)} ${draft.slice(mentionAt + 1)}`
    setDraft(next)
    setMentionAt(null)
    setTimeout(() => ta.current?.focus(), 0)
  }

  const attach = async (files: File[]) => {
    if (!onAttach) return
    let next = draft
    for (const f of files) {
      const at = ta.current?.selectionStart ?? next.length
      next = `${next.slice(0, at)}\n\n${await onAttach(f)}\n\n${next.slice(at)}`
    }
    setDraft(next)
    commit(next)
  }
  const images = (list: Iterable<File | null>) =>
    Array.from(list).filter((f): f is File => !!f && f.type.startsWith("image/"))

  if (!editing)
    return (
      <div
        role="textbox"
        tabIndex={0}
        className={cn(GHOST, "cursor-text leading-relaxed", className)}
        // A link or a mention in the text is followed, and a control around it
        // — a Log entry's "Show more" — is pressed; neither is a request to edit.
        onClick={(e) => !(e.target as HTMLElement).closest("a,button") && begin()}
        onFocus={(e) => e.target === e.currentTarget && begin()}
      >
        {/* The draft, not the value: what you just wrote, until the server's
            copy arrives to replace it. */}
        {draft.trim() ? (
          atRest(<MentionText keepBreaks={!joinLines}>{draft}</MentionText>)
        ) : (
          <span className="text-slate-400">{placeholder}</span>
        )}
      </div>
    )

  return (
    <div className="relative">
      <AutoTextarea
        ref={ta}
        autoFocus
        rows={minRows}
        value={draft}
        placeholder={placeholder}
        className={cn(GHOST, "resize-none overflow-hidden leading-relaxed", className)}
        onChange={(e) => {
          setDraft(e.target.value)
          if (mentions) setMentionAt(mentionStartAt(e.target.value, e.target.selectionStart))
        }}
        onBlur={() => {
          commit(draft)
          // Choosing from the picker blurs the text; you are still in it.
          if (mentionAt == null) setEditing(false)
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape" && mentionAt == null) e.currentTarget.blur()
        }}
        onPaste={(e) => {
          const files = images(Array.from(e.clipboardData?.items ?? []).map((it) => it.getAsFile()))
          if (onAttach && files.length) {
            e.preventDefault()
            void attach(files)
          }
        }}
        onDrop={(e) => {
          const files = images(e.dataTransfer?.files ?? [])
          if (onAttach && files.length) {
            e.preventDefault()
            void attach(files)
          }
        }}
      />
      {mentionAt != null && (
        <div className="absolute left-2 top-full z-20 mt-1">
          <EntityCombobox
            intent="reference"
            onSelect={insertMention}
            onClose={() => {
              setMentionAt(null)
              ta.current?.focus()
            }}
          />
        </div>
      )}
    </div>
  )
}
