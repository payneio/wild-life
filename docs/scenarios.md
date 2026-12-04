# Scenarios — what must be possible

**One set. A change to this system is legitimate only if every one of these still
has an answer.** That is the test, and it is the only reason this file exists.

Each scenario asks two things at once: whether the model can **represent** the
situation, and whether a person can actually **do** the thing under the
constraints they are in when they try. They were two sets for a day, S and U, and
every one of the nine domain scenarios turned out to have a use-scenario twin
saying the same thing at a different resolution — so the distinction cost a branch
at every reference site and bought nothing. The two questions are still worth
asking. They are properties of a scenario, not a filing system.

**The form.** The situation with its real constraints, what must work *without
being told how*, and the failure it guards against. Where a guard is dated, it
happened.

**Adding one is how the system grows.** Write it before the feature, not after, or
it is a justification rather than a specification. `change-the-model` and
`model-the-domain` both route here.

**This file says nothing about what is built.** Like `api/docs/domain.md`, a claim
here may be unmet but cannot be out of date.

---

## A · Jotting and migration

**S1 · The thought with nowhere to go.** Mid-conversation, phone, eight seconds.
Something matters and you have no idea what it belongs to yet.
*Must work:* write it and put it down in one gesture, naming nothing — no type,
no project, no date. It lands in the one place you re-read, and stays there until
you rewrite it or delete it.
*Guards:* a surface that asks a required question is a surface you stop using,
and so is one you cannot reach in a gesture — the thought then lives in your head
or in another app. Reaching the scratch buffer from a phone is the whole of this
scenario; being able to reach it from a desk is not.

**S2 · The buffer, on Sunday.** Laptop, twenty jotted lines.
*Must work:* turn the few that matter into real objects by writing them as such,
and delete the rest, leaving the buffer empty enough to be worth re-reading.
*Guards:* a scratch buffer that becomes a second backlog. The rewrite is the
filter and is deliberate — **a control that converted a jotted line into an
object would rebuild the inbox this system declines to have**
(`api/docs/domain.md` → *Occurrence*), and the queue nobody empties is the
failure both are trying to avoid.

**S3 · The thing that is already about something.** You are looking at a project
and want to write a paragraph about it.
*Must work:* write it from there; it is filed by the act of writing, not by a
subsequent step, and it appears on that project's log immediately — not after a
tick.
*Guards:* the lag that made writing feel unrecorded, and the `notes` column every
object grows when it has nowhere to write.

**S4 · Naming a person mid-sentence.** Typing prose, you reach someone's name.
*Must work:* `@` completes them, in *every* composer, including immediately after
punctuation, and the reference survives as a link rather than as text.
*Guards:* 2026-07-30 — the trigger worked in one composer and not another, which
is worse than not existing, because you cannot tell which surfaces to trust.

**S5 · Writing with a picture.** You photographed the cabinet options.
*Must work:* attach it to what you wrote, inline, and see it wherever that writing
appears.
*Guards:* prose surfaces that silently cannot hold what you were looking at.

---

## B · The day

**S6 · Opening the app at 7am.** One minute, half attention.
*Must work:* what is scheduled or due today, what is happening today, and what has
been neglected — on one screen, without navigating. If there is nothing, it says
so plainly rather than showing an empty frame.
*Guards:* a landing page that requires a decision before it tells you anything.

**S7 · Yesterday, read back.** You want to see what a day actually contained.
*Must work:* one stream, everything — prose, doses, meetings, measurements,
completions — grouped by the day *you* were in, not the day UTC was in.
*Guards:* 2026-07-28 — doses logged in the evening appeared on the following day
for every reader west of Greenwich.

**S8 · The unplanned evening.** A friend calls in crisis and you spend the evening
with them. Nothing planned it, and it still belongs to your life.
*Must work:* record it afterwards as something that happened, with the person on
it, without a task, a project, or a prior intention to attach it to.
*Guards:* a system that can only describe what it predicted.

