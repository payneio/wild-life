import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/services/api/client"
import { createCrud, type Body } from "@/services/api/crud"
import { endOfDay, startOfDay, type CalendarDay, type Instant } from "@/lib/date"
import { slotKeyOf } from "@/lib/moments"
import { finalizePendingImages, type PendingImage } from "@/services/api/momentImages"
import type {
  Affiliation,
  Allergy,
  Area,
  DerivationInfo,
  DropCause,
  Evaluation,
  EntityType,
  GuestStatus,
  Outcome,
  InsurancePlan,
  Location,
  LocationVisit,
  Presence,
  TrackPoint,
  IngestStatus,
  PlaceCandidate,
  PromoteResult,
  Identification,
  Medication,
  Metric,
  MetricGroup,
  GroupMember,
  GroupReading,
  MergeableType,
  MetricEntry,
  Moment,
  MomentKind,
  MomentRole,
  Occurrence,
  CalendarRecord,
  RecurrenceScope,
  Organization,
  Person,
  Effort,
  Protocol,
  RegimenEntry,
  Review,
  JobStanding,
  NotificationList,
  ReviewDashboard,
  Routine,
  RoutineInstance,
  SeriesPoint,
  Task,
  Pause,
  Recipe,
  RecipeAim,
  RecipeApplied,
  RecipePractice,
  RecipeTask,
} from "@/services/api/types"

// --- CRUD resources ---
export const areas = createCrud<Area>("areas")
export const efforts = createCrud<Effort>("efforts")
/** Dated spans in which an effort, a protocol or a routine expects nothing. */
export const pauses = createCrud<Pause>("pauses")
/** Protocols not yet applied, and their parts (`models.recipes`). */
export const recipes = createCrud<Recipe>("recipes")
export const recipePractices = createCrud<RecipePractice>("recipe-practices")
export const recipeTasks = createCrud<RecipeTask>("recipe-tasks")
export const recipeAims = createCrud<RecipeAim>("recipe-aims")
export const tasks = createCrud<Task>("tasks")
export const people = createCrud<Person>("people")
export const organizations = createCrud<Organization>("organizations")
export const locations = createCrud<Location>("locations")
export const affiliations = createCrud<Affiliation>("affiliations")
export const routines = createCrud<Routine>("routines")
export const routineInstances = createCrud<RoutineInstance>("routine-instances")
export const outcomes = createCrud<Outcome>("outcomes")
export const metrics = createCrud<Metric>("metrics")
export const metricEntries = createCrud<MetricEntry>("metric-entries")
export const metricGroups = createCrud<MetricGroup>("metric-groups")
/** A life is a series of moments; everything above is their subject. */
export const moments = createCrud<Moment>("moments")

/**
 * Create a moment, then upload any images that were attached while composing (a
 * new moment has no id to attach to yet) and rewrite their body tokens to the
 * real refs. Returns a `(body, pending) => Promise<Moment>` submit handler.
 */
export function useCreateMomentWithImages() {
  const create = moments.useCreate()
  const update = moments.useUpdate()
  return async (body: Body, pending: PendingImage[]): Promise<Moment> => {
    const moment = await create.mutateAsync(body)
    if (pending.length) {
      const finalBody = await finalizePendingImages(moment.id, String(body.body ?? ""), pending)
      await update.mutateAsync({ id: moment.id, body: { body: finalBody } })
    }
    return moment
  }
}
export const reviews = createCrud<Review>("reviews")

// --- health domain ---
export const medications = createCrud<Medication>("medications")
export const protocols = createCrud<Protocol>("protocols")
export const insurancePlans = createCrud<InsurancePlan>("insurance-plans")
export const allergies = createCrud<Allergy>("allergies")

/** Today's regimen — routines due today (meds, supplements, activities, habits). */
export function useRegimen(day: CalendarDay) {
  return useQuery({
    queryKey: ["regimen", day],
    queryFn: () => apiClient.get<RegimenEntry[]>(`/regimen?date=${day}`),
  })
}

// --- review dashboard ---
/**
 * The standing of every scheduled job — S44.
 *
 * Polled rather than pushed: the failure this exists to surface is the machinery
 * not running, and a thing that has stopped does not send an event saying so.
 * Five minutes matches the tightest tick, so a break is at most two runs old by
 * the time the banner says it.
 */
export function useJobStandings() {
  return useQuery({
    queryKey: ["ops-jobs"],
    queryFn: () => apiClient.get<JobStanding[]>("/ops/jobs"),
    refetchInterval: 5 * 60 * 1000,
    // A ledger that cannot itself be read is not worth a red banner of its own.
    retry: false,
  })
}

