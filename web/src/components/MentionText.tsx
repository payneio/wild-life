import { memo } from "react"
import Markdown, { type Components } from "react-markdown"
import remarkBreaks from "remark-breaks"
import remarkGfm from "remark-gfm"
import { cn } from "@/lib/utils"
import { AuthImage } from "@/components/AuthImage"
import { MentionChip } from "@/components/MentionChip"
import { remarkSplitLists } from "@/components/remarkSplitLists"
import type { EntityType } from "@/services/api/types"

const MENTION_HREF = /^(\w+):([0-9a-fA-F-]{36})$/
const MOMENT_IMAGE = /^moment-image:([0-9a-fA-F-]{36})$/
const IMG_CLS = "my-2 max-h-96 max-w-full rounded-lg border border-slate-200"

const SAFE_SCHEME = /^(https?|mailto|tel):/i

/**
 * Which hrefs survive to the DOM.
 *
 * react-markdown's default transform drops any scheme it doesn't know, which
 * would take our `person:<uuid>` mentions and `moment-image:<uuid>` with it — so
 * this used to be a passthrough. A passthrough is fine for text you wrote, and
 * not fine here: event descriptions are authored by whoever emailed you the
 * invite, and `[Join](javascript:…)` would render as a clickable link. So
 * allow-list instead: the two internal forms, ordinary web/mail/phone links,
 * and anything relative. Everything else renders as inert text.
 */
function safeUrl(url: string): string {
  if (MENTION_HREF.test(url) || MOMENT_IMAGE.test(url)) return url
  if (url.startsWith("moment-image:pending")) return url
  if (SAFE_SCHEME.test(url)) return url
  return /^[a-z][a-z0-9+.-]*:/i.test(url) ? "" : url // bare scheme → drop; relative → keep
}

// Minimal markdown styling (no @tailwindcss/typography in this app).
//
// Blocks carry no margins of their own; the space between them is set once, by
// FLOW on whatever holds them. A blank line is what separates two blocks in
// markdown, so that space is a line — at a few pixels, a blank line you typed
// did not show (2026-12-01). A heading stays close to what it heads.
const FLOW = "[&>*+*]:mt-[1lh] [&>:is(h1,h2,h3)+*]:mt-1"

const COMPONENTS: Components = {
  h1: ({ children }) => <h1 className="text-lg font-semibold text-slate-900">{children}</h1>,
  h2: ({ children }) => <h2 className="text-base font-semibold text-slate-900">{children}</h2>,
  h3: ({ children }) => <h3 className="text-sm font-semibold text-slate-800">{children}</h3>,
  p: ({ children }) => <p className="leading-relaxed">{children}</p>,
  ul: ({ children }) => <ul className="list-disc space-y-0.5 pl-5">{children}</ul>,
  ol: ({ children, start }) => (
    <ol start={start} className="list-decimal space-y-0.5 pl-5">
      {children}
    </ol>
  ),
  li: ({ children }) => <li className={cn("leading-relaxed", FLOW)}>{children}</li>,
  strong: ({ children }) => <strong className="font-semibold text-slate-900">{children}</strong>,
  em: ({ children }) => <em className="italic">{children}</em>,
  blockquote: ({ children }) => (
    <blockquote className={cn("border-l-2 border-slate-200 pl-3 text-slate-500 italic", FLOW)}>{children}</blockquote>
  ),
  // Block code (fenced) lives inside <pre> and scrolls horizontally — never wraps,
  // so formatting/long tokens stay intact. Inline code keeps its pill and *may*
  // wrap a long token (it can't scroll within a line).
  code: ({ className, children }) => {
    const text = Array.isArray(children) ? children.join("") : String(children ?? "")
    const isBlock = /language-/.test(className ?? "") || text.includes("\n")
    if (isBlock) return <code className="font-mono text-[0.85em] text-slate-800">{children}</code>
    return (
      <code className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[0.85em] text-slate-700 [overflow-wrap:anywhere]">
        {children}
      </code>
    )
  },
  pre: ({ children }) => (
    <pre className="max-w-full overflow-x-auto whitespace-pre rounded-lg border border-slate-200 bg-slate-50 p-3">
      {children}
    </pre>
  ),
  hr: () => <hr className="border-slate-100" />,
  // Invite bodies carry real schedules (a Derby Days day-by-day, a rental-car
  // confirmation), so the grid has to survive. Scrolls rather than squeezing —
  // these arrive with columns sized for an email client, not a side pane.
  table: ({ children }) => (
    <div className="max-w-full overflow-x-auto">
      <table className="w-full border-collapse text-left text-[0.9em]">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="border-b border-slate-200">{children}</thead>,
  tr: ({ children }) => <tr className="border-b border-slate-100 last:border-0">{children}</tr>,
  th: ({ children }) => (
    <th className="px-2 py-1 font-semibold text-slate-900 [overflow-wrap:anywhere]">{children}</th>
  ),
  td: ({ children }) => (
    <td className="px-2 py-1 align-top text-slate-700 [overflow-wrap:anywhere]">{children}</td>
  ),
  img: ({ src, alt }) => {
    const s = typeof src === "string" ? src : ""
    const m = s.match(MOMENT_IMAGE)
    if (m) return <AuthImage imageId={m[1]} alt={typeof alt === "string" ? alt : undefined} />
    if (s.startsWith("moment-image:pending"))
      return <span className="my-2 inline-block rounded bg-slate-100 px-2 py-1 text-xs text-slate-400">🖼 image (uploads on save)</span>
    return <img src={s} alt={alt ?? ""} className={IMG_CLS} />
  },
  a: ({ href, children }) => {
    const m = href?.match(MENTION_HREF)
    if (m) {
      const label = String(Array.isArray(children) ? children.join("") : (children ?? "")).replace(/^@/, "")
      return <MentionChip type={m[1] as EntityType} id={m[2]} label={label} />
    }
    return (
      <a
        href={href}
        target="_blank"
        rel="noreferrer"
        className="text-indigo-600 hover:underline [overflow-wrap:anywhere]"
      >
        {children}
      </a>
    )
  },
}

const PLUGINS = [remarkGfm]
const WITH_BREAKS = [remarkGfm, remarkBreaks, remarkSplitLists]

/**
 * Render a note body as markdown with clickable @-mention chips.
 *
 * Memoized on `children`: markdown parsing is expensive and a journal renders
 * many bodies at once, so skip the re-parse when a note's text is unchanged
 * (e.g. when a sibling note updates). `COMPONENTS` is a module constant, so the
 * only meaningful props are the body string and `keepBreaks`.
 *
 * `keepBreaks` renders a single newline as a line break. A field you type into
 * means one by Enter; a moment body does not get it, because a third of the
 * reflections were imported from journal files wrapped at a fixed width, where a
 * newline is the wrapping and standard markdown's joining is the right reading.
 * For the same reason it also ends a list at a blank line (`remarkSplitLists`).
 */
export const MentionText = memo(function MentionText({
  children,
  keepBreaks = false,
}: {
  children: string
  keepBreaks?: boolean
}) {
  return (
    <div className={cn("text-sm text-slate-700 [overflow-wrap:anywhere]", FLOW)}>
      <Markdown
        remarkPlugins={keepBreaks ? WITH_BREAKS : PLUGINS}
        components={COMPONENTS}
        urlTransform={safeUrl}
      >
        {children}
      </Markdown>
    </div>
  )
})
