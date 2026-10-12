import { ProseEditor } from "@/components/ProseEditor"
import { relinkMentions } from "@/services/api/mentions"
import { momentImageToken, uploadMomentImage } from "@/services/api/momentImages"
import type { Moment } from "@/services/api/types"

/**
 * A moment's text, edited where it is read — on its page, in a Log, under a
 * task's ending. `@` names something, and the save carries the links the text
 * now implies, so the named thing's backlinks agree with the words (S4, S25).
 */
export function MomentProse({
  moment,
  save,
  placeholder,
  minRows,
  joinLines,
  atRest,
}: {
  moment: Pick<Moment, "id" | "body" | "links">
  /** One PATCH: the text and the links it implies, together. */
  save: (body: { body: string; links: ReturnType<typeof relinkMentions> }) => void
  placeholder?: string
  minRows?: number
  joinLines?: boolean
  atRest?: Parameters<typeof ProseEditor>[0]["atRest"]
}) {
  const before = moment.body ?? ""
  return (
    <ProseEditor
      value={before}
      onSave={(after) => save({ body: after, links: relinkMentions(moment.links ?? [], before, after) })}
      placeholder={placeholder}
      minRows={minRows}
      joinLines={joinLines}
      atRest={atRest}
      mentions
      onAttach={async (file) => momentImageToken((await uploadMomentImage(moment.id, file)).id)}
    />
  )
}