/** The notification list behind the header bell (S50). Kept live by the SSE
 *  stream: every notification and every mark-read is a `notifications` change. */
export function useNotifications() {
  return useQuery({
    queryKey: ["notifications"],
    queryFn: () => apiClient.get<NotificationList>("/notifications", { limit: "30" }),
  })
}

/** Mark notifications read — the given ids, or every unread one when omitted. */
export function useMarkNotificationsRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (ids?: string[]) =>
      apiClient.post<{ unread: number }>("/notifications/read", { ids: ids ?? null }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  })
}

export function useReviewDashboard() {
  return useQuery({
    queryKey: ["review-dashboard"],
    queryFn: () => apiClient.get<ReviewDashboard>("/review-dashboard"),
  })
}

/**
 * Returns an `invalidate(...resources)` for custom (non-`createCrud`) mutations,
 * so their own writes refresh deterministically like the generic CRUD hooks.
 * Each resource string prefix-matches every list/detail/derived key under it.
 */
function useInvalidator() {
  const qc = useQueryClient()
  return (...resources: string[]) => {
    for (const r of resources) void qc.invalidateQueries({ queryKey: [r] })
  }
}

// --- entity merge (combine duplicates) ---
export interface MergePreview {
  total_references: number
  by_site: Record<string, number>
  note_bodies: number
}

export function useMergeEntities() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: {
      type: MergeableType
      survivor_id: string
      loser_id: string
      fill_fields?: boolean
    }) => apiClient.post("/merge", v),
    // Merge repoints references across many tables — invalidate everything.
    onSuccess: () => qc.invalidateQueries(),
  })
}

export function useMergePreview() {
  return useMutation({
    mutationFn: (v: { type: MergeableType; survivor_id: string; loser_id: string }) =>
      apiClient.post<MergePreview>("/merge/preview", v),
  })
}

export interface DuplicateGroup {
  type: EntityType
  members: { id: string; name: string }[]
}

export function useDuplicates(type?: EntityType) {
  return useQuery({
    queryKey: ["duplicates", type ?? "all"],
    queryFn: () =>
      apiClient.get<DuplicateGroup[]>("/merge/duplicates", type ? { type } : undefined),
  })
}

// --- whiteboard (one buffer, deliberately not an entity) ---
export interface WhiteboardRead {
  content: string
  version: number
  updated_at: string | null
}

export interface WhiteboardRevision {
  id: string
  version: number
  replaced_at: string
  size: number
  preview: string
}

export function useWhiteboard() {
  return useQuery({
    queryKey: ["whiteboard"],
    queryFn: () => apiClient.get<WhiteboardRead>("/whiteboard"),
  })
}

export function useSaveWhiteboard() {
  const qc = useQueryClient()
  return useMutation({
    // `base_version` is not optional, so a caller with no loaded buffer cannot
    // construct this argument. The type is the guard: the page cannot save what
    // it never read, which is the failure that emptied the buffer once.
    mutationFn: ({ content, base_version }: { content: string; base_version: number }) =>
      apiClient.put<WhiteboardRead>("/whiteboard", { content, base_version }),
    // Offline, the default `networkMode` would park each debounced save and
    // release the whole queue on reconnect — a burst of writes all claiming the
    // same base version, of which every one after the first is stale. Fail while
    // offline instead; the page holds the draft and saves it once, on reconnect.
    networkMode: "always",
    retry: false,
    // No SSE fan-out reaches this (it is unaudited by design), so seed the cache
    // from the response rather than waiting for an invalidation that never comes.
    onSuccess: (board) => qc.setQueryData(["whiteboard"], board),
  })
}

/**
 * Add a line without having read the buffer.
 *
 * Deliberately *not* expressible through `useSaveWhiteboard`: concatenating on
 * the client would be a read-modify-write over one shared row, and whatever the
 * other writer typed in between would be gone. The server appends under the row
 * lock, so there is no `base_version` here — an append cannot conflict.
 */
export function useAppendWhiteboard() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (text: string) =>
      apiClient.post<WhiteboardRead>("/whiteboard/append", { text }),
    networkMode: "always",
    retry: false,
    onSuccess: (board) => qc.setQueryData(["whiteboard"], board),
  })
}

/** What the buffer used to hold — most recently displaced first. */
export function useWhiteboardRevisions(enabled: boolean) {
  return useQuery({
    queryKey: ["whiteboard", "revisions"],
    queryFn: () => apiClient.get<WhiteboardRevision[]>("/whiteboard/revisions"),
    enabled,
  })
}