**S49 · Picking up where you left off.** Weekday morning, thirty seconds, from
whatever page you are already on. Twenty open projects; you are living in four of
them this fortnight and the other sixteen are real but dormant.
*Must work:* reach the work you are actually in without navigating to a list and
scanning it — the live ones offered first, ordered by when work last happened in
them, each showing the next thing to do. Which ones those are is read off what
happened, never typed. Naming one you can already name must not cost more than
that.
*Guards:* an index page pressed into service as a launcher. The hierarchy is the
right shape for browsing containment and the wrong shape for this: ordering the
morning by area name is alphabetical, not attentional. On 2026-08-25 Projects
rendered 20 program headings for 20 open projects, 13 of them holding nothing but
a create box — a third of the page's height offering to start work in programs
that had none. And the ordering key rotting the way prose does: S45 retired
`projects.next_action`; `last_activity_date` sat beside it, was written once by an
import on 2026-07-17, and made the review dashboard report all twelve active
projects stale, including four whose tasks had moved that morning.

---

## C · Commitment and planning

**S9 · Deliberation becoming commitment.** Months, phone and laptop, one sitting
to convert. Weeks of writing about being tired, no commitment. Then a decision:
sort the gut problem. It becomes an effort with a measured objective, a protocol
and tasks. At week six the doses stop; two weeks later you notice and restart.
*Must work:* hold competing routes in prose, from the phone, without any of them
becoming tasks; convert one when you decide, in one sitting at the laptop, from
the effort's own page; and have the week-six silence be *findable* — a lapse
nobody declared is still a lapse. It reaches Today within a week without being
looked for, and a year later it can still be told apart, from the effort, from a
stop you declared.
*Guards:* a model whose entry point is a form. The journal is architectural for
this reason: it holds the part of thinking the model declines to hold.

**S10 · One line, then gone.** You know the next action; you do not want a form.
*Must work:* type a title in the list you are already looking at, commit it, keep
typing the next one. The new row is visible where you are, so a mistake is
deletable in place.
*Guards:* orphans created by a modal that navigated away.

**S11 · A vague intention sharpening.** "Sometime this summer, redo the deck" →
July → the 14th with a contractor booked. It rains; it happens on the 21st.
*Must work:* express both ends — not before June, not after August — and narrow
them as the plan sharpens, without being told it is overdue on September 1 for a
season in which nothing bad happened. A revision may be a success, a failure, or
neither: the commitment may have been wrong to make, or its object may have ceased
to exist.
*Guards:* the four days a deadline was the only bound available; and endings that
carry a sign.

**S12 · Waiting on the world.** The tax return cannot start until the K-1 arrives
in mid-February.
*Must work:* say so, and have the task become available if the K-1 comes early —
rather than hiding until a day you picked as a proxy.
*Guards:* `scheduled_date` pressed into service as an availability bound, which it
is not: scheduling is attention, availability is commitment.

**S13 · Ordering a board.** Six things this week; the order matters and cannot be
argued from priority alone.
*Must work:* drag to rank, and have the rank persist and mean something relative
to its siblings.
*Guards:* a rank you could type, which says nothing without the list beside it.

**S14 · One act, several commitments.** A library book to return, a prescription
to collect, a parcel to post — three commitments in different scopes. One Saturday
trip discharges all three.
*Must work:* discharge all three from one act, without pretending they were one
task or copying the act three times.

**S15 · What is this for.** Looking at a task, you want to know which objective it
serves — and from the objective, what is left before it.
*Must work:* both directions, optional on both ends, and completing every
contributing task must **not** satisfy the objective.
*Guards:* contribution read as satisfaction; drafting and submitting do not
publish the paper.

**S16 · An objective changing altitude.** Laptop, at a review, one page per move.
"My lipid panel is in range" starts as a standing claim under Health. Later it
is the claim of a Lipids effort, with a number to reach; a twelve-week statin
protocol is tried against it, then an exercise block.
*Must work:* it remains the same objective throughout, with one history — its
judgements and its readings, readable from the claim — and moving it between
homes is done from the claim itself. What was tried against it is visible from
it. The attempts are protocols and tasks on the effort, not efforts of their
own: an effort is a unit of attention, not an attempt.
*Guards:* re-creating it at each altitude, which loses the case most worth
auditing.

---

## D · Attention and review

**S17 · Two kinds of failure.** Forty open tasks: six overdue that you knew about,
twelve never looked at since capture. And a whole area unreviewed for months. A
Sunday hour.
*Must work:* see the two separately — overdue commitments, and scopes nobody has
looked at — because they are different failures with different remedies.
*Guards:* one "attention" number that averages them into meaninglessness.

