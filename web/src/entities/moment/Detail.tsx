import { X } from "lucide-react"
import { Record, RecordSection } from "@/components/record/Record"
import { HomePicker } from "@/components/graph/HomePicker"
import { Series } from "@/components/calendar/Series"
import { MentionChip } from "@/components/MentionChip"
import { useFields } from "@/components/record/context"
import { recordFields } from "@/components/record/typed"
import { MomentDischarges } from "@/components/MomentDischarges"
import { MomentGenerates } from "@/components/MomentGenerates"
import { isProse, KIND_LABEL } from "@/lib/moments"
import { REGISTRY } from "@/services/api/registry"
import { useEntityResolver } from "@/services/api/mentions"
import { OccasionDetail } from "@/entities/moment/Occasion"
import { Description, Provenance, When, WrittenBy } from "@/entities/moment/parts"
import { Fold } from "@/components/record/Fold"
import type { Entity, EntityType, Moment, MomentLink, MomentRole } from "@/services/api/types"

const F = recordFields<Moment>()

/** Roles in the order a reader wants them: what it's about, then who and where,
 *  then what it merely touched. */
const ROLE_ORDER: { role: MomentRole; label: string }[] = [
  { role: "subject", label: "About" },
  { role: "participant", label: "With" },
  { role: "place", label: "At" },
  { role: "mention", label: "Mentions" },
]

/**
 * What the moment involves — the whole of its filing, in one control.
 *
 * Involvement replaces rootedness: there is no privileged owner column, so an
 * appointment can concern the program *and* the medication without choosing.
 * Adding here writes a `subject`, because that is the involvement a reader can
 * assert about a row in front of them; `participant` and `place` are written by
 * the surfaces that know them (a visit's fence) and are shown and removable but
 * not invented here. The one surface that *does* need to invent a participant is
 * the occasion, which has its own control for it.
 */
function Involvement() {
  const { row, save } = useFields(["links"])
  const resolve = useEntityResolver()
  const links = (row.links as MomentLink[] | null) ?? []

  const set = (next: MomentLink[]) => save({ links: next })
  const add = (type: EntityType, id: string) => {
    if (links.some((l) => l.role === "subject" && l.entity_type === type && l.entity_id === id))
      return
    set([...links, { role: "subject", entity_type: type, entity_id: id }])
  }
  const drop = (l: MomentLink) =>
    set(links.filter((x) => !(x.role === l.role && x.entity_type === l.entity_type && x.entity_id === l.entity_id)))

  return (
    <div className="space-y-2">
      {ROLE_ORDER.map(({ role, label }) => {
        const rows = links.filter((l) => l.role === role)
        if (rows.length === 0) return null
        return (
          <div key={role} className="flex flex-wrap items-center gap-1.5">
            <span className="w-16 shrink-0 text-xs text-slate-400">{label}</span>
            {rows.map((l) => (
              <span key={`${l.entity_type}:${l.entity_id}`} className="flex items-center gap-1">
                <MentionChip
                  type={l.entity_type}
                  id={l.entity_id}
                  label={resolve(l.entity_type, l.entity_id) ?? "…"}
                />
                <button
                  type="button"
                  className="text-slate-300 transition hover:text-red-600"
                  title="Remove"
                  onClick={() => drop(l)}
                >
                  <X size={11} />
                </button>
              </span>
            ))}
          </div>
        )
      })}
      <HomePicker
        label="About…"
        placeholder="What else does this concern? (any area, project, person…)"
        onPick={add}
      />
    </div>
  )
}

/**
 * A moment: something that happened, or that you intend to happen.
 *
 * The two time bands are separate columns rather than two record types, because
 * **tense is not a type** — a planned lunch and a lunch you ate differ by which
 * is filled, and both may be set at once (the delta between "planned two hours"
 * and "took four" is the only way estimation ever improves).
 *
 * Tense is not a type; it is *state*, and `ui-architecture.md` makes a
 * representation `f(object, intent, context, space, state, device)`. That is why
 * `occasion` branches to its own layout here rather than accumulating `kind ===`
 * conditionals inside this one: it is the only kind with a span, a place, a
 * guest list and a series, and a layout that served it alongside a dose ordered
 * itself by the schema because it had nothing else to order itself by.
 */