/** Every reading of a group, newest first, with its values.
 *  Keyed under "group-readings" because that is the table whose changes should
 *  refresh it — recording a reading fires that, not ["metric-groups"]. */
export function useGroupReadings(groupId: string | null) {
  return useQuery({
    queryKey: ["group-readings", "by-group", groupId],
    queryFn: () => apiClient.get<GroupReading[]>(`/metric-groups/${groupId}/readings`),
    enabled: !!groupId,
  })
}

/** The metrics in a group, in the order the form should ask for them. */
export function useGroupMembers(groupId: string | null) {
  return useQuery({
    queryKey: ["group-members", "by-group", groupId],
    queryFn: () =>
      apiClient.get<GroupMember[]>("/group-members", {
        group_id: groupId ?? undefined,
        sort: "position",
        limit: "200",
      }),
    enabled: !!groupId,
  })
}

/** Record one act of measuring: one moment, one context, N values. */
export function useRecordReading() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (v: {
      groupId: string
      recorded_at: Instant
      context?: string | null
      values: { metric_id: string; value: number }[]
    }) =>
      apiClient.post(`/metric-groups/${v.groupId}/readings`, {
        recorded_at: v.recorded_at,
        context: v.context ?? null,
        values: v.values,
      }),
    // The entries land in metric-entries, which is what charts and outcomes
    // read; the sitting may also meet a measurement step on Today.
    onSuccess: () =>
      invalidate("group-readings", "metric-entries", "outcomes", "regimen", "routines"),
  })
}

/** Replace a group's membership with exactly this ordered list. */
export function useSetGroupMembers() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (v: { groupId: string; metricIds: string[] }) =>
      apiClient.put(`/metric-groups/${v.groupId}/members`, { metric_ids: v.metricIds }),
    onSuccess: () => invalidate("group-members"),
  })
}

// --- a log's scope, and its year/month navigation ---
/**
 * Which stream a log shows.
 *
 * **The timeline of X is the moments linked to X**, so one shape answers a
 * program's band, a person's history and a medication's dose log. `kind` narrows
 * it to one act — the Journal is `reflection`, the Inbox is `capture` — which is
 * what lets a surface be defined by what it *is* rather than by what it lacks.
 */
export interface MomentScope {
  kind?: MomentKind
  linked_type?: string
  linked_id?: string
  /** Which involvements count. Repeatable server-side; see `TIMELINE_ROLES`. */
  role?: MomentRole[]
  /** An area's or effort's timeline widened to every effort under it. */
  beneath?: boolean
}

/**
 * The involvements that put a moment on a thing's **timeline**.
 *
 * `subject` is what it was about, `participant` who was there, `place` where. A
 * `mention` is the writing merely naming the thing, and belongs in the backlinks
 * panel instead — showing it in both is what once made 18 of 20 "mentioned in"
 * rows duplicate the list directly above them. Mirrors `TIMELINE_ROLES` in
 * `routers/moments.py`.
 */
export const TIMELINE_ROLES: MomentRole[] = ["subject", "participant", "place"]

const scopeParams = (s: MomentScope) => ({
  kind: s.kind,
  linked_type: s.linked_type,
  linked_id: s.linked_id,
  role: s.role,
  beneath: s.beneath ? "true" : undefined,
})
const scopeKey = (s: MomentScope) => [
  s.kind ?? "",
  s.linked_type ?? "",
  s.linked_id ?? "",
  (s.role ?? []).join(","),
  s.beneath ? "beneath" : "",
]

export interface CalendarBucket {
  year: number
  month: number
  count: number
}

/** Per-(year, month) counts for the stream's navigation rail. Scoped exactly the
 *  way the list is — a rail that disagrees with its stream is worse than none. */
export function useMomentsCalendar(scope: MomentScope, enabled = true) {
  return useQuery({
    queryKey: ["moments", "calendar", ...scopeKey(scope)],
    queryFn: () => apiClient.get<CalendarBucket[]>("/moments/calendar", scopeParams(scope)),
    enabled,
  })
}

/** One year of a scoped stream. `since`/`until` rather than a `year` param: the
 *  API places a moment by occurrence *or* window, and a single column couldn't.
 *
 *  The bounds are the local year. They were UTC, which put the last hours of 31
 *  December into the following year's request — so an evening entry vanished
 *  from the Log band of the year it belongs to. */