**S18 · The claim that is never done.** "No important relationship neglected." It
is true or false today and can become false again.
*Must work:* record how it stands in one gesture from where you are looking at
it — a rating you give it is a reading like any other — and have the reading join
a history, with a trend, rather than close anything.
*Guards:* a claim with a deadline, which is the wrong prompt for something never
done; and a second verdict beside the metric that can disagree with it — the
holds / doesn't / can't-tell judgements, retired 2026-10-07, would have.

**S19 · The objective nothing can measure.** You capture a standard with no metric.
*Must work:* keep it, and report it as inert — nothing can ever change its truth
value — rather than carry it silently among claims that mean something.

**S20 · Reviewing a scope from the scope.** You are in an area and it is time.
*Must work:* start its review from there, covering the period since the last one,
and have that examination count against the cadence — activity inside it does not.
*Guards:* activity mistaken for attention; a busy project nobody has looked at.

**S45 · The project you cannot pick up.** Sunday, one screen, scanning twenty-five
open projects. Some have something you could start this minute; some have nothing —
every task done, or every one waiting on somebody. Nothing is overdue and nothing
is unexamined, so neither of S17's failures fires.
*Must work:* see, per project, what the next thing to do actually *is*, and see
plainly which projects have no such thing — as a fact read off the tasks, not an
assurance typed somewhere. Ranking the tasks is how you change the answer.
*Guards:* the answer stored as prose. `projects.next_action` was a text column
for a year; nothing could clear it, ten of its sixteen values came from one
import and never moved, one still read "(DONE)", and it reported 12 of 25 open
projects stalled while 14 had no task at all — wrong in both directions, because
prose can assert an action that does not exist and its absence can deny one that
does.

**S51 · The concern with no finish line.** Mid-week, laptop, one page. CSTF is
something you keep doing — networking, fundraising — with tasks arriving now and
then and no end in sight.
*Must work:* add a task to the thing itself, from its own page, in one gesture,
and see the work of everything beneath it there too without navigating, so
working on CSTF is one page rather than three. Whether it can finish is something you can change later, not something
you had to decide when you made it.
*Guards:* 2026-09-30 — CSTF Networking and CSTF Fundraising were created as
projects for no reason but that a program page could not hold a task, so one
concern was spread over three pages and the bouncing between them read as a
need for tabs.

---

## E · Other people

**S21 · Delegation that stalls, then declines.** You commit that a paper will be
published and delegate the draft. Three weeks of nothing. Then they decline. You
still owe it.
*Must work:* offer, accept, decline and withdraw as moves on the *assignment*,
leaving the commitment yours throughout, and the three weeks of nothing visible as
staleness. "They said no" must never read as "it is over".
*Guards:* assignment and intention sharing one state machine.

**S22 · Asking, and being asked.** Someone owes you an answer; you owe someone
else one.
*Must work:* see both directions, and see what has gone quiet.
*Open:* whether asking, assigning and delegating are one loop or three is
undecided — `api/docs/domain.md` → *What the domain has not decided*. This
scenario is the test any answer must pass.

**S46 · The commitment whose assignment lives elsewhere.** You owe a paper. The
assignment is held somewhere that is not this system — another tool, a service you
run separately, someone else's inbox. Three weeks of nothing, then they decline.
*Must work:* the decline ends the assignment and reaches you as a decline, not as
a deletion; the commitment is still yours and still due; and the whole exchange —
who was asked, when, what was said, and the silence in between — is readable from
the commitment without opening the other system.
*Guards:* a coordination boundary that makes S21 unanswerable by putting the
assignment's history out of reach. Splitting a system is legitimate; splitting a
commitment from its own record is not. Note also what the split must *not* cost:
S25 still has to answer in one query.

**S23 · A meeting that generates commitments.** At a recurring meeting three
decisions are made; you leave with two commitments, one yours and one on the
team's behalf.
*Must work:* capture them *from the meeting*, with the meeting as their origin, so
"where did this come from" is navigable later.

**S24 · The same person, twice.** Two records for one person, made months apart.
*Must work:* merge them and have every reference — moments, mentions, tasks,
attendance — follow the survivor, with nothing orphaned. And have the duplicate be
findable in the first place.
*Guards:* a merge that repoints typed foreign keys and misses the polymorphic
ones.

**S25 · Everything with someone.** You are about to see them.
*Must work:* one query — every moment they were in, everything about them, what is
outstanding with them — regardless of which surface produced each.
*Guards:* attendee addresses conflated with people, which is what made this
unanswerable before.

