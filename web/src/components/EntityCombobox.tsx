import { PickerBody } from "@/components/graph/PickerBody"
import type { Body } from "@/services/api/crud"
import type { MentionResult, PickerIntent } from "@/services/api/mentions"
import type { EntityType } from "@/services/api/types"

/** Typeahead over mentionable entities, in a plain bordered box (the picker
 *  without the overlay). Optionally restrict to one type / exclude an id.
 *  `intent` is required — see `PickerIntent`.
 *
 *  `allowCreate` is passed straight through: a picker that can only find what
 *  already exists sends you to another page to make the thing you are in the
 *  middle of naming, and you lose the sentence you were writing. */
export function EntityCombobox({
  onSelect,
  onClose,
  placeholder = "Search people, places, projects…",
  type,
  excludeId,
  intent,
  allowCreate = false,
  createDefaults,
}: {
  onSelect: (r: MentionResult) => void
  onClose?: () => void
  placeholder?: string
  type?: EntityType
  excludeId?: string
  intent: PickerIntent
  allowCreate?: boolean
  createDefaults?: Body
}) {
  return (
    <div className="w-72 rounded-lg border border-slate-200 bg-surface shadow-lg">
      <PickerBody
        onSelect={onSelect}
        onClose={onClose}
        placeholder={placeholder}
        type={type}
        excludeId={excludeId}
        intent={intent}
        allowCreate={allowCreate}
        createDefaults={createDefaults}
        listClassName="max-h-64"
      />
    </div>
  )
}