export function useMomentYear(scope: MomentScope, year: number | null, enabled = true) {
  return useQuery({
    queryKey: ["moments", "year", ...scopeKey(scope), year],
    queryFn: () =>
      apiClient.get<Moment[]>("/moments", {
        ...scopeParams(scope),
        ...(year === null
          ? {}
          : {
              since: startOfDay(`${year}-01-01` as CalendarDay),
              until: endOfDay(`${year}-12-31` as CalendarDay),
            }),
        limit: "500",
      }),
    enabled,
    placeholderData: keepPreviousData,
  })
}

/** The whole scoped corpus, fetched once for instant client-side search.
 *  `keepPreviousData` avoids flashing while the query key changes. */
export function useMomentCorpus(scope: MomentScope, enabled: boolean) {
  return useQuery({
    queryKey: ["moments", "corpus", ...scopeKey(scope)],
    queryFn: () =>
      apiClient.get<Moment[]>("/moments", { ...scopeParams(scope), limit: "2000" }),
    enabled,
    placeholderData: keepPreviousData,
    staleTime: 60_000,
  })
}

// --- global cross-entity search (/search) ---
export interface SearchHit {
  type: EntityType
  id: string
  label: string
  snippet: string | null
  rank: number
}

export function useSearch(q: string, opts?: { types?: string; limit?: number }) {
  return useQuery({
    queryKey: ["search", q, opts?.types ?? "", opts?.limit ?? 20],
    queryFn: () =>
      apiClient.get<SearchHit[]>("/search", {
        q,
        types: opts?.types,
        limit: String(opts?.limit ?? 20),
      }),
    enabled: q.length >= 3,
    placeholderData: keepPreviousData,
  })
}

/**
 * Moments that *mention* an entity — the backlinks panel.
 *
 * `role=mention` does server-side what the panel used to do by hand: a moment
 * whose subject is this entity already sits in its Log, and listing it again as
 * a backlink is what made 18 of 20 "mentioned in" rows duplicates. Roles are the
 * closed vocabulary that makes the distinction expressible at all.
 */
export function useMomentsMentioning(type: EntityType | null, id: string | null) {
  return useQuery({
    queryKey: ["moments", "mentioning", type, id],
    queryFn: () =>
      apiClient.get<Moment[]>("/moments", {
        linked_type: type ?? undefined,
        linked_id: id ?? undefined,
        role: "mention",
      }),
    enabled: !!type && !!id,
  })
}

// The three below each read from *two* tables (events + entity_links, or
// attendee_responses + sent_invites), and a query key has only one prefix — so
// the child-resource rule documented under "nested / relationship reads" can't
// be applied cleanly here. They stay keyed by the parent and lean on the
// explicit invalidate in their mutations; a real fix needs invalidation to
// accept a set of resources, not one prefix.

/**
 * Every moment a person was actually *at* — the people-graph payoff.
 *
 * `role=participant`, which is why the 325 self-edges had to go: when everything
 * listed Paul, "every moment with Melissa" was unanswerable. Not a subject link:
 * a meeting *with* someone and a note *about* them are different relations, and
 * flattening them is what the role vocabulary exists to prevent.
 */
export function usePersonOccasions(id: string | null) {
  return useQuery({
    queryKey: ["moments", "with-person", id],
    queryFn: () =>
      apiClient.get<Moment[]>("/moments", {
        linked_type: "person",
        linked_id: id ?? undefined,
        role: "participant",
        limit: "200",
      }),
    enabled: !!id,
  })
}

/** Per-guest invite + RSVP status for a hosted occasion (the Guests panel).
 *  Empty for a moment nothing has been shared about — the honest answer, since
 *  nobody was told and so nobody has a status. */
export function useMomentGuests(id: string | null) {
  return useQuery({
    queryKey: ["moments", id, "guests"],
    queryFn: () => apiClient.get<GuestStatus[]>(`/moments/${id}/guests`),
    enabled: !!id,
  })
}

/** What has been shared about a moment, or null — which is the default. */
export function useCalendarRecord(id: string | null) {
  return useQuery({
    queryKey: ["moments", id, "calendar-record"],
    queryFn: () => apiClient.get<CalendarRecord | null>(`/moments/${id}/calendar`),
    enabled: !!id,
  })
}

/**
 * Share a moment, or change what has been shared.
 *
 * Creating the projection *is* the sharing: privacy is structural here, so a
 * moment with no calendar record has nothing that can leave, and there is no
 * separate switch to forget.
 */
