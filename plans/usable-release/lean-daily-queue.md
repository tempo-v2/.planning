# Lean daily Study queue

This contract follows the accepted daily queue implementation plan, Lean schema 19 at Tempo `40b87f4df0881e3f57b6d6a7278ad692202b57d0`, and Planning `e9e3d5c`. The serving Lean profile owns this increment. Canonical guidance SHA-256 at that revision is `d276d245eb860ab5b8cfa365b8bcb2c4b4d78c2aafb7e3b60f86d5012d45bf0c`.

| Operation and owner | Semantic inputs and result | Lifetime and independence |
| --- | --- | --- |
| Open a study day, Queue and Store | Server local day, one UTC cutoff and the exact schedule/availability versions at capture. Bind the due cohort to obligations that were due at cutoff. Snapshot two Settings limits of 20 by default and the opening order. | Restart uses the same cutoff. A later schedule can satisfy or invalidate its old obligation. It joins on a later study day. Ordinary catalog arrivals enter the next day’s candidate pool. Again remains independent committed work. A limit/order edit starts on the following day. Opening pause is immediate for uncommitted work. |
| Establish prerequisites, Openings/Chess and Learning | Compile current legal authored routes and exact repertoire/reply identities. Each valid route requires its distinct prior authored learner cards. One satisfied route suffices. Standalone tactics explicitly have no prerequisites. The first accepted Good or Again establishes introduction. | An issued, reserved or practiced card has no new introduction fact. A replaced reply uses its own identity. No title, display route, source label, off-route similarity or pack order determines eligibility. Unresolved prerequisite facts hold that candidate. |
| Estimate opening encounter, independent daily worker | Root at a standard game. Weight colors equally and active repertoires equally within each color. Multiply Maia opponent probabilities on distinct authored histories under saved learner play. An unambiguous authored context prefix can continue the forecast. Sum first encounters, including transposed routes, without renormalizing omitted play. Return typed unscored facts for unsupported roots, ambiguity or a horizon cutoff. | Model and authored basis are versioned. The forecast consumes the full active authored reply set. The server addresses the worker to its captured day and the worker declares its model profile. No Learning, Games, reports or browser state may influence the request. Use Maia-3 5M at 1500/1500 and pinned weights, one shared physical Maia slot, two CPU threads, 200 plies, 300 seconds including admission and reaping, and separate 32 MiB input/output limits. |
| Materialize daily work, Queue and Store | Build a complete fallback opening order from the latest compatible complete ranking, with stable Standard tail and Standard bootstrap. Standard uses its existing stable order. Tactics place eligible captures ahead of ordinary unseen tactics. Queue selects up to the allowance in each kind, using a valid dependency route and charging planned ancestors against the same opening cap. | One published plan with independently ready due, tactics and opening lanes. Stage bounded rows, then fence and flip the head. A matching fresh daily result may reorder only uncommitted opening slots once. Persist the producer’s model profile with each complete order. A crash, timeout, or stale result leaves the last compatible order available on this and later days. Coverage Apply can reorder outstanding frozen due work through its separate existing owner. |
| Prioritize explicit puzzle captures, Tactics and Queue | An accepted Capture records stable capture order for an eligible unseen tactic. The next normal tactic rebuild selects eligible captures oldest first within the remaining daily tactic allowance, including captures saved after the day’s ordinary availability cutoff. | Preserve the schedule-version cutoff, issued and reserved work, the due cohort and the review–introduction mix. Repeated capture of an unseen puzzle preserves its order. Recapturing a learned puzzle preserves its schedule. Titles, URLs and import formats have no effect on priority. |
| Consume prepared work, Study and Queue | Resume active first, then committed work, then the fresh mix of frozen due work and ready introductions. Keep each lane’s rank and the existing kind alternation within the chosen group. An unavailable lane leaves other eligible work available. A route edit revalidates any unissued opening filler in the deck. Revocation retains that day’s charge and leaves issued attempts and Again obligations intact. Charge at first issue or reservation. Unissued carryover takes allowance before fresh slots. Accepted parent exposure can unlock selected descendants the same day. | An ordinary card hydrates one definition. Rooted openings use the addressed route budget below. No PGN, modeling, reports, Games, whole-catalog lookups or second live selector in Next or repeat fill. Missing work is typed preparing. A sufficient committed deck can place a repeat while an unrelated lane prepares. A valid Answer saves its original receipt and repeat draw even if placement is deferred. Exact replay adds no effects. |
| Read daily status, UI and Queue | Today's remaining reviews and new work, preparation and opening ranking source. | A passive read cannot start work, change allowance or gate acceptance. Explicit Lichess pack study remains independent. |