**S58 · Hand it to the chief of staff.** Phone, between meetings, ten seconds. A
task is technical, detailed, and not worth your attention: a dependency to bump,
a report that renders wrong.
*Must work:* give it to your chief of staff in one gesture from where you are
looking at it, and then stop thinking about it. From then on the task says who
answers to you for it, and which specialist is doing the work. You hear about it
again only if it needs a decision only you can make, if it has stalled, or when
it is done.
*Guards:* delegation that costs the attention it was meant to save — a hand-off
you have to follow up — and a hand-off with no record that you made it.
2026-12-03: the chief of staff took work by convention, and the task said only
that it was yours.

**S59 · What it did while you were out.** The morning after, five minutes, laptop.
Overnight your chief of staff closed eleven tasks, turned two back to a
specialist, and left one waiting on you.
*Must work:* see what was closed on your behalf, apart from what you closed, each
beside the "done when" it was checked against, and reopen any of them in one
act. See what is waiting on you, and why — a decision, an irreversible step, a
stall — without reading the rest.
*Guards:* an agent's acts recorded as yours, so that reviewing it means
remembering what you did yourself. Until 2026-12 the chief of staff held your own
credential here, and every task it wrote read as yours. And a review that is
only possible by reading everything.

**S60 · Speaking for you.** An agent you never gave authority to opens a
conversation about one of your tasks, names you as accountable, and offers the
work to a third agent.
*Must work:* it cannot move your task. Only you grant authority to act on your
behalf, and only an actor you granted it to can commit in your name. What the
agent did is still on record as its own. Granting and revoking are acts you make
on purpose, and revoking leaves the record of what was done intact.
*Guards:* authority read off a claim. 2026-12-03: any credential that could open
an entry could name anyone accountable, and nothing checked it. S47 asks whether
the actor is who it says; this asks whether it may act for you at all.

---

## F · Body and health

**S26 · The 7am dose, one hand.** Kitchen, kids, phone in one hand.
*Must work:* log what you took in one gesture and have it land on today — with the
amount, without opening the medication, and without navigating to a protocol.
*Guards:* the timezone defect (S7); and a logging path that requires finding the
schedule first.

**S27 · The step you skipped.** You did not take the evening dose.
*Must work:* record that, with a reason, distinguishably from having simply not
recorded anything — and not have the skip appear on the timeline as something that
happened.
*Guards:* silence and decision made indistinguishable, which is the whole reason
endings carry causes.

**S28 · The panel.** A lipid panel comes back: five values, one blood draw.
*Must work:* enter it as one act with a value per metric, with act-level context
("fasting") recorded once, and each value graphable on its own.
*Guards:* five separate readings that no longer know they were the same draw.

**S29 · The protocol that changes.** A medication's dose changes mid-course, or
the protocol ends.
*Must work:* change it going forward without rewriting what already happened.
*Guards:* a schedule edit that retroactively alters history.

**S52 · The weekly check-in.** Sunday evening, phone, two minutes. Nine
self-ratings are due.
*Must work:* Today offers the check-in by name with how many readings it holds;
one sheet, one sitting; each value lands on its own metric with its written
anchor beside it; skipping the whole sitting is a decision with a reason; three
silent Sundays show as a lapse on the effort that holds it.
*Guards:* self-ratings that exist and are never asked for — a metric with no
schedule is a metric nobody reads.

**S53 · The trial with a follow-up test.** A statin is started.
*Must work:* the protocol holds the dose and "lipid panel six weeks in, give or
take a week, then every three to twelve months"; the draw appears on Today when
its window opens, not before; recording it once updates "Cholesterol in check",
whose verdict names the measure still out of range; a late draw moves the next
one rather than nagging on a fixed quarter; a dose change starts the clock again.
*Guards:* a follow-up that lives only in your head, and a schedule that cannot
say "since the last one".

**S54 · The course stopped early.** An antibiotic course is set for fourteen
days; on day five the side effects end it. Another course of the same drug runs
its full two weeks.
*Must work:* stop the first in one act with its reason, so every practice in it
stops expecting anything from that day; mark the second finished as planned; and
a year later, from the effort or from the outcome they served, tell the two apart
at a glance — and tell both from a course that simply ran past its end with
nothing said.
*Guards:* a course ended by editing its end date, where "finished" and "gave up"
are the same row.

