# The schema — an ERD

> **Status: description, not design.** Every table, column and foreign key below
> was read out of the live database, not from the models and not from memory. If
> it disagrees with the code, the code is right and this file has rotted —
> regenerate it rather than patching it (the queries are at the bottom).
>
> **No row counts.** This file describes the *shape* of the schema, which is what
> you read it to find fault with. How many rows a table happens to hold is
> evidence about past guesses, not about what the model needs, and putting it
> here invited exactly that confusion. `domain.md` says what the concepts mean;
> this one says what Postgres actually holds — all 57 tables, nothing elided.

## How to read the diagrams

- **Solid lines** (`||--o{`) are real foreign keys. Every one below exists as a
  constraint in `wild_life`.
- **Dashed lines** (`||..o{`) are **soft polymorphic edges** — an
  `entity_type`/`entity_id` pair with no constraint behind it, because the target
  may be any of sixteen tables. The permitted sets are tabulated in
  [Soft polymorphic edges](#soft-polymorphic-edges).

---

## 0. The map

Nine clusters. `moments` is in the middle because everything dated hangs off it,
and the standing objects around the edge are what moments are *about*.

```mermaid
flowchart TB
    subgraph MOMENTS["Moments — what happened"]
        M[moments]
        ML[moment_links]
        CR[calendar_records]
    end

    subgraph RULES["Rules — what recurs"]
        R[routines]
    end

    subgraph ATT["Attention — scopes you allocate regard to"]
        A[areas] --> E[efforts]
        E --> E
    end

    subgraph INT["Intention — what you have committed to"]
        T[tasks]
        O[outcomes]
    end

    subgraph WHO["People & organizations"]
        PE[people]
        ORG[organizations]
    end

    subgraph MET["Metrics"]
        MT[metrics]
    end

    subgraph HLT["Health"]
        MED[medications]
        PRO[protocols]
    end

    subgraph PLC["Places"]
        LOC[locations]
    end

    subgraph INF["Infrastructure — not part of the model"]
        CL[change_log]
        NT[notifications]
        SJ[scheduled_jobs]
    end

    R -->|projects occurrences| M
    M --- ML
    M --- CR
    ML -. "subject / mention / participant / place" .-> ATT
    ML -.-> INT
    ML -.-> WHO
    ML -.-> MET
    ML -.-> HLT
    ML -.-> PLC
    T -. scope .-> ATT
    O -. scope .-> ATT
    MT -. scope .-> ATT
    T --> O
    M --> T
    O -->|targets| MT
    R -->|measurement steps read| MT
```

---

## 1. Moments — what happened

A life is a series of moments; every other object is their *subject* rather than
their owner.

**A moment is what happened.** It carries no window and no intention — those live
on the intention (`tasks.not_before`/`due_date`, `outcomes.not_before`/`by_when`),
where the two ends close on each other as a plan sharpens. `moments.window_start`/
`window_end` did sit here once; every window ever written was zero-width, which
is what retired them along with the `work` kind (`c1d2e3f4a5b6`).

The apparent exception is not one. `started_at` may be **in the future** — a
scheduled meeting is an occurrence whose time is already settled and has yet to
arrive. That is not a range still closing, which is the thing moments
deliberately cannot express. `started_at` is nullable in the schema and set in
practice by every writer.

Payload hangs off the **link**, not the moment: a reading belongs to
*this moment concerning that metric*, so one measurement moment can carry a whole
panel. That is why `moment_readings` and `moment_doses` key on `link_id`.

`actor_token_id` records **which credential wrote the moment**, and nothing
more. Null is the owner. It is a real foreign key to `api_tokens`
(`ON DELETE SET NULL`), and it deliberately does not answer the wider question
`domain.md` leaves open — whose *attention* a moment consumed.

```mermaid
erDiagram
    moments {
        uuid id PK
        text kind "MomentKind — 11 permitted"
        timestamptz started_at "nullable in schema; every writer sets it"
        timestamptz ended_at
        boolean all_day
        text title
        text body "prose; never null, may be empty"
        text source "authored | derived | imported"
        timestamptz withdrawn_at
        text withdrawal_reason
        text source_ref UK "task:uuid:completion — uq_moments_source_ref"
        uuid rule_id FK "set when projected from a rule"
        timestamptz occurrence_at UK "uq_moments_rule_occurrence (rule_id, occurrence_at)"
        uuid actor_token_id FK "which credential wrote it; null is the owner"
        timestamptz created_at
        timestamptz updated_at
    }
    moment_links {
        uuid id PK
        uuid moment_id FK
        text role UK "participant | place | subject | mention"
        text entity_type UK "soft link — no FK constraint"
        uuid entity_id UK "unique together with moment_id and role"
    }
    moment_readings {
        uuid link_id PK "FK to moment_links, not moments"
        float value
        text context
    }
    moment_doses {
        uuid link_id PK "FK to moment_links, not moments"
        float amount
        text unit
    }
    moment_images {
        uuid id PK
        uuid moment_id FK
        text filename
        text content_type
        integer sort_order
        timestamptz created_at
        timestamptz updated_at
    }
    calendar_records {
        uuid moment_id PK "1:1 — presence *is* shareability"
        text external_ref
        array attendees
        text organizer
        integer sequence "iCal SEQUENCE, told to other systems"
        text rsvp_status
        text rsvp_sent_status
        boolean invites_enabled
        text recurrence "raw RRULE when untranslatable"
        array recurrence_exdates
        uuid recurrence_parent_id FK
        timestamptz recurrence_id
        timestamptz cancelled_at
        text location
        text timezone "TZID captured at import"
        text invite_signature
    }
    sent_invites {
        uuid id PK
        uuid moment_id FK
        text attendee_email UK "uq_sent_invite (moment, email, method, sequence)"
        text method "REQUEST | CANCEL"
        integer sequence
        timestamptz created_at
        timestamptz updated_at
    }
    attendee_responses {
        uuid id PK
        uuid moment_id FK
        text attendee_email UK "uq_attendee_response (moment, email)"
        text partstat
        text comment
        integer sequence
        timestamptz responded_at
        timestamptz created_at
        timestamptz updated_at
    }
    sent_reminders {
        uuid id PK
        text subject_type "soft link — moment | routine"
        uuid subject_id "soft link — no FK constraint"
        timestamptz occurrence_start
        integer lead_minutes
        timestamptz created_at
        timestamptz updated_at
    }

    moments ||--o{ moment_links : "concerns"
    moments ||--o{ moment_images : "carries"
    moments ||--o| calendar_records : "is shareable as"
    moments ||--o{ sent_invites : "invited via"
    moments ||--o{ attendee_responses : "answered by"
    moments ||--o{ calendar_records : "recurrence_parent_id"
    moment_links ||--o| moment_readings : "measured"
    moment_links ||--o| moment_doses : "dosed"
    api_tokens ||--o{ moments : "wrote (actor_token_id)"
```

**`MomentKind` permits ten**, and every one is written by the surface that
creates the moment — no surface asks the user:

`reflection` · `observation` · `occasion` · `exchange` · `visit` ·
`measurement` · `dose` · `activity` · `completion` · `withdrawal`

`decision` went with decision records (`714697f10390`); the eight became
observations.

`work` was removed (`c1d2e3f4a5b6`) — the window belonged to the intention, so a
shadow moment said the same thing twice. `capture` was removed with the inbox
(`16f28ca`): uncategorised writing waits in the whiteboard, not as a moment.
`exchange` is written by `POST /tasks/{id}/assignment`, one moment per move in
the assignment conversation; see §4.

**Link roles** are four and closed: `subject` puts the moment on a thing's
timeline, `mention` puts it in that thing's backlinks, and `participant` /
`place` say who and where.

---

## 2. Rules — one cadence for everything that recurs

`Routine` is a rule, not a habit. `kind` says what its occurrences *are*, exactly
as `Moment.kind` names an act. Occurrences are **computed, never materialised** —
a projection becomes a row in `moments` only when something happens to it.

```mermaid
erDiagram
    routines {
        uuid id PK
        text name "null for a dose — labelled by its medication"
        text kind "MomentKind — what its occurrences are"
        uuid area_id FK
        uuid effort_id FK
        uuid protocol_id FK "nullable since 1ec77e09ce82"
        uuid medication_id FK
        uuid metric_id FK "what a measurement step reads"
        uuid metric_group_id FK "or the panel it reads"
        uuid responsible_id FK
        text status "active | archived"
        array timing "slots within the day"
        array days_of_week "striding selector"
        integer interval_days "stride; ignored when a selector is present"
        array months "calendar selector"
        integer day_of_month
        integer week_of_month
        text timezone "the zone the cadence is stated in"
        integer since_last_min_days "window timing: not before"
        integer since_last_max_days "window timing: due within"
        integer from_start_days "window timing: offset from the start"
        integer from_start_window_days "give or take"
        date start_date
        date end_date
        integer expected_minutes
        numeric amount
        text unit
        text rationale
        text source_ref UK "uq_routines_source_ref"
        integer sort_order
        timestamptz created_at
        timestamptz updated_at
    }
    rule_links {
        uuid id PK
        uuid rule_id FK
        text role UK "unique (rule_id, role, entity_type, entity_id)"
        text entity_type "soft link"
        uuid entity_id "soft link"
    }
    routine_instances {
        uuid id PK
        uuid routine_id FK
        uuid medication_id FK
        date scheduled_date UK "unique (routine, date, slot) WHERE NOT ad_hoc"
        text slot
        text status "pending | done | skipped"
        timestamptz completed_at
        numeric amount
        text unit
        boolean ad_hoc
        text context
        timestamptz created_at
        timestamptz updated_at
    }
    pauses {
        uuid id PK
        uuid effort_id FK "exactly one of the three"
        uuid protocol_id FK
        uuid routine_id FK
        date starts_on
        date ends_on "null until resumed"
        text reason
        timestamptz created_at
        timestamptz updated_at
    }

    routines ||--o{ rule_links : "concerns"
    routines ||--o{ routine_instances : "logged as"
    routines ||--o{ moments : "projects (rule_id)"
    areas ||--o{ routines : "filed under"
    efforts ||--o{ routines : "filed under"
    protocols ||--o{ routines : "step of"
    medications ||--o{ routines : "dosed by"
    medications ||--o{ routine_instances : "taken as"
    people ||--o{ routines : "responsible"
    metrics ||--o{ routines : "read by (measurement)"
    metric_groups ||--o{ routines : "read by (measurement)"
    routines ||--o{ pauses : "paused"
    protocols ||--o{ pauses : "paused"
    efforts ||--o{ pauses : "paused"
```

A rule is timed one way, and three CHECKs say so: on the calendar, since the
last time, or from the start (`ck_routines_one_timing`,
`ck_routines_window_needs_offset`, `ck_routines_window_not_calendar`). A
measurement step reads exactly one metric or panel, and nothing else reads one
(`ck_routines_measurement_reads_one`). Whether a step was met is not stored for
a measurement: the reading is the record. `pauses` holds every pause as a span,
one scope each (`ck_pauses_one_scope`, `ck_pauses_ordered`).

`rule_links` carries the same four roles as `moment_links`, against the same
unconstrained `entity_type`. The typed `area_id`/`effort_id`/`medication_id`
columns are the rule's *filing*; `rule_links` is its subject matter.

---

## 3. Attention — the scopes

Two tables: `areas`, and `efforts` beneath them. An effort nests **under an area
or under another effort, to any depth, one parent each** — the two real foreign
keys `area_id` and `parent_id`, and the check constraint `ck_efforts_one_parent`
(`(area_id IS NULL) <> (parent_id IS NULL)`) that makes exactly one of them set.
A child reaches its area by asking upward; there is no copy to drift. Both FKs are
`NO ACTION`, so an effort with children refuses to be deleted, but a whole subtree
can go in one statement. `position` ranks siblings, as `tasks.position` does.

Efforts replaced the two-rung `programs`/`projects` ladder on 2026-10-01
(`d735514`). `status` (`EffortStatus`: `active | monitoring | someday | waiting |
completed | cancelled`) says what is expected of you now — a pause is a dated
row in `pauses`, not a status (`c429f27fec43`); whether an
effort can finish is read off the target outcomes homed on it, and an effort has
no date of its own to finish by (`target_date` dropped in `155d1bcdf234`). The health facet — `category` (`HealthCategory`) and
`involves` — is carried at any depth; a condition is an effort in the Health area.

**Nothing here stores a next action or a last activity.** `Effort.next_action`
(the first available task in the subtree, by rank) and
`Effort.last_activity_at` (the latest `subject` moment or task change in the
subtree) are computed on every read. Both walk the tree through one SQL function,
**`wild_life.effort_subtree(root uuid, prune text[])`** — a recursive CTE
returning `(id, path)`, where `path` is the sibling `position`s from the root
down, so ordering by it reads the tree depth-first in ranked order; `prune` names
statuses whose subtrees are not descended into, and a `CYCLE` clause guards
against a loop the foreign keys alone would not prevent.

Each scope carries a `review_frequency`. The schema does not propagate a cadence;
the code does — the review dashboard resolves a scope's effective cadence by
walking upward to the nearest ancestor that declares one (`attention.py`).
Examination is not inherited: `reviews.entities_reviewed` names exactly which
scopes a review covered.

```mermaid
erDiagram
    areas {
        uuid id PK
        text name
        text purpose
        text status
        text review_frequency
        uuid accountable_owner_id FK
        uuid responsible_lead_id FK
        timestamptz archived_at
        timestamptz created_at
        timestamptz updated_at
    }
    efforts {
        uuid id PK
        text name
        text purpose
        uuid area_id FK "a root effort; exactly one of area_id / parent_id"
        uuid parent_id FK "a child effort — ck_efforts_one_parent"
        float position "rank among siblings"
        text status "EffortStatus"
        text priority
        date start_date
        date ended_date
        uuid accountable_owner_id FK
        uuid responsible_lead_id FK
        text review_frequency "usually null; inherited upward in code"
        text category "HealthCategory — the health facet"
        array involves
        timestamptz created_at
        timestamptz updated_at
    }
    reviews {
        uuid id PK
        text review_type "daily | weekly | monthly | quarterly | area | effort"
        date period_start
        date period_end
        array entities_reviewed "soft — type:id strings"
        text observations
        text decisions
        text risks
        text follow_up_actions
        timestamptz completed_at
        timestamptz created_at
        timestamptz updated_at
    }

    areas ||--o{ efforts : "contains (area_id)"
    efforts ||--o{ efforts : "contains (parent_id)"
    people ||--o{ areas : "owns / leads"
    people ||--o{ efforts : "owns / leads"
```

---

## 4. Intention — what has been committed to

Two species — `tasks` and `outcomes` — with different shapes for what is
arguably one concept (see `domain.md`). A task names its scope by a **single
polymorphic reference** (`scope_type`/`scope_id`, `ScopeType` = `area | effort`);
it is soft because the altitude varies, and the efforts router refuses to delete
an effort that still holds tasks, since no foreign key can.

```mermaid
erDiagram
    tasks {
        uuid id PK
        text title
        text description
        text status "TaskStatus — open states only"
        text priority
        text scope_type "soft — area | effort"
        uuid scope_id "soft"
        uuid accountable_owner_id FK
        uuid responsible_id FK "RACI R — the only person column left"
        boolean acceptance_required
        date not_before "window opens"
        date due_date "window closes"
        date scheduled_date "when I mean to touch it"
        time scheduled_time
        integer estimated_minutes
        float position
        timestamptz created_at
        timestamptz updated_at
    }
    outcomes {
        uuid id PK
        text statement
        text kind "standard | target — this IS monotonicity"
        text description
        text entity_type "soft scope reference"
        uuid entity_id "soft"
        text status
        date not_before
        date by_when
        timestamptz satisfied_at
        text ending_cause
        text ending_note
        timestamptz created_at
        timestamptz updated_at
    }
    outcome_targets {
        uuid id PK
        uuid outcome_id FK "CASCADE"
        uuid metric_id FK "RESTRICT"
        float target_min "at least"
        float target_max "at most"
        float baseline "where a target-kind started"
        float position
        timestamptz created_at
        timestamptz updated_at
    }
    task_objectives {
        uuid id PK
        uuid task_id FK
        uuid outcome_id FK
        timestamptz created_at
        timestamptz updated_at
    }
    intention_moments {
        uuid id PK
        text intention_type "soft — task | outcome"
        uuid intention_id "soft"
        uuid moment_id FK
        text role "generates | discharges | abandons | voids"
        timestamptz created_at
        timestamptz updated_at
    }
    dependencies {
        uuid id PK
        text dependent_type
        uuid dependent_id
        text blocker_type
        uuid blocker_id
        timestamptz created_at
        timestamptz updated_at
    }

    tasks ||--o{ task_objectives : "serves"
    outcomes ||--o{ task_objectives : "served by"
    outcomes ||--o{ outcome_targets : "met when every one is"
    metrics ||--o{ outcome_targets : "measured by"
    moments ||--o{ intention_moments : "generates / ends"
    people ||--o{ tasks : "accountable / responsible"
```

**What is owed between parties is no longer in this schema.** `requests`,
`commitments` and `delegations` were dropped on 2026-08-20 (`ce168d1`), together
with `tasks.assignee_id`, `claimed_by_id` and `claimed_at` and the `delegated` /
`delivered` values of `TaskStatus`. The assignment loop now lives in `docket`, a
separate service; this database keeps the intention and, for every move you make
through `POST /tasks/{id}/assignment`, an `exchange` moment about the task. The
endpoint moves `responsible_id` only on `accept`/`redirect` (set) and
`decline`/`withdraw` (back to the principal) — an offer does not move
responsibility. Every accountable and responsible column — on `tasks`, `efforts`,
`areas` and `routines` — is NOT NULL with a `RESTRICT` key (`fc515e3afc15`):
unset is the principal, `WILD_LIFE_SELF_PERSON_ID`.

`TaskStatus` is now `planned | in_progress` — no `waiting` (`54f99a27944b`), no
`inbox` (`a832edcd1cff`), and no `completed` or `cancelled` (`41b6f5d9eda7`). A
task has no ending column: it is open until an `intention_moments` edge with role
`discharges`, `abandons` or `voids` names the moment that ended it, and the
partial unique index `uq_intention_moments_ending` allows one such edge per
intention. `acceptance_required` survives on `tasks`, though nothing in this
schema records an acceptance.

**Blocking is said one way.** `dependencies` is the edge: task → task ("after
that is done", written by `PUT /tasks/{id}/blockers/{blocker}`) and task →
person ("until they answer", written by an assignment offer and removed by the
answer). `blocked_by_task_id`, `waiting_on` and the `waiting` status were
retired into it on 2026-10-02 (`54f99a27944b`). Whether a task is waiting is
not stored: `Task.unavailable_because` reads `not_yet`, `blocked` or `held` off
`not_before`, the edges and `responsible_id` on every read.

`task_objectives` is means-end, M:N. An outcome holds its targets in
`outcome_targets` (`4242be113b6d`) and is met only when every one is; its truth
is read off the targets' readings and never stored — `outcome_evaluations`, the
judgements recorded at review, were dropped when every evaluable outcome got a
metric.

---

## 5. People & organizations

```mermaid
erDiagram
    people {
        uuid id PK
        text name
        text nickname
        text relationship
        text role
        text job_title
        jsonb emails
        jsonb phones "stored E.164"
        jsonb addresses
        array websites
        text preferred_contact
        date birthday "the fact; a yearly rule is the recurrence"
        jsonb important_dates
        text photo_url
        text specialty "clinician facet"
        text patient_id
        text portal_url
        timestamptz created_at
        timestamptz updated_at
    }
    organizations {
        uuid id PK
        text name
        text org_type
        text industry
        text website
        text email
        text phone
        text street
        text unit
        text city
        text region
        text postcode
        text country
        text description
        text status
        timestamptz created_at
        timestamptz updated_at
    }
    affiliations {
        uuid id PK
        uuid person_id FK
        uuid organization_id FK
        text role
        boolean is_primary
        date start_date
        date end_date
        timestamptz created_at
        timestamptz updated_at
    }
    api_tokens {
        uuid id PK
        text label
        text token_hash UK "ix_wild_life_api_tokens_token_hash"
        uuid person_id FK
        text role "full | worker"
        timestamptz revoked_at
        timestamptz created_at
        timestamptz updated_at
    }

    people ||--o{ affiliations : "affiliated with"
    organizations ||--o{ affiliations : "employs"
    people ||--o{ api_tokens : "acts through"
```

`api_tokens.role` is `full | worker`; worker tokens are how agents act, and
`moments.actor_token_id` is how a moment records which token wrote it (§1).

---

## 6. Health

A medication is an **identity**; protocols own all scheduling, and every schedule
is a rule (§2). There is no PRN flag and no `notes` column — `adjustments`,
`instructions` and `reason` are each named for the question they answer. There is
no `conditions` table: a condition is an effort (§3), so what a medication treats
is the effort it belongs to. Medications, protocols and routines all name that
effort by `effort_id` (`ON DELETE SET NULL`).

```mermaid
erDiagram
    medications {
        uuid id PK
        text name
        text brand
        text med_type
        text reason
        text instructions
        text adjustments
        uuid prescriber_id FK
        uuid pharmacy_id FK
        uuid effort_id FK
        timestamptz created_at
        timestamptz updated_at
    }
    protocols {
        uuid id PK
        text name
        text purpose
        uuid effort_id FK
        uuid provider_id FK "set by"
        uuid recipe_id FK "made from — provenance, not a link"
        date start_date "Day 1"
        date end_date "planned end; how it ended is an act"
        text adjustments
        timestamptz created_at
        timestamptz updated_at
    }
    protocol_objectives {
        uuid id PK
        uuid protocol_id FK
        uuid outcome_id FK "UK with protocol_id"
        timestamptz created_at
        timestamptz updated_at
    }
    recipes {
        uuid id PK
        text name
        text purpose
        integer length_days
        text adjustments
        timestamptz created_at
        timestamptz updated_at
    }
    recipe_practices {
        uuid id PK
        uuid recipe_id FK
        text kind
        text name
        uuid medication_id FK
        uuid metric_id FK
        uuid metric_group_id FK
        numeric amount
        text unit
        array timing
        array days_of_week
        integer interval_days
        integer since_last_min_days
        integer since_last_max_days
        integer from_start_days
        integer from_start_window_days
        text rationale
        integer sort_order
    }
    recipe_tasks {
        uuid id PK
        uuid recipe_id FK
        text title
        text description
        integer not_before_day
        integer due_day
        float position
    }
    recipe_aims {
        uuid id PK
        uuid recipe_id FK
        uuid metric_id FK
        float target_min
        float target_max
    }
    allergies {
        uuid id PK
        text substance
        text allergy_type
        text reaction
        text severity
        text status
        date noted_on
        timestamptz created_at
        timestamptz updated_at
    }
    insurance_plans {
        uuid id PK
        text name
        text plan_type
        uuid organization_id FK
        text network
        text member_id
        text group_number
        text rx_bin
        text rx_pcn
        text rx_group
        text phone
        text status
        timestamptz created_at
        timestamptz updated_at
    }

    people ||--o{ medications : "prescribes"
    organizations ||--o{ medications : "dispenses"
    efforts ||--o{ medications : "part of"
    efforts ||--o{ protocols : "part of"
    people ||--o{ protocols : "provides"
    organizations ||--o{ insurance_plans : "issues"
    medications ||--o{ routines : "dosed by"
    protocols ||--o{ protocol_objectives : "serves"
    outcomes ||--o{ protocol_objectives : "served by"
    recipes ||--o{ protocols : "made from"
    recipes ||--o{ recipe_practices : "asks"
    recipes ||--o{ recipe_tasks : "comes with"
    recipes ||--o{ recipe_aims : "aims at"
    metrics ||--o{ recipe_aims : "measured by"
    protocols ||--o{ tasks : "holds (protocol_id)"
    routines ||--o{ routines : "replaces (replaces_id)"
```

A protocol is a course (`23c9b593f60d`): it ends by an act — an
`intention_moments` edge with intention_type `protocol`, as a task's does, not a
column — serves outcomes through `protocol_objectives`, holds tasks
(`tasks.protocol_id`), and may be made from a recipe. Its clock (`clock_from`)
and how it ended are read, not stored. A practice changed from a day is a new
row naming the one it replaces. `duration` and `category` were dropped with the
routines' free-text cadence columns.

`allergies` and `insurance_plans` hang off no other health table — they are
reference facts about the person, not part of a protocol.

---

## 7. Metrics

A metric names a scope polymorphically, the same way an outcome does. A *group*
is a panel taken together — a lipid panel is one draw with several numbers —
which is why `group_readings` exists between the group and its entries.

```mermaid
erDiagram
    metrics {
        uuid id PK
        text name
        text unit
        text entity_type "soft scope reference"
        uuid entity_id "soft"
        text source "manual | derived"
        text derivation
        uuid numerator_metric_id FK
        uuid denominator_metric_id FK
        float reference_min
        float reference_max
        float meaningful_change "past it, a direction is claimed"
        boolean meaningful_change_pct "a % of the last reading"
        text data_source
        text scale
        timestamptz created_at
        timestamptz updated_at
    }
    metric_groups {
        uuid id PK
        text name
        text entity_type "soft"
        uuid entity_id "soft"
        text description
        timestamptz created_at
        timestamptz updated_at
    }
    group_members {
        uuid id PK
        uuid group_id FK
        uuid metric_id FK
        integer position
        timestamptz created_at
        timestamptz updated_at
    }
    group_readings {
        uuid id PK
        uuid group_id FK
        timestamptz recorded_at
        text context
        timestamptz created_at
        timestamptz updated_at
    }
    metric_entries {
        uuid id PK
        uuid metric_id FK
        uuid group_reading_id FK
        timestamptz recorded_at
        float value
        text context
        timestamptz created_at
        timestamptz updated_at
    }

    metric_groups ||--o{ group_members : "contains"
    metrics ||--o{ group_members : "member of"
    metric_groups ||--o{ group_readings : "read as a panel"
    group_readings ||--o{ metric_entries : "yields"
    metrics ||--o{ metric_entries : "recorded as"
    metrics ||--o{ metrics : "numerator / denominator"
```

`metric_groups` is called *Panels* everywhere a person reads it. A metric has
no reading frequency (`d57b64d64daa`): how often it is read is said by the
measurement step that asks for it (`routines.metric_id`/`metric_group_id`).

**Measurement is stored on both sides, and the moment side is derived.**
`record_moments.py` writes the moment from the metric write, in one transaction:
`record_metric_entry` for a standalone entry (`source_ref=metric_entry:<id>`) and
`record_reading` for a whole panel (`source_ref=group_reading:<id>`), the latter
folding a panel's members into **one** measurement moment carrying many readings.

Every `metric_entry` is expected to have exactly one `moment_reading`, and every
panel exactly one `measurement` moment. **Nothing in the schema enforces either
correspondence** — no foreign key, no constraint. It holds because one function
produces both sides in one transaction, and it would break silently the day a
second writer appears.

---

## 8. Places

The only cluster with a raw sensor feed. `location_visits` are *derived* — a
visit is a fold over pings — which is the property a rebuild must respect, and
the reason visit moments carry `source='derived'`.

```mermaid
erDiagram
    locations {
        uuid id PK
        text name
        text category
        text street
        text unit
        text city
        text region
        text postcode
        text country
        text description
        float latitude
        float longitude
        float radius_m "geofence"
        timestamptz geo_dirty_at
        timestamptz created_at
        timestamptz updated_at
    }
    location_pings {
        bigint id PK
        text device_id UK "unique (device_id, recorded_at)"
        timestamptz recorded_at
        timestamptz received_at
        float latitude
        float longitude
        float accuracy_m
        float altitude_m
        float velocity_kmh
        float course_deg
        integer battery_pct
        integer battery_state
        text trigger
        text connection
        text message_type
        text transition_event
        jsonb raw
    }
    location_visits {
        uuid id PK
        uuid location_id FK "unique WHERE exited_at IS NULL — one open visit"
        timestamptz entered_at
        timestamptz exited_at
        timestamptz last_seen_inside_at
        integer pending_exit_count
        integer ping_count
        bigint first_ping_id
        bigint last_ping_id
        text close_reason
        text source
        timestamptz created_at
        timestamptz updated_at
    }
    place_candidates {
        uuid id PK
        float centroid_lat
        float centroid_lon
        float radius_m
        integer stop_count
        bigint total_seconds
        timestamptz first_seen_at
        timestamptz last_seen_at
        timestamptz dismissed_at
        uuid promoted_location_id FK
        text label_hint
        timestamptz created_at
        timestamptz updated_at
    }
    geocode_cache {
        uuid id PK
        text provider UK "unique (provider, coord_key)"
        text coord_key
        text display_name
        text name
        text house_number
        text road
        text city
        text region
        text postcode
        text country
        jsonb raw
        timestamptz fetched_at
    }

    locations ||--o{ location_visits : "visited"
    locations ||--o{ place_candidates : "promoted from"
    location_visits }o..o{ location_pings : "folded from (no FK)"
```

`place_candidates` is the staging table for promotion into `locations`;
`geocode_cache` is a provider cache keyed by rounded coordinate, not domain data.

---

## 9. Infrastructure — deliberately outside the model

These are not domain objects. `change_log` is the write-ahead feed that drives
`LISTEN/NOTIFY` → SSE → a global React Query invalidation; the trigger
`change_log_notify` (function `wild_life.notify_change`) is the one trigger in the
schema. The whiteboard is one buffer, not a collection: `ck_whiteboard_single_row`
pins its `id` to 1, and it is `__audit__ = False`, absent from `EntityType` and
from `change_log`, because a scratch space has no subject, no date and no
identity.

Three tables are newer than the rest, and all three are *external* in
`domain.md`'s sense:

- **`notifications`** — what the app told you, whether or not a device received
  it (S50). Written only through `notify.notify`, which also sends the push, and
  pruned there. It carries the payload; `sent_reminders` and `sent_nudges` are the
  idempotency ledgers and must outlive its retention window.
- **`scheduled_jobs`** — one row per scheduled job holding where it stands, not
  one row per run (S44). `expect_within_seconds` is the reporter's own cadence, so
  a job that has stopped firing reads as stale against `last_run_at`. The tick
  script that runs the job is the only writer.
- **`mailbox_cursors`** — how far the calendar-mail tick has read one IMAP
  mailbox. `last_uid` is meaningful only within `uidvalidity`; when that changes,
  the whole mailbox is re-read.

```mermaid
erDiagram
    change_log {
        uuid id PK
        text entity_type "plural table name — not EntityType"
        uuid entity_id "null for keyless join-table rows"
        text entity_label
        text action "insert | update | delete"
        jsonb changes
        timestamptz created_at
    }
    entity_links {
        text source_type PK
        uuid source_id PK
        text target_type PK
        uuid target_id PK
        text relation PK "part of the key, so a pair may carry several"
    }
    not_duplicates {
        text entity_type PK "soft — which kind of record the pair is"
        uuid a_id PK "soft; a_id < b_id — ck_not_duplicates_ordered"
        uuid b_id PK "soft"
        timestamptz created_at
        timestamptz updated_at
    }
    whiteboard {
        integer id PK "single row — ck_whiteboard_single_row"
        text content
        integer version
        timestamptz updated_at
    }
    whiteboard_revisions {
        uuid id PK
        text content
        integer version
        timestamptz replaced_at
    }
    push_subscriptions {
        uuid id PK
        text endpoint UK "uq_push_endpoint"
        text p256dh
        text auth
        text label
        timestamptz created_at
        timestamptz updated_at
    }
    sent_nudges {
        uuid id PK
        text kind UK "unique (kind, nudge_date)"
        date nudge_date
        timestamptz created_at
        timestamptz updated_at
    }
    notifications {
        uuid id PK
        text kind "the sender's label; open on purpose"
        text title
        text body
        text url "in-app path it points at"
        text tag
        timestamptz read_at
        timestamptz created_at
        timestamptz updated_at
    }
    scheduled_jobs {
        uuid id PK
        text job UK "uq_scheduled_job"
        timestamptz last_run_at
        timestamptz last_ok_at "null until it has ever succeeded"
        text last_error
        integer consecutive_failures
        integer expect_within_seconds "silence allowed before stale"
        timestamptz created_at
        timestamptz updated_at
    }
    mailbox_cursors {
        uuid id PK
        text mailbox UK "uq_mailbox_cursor"
        bigint uidvalidity
        bigint last_uid "highest UID whose ingest committed"
        timestamptz last_synced_at
        timestamptz created_at
        timestamptz updated_at
    }
    preferences {
        text key PK
        jsonb value
        timestamptz updated_at
    }
    alembic_version {
        varchar version_num PK
    }

```

`change_log` is append-only and grows with every write; `whiteboard_revisions`
likewise. Neither is pruned. `notifications` is the one infrastructure table
that is.

---

## Soft polymorphic edges

Thirteen places where a reference has no constraint behind it, because the target
may be any of the types in `EntityType`. This is the price of one moments table
rather than many, and it is paid knowingly — but it means **referential integrity
here is the application's job, not Postgres's**.

`EntityType` (`schemas/common.py`) has sixteen members: `area`, `effort`,
`task`, `routine`, `outcome`, `metric`, `metric_group`, `person`,
`organization`, `location`, `review`, `medication`, `protocol`,
`insurance_plan`, `allergy`, `moment`.

| table | columns | permitted target | nullable |
|---|---|---|---|
| `moment_links` | `entity_type` / `entity_id` | all of `EntityType` | no |
| `rule_links` | `entity_type` / `entity_id` | all (no schema validates it) | no |
| `tasks` | `scope_type` / `scope_id` | `ScopeType`: area, effort | **yes** |
| `outcomes` | `entity_type` / `entity_id` | all of `EntityType` (the model means a scope) | no |
| `metrics` | `entity_type` / `entity_id` | all of `EntityType` | no |
| `metric_groups` | `entity_type` / `entity_id` | all of `EntityType` | no |
| `intention_moments` | `intention_type` / `intention_id` | task, outcome (by convention; no `Literal`) | no |
| `dependencies` | `dependent_*` / `blocker_*` | task → task, task → person (API-written only) | no |
| `not_duplicates` | `entity_type` / `a_id`, `b_id` | any mergeable type | no |
| `entity_links` | `source_*` / `target_*` | unvalidated — only `merge` writes it | no |
| `sent_reminders` | `subject_type` / `subject_id` | moment, routine | no |
| `reviews` | `entities_reviewed` (array of `type:id` text) | area, effort | no (may be empty) |
| `change_log` | `entity_type` / `entity_id` | *(a different vocabulary — see below)* | `entity_id` **yes** |

**A nullable soft reference is two defects, not one.** It cannot be checked by
Postgres *and* it need not be present, so a row can belong to nothing — with no
constraint, no default, and nothing that would ever notice. `resources` was the
case in point until it was retired (`0b4df920a61d`): thirty of its seventy rows
were filed nowhere, and four more on an effort that had been deleted. `tasks` is
nullable on purpose: an unfiled task is a designed state, since capture takes a
title and nothing else.

**`reviews.entities_reviewed` is a soft reference packed into a string.** It uses
the same `type:id` form as everything else (`attention.scope_ref`), but as array
elements rather than a type/id column pair, so no index or merge that walks the
pairs above can see it.

**`change_log.entity_type` is not `EntityType`.** It stores *plural table names*
(`tasks`, `moments`), so it shares not one value with the singular vocabulary
every other row in this table draws from — a second namespace, not a superset of
the first. It is also unpruned, so it still carries the names of tables that no
longer exist. That is correct as history — a feed of what changed is *supposed*
to remember tables that have since gone — but it means the set of values there is
not a statement about what the schema currently holds.

`EntityType` deliberately **excludes `event`, `note`, `protocol_item`,
`commitment`, `request`, `delegation`, `program` and `project`**: each names a
table that no longer exists, and a type that can be named but not constructed is
a constructor for something that cannot exist.

---

## What the ERD makes visible

Stated as observations rather than proposals.

**1. The scope tree has real constraints; what points into it does not.**
`efforts` is held together by two foreign keys and a check constraint, so the
tree itself cannot dangle. But every reference *to* a scope — `tasks.scope_*`,
`outcomes`, `metrics`, `metric_groups`, `moment_links`, `rule_links`,
`reviews.entities_reviewed` — is soft. The efforts router refuses a delete while
tasks or child efforts remain; nothing refuses it on account of outcomes,
metrics or moments that name the effort, and those would be left pointing at
nothing.

**2. Soft references outnumber the constraints that could police them.** Thirteen
places carry a type-plus-id reference Postgres cannot check, two of them
nullable. That is the price of one moments table rather than many, and it is the
reason a referential bug here surfaces as a 404 in the UI rather than an error at
write.

**3. Waiting is read, not stored.** One edge table says what a task waits on,
and one derived reading (`Task.unavailable_because`) is shared by the next
action, the `available` filter and the board. It replaced five representations
of which two were read.

**4. A moment's actor is asserted, not attested.** `moments.actor_token_id`
records which credential wrote a moment. A bearer token names itself and nothing
checks the claim, so the column is exactly as good as the writer's honesty (S47);
and it answers *which credential*, not *whose attention* — the question
`domain.md` still leaves open.

---

## Regenerating this

```bash
P="$(wildpc secret get POSTGRES_PASSWORD)"
PSQL() { docker exec -e PGPASSWORD="$P" wildpc-postgres psql -U castle -d castle -At -F'|' -c "$1"; }

# every table
PSQL "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='wild_life' AND relkind='r' ORDER BY 1;"

# every column, in order, with nullability
PSQL "SELECT table_name, ordinal_position, column_name, data_type, is_nullable
      FROM information_schema.columns WHERE table_schema='wild_life'
      ORDER BY table_name, ordinal_position;"

# every foreign key
PSQL "SELECT src.relname||'|'||ka.attname||'|'||tgt.relname
      FROM pg_constraint con
      JOIN pg_class src ON src.oid=con.conrelid
      JOIN pg_class tgt ON tgt.oid=con.confrelid
      JOIN pg_namespace n ON n.oid=src.relnamespace
      JOIN pg_attribute ka ON ka.attrelid=src.oid AND ka.attnum=con.conkey[1]
      WHERE con.contype='f' AND n.nspname='wild_life' ORDER BY 1;"

# every CHECK and UNIQUE constraint, and every unique index
PSQL "SELECT c.relname, con.conname, pg_get_constraintdef(con.oid)
      FROM pg_constraint con JOIN pg_class c ON c.oid=con.conrelid
      JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='wild_life' AND con.contype IN ('c','u') ORDER BY 1,2;"
PSQL "SELECT indexrelid::regclass, pg_get_indexdef(indexrelid) FROM pg_index i
      JOIN pg_class c ON c.oid=i.indrelid JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='wild_life' AND i.indisunique AND NOT i.indisprimary ORDER BY 1;"

# functions that are ours (the rest are pg_trgm's)
PSQL "SELECT pg_get_functiondef('wild_life.effort_subtree'::regproc);"
```