export function useShareMoment() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string } & Partial<CalendarRecord>) =>
      apiClient.patch<CalendarRecord>(`/moments/${id}/calendar`, body),
    onSuccess: () => invalidate("moments"),
  })
}

/** Send a shared occasion's pending REQUEST/CANCEL now. */
export function useSendInvites() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (momentId: string) =>
      apiClient.post<{ disabled: boolean; requests_sent: number; cancels_sent: number }>(
        `/moments/${momentId}/invites/send`,
        {},
      ),
    onSuccess: () => invalidate("moments"),
  })
}

/** Set my RSVP to a received invitation; the reply is emailed immediately. */
export function useSetRsvp() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      apiClient.post<Moment>(`/moments/${id}/rsvp`, { status }),
    onSuccess: () => invalidate("moments"),
  })
}

// --- preferences (generic single-user settings KV) ---
export function usePreference<T = Record<string, unknown>>(key: string) {
  return useQuery({
    queryKey: ["preferences", key],
    queryFn: () => apiClient.get<{ key: string; value: T }>(`/preferences/${key}`),
  })
}

export function useSetPreference(key: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (value: Record<string, unknown>) =>
      apiClient.put<{ key: string; value: Record<string, unknown> }>(
        `/preferences/${key}`,
        value,
      ),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["preferences", key] })
    },
  })
}

// --- nested / relationship reads ---
//
// A nested query's key MUST start with the resource whose *changes* should
// refresh it — the child, not the parent. The SSE stream invalidates by the
// changed row's table (`live.ts`), so `["metrics", id, "entries"]` never heard
// about a new metric entry: that fires `["metric-entries"]`. The endpoint the
// data comes from is irrelevant; what matters is what makes it stale.

// --- person <-> organization affiliations ---
export function usePersonAffiliations(personId: string | null) {
  return useQuery({
    queryKey: ["affiliations", "by-person", personId],
    queryFn: () => apiClient.get<Affiliation[]>(`/people/${personId}/affiliations`),
    enabled: !!personId,
  })
}

export function useOrganizationAffiliations(orgId: string | null) {
  return useQuery({
    queryKey: ["affiliations", "by-organization", orgId],
    queryFn: () => apiClient.get<Affiliation[]>(`/organizations/${orgId}/affiliations`),
    enabled: !!orgId,
  })
}

export function useSaveAffiliation() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: Body }) =>
      id
        ? apiClient.patch<Affiliation>(`/affiliations/${id}`, body)
        : apiClient.post<Affiliation>("/affiliations", body),
    onSuccess: () => invalidate("affiliations", "people", "organizations"),
  })
}

export function useDeleteAffiliation() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (id: string) => apiClient.delete<void>(`/affiliations/${id}`),
    onSuccess: () => invalidate("affiliations", "people", "organizations"),
  })
}

/** Visits derived inside one location, newest first.
 *
 *  Keyed under "location-visits" — the table whose changes make it stale — so
 *  arriving or leaving refreshes it over the SSE path. Read-only: visits are
 *  derived from readings, and the tick owns them. */
export function useLocationVisits(locationId: string | null) {
  return useQuery({
    queryKey: ["location-visits", "by-location", locationId],
    queryFn: () => apiClient.get<LocationVisit[]>(`/locations/${locationId}/visits`),
    enabled: !!locationId,
  })
}

/** Everywhere you were at one instant, innermost first.
 *
 *  A list, not a place: fences nest, so at any moment you are inside several.
 *  `places[0]` is the most specific answer and the tail is the breadcrumb. */
export function usePresence(at?: string) {
  return useQuery({
    queryKey: ["location-visits", "where-was-i", at ?? "now"],
    queryFn: () =>
      apiClient.get<Presence>(`/where-was-i${at ? `?at=${encodeURIComponent(at)}` : ""}`),
  })
}

/** Visits overlapping a window, for the day timeline. */
export function useVisitsBetween(fromIso: string, toIso: string) {
  return useQuery({
    queryKey: ["location-visits", "between", fromIso, toIso],
    queryFn: () =>
      apiClient.get<LocationVisit[]>(
        `/location-visits?entered_at__lte=${encodeURIComponent(toIso)}&limit=500`,
      ),
    // The API filters on entry; a visit that began earlier and is still running
    // overlaps this window too, so the tail is trimmed client-side.
    select: (rows) =>
      rows.filter((v) => v.exited_at === null || v.exited_at >= fromIso),
  })
}

/** Raw positions for a day's track. Keyed on "location-pings" so a new reading
 *  refreshes the line — the table name the SSE stream reports. */
