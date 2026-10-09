import { useEffect, useMemo, useRef, useState } from "react"
import { useLocation } from "react-router-dom"
import { useQueryClient } from "@tanstack/react-query"
import { AutoTextarea } from "@/components/AutoTextarea"
import { EntityCombobox } from "@/components/EntityCombobox"
import { MentionText } from "@/components/MentionText"
import { apiClient } from "@/services/api/client"
import { useMeetingNotes } from "@/services/api/meetingNotes"
import {
  mentionStartAt,
  mentionToken,
  mergeLinks,
  type MentionResult,
} from "@/services/api/mentions"
import { momentImageToken, uploadMomentImage } from "@/services/api/momentImages"
import { nowInstant } from "@/lib/date"
import { cn } from "@/lib/utils"
import type { Moment } from "@/services/api/types"

/** How long typing must pause before it is saved. */
const SETTLE_MS = 800

type Status = "idle" | "saving" | "saved" | "failed"

/**
 * Notes taken in a meeting — one document, saved as you type (S33).
 *
 * Not the Log's composer. A meeting is written *during*: you type, stop, go
 * back and fix a line, and a Post button in the middle of that both interrupts
 * it and cuts it into separate entries. So this is a document that saves itself
 * when you pause, and says so — S39 asks that a save which failed never look
 * like one that worked, which matters more once there is no button to watch.
 *
 * A meeting that is still only a projection has no row to write about. The
 * first save asks `ensureMeeting` for one — writing about a Thursday is the
 * thing that happens to it — and the notes are filed there.
 *
 * Its time is when you started writing, not noon: a note taken inside a timed
 * event belongs inside it on the timeline.
 */
export function MeetingNotes(props: {
  meetingId: string | null
  /** Give a projected meeting a row, and answer its id. */
  ensureMeeting?: () => Promise<string>
  autoFocus?: boolean
}) {
  const { notes, loading } = useMeetingNotes(props.meetingId)
  // Seeded once from what is stored, by mounting after it has loaded. Never
  // again: a refetch landing mid-sentence would otherwise put back what you
  // were in the middle of replacing.
  if (loading) return null
  return <NotesEditor {...props} stored={notes ?? null} />
}

