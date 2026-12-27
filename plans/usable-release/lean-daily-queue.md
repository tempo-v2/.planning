# Lean daily Study queue

This contract governs daily eligibility, ordering and charges. Schema 37 in
[Tempo #176](https://github.com/tempo-v2/tempo/pull/176) replaces the repeat deck
and grouped opening execution with Queue-owned pending work and opaque
completion tickets. Schema 59 adds prepared opening passes with one active
lease per pass. Schema 60 requires Queue to publish a fresh order using exact
authored prefixes before selecting unissued work from a retained plan. The
migration preserves predecessor rows, issued passes, and command receipts. The
ready-work rules below supersede the strict unavailable-lane gate from
[Tempo #269](https://github.com/tempo-v2/tempo/pull/269). The
[current Study boundary](lean-operation-contract.md#contextual-opening-study)
governs exercise construction; selection provenance never chooses a Study path.

Historical origin: the daily queue increment used schema 19 at Tempo
`40b87f4df0881e3f57b6d6a7278ad692202b57d0` and Planning `e9e3d5c`, whose guidance
SHA-256 was `d276d245eb860ab5b8cfa365b8bcb2c4b4d78c2aafb7e3b60f86d5012d45bf0c`.
That revision identifies predecessor evidence, not the current guidance or an
executable compatibility path.

| Operation and owner | Semantic inputs and result | Lifetime and independence |
| --- | --- | --- |
| Open a study day, Queue and Store | Server local day, one UTC cutoff and the exact schedule/availability versions at capture. Bind the due cohort to obligations that were due at cutoff. Snapshot the two Settings targets and opening order. Each target defaults to 20 and accepts a non-negative whole number in the exact browser integer range. | Restart uses the same cutoff. A later schedule can satisfy or invalidate its old obligation. It joins on a later study day. Ordinary catalog arrivals enter the next day’s candidate pool. Again remains independent committed work. A target or order edit starts on the following day. Each saved pause immediately suppresses uncommitted regular introductions of its own kind. Due reviews and issued work continue. Resuming uses the same frozen target and existing charges. |
| Establish prerequisites, Openings/Chess and Learning | Compile current legal authored routes and exact repertoire/reply identities. An authored move may match any accepted move of that version. Each valid route requires its distinct prior authored learner cards. One satisfied route suffices. Standalone tactics explicitly have no prerequisites. The first accepted Good or Again establishes introduction. | An issued, reserved or practiced card has no new introduction fact. A replaced reply uses its own identity. No title, display route, source label, off-route similarity or pack order determines eligibility. Unresolved prerequisite facts hold that candidate. |
| Estimate opening encounter, independent daily worker | Root at a standard game. Weight colors equally and active repertoires equally within each color. Multiply Maia opponent probabilities on distinct authored histories under saved learner play. An unambiguous authored context prefix can continue the forecast. Sum first encounters, including transposed routes, without renormalizing omitted play. Return typed unscored facts for unsupported roots, ambiguity or a horizon cutoff. | Model and authored basis are versioned. The forecast consumes the full active authored reply set. The server addresses the worker to its captured day and the worker declares its model profile. No Learning, Games, reports or browser state may influence the request. Use Maia-3 5M at 1500/1500 and pinned weights, one shared physical Maia slot, two CPU threads, 200 plies, 300 seconds including admission and reaping, and separate 32 MiB input/output limits. |
| Materialize daily work, Queue and Store | Build a complete fallback opening order from the latest compatible complete ranking, with stable Standard tail and Standard bootstrap. Standard uses its existing stable order. Queue selects up to the allowance in each kind, using a valid dependency route and charging planned ancestors against the same opening cap. | Due, immediate tactic, tactic introduction and opening introduction projections feed one published order. Queue uses the compatible ready portion of each lane. Stage bounded rows, then fence and flip the head. Each of the independent daily Maia and personal results may reorder only uncommitted opening slots once. Persist the producer’s model profile with each complete order. A crash, timeout, or stale result leaves the last compatible order available on this and later days. Coverage Apply can reorder outstanding frozen due work through its separate existing owner. |
| Schedule accepted Capture and published game puzzles, Queue and Store | An accepted Capture or a qualified game exercise supplies a published target through Catalog. Queue admits an active, unheld target with no Learning schedule to the personal backlog, independently of the daily cutoff and remaining tactic allowance. PGN Capture adds one Queue-owned immediate offer for the addressed unissued, unscheduled and unheld target, ahead of other unissued work. The newest eligible PGN capture goes first in ordinary Study and Captured practice. Explicit opening focus retains its opening-only scope. The active exercise resumes first. An unissued continuation of a grouped opening pass may lose its prepared position and re-enter the ordinary mix under the current facts. Other ready pending work keeps its order. Offer ready regular scheduled reviews and daily introductions before the remaining personal backlog. If no regular work can issue, continue with ready captured puzzles and then ready game puzzles in stable availability order within each source. Restore regular priority when its work becomes ready. An unavailable regular lane does not certify exhaustion or shorten retry spacing. | Keep the active attempt, unrelated regular new and review membership, and existing daily charges. If Capture matches an unissued ordinary slot, offer the puzzle once and refill its freed ordinary slot from eligible ordinary candidates. PGN capture priority does not advance spaced retries, use a daily slot, or move the daily mix. The capture receipt, version binding and one addressed priority row commit atomically. The writer reads the addressed Queue projection, pending and issued identities, and the first indexed pending position. An expired hold is eligible on the new Study day even if it still awaits projected cleanup. A fresh recapture promotes its priority offer or an ungraded reservation for the same card. Existing accepted obligations keep their timing. A first accepted game-practice grade for the same card removes any unissued PGN introduction in the same writer transaction and retains its Learning schedule. Queue uses the same prepared order and version fences, with preparing returned if the plan is unavailable. An already charged slot keeps its charge. Existing eligible puzzles use the same rule. Bury and ungraded close release one-shot PGN priority. The puzzle returns to its captured backlog once eligible; a game-miss obligation retains its existing lifecycle. Game publication withdrawal does not cancel independent PGN priority. Queue carries the one-shot lease marker internally and Study receives the same opaque work identity and pinned exercise as before. Apply the played-date window to automatic game introductions and the rules below to Daily due reviews and game-puzzle misses. Exact capture replay adds no work. Recapture preserves the schedule. |
| Select prepared work, Queue | Return the existing valid lease first. Otherwise consume the next indexed entry of the published order. Queue preparation places ready pending work before the fresh mix of frozen due work and ready introductions. Use each lane's rank and Queue-owned kind alternation at each free choice. A short prepared opening pass may bring ready opening work forward. When the prepared fresh selector is exhausted, a pending ordinary selection-spaced retry may use shorter spacing. An interrupted opening route waits for its saved, uniformly drawn count of 3–15 distinct other Study card completions, including after exhaustion or rollover. Charge the actual selected introduction once. Carryover charges precede fresh slots. The first accepted Good or Again for a parent can unlock selected descendants for a subsequent publication. | Return the addressed card and kind with its opaque completion ticket. For each opening, include its compiled authored content, route version and addressed target occurrences. Before the route’s authored start, require another active authored line of the same repertoire and color with the exact root and prefix through the selected reply. A position reached by a different move order does not establish that prefix. Queue retains retry and eligibility policy and cannot read Study attempts, phases, cursors or recall coverage. Grouped members come from today’s prepared work on the same authored route, including allocated introductions whose outstanding prerequisites are earlier introduction targets in the pass. Ordinary retry spacing counts preceding selections on the pass and is revalidated at issuance. Queue keeps a shortened exhausted ordinary retry as a singleton when its threshold has yet to be met. An interrupted opening route becomes eligible only on accepted completion evidence. Keep the latest 16 distinct card completions. Retry offer preparation merges indexed time ranges for the 13 allowed counts. Each page examines at most 16 keys per range and hydrates at most 16 addressed candidates. On a completion, compare only the bounded recent window and probe one common range and at most one range per affected card for each changed cutoff. Issuance checks the saved count again. Pause scheduled offers on that exact authored route until its missed position is correctly recalled. Independent authored routes remain eligible. No speculative filler, PGN, modeling, reports, Games, whole-catalog lookup or alternate selector. An unavailable lane leaves unrelated ready work available. When no valid offer can issue, distinguish incomplete preparation from confirmed exhaustion. Rollover and carryover run only in the background planner. |
| Deliver and accept work, Study and application | Resume an active exercise before requesting a new selection. Every opening target enters the same contextual builder; tactics retain their published activity mode. The application accepts any Learning intent, exact receipt and addressed Queue effect atomically. | Study cannot inspect selection provenance, daily plan rows, reservations or retries to choose presentation. Again saves only the addressed repeat obligation, selecting and charging zero unrelated cards. Ordinary repeats retain their original draw. An opening route miss saves the route and reply versions and completion basis. An issued answer is accepted independently of daily preparation. Next continues whenever an offer is ready. Exact replay adds no effects. |
| Read daily status, UI and Queue | Today's remaining scheduled reviews and new work, separate captured-puzzle and game-puzzle backlog totals, preparation and opening ranking source. | A passive read cannot start work, change allowance or gate acceptance. Explicit Lichess pack study remains independent. |

The unscheduled personal tactic lane reads Queue's maintained availability, reservation,
hold and Learning schedule projection. Capture acceptance and a published game
occurrence are authoritative intake facts. Titles, URLs, raw findings, job
state and import formats have no scheduling authority. Preparation captures
at most 64 indexed immediate targets for the published order under the shared
32 MiB and 15-second read budget. It compares at most 64 candidates per game
date bucket to preserve the existing availability order. The existing bounded staging and revision fence publish one
order. Next uses that order and the normal addressed lease and assessment.
This backlog contributes zero to the regular review–introduction
balance and zero to introduction charges, including across midnight. An
immediate selection counts for retry spacing and preserves the last regular
kind used for opening–tactic alternation. Summary
reports independently capped captured and game counts plus their capped combined
immediate total. Each source scan stops at 10,001 candidates; committed unlearned
work remains in its source count and learned due work belongs to reviews. A full
10,001-row pending sample makes affected totals provisional lower bounds,
including `0+` when the observed prefix contains none of that category. The UI
shows provisional totals with an updating indication without treating them as
proof of readiness or completion. During a routine counts refresh, the browser
keeps the last confirmed display for the current dataset. Failed or malformed
delivery and invalidation make those counts display-only. A valid current
response restores freshness. Queue rebuilds stale work in the background
and can serve independently ready work. Before serving after restart, a single bounded Queue-owned
update invalidates only the saved order basis and in-progress stage claims under
the exclusive service database lock. Day membership, allowances, active exercises,
issued leases, retries and Learning remain unchanged; normal preparation rebuilds
unissued work under the current policy.
[Tempo #147](https://github.com/tempo-v2/tempo/pull/147)

### Captured puzzle recall

The first completed personal capture remains a pending confirmation without
advancing its Learning schedule. After three distinct other cards have completed
in Study, its fresh solve becomes eligible in the prepared daily order and the
existing Captured practice selector. A failed or revealed confirmation restarts
the spacing; a successful confirmation advances the normal review schedule.
The user elected to retain the existing Captured selector for this change.
Previously reviewed captures receive one ready confirmation at schema 107,
including an ordinary reviewed tactic newly promoted to a capture. Their
prior Learning and accepted history are preserved. Holds and current publication
availability still govern issuance, and restored availability restores any
outstanding recall reservation. The active exercise resumes first and receipt
replay adds no work.

Schema 108 maintains an addressed indexed candidate projection for the
explicit Captured selector. Candidate membership consists of an outstanding
Learning confirmation matched to an active, unheld captured card and the
current Queue pending availability identity. Its saved completion ordering
fact comes from Learning. Candidate rows remain while the confirmation waits;
Learning owns the published readiness decision. Store maintains the affected
candidate row atomically with marker, prepared availability and pending
reservation changes. The stopped migration derives the complete projection
from predecessor facts and managed qualification independently verifies it.
Migration restores a missing pending reservation for an active unheld
waiting confirmation with no pending or issued work. It uses the current
availability identity and the previous confirmation backfill ordering
values, without accepting a new grade. For each such active, unheld waiting
confirmation, every existing pending or issued reservation must
independently match the current availability identity. A conflicting
reservation or unreserved flag on its existing work rejects the migration.
The finite restoration preserves an owed confirmation left by a predecessor
hold or recapture. The existing confirmation and its reservation must survive
holding and later restored availability. Withdrawn or held confirmations
cannot cause unbounded selection work.

### Game puzzle played-date window

The played-date window includes the current local Study day and the previous
89 calendar days. Windowed offers require a confirmed archived date within
those days. Capture and ordinary tactics keep their own eligibility.

- Automatic Daily introductions use the window for unfamiliar, verified game
  puzzles. Ready regular work and captured tactics precede these introductions.
- Daily scheduled reviews use the window for legacy game cards without a
  current collection binding. Completed intentional practice can establish a
  Learning schedule for an enrolled collection puzzle. Daily Due follows the
  resulting schedule regardless of game age while the exact binding is current,
  including when the collection reuses a card with an existing schedule.
- The explicit **From your games** backlog applies the window to both due
  reviews and introductions, including enrolled cards. It probes at most 90
  indexed dates per lane and offers due work before introductions. Browsing and
  playing a published puzzle in the Tactics collection use their own contract.

A miss or reveal on a current verified Tactics play can add an exact immediate
review regardless of game age. It follows any active exercise and precedes
regular work and spaced retries, with zero regular introduction or review
charges. Queue carries the obligation through issuance and an ungraded close.
Bury holds it until eligibility returns, at which point it regains immediate
priority if its binding is still current. Withdrawal or a version change
invalidates the old binding's pending or issued immediate obligation. The
issued board can still settle its receipt, and a reused legacy card retains
its independent Learning schedule. Reseeding the Queue projection checks the
exact current binding before restoring the Daily due exemption.

Games supplies the archived date when Catalog publishes or republishes the
addressed puzzle. For a shared exercise Catalog supplies the newest current
occurrence day for its exact binding. Store projects the date and current binding for Queue.
An archive enrichment can update a game without synchronously rewriting its
puzzles. Date and eligibility changes invalidate affected unissued order and due preparation when a card can participate in the current Study day. A held card regains normal eligibility when its hold expires.
The window advances with the normal Study-day rollover. The filter writes no
Learning or attempt history. Daily Next resumes active work or consumes the
indexed prepared order. If preparation is incomplete and no valid offer can
issue, Queue reports typed unavailability. Enforcement uses the projected
date, current binding and Study day without reading game content, provider or
worker status, or detector evidence.

### Fresh selection

Queue adds the share of ready introductions to the saved daily balance at
each fresh selection. A threshold derived from the study date and remaining
ready introduction count varies the gap between introductions. Selecting an
introduction subtracts one from the balance. When only one group has work,
it can proceed and the balance clears. Titles, ranking source and plan
generation identity do not affect this decision when the ready totals
are the same.

This mix applies when regular preparation has a complete basis. While regular
work is unavailable, ready reviews precede ready introductions and leave the
saved mix balance intact. Differences in how Queue records deferred work cannot
change partial-order priority. When a bounded preparation turn definitively
defers unavailable opening targets, Queue promptly continues looking for ready
regular work and keeps any already published valid offers usable in the meantime.
The same rule applies to ordinary publication, due replacement and rank refresh.

Queue captures the lane heads, authoritative memberships, saved balance,
selection counter and last kind, pending obligations, settings in force for the
day, and the day and cutoff in one Store snapshot. It merges these into one
ordered generation in the required preparation worker. A row carries the
addressed target, applicable work identity and versions, and any mix-balance
effect. The inventory and the publication basis describe the same snapshot.
For each row, the merge projects the next selection counter and last kind.
Pending work sorts by eligibility counter, acceptance time and card identity.
It can preempt fresh work after any selection and preserves the saved mix
balance. The merge accounts for any due or introduction slot consumed by that
pending entry before computing the next fresh choice.

Next reads the existing valid lease or uses the indexed prepared order and
validates only the addressed work. It commits the cursor, slot charge, balance
and lease with issuance. A rolled-back selection saves none of these effects.
Active exercise resume, receipt replay and pending work leave the balance alone.
Again saves only its addressed obligation.

Catalog and Chess compile an addressed opening's current authored route and
reply identities during Queue preparation. Prepare a working single-target
offer first. When the ordinary picker chooses an opening, the captured ready
window can supply up to 64 eligible targets including that choice. Choose an
active exact route with the most targets, then the shortest prefix through the
last target, then stable line identity. Publish those targets in board order.
For a move before a continuation's authored start, use exact prefix authority
from the already captured witnesses. Optional matching may extend the selected exact authored suffix at or after its authored start using addressed Catalog content and the allocated prerequisite records. It shares the existing grouping deadline and byte budget and cannot charge any unissued slot.
Ordinary intervening tactics or unrelated openings resume in the normal mix
after the pass. Ready retries and published Game openings keep their priority.
Each issued member accounts for its actual review or introduction and obtains
its own lease. If a target has no valid route, leave its work and obligations
intact and continue with other ready work. A failed addressed validation rolls
back issuance and records an exact dirty marker for Queue recovery.

A membership change, including replacement of one pending obligation, applies
a proved addressed update or invalidates the affected portion in the accepted
transaction. Independently valid work remains eligible. Rank-only refresh can
leave the existing valid order usable. Summary freshness stays separate and
cannot certify zero from a stale count or gate assessment.

Queue stages up to 64 prepared entries from indexed lane prefixes and their
authoritative ready totals. It starts a bounded refill when 32 or fewer entries
remain and leaves valid entries available while refilling. A compatible refill
can retain up to three remaining addressed pass members at its head. The
preservation check has a 25 ms budget in the existing worker. Advance validates the
current member and priority before issuing the next lease, even across expected order invalidation from accepted earlier moves. Ordinary issuance outside the current head fences that order for background rebuilding and computes the mix effect from current maintained ready lane counters. Game issuance uses the existing membership and retry-spacing fences. Queue may settle at most twelve exact prerequisite records for the addressed successor using earlier pass targets and durable accepted-parent unlock markers. A remaining worker-owned unlock returns Preparing without accepting Advance. If the pass ends
early, completed effects and unissued work retain their own identities.
Publish only against the captured Study day, compatible versions and committed
cursor. When the basis has not changed, an identical empty incomplete order
leaves the published identity in place. A fully exhausted, complete basis is
required to certify an empty session or shorten retry spacing.

Schema 84 fences the predecessor's disposable order and adds Queue-owned
deferrals for an opening that fails hydration. The deferral addresses the Study
day, availability and schedule versions, and current authored revision. It
leaves Learning, issued passes and accepted command receipts intact.

Schema 89 fences disposable orders built before compiled opening content.
Existing issued exercises keep their pinned content, leases and receipts.

Capture and computation have a 15-second budget and a 32 MiB capture limit.
The preparation deadline is 60 seconds including staging and writer admission.
A single required preparation worker coalesces requests. Stage and retire rows
in indexed batches of at most 128 affected rows including triggers. Fence a
stale build when rollover, invalidated input or incompatible consumption
changes its publication basis. Optional grouping uses at most 32 additional
route probes and 250 ms within the same preparation budget, shared across alternate witnesses and exact suffix extension. Nonexact Catalog lookup pages reference addresses before current membership checks and counts retired references toward the probe limit. If grouping cannot
finish, prepared single-target work can publish.

Ordinary tactic preparation and tactic Add New share one indexed capture path.
For a multi-page build, the worker stages each bounded page into an inactive
generation and retains the acknowledged cursor between turns. Each ordinary
tactic page has the 15-second read and 60-second operation deadlines, and its
generation may span several turns. An Add New request keeps its original
absolute 60-second expiry. The worker checks the current day, tactic version,
pause, commitments and head
before publishing an exact staged count. A valid page renews the inactive
stage's 120-second expiry. Expired or incompatible stages are reclaimed in the
background. Due work can use compatible prepared order while this lane is
incomplete.

Use one writer, at most 128 affected rows per background write turn, and the
existing admission and fairness rules. Test previous-release delivery loss and
interrupted Next separately. Kill the daily worker across rollover on retained
disposable data, then verify preparation and recovery of due work, tactics and
saved-order openings. Exercise same-day dependencies, authored replacement,
duplicate or late ranking, exact obligation revalidation, count freshness and
SQL-authorized calls through the real consumer. Queue preparation and selection
must perform zero Study-state reads. Record the reviewed artifact combination
in the assembly ledger.

Schema 45 preserves the issued lease and any pending retry identity that schema
44 retained. Schema 44 had already removed the original pending row when it
issued a retry. Such a retained lease resumes with its existing work ticket,
and an unfinished release cannot reconstruct the old obligation from a later
assessment. Schema 45 records the exact pending obligation on new retry leases
and preserves it across unfinished release.

Historical initial daily-queue cutover: before its first midnight, only due and
committed work was allocated because the predecessor lacked reliable first-issue
timestamps. That migration rule does not require retaining the old tables or
controllers. Schema 37 preserves their accepted effects and retained work through
its finite conversion, then drops the retired execution tables.

### Personal opening order (schema 118)

The existing Settings choice `maia` means Personalized for ordinary new
openings. Standard and explicit focus keep their own order. Queue applies
explicit goals first, then stable-sorts ordinary candidates by descending
personal weight with the existing Maia or fallback ordinal breaking ties.
Existing prerequisite, allowance, grouping, charge and review rules still
apply. Use the same comparison for initial preparation, additional slots,
manual rebuild, restart and late model delivery. Neither colour nor repertoire
has a quota. The Maia worker contract below is unchanged.

A separate optional daily application task gets active card and position
keys from Openings and bounded dated mainlines from Games. The application
owns the visit policy and aggregates evidence for Queue. Chess identifies legal positions before actual
learner moves in the first 30 plies from a standard start. Count each position
once per accepted game, including wrong replies and transpositions. Use local
played dates 1–450 days before the Study day. Sum 2^(-age/14) per encounter.
Shared positions give equal evidence to distinct cards without merging them.
Later games and date corrections enter the following daily capture.

One physical job, no backlog. Capture dataset, day, authored revision and
archive revision with the inputs. Seek ordered 16-game pages with at most
32,768 games including date margins, 32 MiB combined input and 32 MiB
score output. Apply a 60-second deadline including admission and cleanup.
Stage in 64-row batches with at most 128 affected rows per transaction.
Store changes the complete evidence head, uncommitted slots and prepared
order together against the original basis and current commitments. A race
must retry within budget or keep the published order. Ignore incomplete
scores and mismatched authored revisions. During explicit focus publish evidence alone under the same scope fence.
Ordinary preparation uses it on leaving focus. Suppress personal capture on
the actual local migration day even with a missing day or stale clock.
Reserve before archive reads. A live producer can recapture once after a
stale basis within the same aggregate game, byte and time limits. Retry
transient writer contention within that deadline using captured evidence.
A terminal failure or an interrupted process consumes
that day’s claim and cannot restart a partial generation.
Do not wait for either optional input to serve Study. No interactive archive
read, model call or evidence of completed practice arises from ranking.

### Optional ranking publication

Required preparation owns day rollover, due work, tactics, and opening eligibility using a complete saved order or Standard. Optional ranking has its own worker and application admission. Its private protocol accepts one authored/model claim per study day and returns scores for exactly those cards. Titles, Learning, Games, and currently issued work do not enter model input. The application derives the ranking and Queue uses its own selection rule. Store only publishes against the original dataset, day, authored revision, complete evidence and a currently ready opening lane with matching commitments. Failure or expiry leaves the published fallback usable. Publication can reorder only uncommitted openings and never establishes eligibility or replaces a Learning effect.

The application reserves the exact daily claim before reading the authored catalog. An oversized, expired, or interrupted input capture consumes that optional claim for the day and leaves fallback in effect. Ordinary preparation and Queue selection read published order and lane state; Study receives the selected target without those details. Only forecast operations read their private capture, delivery, and staging state.

The worker has no database capability. The existing database writer admits at most one pending optional proposal outside ordinary capacity and selects it when ordinary work is absent. All staging, selection and publication retain the existing short-transaction limit of 128 affected rows. Model inputs and outcomes have separate 32 MiB limits. Work expires 300 seconds after claim admission and validated results have a separate 60-second publication window. An identical redelivery resumes the same stage or returns the durable outcome; a different result cannot replace the original. An incomplete predecessor forecast is retired at cutover while the latest complete order remains usable.

### Explicit opening introduction priority

An accepted external miss may create or join a durable goal keyed by the exact
target lifecycle. Queue uses current authored prerequisites and actual Learning
to resolve one sufficient route, even for a known target with unseen parents.
Prefer a satisfied route. Otherwise try alternatives by unintroduced member
count and sorted canonical IDs, expand dependencies before children, and use
first-acceptance order across goals. Retain a blocked goal with a reason and
continue to later goals. Fulfillment and cancellation are terminal.

Required opening preparation owns the priority prefix and its dependency proof.
The ordinary draft and Maia publication use the same overlay ahead of ordinary
uncommitted selections. Preserve committed work, active Study, pause, kind
alternation and review mixing. Use the normal daily charge and genuine first
Good or Again to introduce each card. The unintroduced remainder survives
rollover, restart and exhausted quota. Allow an exact validated priority closure
past the ordinary availability cutoff, while preserving the schedule-version
cutoff and cutover allowance. First grades unlock selected children immediately
and wake bounded goal-status housekeeping.

Use coherent 32 MiB capture, 15-second planning slices, 64 roots per page and
per-goal limits of 4,096 examined cards and 8,192 alternatives. Keep the
accumulated prefix and cursor fenced by dataset, day, opening and priority
generations and commitments. A new slice or process restart retains a compatible
published prefix while reconstructing from durable goals. Structural exhaustion
blocks that goal. Time exhaustion keeps unfinished work available for another
turn. Publication stays within 128 affected rows per writer turn.

The required worker reads a compatible retained prefix under the 32 MiB capture
budget, keeps its count, and releases the captured proof before reading authored
inputs. Both reads use the same Queue basis. The computed priority window allows
up to 16 MiB for serialized and decoded proof data. It keeps the earliest
eligible prerequisites, with later goals retained across rebuilds. Accepted
introductions change the basis and allow the window to advance. The regular
opening lane still uses the day's frozen allowance.

### Add new cards for today

The Study form submits a positive quantity for opening moves or tactics. Queue
uses the current dataset and server study day, existing cutoff, saved order,
the requested kind's live pause, priority goals, prerequisites, candidate availability and
already charged work. It uses the ordinary lane planner with room for the
requested additional cards. Only slots above the existing allowance count as
added. An unfilled part of the request expires on completion. Card titles,
provenance labels, Study board state and recent grades' presentation do not
decide eligibility. The ordinary queue consumes the resulting slots.

Queue records the intake decision when Store opens the study day. A day
opened on the schema-20 migration marker suppresses both regular allowances
and holds additions for that day. An already-open day keeps its saved
decision, including when the marker changes or both saved Settings
allowances are zero. The requested kind's live intake pause continues to apply through receipt commit.

Schema 29 preserves the predecessor decision for an already-open legacy day
with two zero regular allowances and a matching migration marker. Those rows
have no record of whether the hold was applied at day opening. Store marks
that day as a legacy hold during migration. At rollover the next day records
its own intake decision. Existing additions and receipts retain their IDs
and results.

The application admits an immutable request ID, dataset, day, card type and
quantity at `POST /api/study/add-new` and returns pending or the exact receipt.
It accepts up to eight pending opening requests and eight pending tactic requests
for the current study day. The daily worker processes the two lanes independently.
Each lane takes the current day's earliest expiration first, breaking ties by
insertion order. The opening lane also expires pending requests outside the
current day for both card types. Before publication the worker rechecks the
dataset day, content versions, charges, lane head and opening priority/ranking.
A bounded preparation slice runs for up to 15 seconds, and a request has a
60-second lease before it ends without a grant. The UI checks the addressed
receipt through a passive GET while visible and retains the original request in
its tab. After transport or temporary service failure, the mounted visible UI
retries the exact POST until admission is confirmed, then retries the addressed
receipt GET; a missing receipt reconciles through the original POST. Backoff is
300/750/1500/3000/5000 ms, capped at five seconds, one delivery at a time, with
the existing five-second command and one-second read deadlines. A confirmed
terminal result never creates a fresh request; profile mismatch parks the
original request until its dataset is reconfirmed. If the tab hides during that context read, wait until it is visible before sending the saved command. A pending request cannot grant anything after midnight.
Accepted receipts can be read after midnight.

Opening Add New preserves the compatible published priority prefix and covered
goals. It records an added count of zero and keeps the existing lane and
allowance when the bounded extension would replace the proof with a shorter or
incomplete one, or when ordinary preparation has yet to refresh a compatible
proof after a commitment change. The receipt transaction rechecks the current
projection first.

Store stages larger introduction plans in batches of up to 64 slots, with one
aggregate update per slot. It publishes the new lane head, today's actual
allowance increase and the receipt in one transaction. When carryover
commitments already exceed today's regular cap, the new total includes those
existing commitments plus the added slots. Committed introductions remain
addressable independently of the generation. The published generation's
ready and total counts support indexed Next and Study counts. Priority
completion evidence is saved before its cards can be issued. Expanded
priority prefixes stage in 32 KiB chunks and switch with the lane head.
An opening grade on a staged lane uses the parent-to-child index to unlock
up to 12 children in the acceptance transaction. The ordinary daily worker
unlocks up to 32 more per transaction. While a wider unlock is pending, fresh
opening selection waits for the complete priority order. Previously committed
openings retain Queue's prerequisite and charge facts, and due reviews and
tactics can continue. A priority progress refresh retains the active lane when its exact
ordered slots and remaining dependencies agree. When only the commitment
count changes, the previous lane remains available until the worker has
revisited the goals covered by its published frontier or exhausted the
remaining goals. Authoring, priority, and ranking keep their existing owners.

### Archived book recovery

A newly archived game with a uniquely identified first learner departure
creates same-day opening work. Apply FSRS Again once for an introduced target.
An unseen target and any unseen authored parents receive ordinary Teach outside
the daily introduction allowance. Serve the parent moves along the exact route
in order. Already-due parent reviews can take their usual assessment.
Other introduced parents use normal contextual recall and daily coverage.

After any active exercise, Queue may offer the oldest eligible verified Game
goal that has a published offer. A separate, best-effort Queue worker
captures up to 12 indexed goal addresses and one yielded address in a 500 ms
turn, including writer admission. Its reads use at most 1 MiB, the addressed
canonical line and current published replies. It uses one physical turn at a
time and the shared idle-only projection admission. A short write revalidates
the current day and Queue order generation and publishes at most one
additional opening entry into that same order. A captured turn with neither
an offer nor a changed scan checkpoint submits no writer request. A
completed pass with no offer waits 60 seconds before another capture.
Partial scans and ready work keep their bounded short turns. Capture has up
to 450 ms of the 500 ms turn, reserving the rest for writer admission and a
transaction of up to 25 ms. An addressed goal that needs more work stays
pending and is retried when the scan wraps. The scan can prepare later ready
goals first. Busy admission defers disposable publication while the durable
Game goal remains pending. A rejected checkpoint may retain in-memory scan
progress for the same day and order basis. Publication still rechecks the
current basis. A changed basis or restart discards that in-memory progress.
Before this publication,
ordinary opening and tactic work proceeds. A missed opportunity can be
retried on the following day. A stale or unhydratable optional entry is
removed by address. Issuance continues with the unchanged ordinary head.

Holds, the selected Focus scope and the pause on new opening moves still
apply. A yielded goal follows another actual selection, except that a
complete ordinary order with no work may offer it. The ordinary Study summary
keeps Game introductions outside New. General Study
shows a separate count of eligible unfinished Game route goals, including an
active lease or temporarily yielded goal. A valid issued lease is counted for
its exact goal generation through an authoring refresh. For unissued work, the
count uses current authored route evidence, required reply availability and
holds, and the opening pause.
The count can settle before the first offer publishes and covers opening work.
Clearing the terminal goal generation changes it even while the order rebuilds.
Issuing a Game opening advances the actual selection counter
and leaves kind alternation and the ordinary cursor in place. If a pending
threshold can move within the remaining prepared window, Queue fences that
affected order at issuance and requests a rebuild. Otherwise the ready
ordinary window stays current.

An issued Game lease pins its goal generation. A later Game miss may advance
that generation while the earlier lease is open. Completion of the older
lease leaves the later one available. The quota exemption survives restart
and midnight, while a regular slot charged before Game priority remains
charged. Urgent issuance leaves any existing ordinary repeat and its spacing
intact. A newly created repeat inherits the Focus request from its issued
lease. Leaving an unfinished Game lease follows the existing one-selection
yield and keeps the Game obligation. A published Game offer can supersede an unissued
ordinary continuation after the current attempt finishes. Schema 85 preserves prior accepts, exact receipts, published
order and issued work. Schema 86 rebuilds the order and scan position while
preserving all goal and issued identities. Forward previews awaiting acceptance use the current
book witness. Explicit historical backfill and manual misses keep their
existing allowance and retry rules.

## Opening exercise delivery

Queue selects addressed work and owns its lease, introduction accounting and
pending retry. It passes an opaque completion ticket and, for an opening pass,
the compiled authored content and route version with its ordered target occurrences.
Fresh, retained, released and retry targets use the same Study issuance path.

Study checks the exact current content addresses, batches the applicable
Learning introduction facts and uses daily Study coverage. The exercise begins
at the saved context root and proceeds through its issued target occurrences.
A learned prefix is recalled on its first encounter that day. Exact covered
versions replay later, including transpositions.
Unknown prefix moves are shown without a grade or recall coverage. The selected
issued target receives its normal assessment. Missing or malformed context is
unavailable, not an alternate delivery mode.

Correct incidental recall changes coverage only. A qualifying contextual miss
or Reveal uses ordinary Again for that decision; it cannot consume another
scheduled target. The selected target's introduction charge remains Queue-owned.
First Good or Again can unlock another selected introduction, which must still
be issued through Queue before becoming an exercise target. If issuance fails,
the unissued target is not graded and earlier accepted receipts remain valid.

Again saves the failed target's obligation and original draw without selecting,
reserving or charging filler. Retry spacing counts actual target selections,
not contextual moves. An unfinished Leave releases its exact ticket and yields
to one other actual target selection when available; it preserves any existing
Again obligation. Opening Again also retains the content-versioned next local
Study day requirement after successful same-day retries. Correct recall and
guided correction do not settle it.

Day opening and unseen carryover are background work. Next cannot create a day
or scan a retry backlog when no offer is ready. An expired opening exercise has no
playable prompt; closing it returns the target through the same Queue interface,
and the next exercise starts from context. Accepted answers and receipts remain
independent of the next day's preparation.

Historical schema-37 cutover converts retained deck entries and old opening
claims into Queue-owned obligations. Accepted predecessor receipts remain
recoverable without their old controllers. The old opening paths, speculative
filler deck and repeat interpreter do not execute after cutover. Explicit packs
retain their separate activity semantics.