export function useTrack(fromIso: string, toIso: string) {
  return useQuery({
    queryKey: ["location-pings", "track", fromIso, toIso],
    queryFn: () =>
      apiClient.get<TrackPoint[]>(
        `/location-pings?from=${encodeURIComponent(fromIso)}&to=${encodeURIComponent(toIso)}`,
      ),
  })
}

/** The review queue of proposed places. Keyed on the table name so a nightly
 *  recompute, a promote, or a dismissal all refresh it over the SSE path. */
export function usePlaceCandidates() {
  return useQuery({
    queryKey: ["place-candidates"],
    queryFn: () => apiClient.get<PlaceCandidate[]>("/place-candidates"),
  })
}

/** Ask what is at a candidate's coordinates. A button, not something that fires
 *  on render — the rule is that a coordinate leaves the box only when you ask,
 *  not that you should have to guess what the place is. */
export function useIdentifyCandidate() {
  return useMutation({
    mutationFn: (id: string) =>
      apiClient.post<Identification>(`/place-candidates/${id}/identify`, {}),
  })
}

export function usePromoteCandidate() {
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; name?: string; radius_m?: number }) =>
      apiClient.post<PromoteResult>(`/place-candidates/${id}/promote`, body),
  })
}

export function useDismissCandidate() {
  return useMutation({
    mutationFn: (id: string) =>
      apiClient.post<PlaceCandidate>(`/place-candidates/${id}/dismiss`, {}),
  })
}

/** Whether readings are still arriving at all — see IngestStatus on the API. */
export function useIngestStatus() {
  return useQuery({
    queryKey: ["location-pings", "status"],
    queryFn: () => apiClient.get<IngestStatus>("/location-status"),
  })
}

export function useMetricEntries(metricId: string | null) {
  return useQuery({
    queryKey: ["metric-entries", "by-metric", metricId],
    queryFn: () => apiClient.get<MetricEntry[]>(`/metrics/${metricId}/entries`),
    enabled: !!metricId,
  })
}

export function useRoutineInstances(routineId: string | null) {
  return useQuery({
    queryKey: ["routine-instances", "by-routine", routineId],
    queryFn: () => apiClient.get<RoutineInstance[]>(`/routines/${routineId}/instances`),
    enabled: !!routineId,
  })
}

/**
 * Drop a task between two of its siblings, optionally restatusing it.
 *
 * Anchors, not a number — the board knows what the row landed between, and the
 * server turns that into a position it alone can guarantee is unique. Carrying
 * `status` means a drag across a section boundary is one write, so the row
 * doesn't visibly land and then change again.
 */
export function useMoveTask() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: ({
      id,
      ...body
    }: {
      id: string
      after_id?: string | null
      before_id?: string | null
      status?: Task["status"] | null
    }) => apiClient.post<Task>(`/tasks/${id}/move`, body),
    onSuccess: () => invalidate("tasks"),
  })
}

/**
 * Re-derive this location's whole visit history from the ping log — S31.
 *
 * Promoting a place means everything **past and future** refers to it, and the
 * past half needs this: a fence drawn today explains where you were last month
 * only if the pings are replayed against it. The endpoint has existed since
 * fences did and nothing called it, so the only way to get history was to wait
 * for the nightly full rebuild of every location.
 *
 * Derived visits are rebuildable by definition (`source: 'derived'`), which is
 * what makes replaying safe — an authored moment is never touched.
 */
export function useRebuildVisits() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (id: string) =>
      apiClient.post<{ location_id: string; visits: number; detail?: string }>(
        `/locations/${id}/rebuild-visits`,
      ),
    onSuccess: () => invalidate("location-visits", "locations", "moments"),
  })
}


/**
 * Answer a request — S22.
 *
 * Not a status write. `POST /requests/{id}/resolve` also clears the block on a
 * task that was `waiting` on this request, and the detail used to set `status`
 * and `resolved_at` directly, so answering someone left the work they were
 * blocking still waiting. One fact, two writers, and the second one did less.
 */
export function useResolveRequest() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: ({ id, resolution }: { id: string; resolution?: string }) =>
      apiClient.post(`/requests/${id}/resolve`, { resolution: resolution ?? null }),
    onSuccess: () => invalidate("requests", "tasks", "review-dashboard"),
  })
}

/**
 * Record that a step was deliberately not taken, and why — S27.
 *
 * Not the same as leaving it unchecked. An unchecked step is a silence, and the
 * adherence detector counts silences; a skip leaves the denominator, so a
 * disciplined week off stops reporting as a compliance failure.
 */