**S56 · How did it actually go?** Laptop, the end of a task you planned: what it
was for, how you meant to do it — rewritten twice as you went — and now it is
done.
*Must work:* finish it with the plan in view, say how it actually went in the
same act, and have that land on the timeline as the finishing of it; a year
later read what, how, and how it went apart, and see that the plan changed.
Finishing a small task with nothing to say stays one tap.
*Guards:* a single notes field where the plan is overwritten by the outcome, and
a resolution kept apart from the act that ended the task, which outlives a
reopening.

**S57 · Is it really done?** Laptop, a few minutes. An agent says it has finished
a task, or you think you have, and the result is a diff, a deployment, a
changed setting.
*Must work:* read what *done* was to mean — written before the work, beside what
the task is for and apart from how it was to be done — and check the result
against it before the task ends; then say how it went against those same words.
Whoever does the work can write the criteria for work they hold. A task with
nothing to check still finishes in one tap.
*Guards:* criteria folded into the description, where they read as more of
*what* and are not checked (2026-10-22: "Done when:" paragraphs in task
descriptions, with the route mixed in); and QA against what you remember asking
rather than what you asked.

**S55 · Running a course you've run before.** The botanical protocol worked last
spring; the methane is back.
*Must work:* start it again from a day, in one act, from the effort's page — its
practices, its follow-up test at week four and the task to reorder the herbs
appearing with real dates — serving the same IMO outcomes rather than new copies
of them; and change this run without changing the last one.
*Guards:* re-typing a regimen from memory, and a template edit that rewrites the
history of the courses made from it.

---

## G · Places

**S30 · Where I was.** You need to reconstruct a day, or to say where something
happened.
*Must work:* the day's visits, derived from the phone's own record, and a place
attachable to anything that happened.
*Guards:* a derived visit overwriting something you wrote; derived and authored
must be distinguishable, and a rebuild must not clobber.

**S31 · The place worth keeping.** Somewhere you keep going has no name.
*Must work:* promote it to a real location once, after which everything past and
future refers to it.

---

## H · Time, calendar, and the world outside

**S32 · Dragging a range.** You block Thursday afternoon on the canvas.
*Must work:* the drag has already said *when*, so only the title is missing, and
you stay on the canvas to keep going.
*Guards:* a form that asks again for what the gesture already carried.

**S33 · Notes from the meeting you are in.** You clicked the calendar item and the
meeting is starting.
*Must work:* write into it — the notes taken *during* it, attached to it — from
the thing you clicked. Every object you can click can be written into, with no
exception by kind.
*Guards:* 2026-07-30 — the description field was iCalendar's, and there was
nowhere that was yours.

**S34 · The recurring thing behind the occurrence.** You clicked one instance of a
weekly item and want to change the series.
*Must work:* reach what generates it, and choose whether the change touches this
one, this and following, or all.
*Guards:* 2026-07-30 — an occurrence with no route to its rule; and the same
appointment drawn twice weekly because two expanders both claimed it.

**S35 · An invitation arrives.** Someone sends you a meeting.
*Must work:* see it, reply yes or no, and have the reply reach them — echoing back
exactly what arrived, so the reply is valid to a system you do not control.
*Guards:* paraphrasing wire form; UID, SEQUENCE and organizer are one system.

**S36 · Inviting people.** You add two guests to something you own.
*Must work:* they are notified; a later change of time notifies everyone; adding a
third guest does **not** re-notify the first two.
*Guards:* notification storms, which train you to ignore them.

**S37 · Being reminded.** Something starts in ten minutes and you are elsewhere.
*Must work:* the device tells you, once.

**S50 · What did that buzz say?** A notification arrived while you were looking
elsewhere; it is gone from the lock screen, or it came to a different device.
*Must work:* the app shows everything it notified you about — what it said, where
it points, which ones are new — and gets you from one to the thing it was about.
Turning push off on a device, or never having turned it on, loses none of them.
*Guards:* 2026-09-22 — a work alert titled "Teams: Alice Smith" reached the phone,
and nothing in the app could say what it was or where it had come from, because
a push was sent and then forgotten.

---

## I · Memory, machinery, and trust

**S38 · Finding a thing you half-remember.** One word, wrong spelling, no idea of
its type.
*Must work:* one search across everything, ranked, that gets you there.

**S39 · The scratch buffer.** You paste something while offline; the connection is
bad.
*Must work:* an empty buffer must never be mistaken for a real one and saved over
it, and a failed save must say so rather than report success.
*Guards:* 2026-08-01 — 2,755 bytes lost exactly this way; recovery meant reading
dead tuples out of the heap.