The capture priority rule comes from the accepted Lean Capture release.
[Tempo #147](https://github.com/tempo-v2/tempo/pull/147)

### Fresh selection in schema 21

Queue adds the share of ready introductions to the saved daily balance at
each fresh selection. A threshold derived from the study date and remaining
ready introduction count varies the gap between introductions. Selecting an
introduction subtracts one from the balance. When only one group has work,
it can proceed and the balance clears. Titles, ranking source and plan
generation identity do not affect this decision when the ready totals
are the same.

Store reads the published generation’s due count and the bounded ready
introduction membership. Existing checks still validate the chosen head.
Fresh issuance and repeat filler reservation save the balance with the
slot commitment. A rolled-back reservation saves neither. Active attempt
resume, receipt replay and consumption of committed deck entries leave the
balance alone. Schema 21 derives counts from the existing due rows and
begins mixing the remaining fresh work with a zero balance.

One writer, at most 128 affected rows per background write turn, existing writer admission and fairness. Managed cutover preserves predecessor tables and active/committed work. Before the first midnight following cutover, allocate only due and committed work because the predecessor lacks reliable first-issue timestamps. Test the two previous-release delivery-loss states and interrupted Next separately. Kill the daily worker across rollover against retained disposable data, then verify that due, tactics and saved-order openings remain available. Exercise same-day dependencies, authored replacement, duplicate or late ranking, exact obligation revalidation, count freshness, and SQL-authorized work through Study. Review the final candidate and record its artifact combination in the existing assembly ledger.

### Optional ranking publication

Required preparation owns day rollover, due work, tactics, and opening eligibility using a complete saved order or Standard. Optional ranking has its own worker and application admission. Its private protocol accepts one authored/model claim per study day and returns scores for exactly those cards. Titles, Learning, Games, and currently issued work do not enter model input. The application derives the ranking and Queue uses its own selection rule. Store only publishes against the original dataset, day, authored revision, complete evidence and a currently ready opening lane with matching commitments. Failure or expiry leaves the published fallback usable. Publication can reorder only uncommitted openings and never establishes eligibility or replaces a Learning effect.

The application reserves the exact daily claim before reading the authored catalog. An oversized, expired, or interrupted input capture consumes that optional claim for the day and leaves fallback in effect. Ordinary preparation and Study commands read published order and lane state. Only forecast operations read their private capture, delivery, and staging state.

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

### Add new cards for today

The Study form submits a positive quantity for opening moves or tactics. Queue
uses the current dataset and server study day, existing cutoff, saved order,
opening pause, priority goals, prerequisites, candidate availability and
already charged work. It uses the ordinary lane planner with room for the
requested additional cards. Only slots above the existing allowance count as
added. An unfilled part of the request expires on completion. Card titles,
provenance labels, Study board state and recent grades' presentation do not
decide eligibility. The ordinary queue consumes the resulting slots.

Queue records the intake decision when Store opens the study day. A day
opened on the schema-20 migration marker suppresses both regular allowances
and holds additions for that day. An already-open day keeps its saved
decision, including when the marker changes or both saved Settings
allowances are zero. The live opening intake pause continues to apply.

Schema 29 preserves the predecessor decision for an already-open legacy day
with two zero regular allowances and a matching migration marker. Those rows
have no record of whether the hold was applied at day opening. Store marks
that day as a legacy hold during migration. At rollover the next day records
its own intake decision. Existing additions and receipts retain their IDs
and results.

The application admits an immutable request ID, dataset, day, card type and
quantity at `POST /api/study/add-new`. It accepts up to eight pending requests
and returns pending or the exact receipt. The normal daily worker completes
requests in admission order and rechecks the dataset day, content versions,
charges, lane head and opening priority/ranking before publication. A bounded
preparation slice runs for up to 15 seconds, and a request has a 60-second
lease before it ends without a grant. The UI checks the addressed receipt
through a passive GET while visible and retains the original request in its tab
for retry. A pending request cannot grant anything after
midnight. Accepted receipts can be read after midnight.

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
openings keep their route certificate, and due reviews and tactics can
continue. A priority progress refresh retains the active lane when its exact
ordered slots and remaining dependencies agree. When only the commitment
count changes, the previous lane remains available until the worker has
revisited the goals covered by its published frontier or exhausted the
remaining goals. Authoring, priority, and ranking keep their existing owners.

### Archived book recovery

A uniquely identified first departure can use the normal external opening-miss
acceptance. Known targets use ordinary Again. Unseen targets and required
parents use normal queued introductions. The archive worker cannot choose
another card when that exact target or its Learning basis becomes stale.
Partial backfill progress is durable. Accepted outcomes share the Learning
and queue transaction with the corresponding receipt. Settings owns the
forward opt-in. Merely importing a game remains independent of the result.

## Rooted opening exercises

Queue selects fresh ordinary openings through the normal due and new mix.
A prepared authored route can combine compatible due obligations and
guided introductions already selected for today. The learner starts from
the saved root. After the last eligible target, the exercise can finish.
Committed deck work, preexisting attempts and explicit packs retain their
existing paths.

Keep each original due row counted while held. Hold up to six exact
claims per window. Apply the rounded introduction share to every accepted
original before shared Again placement can reserve new filler. A guided
introduction spends Queue's credit and consumes its slot when issued.
Accepting its first Good or Again can unlock the next selected child.
The future child keeps its prerequisite and allowance checks until issue.

The active exercise stays ahead of the committed deck. When real repeat
filler could take unheld work from its next window, defer placement while
preserving the repeat identity and its original draw. A later Again retry
is a separate obligation. Independently keep the next local Study day's
requirement after an opening Study Again, even after a successful same-day
retry. A subsequent Study assessment of the exact issued reply can settle
that dated requirement. Recall success, correction and explicit practice
have zero review or introduction credit.