export function useSkipRoutine() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: ({
      id,
      on,
      slot,
      reason,
    }: {
      id: string
      on?: string
      slot?: string
      reason?: string
    }) => {
      const q = new URLSearchParams()
      if (on) q.set("on", on)
      if (slot) q.set("slot", slot)
      if (reason) q.set("reason", reason)
      return apiClient.post(`/routines/${id}/skip?${q.toString()}`)
    },
    onSuccess: () => invalidate("routines", "routine-instances", "review-dashboard"),
  })
}

export interface DoseLog {
  medication_id?: string | null // required when there is no routine_id
  routine_id?: string | null // optional; pre-fills amount/unit/medication
  amount?: number | null // the dose taken (amount + unit)
  unit?: string | null
  slot?: string
  scheduled_date?: CalendarDay // LOCAL day of the intake (dayOf(taken_at))
  completed_at?: Instant // actual time taken
  context?: string | null // why this one went the way it did
}

/** Log a routine step or a dose (`POST /intakes`). The server decides whether
 *  it fills the day's slot or is an extra; undo is deleting the instance. */
export function useLogStep() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (body: DoseLog) => apiClient.post<RoutineInstance>("/intakes", body),
    onSuccess: () => invalidate("routines", "routine-instances"),
  })
}

// --- how a task ends ---
// Three acts, and the only ways a task stops being open: a status cannot end
// one (`api/docs/domain.md` -> *Endings are acts*). Each writes a moment, so the
// timeline and every Log refresh with the task.
export type TaskAct =
  | { act: "complete"; id: string; at?: Instant; by?: string; resolution?: string | null }
  | { act: "drop"; id: string; cause: DropCause; why?: string; at?: Instant }
  | { act: "reopen"; id: string }

export function useTaskAct() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: ({ act, id, ...body }: TaskAct) =>
      apiClient.post<Task>(`/tasks/${id}/${act}`, body),
    onSuccess: () => invalidate("tasks", "moments", "efforts"),
  })
}

// --- where an outcome actually stands ---
// Keyed under "outcomes" so an edit to the claim refreshes it; a *reading*
// changes the verdict without touching that row, which `DERIVED_FROM` in
// live.ts handles.
/** The readings, however they arise — typed in, or computed on read.
 *  Keyed under "metric-entries" so logging one refreshes the chart; a derived
 *  series has no entries to change, and recomputes when its inputs do. */
export function useMetricSeries(metricId: string | null) {
  return useQuery({
    queryKey: ["metric-entries", "series", metricId],
    queryFn: () => apiClient.get<SeriesPoint[]>(`/metrics/${metricId}/series`),
    enabled: !!metricId,
  })
}

export function useDerivations() {
  return useQuery({
    queryKey: ["derivations"],
    queryFn: () => apiClient.get<DerivationInfo[]>("/derivations"),
    staleTime: Infinity,
  })
}

/** The courses run against an outcome — what was tried, and when (S16). */
export function useOutcomeCourses(outcomeId: string | null) {
  return useQuery({
    // Under "outcomes" and "protocols" alike: serving and ending both move it.
    queryKey: ["outcomes", outcomeId, "protocols"],
    queryFn: () => apiClient.get<Protocol[]>(`/outcomes/${outcomeId}/protocols`),
    enabled: !!outcomeId,
  })
}

export function useOutcomeEvaluation(outcomeId: string | null) {
  return useQuery({
    queryKey: ["outcomes", outcomeId, "evaluation"],
    queryFn: () => apiClient.get<Evaluation>(`/outcomes/${outcomeId}/evaluation`),
    enabled: !!outcomeId,
  })
}

// --- person photos (multipart upload / delete) ---
export function useUploadPersonPhoto() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: ({ id, file }: { id: string; file: File }) => {
      const form = new FormData()
      form.append("file", file)
      return apiClient.postForm<Person>(`/people/${id}/photo`, form)
    },
    onSuccess: () => invalidate("people"),
  })
}

export function useDeletePersonPhoto() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (id: string) => apiClient.delete(`/people/${id}/photo`),
    onSuccess: () => invalidate("people"),
  })
}


// --- the calendar: one read path, expanded server-side ----------------------
/**
 * Everything on the calendar in a window, whatever produced it.
 *
 * The browser used to hold an RRULE library and expand 74 series itself, which
 * meant the calendar page was the only thing in the app that knew when a
 * recurring meeting happened. The server answers now, from a plain moment, a
 * wire rule it could not translate, or a rule of ours projected forward — and
 * this hook cannot tell which, which is the point.
 */