function NotesEditor({
  meetingId,
  ensureMeeting,
  autoFocus,
  stored,
}: {
  meetingId: string | null
  ensureMeeting?: () => Promise<string>
  autoFocus?: boolean
  stored: Moment | null
}) {
  const qc = useQueryClient()
  const notes = stored
  const [text, setText] = useState(stored?.body ?? "")
  // The document's id for rendering (the anchor a timeline link lands on);
  // the ref below is what saves read, so a save in flight and the next
  // keystroke agree without waiting for a render.
  const [anchor, setAnchor] = useState<string | null>(stored?.id ?? null)
  const [editing, setEditing] = useState(!!autoFocus)
  // Arrived from a link to these notes (the timeline): bring them into view.
  const { hash } = useLocation()
  const sectionRef = useRef<HTMLElement>(null)
  const linked = !!stored && hash === `#m-${stored.id}`
  useEffect(() => {
    if (linked) sectionRef.current?.scrollIntoView({ block: "start", behavior: "smooth" })
  }, [linked])
  const [status, setStatus] = useState<Status>("idle")
  const [mentionAt, setMentionAt] = useState<number | null>(null)
  const taRef = useRef<HTMLTextAreaElement>(null)
  // The document being written, once it exists — a ref, so a save in flight
  // and the next keystroke agree on it without waiting for a render.
  const docId = useRef<string | null>(stored?.id ?? null)
  const creating = useRef<Promise<string> | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const dirty = useRef(false)

  const links = useMemo(() => mergeLinks(text, []), [text])

  async function ensureDoc(body: string): Promise<string> {
    if (docId.current) return docId.current
    if (!creating.current) {
      creating.current = (async () => {
        const meeting = meetingId ?? (ensureMeeting ? await ensureMeeting() : null)
        if (!meeting) throw new Error("no meeting to file the notes on")
        const made = await apiClient.post<Moment>("/moments", {
          kind: "observation",
          started_at: nowInstant(),
          all_day: false,
          title: null,
          body,
          links: [
            { role: "subject", entity_type: "moment", entity_id: meeting },
            ...mergeLinks(body, []).map((r) => ({
              role: "mention",
              entity_type: r.type,
              entity_id: r.id,
            })),
          ],
        })
        docId.current = made.id
        setAnchor(made.id)
        return made.id
      })().finally(() => {
        creating.current = null
      })
    }
    return creating.current
  }

  async function save(body: string) {
    dirty.current = false
    setStatus("saving")
    try {
      const existed = !!docId.current
      const id = await ensureDoc(body)
      if (existed) {
        // Links go wholesale (`PATCH /moments`), so the subject rides along
        // with the mentions or the notes would come unfiled from the meeting.
        const subject = notes?.links.find((l) => l.role === "subject") ?? null
        await apiClient.patch(`/moments/${id}`, {
          body,
          links: [
            ...(subject ? [subject] : []),
            ...(notes?.links ?? []).filter((l) => l.role !== "subject" && l.role !== "mention"),
            ...mergeLinks(body, []).map((r) => ({
              role: "mention",
              entity_type: r.type,
              entity_id: r.id,
            })),
          ],
        })
      }
      // Dirty again if typing resumed while this was in flight; the next pause
      // saves it.
      setStatus(dirty.current ? "saving" : "saved")
      void qc.invalidateQueries({ queryKey: ["moments"] })
    } catch {
      dirty.current = true
      setStatus("failed")
    }
  }

  function schedule(body: string) {
    dirty.current = true
    setStatus("saving")
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => void save(body), SETTLE_MS)
  }

  function flush() {
    if (timer.current) clearTimeout(timer.current)
    timer.current = null
    if (dirty.current) void save(text)
  }

  // Leaving with words unsaved is the one way to lose them; say so.
  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty.current) e.preventDefault()
    }
    window.addEventListener("beforeunload", warn)
    return () => window.removeEventListener("beforeunload", warn)
  }, [])
  // And on leaving the page inside the app, save what is pending.
  const flushRef = useRef(flush)
  useEffect(() => {
    flushRef.current = flush
  })
  useEffect(() => () => flushRef.current(), [])

  function onChange(e: React.ChangeEvent<HTMLTextAreaElement>) {
    const val = e.target.value
    setText(val)
    setMentionAt(mentionStartAt(val, e.target.selectionStart))
    schedule(val)
  }

  function insertMention(r: MentionResult) {
    if (mentionAt == null) return
    const next = `${text.slice(0, mentionAt)}${mentionToken(r)} ${text.slice(mentionAt + 1)}`
    setText(next)
    setMentionAt(null)
    schedule(next)
    setTimeout(() => taRef.current?.focus(), 0)
  }

  async function attach(files: File[]) {
    const images = files.filter((f) => f.type.startsWith("image/"))
    if (!images.length) return
    setStatus("saving")
    try {
      const id = await ensureDoc(text)
      let next = text
      for (const f of images) {
        const img = await uploadMomentImage(id, f)
        const at = taRef.current?.selectionStart ?? next.length
        next = `${next.slice(0, at)}\n\n${momentImageToken(img.id)}\n\n${next.slice(at)}`
      }
      setText(next)
      schedule(next)
    } catch {
      setStatus("failed")
    }
  }

  return (
    <section
      ref={sectionRef}
      id={anchor ? `m-${anchor}` : undefined}
      className="space-y-1.5 scroll-mt-24"
      aria-label="Notes"
    >
      <div className="flex items-baseline justify-between">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">Notes</h3>
        <span
          className={cn("text-[11px]", status === "failed" ? "text-red-600" : "text-slate-400")}
          role="status"
        >
          {status === "saving"
            ? "Saving…"
            : status === "saved"
              ? "Saved"
              : status === "failed"
                ? "Not saved — keep typing or click away to retry"
                : ""}
        </span>
      </div>
      <div className="relative">
        {editing ? (
          <AutoTextarea
            ref={taRef}
            autoFocus
            value={text}
            onChange={onChange}
            onBlur={() => {
              flush()
              if (mentionAt == null) setEditing(false)
            }}
            onPaste={(e) => {
              const files = Array.from(e.clipboardData?.items ?? [])
                .map((it) => it.getAsFile())
                .filter((f): f is File => !!f && f.type.startsWith("image/"))
              if (files.length) {
                e.preventDefault()
                void attach(files)
              }
            }}
            onDrop={(e) => {
              const files = Array.from(e.dataTransfer?.files ?? [])
              if (files.some((f) => f.type.startsWith("image/"))) {
                e.preventDefault()
                void attach(files)
              }
            }}
            onDragOver={(e) => e.preventDefault()}
            placeholder="Notes from this meeting — they save as you type. @ to name someone."
            className="min-h-48 w-full rounded-lg border border-slate-300 bg-surface px-4 py-3 text-[15px] leading-relaxed outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
          />
        ) : (
          <div
            role="textbox"
            tabIndex={0}
            onClick={() => setEditing(true)}
            onFocus={() => setEditing(true)}
            className="min-h-24 cursor-text rounded-lg border border-transparent px-4 py-3 text-[15px] leading-relaxed hover:border-slate-200"
          >
            {text.trim() ? (
              <MentionText>{text}</MentionText>
            ) : (
              <span className="text-slate-400">Take notes — they save as you type.</span>
            )}
          </div>
        )}
        {mentionAt != null && (
          <div className="absolute left-2 top-full z-20 mt-1">
            <EntityCombobox
              intent="reference"
              onSelect={insertMention}
              onClose={() => {
                setMentionAt(null)
                taRef.current?.focus()
              }}
            />
          </div>
        )}
      </div>
      {links.length > 0 && (
        <p className="text-[11px] text-slate-400">
          Mentions {links.map((r) => r.label).join(", ")}
        </p>
      )}
    </section>
  )
}
