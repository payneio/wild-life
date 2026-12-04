# The domain — what the concepts mean

> **This file holds definitions, not status.** What a concept *is*, where the
> definition comes from, and what it deliberately excludes. Nothing here says
> what is built, how many rows anything has, or what comes next — those claims
> rot at a different rate and their last home rotted the whole document with
> them. For what Postgres actually holds, read `erd.md`. For what a specific
> column means, read the docstring beside it in `models/`.
>
> A definition here can be *unmet* by the code. It cannot be *out of date*. If
> one is wrong, the domain changed or we were wrong about it — either way, argue
> with it rather than patching it to match the schema.

## Three kinds of thing

A life-management system holds three, and most of the difficulty in this
codebase came from having names for one and a half of them.

| | what it is | how it fails |
|---|---|---|
| **Occurrence** | something that happened | — it is a fact; it cannot fail |
| **Intention** | a commitment to bring something about | not discharged |
| **Attention** | a scope you allocate finite regard to | not examined |

They are **facets, not disjoint types**. A task carries an intention (it is due)
*and* an attention allocation (it is scheduled), and those fail independently: a
task never looked at did not fail as a commitment; it never got regard.

**Why three, and why not more.** The AI planning tradition supplies intention and
occurrence and has no concept of attention, because a planner's attention is
unbounded. Personal-productivity methodology supplies attention — GTD's
[Horizons of Focus](https://gettingthingsdone.com/2011/01/the-6-horizons-of-focus/)
is altitudes of *perspective*, and "Areas of Focus **& Responsibility**" is why
accountability attaches to a scope. Neither literature has all three. This model
looks bespoke because it is a join across two fields, not an invention.

---

## The concepts

Each definition is the test to apply when you are unsure whether something is one
of these.

### Attention

**Area** — *a standard you maintain indefinitely, not a goal you complete*
(GTD's Areas of Focus). If it can be finished, it is not an area. Areas never
end, which is why they attract claims that are never done rather than objectives
that get satisfied.

**Effort** — a body of work you have decided to give attention to, inside an
area or inside another effort. Where an area is a standard, an effort is
something you are doing about one. It nests to any depth, holds tasks and
routines at any depth, and is worked from its own page with everything beneath
it in view.

**Whether an effort can finish is read off what it serves, not set on it.** A
target outcome homed on it is achieved once and stays achieved, so an effort
holding one has a finish line, dated by the outcome's `by_when`; an effort
serving only standards — never done — has none. An effort carries no date of
its own to finish by: that window belongs to the intention, and stored on both
it was the same deadline twice.

**Its status says what is expected of you now.** `active` says work is
expected, so an active effort with nothing available is *stalled*;
`monitoring` says it is held without expecting work — a condition you carry, a
relationship you keep — and is never stalled; `someday` is not committed to at
all (GTD's Someday/Maybe), kept and reviewed but out of every reading of what you
could do now. **A pause nests**: an effort paused, put off or ended expects
nothing it holds — no step of its protocols, no routine filed on it — and
neither does anything inside it, because pausing an effort, a protocol and a
single routine are one decision at three scopes. A declared pause therefore
never reads, later, as the silence of a lapse. **A pause is dated** — from a
day, until a day or until you resume — and not a state: a state flipped today
rewrites every week before it, so last month's missed doses would vanish the
moment you paused, and a pause a year ago could no longer explain the silence
it covered. It is a span, as FHIR's *on-hold* and openEHR's *suspended* are
states with a history, and it is the one way to say paused at all three scopes;
a status that also said it would be a second writer of one fact. Moving between them is how one
effort changes character and keeps one history: a lipids effort is monitored, then pushed on, then monitored again.
The push itself — a statin trial, a twelve-week exercise block — is a protocol
or a handful of tasks filed on the effort, not an effort of its own: an effort
is a unit of attention, and splitting one concern into an effort per attempt
makes the attention harder to hold, not easier. The claim "my lipid panel is in
range" is an outcome, homed on the effort that answers for it.

This replaces a Program/Project ladder, and the reason is worth keeping. Every
difference between the two rungs turned out to be finishability, a facet one
side happened to carry, or an asymmetry nobody chose — and the ladder made you
decide finishability at the moment of filing, when it is least known. Two
efforts made as *projects* only so that a program could hold their tasks were
the evidence. [OmniFocus](https://www.omnigroup.com/omnifocus) reaches the same
answer from the other side: an ongoing bucket is a project of type *single
actions*, not a second kind of container. [Things](https://culturedcode.com/things/)
declines nesting outright, on the grounds that depth is structure you maintain
instead of doing the work; the answer here is that the page reads the whole
subtree, so depth costs nothing to read.

**Health is a facet, not a rung.** Any effort may involve medications,
protocols and routines — a dated intervention runs a protocol as surely as a
chronic condition does.

Scopes **nest, one parent each**. Each carries a review cadence. **A cadence
declared at a scope is meant to apply to its descendants**; examination is not
inherited — reviewing an effort covers the efforts beneath it only if it says so. A scope
unexamined past its cadence is a failure of attention, at every altitude, and
that is a different failure from anything being overdue.

Accountability and responsibility are distinct and both attach to a scope
([RACI](https://en.wikipedia.org/wiki/Responsibility_assignment_matrix)):
Accountable does not move, Responsible does. **Neither is ever empty**: unset is
the principal. "Unassigned" was a third answer the model has no use for — work
nobody else has taken on is still yours — and an empty value had to be read as
"yours" by every reader, which the ones that forgot reported as a gap. A
declined assignment hands responsibility back to the principal for the same
reason, rather than to no one.

### Intention

**An intention names exactly one scope**, at any altitude, by one polymorphic
reference — not by a nullable foreign key per rung.

**It carries a window: two bounds that close on each other as the plan
sharpens.** `not_before` and `due_date`/`by_when`. A deadline alone cannot say
"not until the K-1 arrives", and it reports overdue the day after a soft season
in which nothing bad happened. **The window belongs to the intention. An
occurrence has none** — a thing that happened happened at a time.

**Task** — an intention to act, with a window and optionally a scheduled day.
Scheduling is an attention claim, not a commitment one; the two are separate
columns because they fail separately.

**A task says what, when it is done, how, and — once it ends — how it went, in
four places.** *What* is to be accomplished is its description, and rarely
changes. *When it is done* is its own text: the conditions the result is checked
against before the task ends — Winograd and Flores's *conditions of
satisfaction*, which a request carries and the declaration of satisfaction
answers, and the acceptance criteria [Azure
DevOps](https://learn.microsoft.com/en-us/azure/devops/boards/work-items/guidance/agile-process-workflow)
keeps apart from a story's description. *How* you
mean to do it is its plan: optional, rewritten as the work teaches you, the
partial plan [Bratman](https://doi.org/10.2307/2185235) calls an intention and
fills in as the means become clear. *How it actually went* is the words of the
act that ended it — the completion's, as a withdrawal's *why* is its own — so it
is on the timeline where the ending already is, and reopening the task takes it
back. Kept apart, they let the end be read against the plan, which is the
whole of an [after-action review](https://en.wikipedia.org/wiki/After-action_review)
and of Deming's *check*, and against what done was to mean, which is the
review's first question — what was supposed to happen; folded into one notes
field, as most task tools do, the comparison has nothing to compare. An
assignment's terms may narrow the task's conditions for one delegate, never
replace them. A plan is not deliberation (see *What this is
not*): it is the route chosen, written after committing to it.

**Outcome** — an intention that a *claim become true*, rather than that an act be
performed. Satisfaction follows **monotonicity, not altitude**: a monotonic claim
("the paper is published") is satisfied at a moment and stays satisfied; a
non-monotonic one ("no important relationship neglected", "LDL under 100") has a
truth history — its metric's readings — and is never completed.
Altitude does not decide which — areas attract non-monotonic claims only because
areas never end.

**An outcome's truth has one writer: its targets' readings.** An outcome holds
zero or more *targets*, each a metric and the band it must stay in — "Cholesterol
in check" holds LDL, total cholesterol and triglycerides. **It is met only when
every target is met**, and when it is not, the verdict names the target that
fails. This is [FHIR Goal](https://hl7.org/fhir/R5/goal-definitions.html)'s rule
("all targets must be met for the overall goal to be met") and the one clinical
practice reached the hard way: ACR/EULAR abandoned the weighted DAS28 score as a
definition of remission because a good average hid swollen joints, and adopted a
[Boolean rule](https://arthritis-research.biomedcentral.com/articles/10.1186/ar3353),
every component under its own threshold. Nothing averages targets — the S17
failure in another place. A target whose latest reading is older than its
schedule allows makes the outcome *stale*, not met.

**Direction is per target, and must clear the noise.** A target is *improving*
when its distance to the band shrank, *worsening* when it grew — by more than the
metric's *meaningful change*, the size of change that is real rather than
measurement and biological noise. Lab medicine computes it as the
[reference change value](https://myadlm.org/science-and-research/clinical-chemistry/clinical-chemistry-trainee-council/pearls-of-laboratory-medicine-in-english/2012/biological-variation)
(about 25% for LDL, 49% for triglycerides); for a self-rating it is a point or
two. "No clear direction" is the honest answer more often than not: cholesterol
measured yearly takes years for signal to exceed noise
([Glasziou et al.](https://pubmed.ncbi.nlm.nih.gov/18458278/)).

A judgement you would make is a reading too — a rating you record, 1–10 against a
threshold, is a metric like any other — so there is no second verdict beside the
numbers to disagree with them.
This follows patient-reported outcome measures ([PROMIS](https://www.healthmeasures.net/explore-measurement-systems/promis)),
where a person rating their own state is the instrument, and it buys what a bare
"holds / doesn't" never had: a trend. "Couldn't tell" is not kept as an answer;
an outcome that keeps resisting a rating is usually two outcomes in one sentence,
and splitting it is the remedy.

**An outcome must be evaluable to be live.** A standard with no target is
*inert*: nothing can ever change its truth value. A target with none is not —
it is a milestone ("the alpha is complete"), monotonic, made true at the moment
you mark it achieved; a target with no targets is that milestone. Inert outcomes are permitted — one you
cannot yet measure is worth capturing — but they are reported as inert rather
than carried silently among outcomes that mean something.

**Contribution is not satisfaction.** A task or a protocol may serve one or more
outcomes, M:N and optional; not everything you do serves a declared end. Drafting,
editing and submitting do not publish the paper, and finishing a statin course does
not put the lipid panel in range — only the readings do.

**An outcome has one home and many contributors.** Its home is the scope that
holds it to account — where it is shown, reviewed and owned. Which efforts
*serve* it is not a second link: it is read off the tasks and protocols that
contribute, so an objective that cuts across two efforts is served by both without
either owning it, and without a link that could disagree with the work. What was
*tried* against it (S16) is the same reading: the protocols that served it, each
with its own window.

**A next action is a reading of a scope's intentions, never a fact about the
scope.** It is the first *available* one — available meaning you could begin it
now: not ended, past its `not_before`, not waiting on another open task or on
someone's answer, and not held by someone else. **Whether a task is waiting is
read off what it waits on, never set**: a status set by hand goes stale the
moment the thing it waits on changes, and a wait on the world ("the K-1
arrives") is a task too, completed when it happens. First means first by
rank, since rank is the only ordering the scope carries that you authored — a
scope's own intentions first, then each child scope's reading in the order you
ranked the children. A scope that expects work and has no available intention
anywhere beneath it is *stalled*, and that is a third failure
beside overdue and unexamined: nothing is late and nothing is neglected, there is
simply nothing you could pick up.

This follows GTD, where the Weekly Review's question is whether every project has
a next action — but Allen's projects list is an *index*, and the action itself
lives on the list you work from. [OmniFocus](https://www.omnigroup.com/omnifocus)
is the faithful implementation and makes "next action" a derived designation of a
task, with sequential ordering and deferral deciding it; Things and Kanban both
read it off list order. **Nobody stores it**, and the reason is that no act can
clear a stored one: completing the task it named leaves the prose behind,
asserting an action that no longer exists.

**Endings have causes**: *discharged*, *abandoned*, *voided*. Not *revised* — a
revised commitment continues, so recording a revision as an ending closes
something still owed. Not *lapsed* — a lapse is a silence, derived from absence,
and telling a silence apart from a decision is the entire point of writing the
other three down.

**No cause carries a sign.** Revising because you should never have committed is
good judgement; revising because you keep deferring is not; revising because the
object ceased to exist is neither. Valence is a judgement recorded *as a moment
about the intention*, later and revisable.

**Endings are acts.** A commitment is open until something ends it, and what
ends it is an occurrence — a completion, or a withdrawal that lets it go — so
the cause is what that act did to the intention, not a field set beside it. A
status therefore says only where an *open* commitment stands. The prior art
agrees on keeping the ending and divides on where its cause lives: iCalendar's
`VTODO` ([RFC 5545](https://www.rfc-editor.org/rfc/rfc5545.html)) and
[Linear](https://linear.app/docs/configuring-workflows) fold it into the status
(`COMPLETED`, `CANCELLED`); Jira's *Resolution* and
[FHIR Task](https://www.hl7.org/fhir/task.html)'s `statusReason` hold it apart;
the conversation for action ([Winograd & Flores,
1986](https://en.wikipedia.org/wiki/Understanding_Computers_and_Cognition)) ends
with a *declaration*, which is to say an act — the reading taken here, because
it is the one where the ending has a time, an actor and somewhere to attach the
later judgement of it. The causes follow [Cohen & Levesque
(1990)](https://doi.org/10.1016/0004-3702(90)90055-5), for whom a commitment is
dropped when it is achieved, believed impossible, or its reason no longer holds:
*discharged* and *voided*. *Abandoned* is the reconsideration Bratman allows and
they do not.

**Protocol** — a *course*: a commitment to follow a set of practices, and the
tasks that go with them, for a while, toward outcomes. "Rifaximin three times a
day for two weeks, then a breath test" is one; so is "the statin, every night,
indefinitely". It is an intention, not a folder: it has a window — a Day 1 and,
when it is bounded, an end — someone who set it, the outcomes it serves, and an
ending with a cause. A course run as planned is *discharged*; one stopped on day
five for side effects is *abandoned*; and the two must not look alike a year later
(S54). It may be paused, as a span (see *Effort*), and pausing it is one decision
for all of its practices.

It is not an effort. An effort is attention — indefinite, reviewed, failing by
neglect; a protocol is commitment — bounded, failing by not being done, and
ending by an act. A trial against high cholesterol is a protocol *in* the
Hyperlipidemia effort, not an effort of its own. Nor is it a label over things
you do regularly: practices that start and stop on their own belong directly to
their effort, and a protocol is used when several start, pause and end together.

This is [FHIR CarePlan](https://hl7.org/fhir/R5/careplan.html)'s split, and every
system with both levels draws it the same way: the plan carries the commitment —
period, author, goals, how it ended (`completed`, `revoked`,
`entered-in-error`) — and each activity carries its own timing. A plan's own
offsets count from its Day 1, as a trial's
[schedule of activities](https://database.ich.org/sites/default/files/ICH_Step4_M11_Final_Template_2025_1119.pdf)
does; and a dose change starts that clock again, because the lipid panel that
follows a statin is due weeks after the *change*, not after the first dose
([ACC/AHA 2018](https://www.ahajournals.org/doi/10.1161/CIR.0000000000000625)).

**A recipe is a protocol not yet applied.** It names its practices, its tasks and
the outcomes it aims at, timed relative to a Day 1 and belonging to no effort.
Applying it in an effort, from a day, makes a protocol: practices and tasks are
*created*, with real dates; what they act on — a medication, a metric, an outcome
already held — is *matched*, never duplicated, so a statin recipe applied on
Hyperlipidemia serves the "Cholesterol in check" that is already there (S16).
The protocol remembers which recipe made it and is not linked to it: editing a
recipe later changes no course already run (S29). This is FHIR's
[PlanDefinition](https://hl7.org/fhir/R5/plandefinition.html) and its `$apply`,
and a project tool's template; a protocol may also be written without one.

**Practice** — a recurring intention: something you commit to doing repeatedly —
a dose, an activity, a measurement — on a timing (see *Rule*). It belongs to a
protocol or directly to an effort or area. Each occurrence ends the way a task
does: done, skipped as a decision with a reason, or — derived from silence —
lapsed. **A practice changes by succession, not by edit.** Changing what it asks
— the dose, the medication, the timing — ends it the day before and starts its
successor, which names what it replaces; the past is judged against what was
asked then (S29). Correcting a mistake is different, and edits in place. This is
how a prescription changes ([FHIR MedicationRequest](https://hl7.org/fhir/R5/medicationrequest.html)'s
`priorPrescription`): a new request, not a rewritten one.

**Letting go is not deleting.** A dropped commitment stays, so that a year later
"I let this go" can be told apart from "I never had it" (S11). Delete is for a
record that should never have existed — FHIR keeps `entered-in-error` distinct
from `cancelled` for exactly this reason. [Things](https://culturedcode.com/things/)
and [OmniFocus](https://www.omnigroup.com/omnifocus) keep a dropped item beside
completed ones; Todoist offers complete or delete and nothing between, which is
the position declined.

### Occurrence

**Moment** — something that happened. It carries no window and no intention.
Its `started_at` may be in the future when the time is already settled: a meeting
next week is an occurrence awaiting arrival, not a range still closing.

**A moment happens at an instant or on days, and a day is never an instant.**
"The 5th" is the 5th for every reader; an instant is a point each reader converts
into their own zone, so a day stored as one — midnight, noon, in any zone — is a
different day for someone. A day-precision moment holds its first day and the
day after its last, as DTEND does, and no end at all for a single day. Every
calendar standard draws this line:
iCalendar's `VALUE=DATE` ([RFC 5545 §3.3.4](https://www.rfc-editor.org/rfc/rfc5545#section-3.3.4)),
Google Calendar's `start.date` beside `start.dateTime`, JSCalendar's
`showWithoutTime` ([RFC 8984](https://www.rfc-editor.org/rfc/rfc8984)), and
Temporal's `PlainDate` beside `Instant`. Where a day must meet an instant — a
window, an ordering — it is read in the principal's zone, and it opens there.

**`kind` names the act**, never its subject, never its target type, never its
tense. A planned lunch and a lunch you ate are both `occasion`. Every kind is
written by the surface that creates the moment; no surface asks the user, and
there is no exception — a kind that meant "not yet said what this is" would be a
state wearing a type's clothes.

**Prose comes in two acts, and the difference is who could have written it.**
An **observation** is of the world: it could in principle be corroborated by
another observer, and any actor may write one — an agent reporting that a backup
failed is observing. A **reflection** is the principal's own interiority, and no
other actor can write one, because there is nothing for them to be inside of.
This is the line ethnographic method already draws between descriptive and
reflective field notes ([Schatzman & Strauss,
1973](https://archive.org/details/fieldresearchstr0000scha); Bogdan & Biklen),
and the older one between a commonplace book and a diary.

**The distinction is authorship, not subject matter.** A reflection may be
*about* something — being frustrated with a project is inward, and it belongs on
that project's timeline. Reading the difference off the presence of a subject
link would restate the link in the kind, which is the redundancy that retired
`note_type`.

**There is no capture kind and no inbox.** Writing you have not categorised goes
in the whiteboard — one scratch buffer you re-read — and becomes a real object
only by being rewritten as one. That rewrite is deliberate and is the filter:
this follows [Bullet Journal](https://bulletjournal.com/pages/learn)'s *migration*
rather than GTD's in-basket, on the grounds that anything not worth retyping was
not worth keeping, and that a queue nobody empties is worse than no queue. **A
button that converted whiteboard text into an object would rebuild the inbox**,
and is the thing this declines.

**A moment's relation to a thing is one of four roles**, closed and about the
*manner* of involvement rather than what is on the other end: `subject` puts the
moment on that thing's timeline, `mention` puts it in that thing's backlinks,
`participant` and `place` say who and where. A per-type vocabulary (`doses`,
`measures`) would restate kind plus target type.

**Moments and intentions relate two ways**, M:N in both directions: a moment may
**generate** intentions and may **discharge** them. One errand discharges three
commitments; one meeting generates two.

**Rule** — a statement of what recurs. Its occurrences are *computed, never
materialised*; a projection becomes a moment only when something happens to it.
`kind` says what its occurrences are, exactly as a moment's `kind` names an act.

**A rule is a practice or a series, and the two share only their timing.** A
practice (a dose, an activity, a measurement) is an intention that recurs: it can
lapse, be skipped, and be measured for adherence. A *series* — a weekly meeting —
is an occurrence that recurs: it happens whether or not you commit to anything,
and missing one is not a lapse. [RFC 5545](https://www.rfc-editor.org/rfc/rfc5545.html)
draws the same line between a recurring `VTODO` and a recurring `VEVENT`. What
they share is *timing*, which is a property things have rather than a thing —
FHIR's `Timing` is a datatype used by many resources, not a resource.

**A rule is timed one of three ways.** *On the calendar* — "Sundays at 8pm" —
following [FHIR Timing](https://build.fhir.org/datatypes-definitions.html) and
RFC 5545. *Since the last time* — a window after the last fulfilment, *not
before* a minimum gap and *due within* a maximum: "lipids every three to twelve
months" is both, and a late draw moves the next one rather than leaving a fixed
quarter to nag ([OmniFocus](https://support.omnigroup.com/of2-catch-up/)'s
*defer another* and *due again*; Todoist's `every!`). *From the protocol's start*
— a one-off at an offset, with a window: "lipid panel at week six, give or take a
week", as a clinical trial's
[schedule of activities](https://database.ich.org/sites/default/files/ICH_Step4_M11_Final_Template_2025_1119.pdf)
times its assessments from Day 1. No calendar standard can say the second or the
third; both stay computed, by reading the last fulfilment or the start. Chained
succession — where only finishing this one says when the next is owed — is the
second timing, so a commitment that recurs is a rule like any other: there is one
way to say that something recurs, not one for tasks and another for the rest.
*As needed* is not a timing: it is permission and a ceiling. A rate with no fixed
days — "three times a week" — is declined until something needs it, because it
moves *missed* to the period's end.

**A protocol's practices are doses, activities and measurements.** A measurement
step reads one metric or one panel, and is *fulfilled by the reading* — recorded
from Today, from an outcome, or from the panel itself, the step is met the same
way. As with every step, a missed one is derived from silence and a skipped one
is a decision with a reason, so a check-in you stop doing is a lapse on its
effort. This is how every care plan standard composes a regimen —
[FHIR CarePlan](https://hl7.org/fhir/R5/careplan.html), openEHR task planning,
the trial schedule of activities: interventions and assessments in one schedule,
the result recorded apart from the request.

**A panel is the metrics read together** — by a lab from one draw, or by you in
one sitting. A lipid panel and a weekly check-in are the same shape: one act, one
time, one context written once ("fasting"), several values, each still its own
reading on its own metric and trended alone
([FHIR Observation `hasMember`](https://hl7.org/fhir/R4/observation.html); a
check-in is FHIR's QuestionnaireResponse). A self-rating carries its written
*anchors* — what 1 and 10 mean — because the meaning of a number you give drifts
([Sprangers & Schwartz, 1999](https://doi.org/10.1016/s0277-9536(99)00045-3)).

---

## What this is not

- **Not BDI, though it borrows its line.** Commitment is what distinguishes
  intention from desire ([Bratman; Rao & Georgeff](https://cdn.aaai.org/ICMAS/1995/ICMAS95-042.pdf)),
  which is why endings record causes. But no beliefs, no desires, no plan
  library. **Deliberation is not represented** — competing routes live in prose,
  and the system's entry point is *commitment*. The journal is therefore
  architectural, not a feature: it holds the part of thinking the model declines
  to hold.
- **Not joint-intention theory.** RACI plus a staleness detector carries the
  usable content of collaborative commitment without mutual-belief logic.
- **Not event sourcing of the whole model.** Standing things are not folds over
  moments. Only intention and attention *state* is, because endings and appraisal
  need the history.
- **Not a planner.** Nothing propagates. If B must follow A, moving A does not
  move B. Adding that means Simple Temporal Networks, and it is a separate
  decision.

Prior art this rhymes with, for a reader who wants to check it:
[PROV-O](https://www.w3.org/TR/prov-o/) makes `Plan` an Entity and `Activity` an
occurrence, for the same reason satisfaction is separated from contribution.
[Lifestreams](https://www.cs.yale.edu/homes/freeman/lifestreams.html) put past and
future in one stream — that unification belongs in the *view*, and this model
keeps it there. [Dyreson & Snodgrass](https://dl.acm.org/doi/10.1145/288086.288087)
formalised the closing window as valid-time indeterminacy, and went further than
we do: theirs carries a distribution, ours only bounds. Cadence follows the
[HL7 FHIR Timing](https://www.hl7.org/fhir/datatypes.html#Timing) subset;
calendar interchange follows [RFC 5545](https://datatracker.ietf.org/doc/html/rfc5545);
addresses follow the intersection of vCard ([RFC 6350](https://datatracker.ietf.org/doc/html/rfc6350))
and schema.org `PostalAddress`.

---

## Core and external

**Core** is what would still mean something if every other system disappeared.
**External** is what exists only because another system exists. The test is that
question, applied to the concept rather than the table.

| | core | external |
|---|---|---|
| calendar | a moment, and who was in it | how it was shared: the iCalendar record, invites sent, RSVPs received, reminders fired |
| places | a location; a visit | the raw sensor feed, unpromoted candidates, the geocoder's cache |
| people | a person, an organization | — |
| notification | — | push subscriptions, nudges already sent |
| operations | — | the change feed, tokens, preferences, migration state |

Two rules follow, and both are worth keeping:

1. **Dependencies point one way: external may reference core; core may not
   reference external.** The calendar record keys on the moment, not the reverse;
   a visit references a location, not the reverse. This is currently true of
   every foreign key in the schema, and it is what makes an integration
   removable.
2. **A derived external record must be rebuildable and must not clobber authored
   data.** A visit is a fold over pings and can be recomputed; a moment you wrote
   cannot. That is why derived moments carry `source='derived'` — a rebuild has
   to be able to tell them apart.

---

## Delegation asks four questions

Delegation is four questions, not one, and only the last of them is this model's.

| | the question | answered by |
|---|---|---|
| **identity** | who is this actor | a Person, and whatever portable form vouches for them |
| **authority** | what may they do, on whose behalf | a grant, held apart from the thing granted |
| **enforcement** | what can they in fact touch | the machine — a uid, a mode bit, a socket |
| **commitment** | what is owed, by when, to what end, and what survives a refusal | **this model, and only this** |

The first three are *external* by the test above: they exist only because other
actors exist, and they are older and better solved than anything here. The fourth
is core — it would still mean something if every other actor disappeared, because
you make commitments to yourself.

**They are separate because they are checked at different times.** Authority is
ambient and instantaneous; it answers *may this act happen now*. A commitment is
outstanding over an interval and is answered by whether it was discharged. A
system that expresses delegation as permission can say who may act and can never
say who owes what — and the substitution is silent, because **permission is not
promise**.

**The prior art covers the assignment and not the commitment, without exception.**
The line is unbroken: [Winograd & Flores](https://en.wikipedia.org/wiki/Understanding_Computers_and_Cognition)'s
conversation for action (1986); [FIPA-Request](https://www.fipa.org/specs/fipa00028/SC00028H.html)'s
request/agree/refuse/inform-done and [Contract Net](https://www.fipa.org/specs/fipa00029/XC00029G.html)'s
allocation by bid; iCalendar's `VTODO` with `PARTSTAT`, `DELEGATED-TO` and iTIP's
`REQUEST`/`REPLY`/`COUNTER` ([RFC 5545](https://www.rfc-editor.org/rfc/rfc5545.html),
[RFC 5546](https://datatracker.ietf.org/doc/rfc5546/)); [WS-HumanTask](https://docs.oasis-open.org/bpel4people/ws-humantask-1.1-spec-cs-01.html)'s
claim/start/complete; and [A2A](https://a2a-protocol.org/v0.2.5/specification/)'s
task lifecycle. Every one standardises who holds the work and whether they took
it. None carries what is owed, to what end, or what becomes of the obligation when
the holder refuses. Surveyed against a governance taxonomy the same hole appears
from the other side — *"agent community governance constitutes a missing
architectural layer above current interoperability standards, not a missing
feature within them"* ([Kang & Diponegoro, 2026](https://arxiv.org/abs/2606.31498)).

Two consequences. **Assignment is expressible in a standard and commitment is
not**, which is why the loop may live behind a boundary while the obligation does
not. And **every operating system's built-in way to act for someone else is
impersonation** — `sudo -u`, a service account, a shared login. Each one drops
the delegator from the record, inverting the rule that delegation moves
Responsible and never Accountable. Whatever carries an assignment must name both
parties; anything that makes the act look like the delegate's own cannot.

---

## Acting for the principal

Three kinds of actor, told apart by what they may do in the principal's name.

| | who | what they may do |
|---|---|---|
| **principal** | the person this system belongs to | everything, including granting authority |
| **deputy** | an actor the principal has granted authority to act on their behalf | commit, delegate and declare satisfaction in the principal's name, within the grant |
| **delegate** | an actor doing work it accepted | answer what it was offered, report, deliver, and hand on what it holds |

**Commitment can be delegated; authority is granted only by the principal.** A
deputy may offer work, accept it for you, settle it and end it, but no actor may
create a deputy or widen a grant except the principal. Otherwise authority could
be passed along a chain nobody chose (S48), and revoking it would not reach the
end of the chain.

**A deputy's act is recorded as the deputy's, on the principal's behalf.**
Delegation is not impersonation. A record that says only "the principal did
this" cannot be reviewed, and reviewing the deputy is the reason to have one at
all (S59). This is the split OAuth 2.0 Token Exchange draws between impersonation
and delegation: the token names the subject and, separately, the actor
([RFC 8693 §4.1](https://www.rfc-editor.org/rfc/rfc8693#section-4.1)). FHIR's
Provenance draws the same split as `agent.who` and `agent.onBehalfOf`
([FHIR Provenance](https://hl7.org/fhir/R5/provenance.html)). A claim to act for
the principal that no grant stands behind is not an act on their behalf, however
it is worded (S60).

**Accountable is the principal, for everything in the system.** It answers for
the outcome and has no moves of its own. It is fixed when a commitment is made,
and no hand-off moves it, however long the chain.

**Responsible is relative to who asked.** On one of your commitments it names
whoever answers *to you* for it: you, until someone accepts it from you. A
delegate that hands part of the work on keeps answering to you. The hand-on is
its own conversation, and who is doing the work now is read off that chain, not
written on the commitment. RACI assigns R relative to an A, and this applies that
at each step. It is also what keeps a chain of agents out of the principal's
attention without hiding it (S58).

**A deputy may declare satisfaction when the criteria were written before the
work.** Ending a commitment as discharged is a judgement. A deputy may make it on
the principal's behalf when the commitment's *done when* was written in advance
and the result can be checked against it, because the judgement is then the
principal's own, made earlier. Where there is no such criterion, or the result
cannot be checked, the deputy delivers to the principal instead. Either way the
ending is the deputy's act and can be reopened. A grant is the principal's choice
of where this applies, and may cover every area.

---

## The scenarios

They live in **`docs/scenarios.md`**, at the repository root, and a change to this
model is legitimate only if every one of them still has an answer.

They are not here because this file holds *definitions*, and a scenario is not
one — it is a situation the definitions have to survive. They also have to answer
for the SPA as much as for the API, and both interaction defects of 2026-07-30
had correct answers at every table, so a scenario set filed under the data model
would have been asking only half its question.

---

## What the domain has not decided

Open questions about *what a concept is* — not about what is built. Each is a
question this file cannot currently answer, which is the only reason it is here.

**What is a request, and is it one concept or several?** Six overlapping answers
exist — `tasks`, `requests`, `commitments`, `delegations`, the
`POST /tasks/{id}/assignment` endpoint, and the `delegated`/`delivered` values
inside `TaskStatus` (see `erd.md` §4). The domain has a well-developed formal model for this — the
*conversation for action*: request, promise, performance, declaration of
satisfaction, with counter-offer and decline as first-class moves
([Winograd & Flores, 1986](https://en.wikipedia.org/wiki/Understanding_Computers_and_Cognition);
built as The Coordinator, later Action Workflow). What is undecided is whether
assigning a task, asking someone a question, and delegating an outcome are one
loop with different payloads or genuinely different concepts. Until that is
settled, `scenarios.md` S21 and S22 have four possible homes and no answer.

Two constraints already hold and any answer must keep them: **delegation moves
Responsible, never Accountable**; and **assignment and intention must not share a
state machine**, or "they said no" reads as "it is over". The second is currently
violated in one place — `TaskStatus` contains `delegated` and `delivered` — and
no row uses either value, so it is cheaper to fix now than it will ever be.

What the prior-art survey narrows, without closing: *assignment* is the half every
standard already speaks, so an answer that names it as one concept can be
expressed in one, and an answer that keeps three cannot be expressed in any. That
is an argument about legibility rather than a decision — the question is still
whether asking, assigning and delegating differ in kind or only in payload.

**Is a person assigned, or responsible, or both?** `tasks` carries
`assignee_id` and `responsible_id` and they name the same person on every row.
Either they are one concept with two names, or they are the RACI *R* and a
narrower "who is holding this right now" — in which case nothing has ever
written them apart. Until it is settled, any read that routes work must accept
both, because a writer that moves only one is otherwise invisible.

**Whose attention did a moment consume?** A moment has a duration and no actor.
That is a saving while one person writes every moment, and a defect the first
time an agent writes one.

Undecided beneath it, and only visible once there is more than one actor: whether
an actor is *asserted* or *attested*. A bearer credential asserts — the writer
names itself and nothing checks the claim, so the record is exactly as good as the
writer's honesty. An attested actor is corroborated by something the actor did not
write. The two are the same column and different evidence, and which one the model
requires has never been stated.
