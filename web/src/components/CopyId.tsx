import { useState } from "react"
import { Check, Copy } from "lucide-react"
import { cn } from "@/lib/utils"
import { showActionToast } from "@/lib/toast"

/**
 * A task's id, onto the clipboard — for naming it to an agent, a CLI or a URL
 * (2026-10-09). On a board row, without opening the task; on the task's page,
 * because that is where you are when you decide to hand it on (2026-12-01).
 */
export function CopyId({ id, className }: { id: string; className?: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      type="button"
      title="Copy the task's id"
      aria-label="Copy id"
      onClick={() => {
        void navigator.clipboard?.writeText(id).then(
          () => showActionToast("Copied the task's id"),
          () => showActionToast("Couldn't copy — the browser refused", undefined, "error"),
        )
        setCopied(true)
        setTimeout(() => setCopied(false), 1200)
      }}
      className={cn("shrink-0", className)}
    >
      {copied ? <Check size={14} className="text-emerald-600" /> : <Copy size={14} />}
    </button>
  )
}