export function useOccurrences(
  range: { start?: Instant; end?: Instant },
  enabled = true,
) {
  return useQuery({
    queryKey: ["moments", "occurrences", range.start ?? "", range.end ?? ""],
    queryFn: () =>
      apiClient.get<Occurrence[]>("/occurrences", {
        since: range.start,
        until: range.end,
      }),
    enabled: enabled && !!range.start && !!range.end,
    placeholderData: keepPreviousData,
  })
}

/** A projection has no id of its own; a slot does. */
export const occurrenceKey = (o: Occurrence) =>
  `${o.moment_id ?? o.rule_id}:${slotKeyOf(o)}`

/** At an instant or on days: a start of one kind makes the occurrence timed or
 *  all-day, and the server clears the other pair. `end_day` is exclusive. */
export interface OccurrenceChanges {
  start_at?: Instant
  end_at?: Instant | null
  start_day?: CalendarDay
  end_day?: CalendarDay | null
  title?: string | null
  body?: string
}

/** Edit one occurrence, the following ones, or the whole series. */
export function useEditOccurrence() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: {
      scope: RecurrenceScope
      rule_id?: string | null
      moment_id?: string | null
      occurrence_at?: Instant | null
      occurrence_day?: CalendarDay | null
      changes: OccurrenceChanges
    }) => apiClient.patch<Occurrence>("/occurrences", v),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["moments"] })
      void qc.invalidateQueries({ queryKey: ["routines"] })
    },
  })
}

export function useDeleteOccurrence() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (v: {
      scope: RecurrenceScope
      rule_id?: string | null
      moment_id?: string | null
      occurrence_at?: Instant | null
      occurrence_day?: CalendarDay | null
    }) => {
      const q = new URLSearchParams({ scope: v.scope })
      if (v.rule_id) q.set("rule_id", v.rule_id)
      if (v.moment_id) q.set("moment_id", v.moment_id)
      if (v.occurrence_at) q.set("occurrence_at", v.occurrence_at)
      if (v.occurrence_day) q.set("occurrence_day", v.occurrence_day)
      return apiClient.delete<void>(`/occurrences?${q.toString()}`)
    },
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: ["moments"] })
      void qc.invalidateQueries({ queryKey: ["routines"] })
    },
  })
}

/** Resume a pause today: it ends yesterday, or — begun today — is removed. */
export function useResumePause() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (id: string) => apiClient.post(`/pauses/${id}/resume`, {}),
    onSuccess: () => invalidate("pauses", "efforts", "protocols", "routines", "regimen"),
  })
}

/** End a course by an act, or open it again (`api/docs/domain.md` → Protocol). */
export function useEndCourse() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (v: {
      id: string
      act: "complete" | "drop" | "reopen"
      cause?: "abandoned" | "voided"
      why?: string | null
    }) =>
      apiClient.post<Protocol>(
        `/protocols/${v.id}/${v.act}`,
        v.act === "drop" ? { cause: v.cause ?? "abandoned", why: v.why ?? null } : {},
      ),
    onSuccess: () => invalidate("protocols", "regimen", "routines", "moments", "review-dashboard"),
  })
}

/** Keep a course's shape to run again. */
export function useSaveRecipe() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (protocolId: string) => apiClient.post<Recipe>(`/protocols/${protocolId}/recipe`, {}),
    onSuccess: () => invalidate("recipes", "recipe-practices", "recipe-tasks", "recipe-aims"),
  })
}

/** Run a recipe in an effort from a day — a course with real dates (S55). */
export function useApplyRecipe() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (v: { recipeId: string; effort_id: string; start_date: string; name?: string | null }) =>
      apiClient.post<RecipeApplied>(`/recipes/${v.recipeId}/apply`, {
        effort_id: v.effort_id,
        start_date: v.start_date,
        name: v.name ?? null,
      }),
    onSuccess: () => invalidate("protocols", "routines", "tasks", "outcomes", "regimen"),
  })
}

/** Change what a practice asks from a day: it ends, its successor starts (S29). */
export function useRevisePractice() {
  const invalidate = useInvalidator()
  return useMutation({
    mutationFn: (v: { id: string; from_date: string; changes: Record<string, unknown> }) =>
      apiClient.post<Routine>(`/routines/${v.id}/revise`, {
        from_date: v.from_date,
        changes: v.changes,
      }),
    onSuccess: () => invalidate("routines", "protocols", "regimen"),
  })
}