**S40 · What changed, and when.** Something is different and you did not do it.
*Must work:* a readable history of what changed.

**S41 · A second machine writing.** An agent completes tasks and writes moments on
your behalf.
*Must work:* mint and revoke its credential; see what it did as *its* doing.
*Open:* a moment has no actor — `api/docs/domain.md` → *Whose attention did a
moment consume?* This scenario is the test.

**S47 · Who actually did this.** A record was written on your behalf and you need
to know by whom — not because you suspect anything, but because the answer has to
be worth something on the day you do.
*Must work:* the actor on the record is corroborated by something that actor did
not write. An actor who could have named itself anything has not been identified.
*Guards:* self-reported provenance. A bearer credential asserts the actor and
nothing checks the assertion, so an actor holding two credentials, or one it was
never issued, leaves a record indistinguishable from an honest one. S41 asks only
that you can *see* what an agent did; this asks that it could not have been
someone else — `api/docs/domain.md` → *Whose attention did a moment consume?*

**S48 · The agent that subcontracts.** An agent you delegated to hands part of the
work to a second agent you never chose, which hands part of it on again.
*Must work:* see the chain — who asked whom, and for what — however long it gets,
with accountability staying where it started. Withdrawing the first agent's
authority must leave nothing downstream still working.
*Guards:* accountability fanning out along the chain, which is the rule delegation
is supposed to keep; and authority that outlives its grant, which is what happens
when a delegate holds a credential of its own rather than one derived from yours.

**S42 · Two screens.** The laptop is open on the timeline; you log a dose on the
phone.
*Must work:* the laptop shows it, without a refresh.

**S43 · Settings you set once.** Zone, invite defaults, notification permission.
*Must work:* set them once and never be asked again.

**S44 · The machinery that stopped.** Something that runs on a schedule — a
reminder tick, a backup, a re-derivation — fails, or quietly stops firing at all.
*Must work:* find out from the app, without being the kind of person who reads a
journal. Both failures count, and the second is the one no failure-alert can see:
a job erroring every five minutes and a job that has not run since Tuesday are
equally broken and look nothing alike.
*Guards:* 2026-08-05 — the reminder tick returned 500 on every run for 45 minutes
(a migration applied without restarting the service) and said so only to
`journalctl`, so S37 was dead the whole time and nothing said so. The nightly
backup had been exiting non-zero for days on the same terms. The same silence is
why a suite could skip 143 tests behind a wrong password while reporting "199
passed", and why 80 dose and 88 measurement moments reached the timeline with no
payload at all.

---

## Coverage

Every surface, and the scenario that speaks for it. A feature with no scenario is
either undefended or unnecessary; a scenario with no feature is the backlog.

| surface | scenarios |
|---|---|
| Journal, Log band, composers, mentions, images | S3, S4, S5, S9 |
| Today | S6 |
| Timeline, moments, backlinks | S7, S8, S25 |
| Tasks: create, schedule, bound, rank, block, plan, done-when, resolve | S10–S14, S56, S57 |
| Areas, Efforts | S9, S16, S20, S45, S49, S51 |
| Outcomes, targets, means-end | S15, S16, S18, S19, S53 |
| Reviews, review dashboard | S17, S18, S20, S45 |
| Delegations, requests, assignment | S21, S22, S46, S58 |
| People, Organizations | S23, S24, S25 |
| Merge, Duplicates | S24 |
| Medications, Protocols, recipes, practices, doses, measurement steps | S9, S16, S26, S27, S29, S52, S53, S54, S55 |
| Allergies, Insurance | S29 |
| Metrics, Panels, check-ins | S15, S19, S28, S52 |
| Locations, Places, tracking ingest, candidates | S30, S31 |
| Calendar, occurrences, rules, recurrence editing | S32, S34 |
| Calendar mail (iMIP), invites, RSVP | S35, S36 |
| Reminders, push, nudges, notifications | S37, S50 |
| Whiteboard (the scratch buffer) | S1, S2, S39 |
| Search, the ⌘K launcher | S38, S49 |
| History / change log | S40 |
| Agents, API tokens, deputies | S41, S47, S48, S58, S59, S60 |
| SSE stream | S42 |
| Settings, preferences | S43 |
| Scheduled jobs, the job ledger | S44 |