export function MomentDetail({
  entity,
  onClose,
  onDelete,
}: {
  entity: Entity
  onClose: () => void
  onDelete?: () => void
}) {
  if ((entity as Moment).kind === "occasion")
    return <OccasionDetail entity={entity} onClose={onClose} onDelete={onDelete} />
  if (isProse((entity as Moment).kind))
    return <ProseDetail entity={entity} onClose={onClose} onDelete={onDelete} />

  return (
    <Record
      def={REGISTRY.moment}
      entity={entity}
      onClose={onClose}
      onDelete={onDelete}
      omit={["rule_id", "occurrence_at"]}
    >
      <RecordSection>
        <F.Title field="title" placeholder="Untitled" />
      </RecordSection>

      <When />
      {(entity as Moment).rule_id && <Series ruleId={(entity as Moment).rule_id!} />}

      <RecordSection title="Involves">
        <Involvement />
      </RecordSection>

      <WrittenBy />

      {/* The two directions an act relates to commitment: what it finished, and
          what it started. Both were data with no way in — discharges are the
          numerator of the audit, generates the denominator, and neither is
          derivable from the other. */}
      <RecordSection title="What this finished" columns={false}>
        <MomentDischarges momentId={entity.id} />
      </RecordSection>

      <RecordSection title="What came out of this" columns={false}>
        <MomentGenerates momentId={entity.id} />
      </RecordSection>

      <Description />

      <Fold label="Times">
        <RecordSection title="What happened">
          <F.DateTime field="started_at" label="Started" />
          <F.DateTime field="ended_at" label="Ended" />
          <F.Checkbox field="all_day" label="All day" />
        </RecordSection>

        {/* Deciding not to do something is an act and is recorded. Letting a
            date pass is a silence, and *that* is derived. */}
        <RecordSection title="Withdrawn">
          <F.DateTime field="withdrawn_at" label="Withdrawn at" />
          <F.Text field="withdrawal_reason" label="Because" />
        </RecordSection>
      </Fold>

      <Provenance label={KIND_LABEL[(entity as Moment).kind]} />
    </Record>
  )
}

/**
 * Writing, on its own page: the words first, then what they are about.
 *
 * The generic layout put a note's text under "Description", below two empty
 * commitment panels, beneath a title reading "Untitled" — a note shown as the
 * metadata of itself (2026-10-09). A note is its text. The title is optional,
 * so it reads as an invitation rather than as a missing name, and what the
 * writing finished or started follows it, because S23 asks for that from a
 * meeting's notes, not instead of them.
 */
function ProseDetail({
  entity,
  onClose,
  onDelete,
}: {
  entity: Entity
  onClose: () => void
  onDelete?: () => void
}) {
  const m = entity as Moment
  return (
    <Record
      def={REGISTRY.moment}
      entity={entity}
      onClose={onClose}
      onDelete={onDelete}
      omit={["rule_id", "occurrence_at"]}
    >
      <RecordSection>
        <F.Title field="title" placeholder="Title (optional)" />
      </RecordSection>
      <RecordSection title="About">
        <Involvement />
      </RecordSection>
      <RecordSection columns={false}>
        <F.Textarea field="body" label="" minRows={8} placeholder="Write…" joinLines />
      </RecordSection>
      <When />
      <WrittenBy />

      <RecordSection title="What this finished" columns={false}>
        <MomentDischarges momentId={m.id} />
      </RecordSection>
      <RecordSection title="What came out of this" columns={false}>
        <MomentGenerates momentId={m.id} />
      </RecordSection>

      <Fold label="Times">
        <RecordSection title="When it was written">
          <F.DateTime field="started_at" label="At" />
          <F.DateTime field="ended_at" label="Until" />
          <F.Checkbox field="all_day" label="All day" />
        </RecordSection>
        <RecordSection title="Withdrawn">
          <F.DateTime field="withdrawn_at" label="Withdrawn at" />
          <F.Text field="withdrawal_reason" label="Because" />
        </RecordSection>
      </Fold>

      <Provenance label={KIND_LABEL[m.kind]} />
    </Record>
  )
}
