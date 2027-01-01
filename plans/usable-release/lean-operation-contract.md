# Lean operation contract

This contract governs Lean. [Tempo #176](https://github.com/tempo-v2/tempo/pull/176)
replaces the opening Study and Queue execution contract on schema 37. Its
[opening Study boundary](https://github.com/tempo-v2/tempo/blob/e73bbe52098e4c5fdd7d8d06a91b32fc47b4fe2e/docs/opening-study-boundary.md)
and the current rules below govern selection, progression and cutover. Keep
Learning, authored content, accepted receipts, opening preferences, provider
imports and scanner-driven tactic publication. Pending work belongs to Queue;
there is no executable legacy repeat deck or alternate opening controller.

Tempo #104's schema-2 baseline was
`4f97e742b0f259ba3c26109d69aa365d570439f8`. Numbered schema sections record the
origin of retained rules and explicitly identified migration history. They do
not require a retired Study path to remain executable. The older
structural-cleanup contract is predecessor evidence.

The [daily Study queue contract](lean-daily-queue.md) supersedes the prior selection and prepared-membership rules for the daily queue increment.

| Operation | Owner and permitted facts | Effect and lifetime |
| --- | --- | --- |
| Study resume and Next | Study identifies its current exercise or attempt. Queue returns its valid lease or consumes one indexed entry of its published mixed order. The background planner applies saved retry, alternation and new-work policy. It returns the addressed work and its opaque completion ticket, with the versioned route and target occurrences for an opening exercise. | Every selected opening enters the same contextual builder, independent of selection origin. Tactics retain their single-answer or full-line activity. Next continues with independently ready work. It returns typed unavailability when no ready offer can issue and exhaustion is unconfirmed. Next never creates the day, scans the retry backlog, or invokes another selector. An expired opening exercise has no playable prompt and must close before restarting from context. |
| Answer | Study validates dataset, issued identity and immutable submission. Chess grades the issued moves. Learning computes FSRS. The application delivers an accepted miss to Queue with its addressed repeat facts. Ordinary spaced repeats retain their saved draw. Opening Study route misses use the completion rule below. | Store atomically accepts the assessment, Learning effect, exact receipt and applicable Queue effect. Again selects and charges no unrelated cards. An issued answer remains acceptable while daily preparation is stale. Exact replay has zero new effects and precedes current-state checks. |
| Stop and retry a missed opening line | Study supplies the first accepted miss and its exact authored route, route version, position, reply version and assessment identity. The application lends Queue only these facts and accepted Daily Study completion facts. Queue owns retry eligibility and the prepared selection. | Save Again once. Study shows the authored correction on the original board and requires the learner's Play of that move before handing off to ordinary Next. The correction neither changes the accepted grade nor contributes a completion. Queue draws a uniform integer from 3 through 15 when the miss first commits and stores it with that retry. Make the same line eligible to return after that many distinct other cards complete. Selections, ungraded moves, skipped work and receipt replays contribute no completion. Keep the delay across reloads, days and exhaustion. Pause further scheduled offers on that exact authored route. Independently authored routes remain eligible. On return, replay the prefix and require blind recall at the missed position before issuing more work on the interrupted route. A new miss replaces the addressed retry and draws a fresh wait. An accepted miss from schema 102 keeps its three-card threshold and its recorded completion basis. A matching correct answer resolves only its own issued retry. Edited or withdrawn content cannot revive old work. Earlier assessments and independently eligible work are preserved. The schema-100 rule applies at first acceptance. A predecessor miss accepted before migration keeps its original Queue obligation and immutable receipt. An unanswered retained exercise uses the new rule when its exact route and reply remain current. |
| Prepared membership | Store captures the revision and owns publication. Queue owns ordering. Use card identity, kind, active status, due or unseen state, saved rank and reservations. | Apply addressed deltas in the original mutation. Initial seeding and its cursor commit together in turns of at most 128 affected rows. While seeding, every authoritative mutation updates its addressed entry in the same transaction, including inserts behind the cursor. Only an exhausted cursor may mark the queue ready. Any future builder that computes from an independent snapshot must fence publication against that snapshot’s original revision. Never use stale membership to issue new work. Use exact Lean due times, with no new calendar or review policy. |
| Games | Provider adapters supply normalized games. Runner owns checkpoints and retries. Scanner returns versioned observations, and Tactics publishes puzzles through its existing intake. | Archive acceptance, scanning and publication have separate durable progress and retry. Status reads never advance jobs. No provider, scan or optional enrichment gates Study acceptance or issuance. |
| Content and settings | Chess validates submitted content. Openings owns the repertoire destination, position and one-active-reply rule. Settings saves one authoritative value per preference. | Ordinary online content saves that would change more than 128 rows reject atomically. Openings owns authoring, including the explicit Study shortcut to the repertoire reply editor and its bounded publication operation. Study issuance, grading and active practice never call an engine. Explicit review of a completed solution uses only its already disclosed position. Settings and catalog mutations update only their addressed facts and affected projection. Large Games uploads retain the 64 MiB limit and run in bounded, resumable batches. |

Daily Queue settings are dataset-owned. A Settings save includes its observed
dataset and settings revision. The writer compares both before changing the four
preferences, and each accepted update advances the revision. A stale request
returns a typed conflict and current values without changing the user's draft.
Retrying an old ambiguous request cannot revert a later revision. Provider
usernames and the opening move pause retain their installation scope.

### Global review scheduling (schema 108)

Learning owns one dataset-scoped FSRS target retention preference, a whole
percentage from 70 through 99, initially 97. Settings reads and saves the
single authoritative value with the observed dataset and revision. Replaying
the same value in the same dataset is harmless. A different value whose
revision is stale returns a typed conflict. Every scheduled grade, including
a first reviewed pack puzzle, uses the same FSRS rating, prior stability,
difficulty, last assessment time, acceptance time and saved target. Card
kind, queue provenance and source are not scheduling inputs. Capture
confirmation and addressed opening miss/Again remain separate obligations.

Changing the target is an explicit administrative write. It reads Learning
rows in indexed batches of at most 256 and computes new due dates using the
unchanged stability and last assessment time. The target, revision, changed
dates and Queue's affected projection and dirty basis commit atomically. The
HTTP body is limited to 1 KiB, ordinary writer admission to two seconds and
rescheduling execution to 750 ms before commit. Budget exhaustion rolls back
all effects. No assessment, memory state, receipt, hold, issued attempt or
new-card allowance is rewritten. The current-day due basis advances without
advancing the frozen availability watermark. Due-only changes never advance
an opening assessment revision. Queue rebuilds the due/order plan separately.

The stopped schema 107 to 108 migration uses that same date calculation at
97 percent, retaining the Learning memory and all accepted history. Managed
qualification independently calculates each expected FSRS date from the
predecessor, verifies the exact changed schedule versions, removed current
due rows and counts, current due-head and order fence, and preservation of
all other predecessor columns and rows. It also derives the complete new
indexed capture confirmation candidate projection from the predecessor:
the Learning confirmation identity and saved completion ordering fact,
matched to active unheld Captured Queue work with the same pending
availability identity. Waiting candidates remain in this index. Their
readiness is Learning's authoritative result, independent of the candidate
membership check. The staged data must contain exactly the derived rows.
Qualification independently derives missing pending reservations for active
unheld waiting confirmations with no prior pending or issued row. It verifies
their exact current availability identity, backfill ordering values, reserved
flag and any order fence, then checks the new candidate projection against
the repaired pending set. For each such active, unheld waiting confirmation,
each existing pending and issued reservation must independently match the
current availability identity. A conflicting reservation or unreserved flag
on its existing work blocks migration. Repeated migration must have no new
effects. Qualification excludes neither Learning nor Queue wholesale from
retained-row comparison. The schema-108 preservation comparator qualifies the
selected direct upgrade from the installed schema 107; an older predecessor
requires separately qualified migration steps.


The runtime has one write connection and eight ordinary waiting proposals. Two places are reserved for Next, Answer, opening progression and Study puzzle moves, one for required Study preparation, and five for other interactive and background operations. An admitted ordinary proposal has up to two seconds to enter execution. The writer serves admitted foreground proposals in enqueue order across their reserved and general places. Background work receives a turn after at most four foreground turns. Optional order publication and forecasts share a separate idle-only waiting proposal. A claimed proposal can finish after a disconnect. Parse, network, ranking, and scanning run outside write transactions. Offline writers acquire the same exclusive database lock as the service. Ordinary JSON uses the 16 KiB budget. Deliberate PGN inputs have a separate bounded path. Online applies count all affected rows, including projection changes.

Display titles, provenance, optional game metadata and equivalent representation do not change acceptance or queue policy. A changed authoritative due time, card availability, saved rank or committed repeat position may change selection. Qualification uses the real HTTP and browser consumers, read-only SQL access checks and row budgets, writer contention, restarted imports, and original pending Answer envelopes from the preceding installed build on disposable data.

## Server and managed rehearsal shutdown

On shutdown the server stops admitting unclaimed Study preparation, including
post-seed captures and writer proposals. It drains already claimed transactions
and joins the Study preparation worker before tearing down the server runtime.
A seed waiting for SQLite to grant its write transaction can still be cancelled.
A claimed seed commit failure rolls back and fails shutdown. Games cancels
uncommitted provider fetches on its own network and timer runtime. Games resumes
each interrupted job from its committed checkpoint. The service drains complete
HTTP commands and bounds incomplete request receipt to five seconds once its
body reader observes the stop signal. It stops its
private worker listeners and joins their active work and the forecast, Games,
staged-file cleanup, and Openings workers before closing the writer and
releasing the database lock. A timed-out Games upload keeps its physical
staging slot until the file operation finishes. The physical writer records
the first surfaced SQLite failure from a claimed write during shutdown, even
if its caller stopped waiting. A cooperative SQLite interrupt is exempt. The
writer reports the recorded failure through its join, and the server exits
nonzero.

Planning rehearses the staged binary with `--no-worker` on a disposable copy
of the retained dataset. After verifying readiness and retained Study, it sends SIGTERM to
the running server and requires exit status zero within eight seconds and the
exact stdout acknowledgement `Tempo stopped cleanly`. The server emits it only
after graceful shutdown completes. A Rust thread panic diagnostic, premature
exit, missing acknowledgement, or forced termination fails
rehearsal. Cleanup reaps the child before the rehearsal directory is removed.
This exit status and acknowledgement are the disposable rehearsal contract.
Managed live stop verifies that the registered processes and listeners have
exited before backup and migration. Only a successful rehearsal qualifies the
candidate for managed cutover.
Across schema 47, compare every original capture finding unchanged and verify
the exact archived FEN keys and values against the disposable canonical replay.
When crossing schema 52 from schema 50 or 51, remove only active opening Queue projections absent
from the current catalog in a repertoire and color with a saved replacement
generation. Preserve every projection with outstanding pending or issued work.

## Priority Gaps refresh and optional writer isolation

Coverage owns a single preparation permit shared by manual refresh and the
nightly job. Manual refresh and a confirmed Priority Save may each offer
one preparation independently of navigation. Take a Coverage reader
before receiving the body, retain its deadline through dataset verification,
and charge intake against the original 600-second preparation deadline.
A changed basis, status poll, journal observation or return to the page
cannot admit work. Manual refresh checks the dataset. Nightly scheduling consumes
Queue's published-day fact through application composition. Neither path
can make Study depend on Coverage readiness. The 600-second monotonic
deadline starts at admission and includes dispatch, capture, model and
archive work, staging, publication and cleanup. Shutdown or expiry stops
new work. Hold the permit until physical work exits. Bound model retries
by the original deadline. Preserve the previous complete generation on
failure. An interrupted nightly claim remains recoverable on a later turn.

Perform model work, replay, ranking and encoding outside the writer.
Keep the 32 MiB output limit and at most 96 gap rows per staging or
reclamation turn. Coverage may write only its staged generation, rows,
published head and nightly state. Publish only the complete staged count
against the original dataset, local day, opening, archive, variant,
exclusion and model input basis. Commit nightly success with the head.
An expired turn cannot switch heads or start a new cleanup budget.
Reclaim unpublished rows on a subsequent bounded turn. Preserve retained
addresses and accepted Save receipts under the existing authoring rules.

Store admits at most one pending optional proposal behind ordinary work.
Bound admission by the original deadline and two seconds at most.
Each claimed optional write uses zero SQLite lock wait and at most 25 ms
of execution before commit, capped by its operation deadline. Preserve
the archive lane's tighter 15 ms admission and 10 ms execution limits.
Check cancellation and expiry during SQL and at the SQLite commit hook.
Restore the connection's ordinary policies before yielding. A claimed
transaction retains physical ownership through rollback or completion.
A caller timeout never revokes an accepted durable command. Preserve job
checkpoints and retry rules. A blocked provider, model or report must
never hold the writer. Queued Study precedes the next optional turn.
The bound governs authorization to commit. It cannot bound an operating
system stall during physical I/O.

Opening Patterns, departure cues, comparison discovery, opening branches
and Spar report publication use this optional writer limit. Admission
and execution share the originating deadline. A rejected publication
preserves the prior result and leaves accepted gameplay intact.

The HTTP adapter reserves the addressed reader before parsing optional
POST bodies. Spar comparison, evidence and review intake share one reader
and a 2 KiB input limit. Each receives 250 ms for the initial snapshot
including receipt. The review job's 180 seconds include that reception.
Opening miss preview has one 250 ms reader. Mistake-note preview reserves
the Study card notes reader before receiving its 1 MiB body. The same 250 ms
deadline covers extraction, addressed position checks and encoding. It never
takes the import slot. A confirmed import and its exact retry retain the
separate 1 MiB, ten-second command budget. In the visible transfer panel
recheck addressed previews on Study change, return and every five seconds.
Hide saved notes and cancel obsolete previews on invalidation. Verify the
saved revisions again before an explicit replacement download. Keep the
original file and unresolved command separate from these results. Opening Patterns preparation
has one 750 ms reader. Only Prepare patterns offers a worker turn.
The first page, status, visibility, day rollover and dataset changes perform
reads only, including when a previous preparation has expired. Keep their existing request size limits. Admission
has no waiting room for a second body on the same reader. Reject saturation
and expiry with 503 before handing off new work. Release the reservation
on parse failure or cancellation. Keep a dispatched reader until physical
completion. A later attempt cannot extend an earlier publication deadline.

When stopping Daily preparation, a Store read stopped by that caller
during connection setup has the same cancellation outcome as an
interrupted query. Store reports this explicitly. A broken database or
independent setup budget error remains a failure. Cancellation grants
no permission to publish an incomplete plan.

The opening replacement preview reserves its existing removal preview
reader for two seconds including the 2 KiB body. Variant preview and comparison
reserve their respective readers for the first 250 ms including the body.
Comparison has 5.5 seconds total from receipt through the final disclosure
and version check. Engine work receives at most five seconds of the
remainder. The existing 128 KiB variant request limits remain in force.

For a linked variant comparison, the application checks the pre-move
positions of both returned continuations as well as the authored draft
against the final disclosure snapshot. Chess validates the legal route.
Require the two requested roots and at most five plies per line at depth
eight. A protected decision withholds the entire response with 409
opening_answer_withheld. A malformed frame makes comparison unavailable.
Busy and unavailable replies carry no generated moves. A final position
with no suggested move from it is not disclosed by that continuation.

A Study hint or loss of visibility retires variant previews, engine lines,
removal confirmations and the visible Coverage report. Cancel their
disposable requests. The visible replacement list and report recheck
their addresses on return, on a hint and every five seconds. Authorize
the selected page separately. Keep entered PGN and ply and any outstanding
Save. Only an explicit Preview or Compare may rerun the corresponding
operation. A refresh cannot start an engine or accept a command.

Coverage preview and correction each admit one request immediately. They
accept at most 800 KiB in two seconds. Preparation and the final freshness
check share ten seconds from admission. Each reservation follows its
physical worker through return or cancellation. Each read transfers its
original permit into both its preparation and its final snapshot. Neither
takes a command preparation slot at any stage. On shutdown the database
owner waits for both physical permits. Replace and Save retain their
existing command and receipt rules. A browser scan reserves the actual
Coverage scan slot with 750 ms for up to 16 KiB of input, counted within
its 300-second budget. It transfers that reservation to the physical scan.
Busy or expired intake returns 503 before dispatch. Malformed input or
abandoned receipt releases the reservation without publishing anything.

Spar's visible browser opponent loop owns one physical delivery per page
through fetch and decode, even across remount or a 12-second timeout.
Reconcile interrupted work through a separate addressed game read before
retrying the same dataset, game, revision and request. Every return to
visibility reloads that game first, including during a retry delay. Keep
the original deadline for an unchanged turn. A changed turn ends that
retry, and a failed reload stops it for explicit saved game recovery.
A busy slot cannot queue a late send. Check scope again after backoff. Evidence uses
a distinct three-second physical slot and drops offers while busy. A held
opponent or evidence delivery cannot delay a learner command or Finish.

Spar may offer automatic review only for a newly committed move or
finish. Both a fast receipt lookup and a replay resolved inside the
transaction return the original result without occupying review capacity.
The browser offers evidence only after a newly confirmed learner move.
Replaying a saved move reconciles the current revision with no new evidence.
Opening a saved game or polling a missing or pending generation cannot
start analysis. Explicit start and retry by saved generation remain available
after interruption. A fresh repertoire comparison rechecks disclosure in its
optional publication transaction before saving. If another proposal wins,
read and authorize the stored winner within the original deadline.
A saved comparison uses only its read snapshot. Neither can change a
gameplay receipt. Spar allows one two-million-step snapshot and one more
only on publication conflict, within the original 250 ms total. Bound
stored report and game inputs to 2 MiB each before decoding. Enforce the
2 MiB output limit during encoding under reader admission. Exact evidence
and engine status have one reader budget each. Check at most 128 addressed
plies with 16 KiB per evidence row and 256 KiB per engine observation.

## Tactic retry acceptance

For an eligible tactic miss Queue records the addressed retry. Store dirties
membership in the same transaction as the rating and receipt. No successor
lookup or rewrite can gate acceptance. Next waits for current prepared order.
Successful answers keep compatible remaining order.

## Bounded interactive reads

Study counts, opening labels, opening playback settings, Games status and the
repertoire picker return HTTP 503 with `view_unavailable` when their read
projection fails. This translation belongs to the serving boundary and
does not change each read's owner. The HTTP composition supplies separate
execution capacity according to the operation's role.

| Read | Inputs and authority | Capacity and failure |
| --- | --- | --- |
| Current Study and app context | Study's issued activity and the Store's addressed dataset metadata. | Two physical workers and two waiting deliveries reserved for these reads. Each operation admits one running and one waiting delivery within 750 ms. |
| Primary view reads | The existing addressed catalog, game, saved report, Settings, Drill, and Study summary facts. Catalog owns repertoire choices and the addressed name. The cursor, dataset, requested record, and saved preferences provide the existing authority. | Four physical workers, eight waiting deliveries across the class, and at most one running and one waiting delivery per read operation within 750 ms. Drill commands reserve their route before reading the body and retain their 250 ms command deadline. |
| Optional projections | The visible panel's addressed saved evidence or receipt facts from its existing owner and version. | Two physical workers, immediate admission with no waiting queue, at most one running delivery per operation, and the existing operation-specific deadline. |
| Command preparation and recovery | The command's exact dataset, addressed authoritative preparation facts, and accepted receipt or status. | Two separate physical workers with immediate admission and each operation's existing deadline. This capacity is independent of the optional display pool. Commit still uses the command's existing writer admission, checks, and receipts. |

Admission, dispatch, SQLite open and query, and response encoding all count
toward the declared deadline. Reads use zero SQLite lock wait and their
existing SQL, row, and byte budgets. Current Study, application context,
Study counts and the opening-correction count can reuse one idle read-only
handle per existing worker for the same database file. A request starts its
own snapshot and returns the handle only after the transaction ends. Cancellation retains capacity until the
physical work finishes. Drill commands use primary capacity for disposable,
in-memory session effects. A first blind miss transfers an addressed command to the foreground writer within the same deadline. Read executors never accept durable commands or
dispatch engine, provider, queue, or analysis jobs. Work returning 503 has
no durable effects. Interactive failures may include stage timings, sampled
step counts, and the SQLite error code without query text or dataset content.

The Gaps browser reads the saved repertoire by exact ID, practice color, and
dataset independently of the cursor-paged picker. A transient failure keeps
the confirmed options, current report, and Gaps draft while either read
recovers. A saved variant belonging to the active dataset must be confirmed
before scanning it. A transient variant-list failure cannot substitute the
base repertoire. A confirmed absence or a selection from another dataset
may show the base scan with a notice. Every report page validates both the
report ID and dataset. A stale address or dataset cannot authorize a mutation.
A visible primary query may retry one temporary 503 or delivery timeout.
Superseded reads and retries are cancelled, and replies belong to the
request's original dataset and view identity. Pending command journals
continue to resolve against their original addresses. Study Answer owns the HTTP 409
`wrong_assessment_surface` decision for an external assessment identity.

## Transient confirmations

Lean's browser shell owns one transient notification. The accepting page
supplies display text after its existing completion check. Core displays a
polite, fixed bottom-right toast for four seconds, or five seconds for an
accepted Study opening completion, followed by a 200 ms fade. Reduced motion
skips the fade. A replacement starts a fresh hold and an old timer cannot
dismiss it. Capture renders through the same slot inside the active dialog.

Notification state lives in memory and has zero reads, writes, dispatch or
polling. Notification identity has no authority over command handling. Pending
operations, errors, navigation and recovery actions remain available in the
owning view. Study announces accepted Leave from validated result data through
its Next handoff and clears that notice on exit or dataset invalidation.
Gaps observes newly settled acknowledgements through its existing journal and
keeps coverage figures and scan recovery in the report.

## Saved repertoire names and replay

| Operation | Owner and permitted facts | Independence, limits and lifetime |
| --- | --- | --- |
| Rename one repertoire | Openings owns the saved display name for an addressed repertoire and practice color. Accept the active dataset, exact request identity, expected name revision and a trimmed name of 1–160 characters. The first authored line seeds the name when a repertoire is created. | Accept at most one name update and one durable receipt in the same writer transaction. Exact replay returns the original accepted name and revision. A stale name revision, unavailable address or invalid input has zero effects. The 4 KiB command uses the shared writer's bounded admission. Schema 48 retains existing names and starts their name revisions at zero. Authored line identity, replies, freshness, Learning and Queue are independent. |
| Browse an existing repertoire | Openings Library reads up to 50 indexed choices per page and up to 100 active saved lines for the selected repertoire and color, with a line-ID cursor. Selecting a saved line uses its canonical route for local replay. A page response cannot replace a newer observed name revision. | The read uses primary view admission, a 750 ms whole-operation deadline, a two-million-step SQL limit and a 2 MiB response limit. Page reads have no writes, engine, provider or PGN parse. The application obtains only Study’s withheld positions in the page snapshot. A cursor cannot cross a change in the disclosure basis. The visible Library line list and selected replay, Openings Browse replies and Spar route picker discard obsolete protected material on Study notification, hide or scope change. Cancel or coalesce superseded deliveries, reauthorize on return and restore available material after settlement. Retain independent drafts, command recovery and game replay. The retired unscoped route is absent. A parked draft keeps its moves, source and destination while another repertoire is browsed. Replay exposes no draft source actions. Normal save supplies the Catalog-resolved repertoire address for invalidation, including an explicitly New save that reuses a retained root. A late line-edit receipt only clears or refreshes the addressed replay or line list. |
| Recover rename delivery | The Library journals the exact command by dataset until a conclusive result. A confirmed receipt may trigger one separate addressed read of the current name. | Recovery keeps an unrelated rename form intact. The name refresh is disposable, visible only, and independent of accepted results. Unreadable rename or line-edit recovery preserves the journal bytes and fences only that command. Browsing and the other command remain available during a pending delivery. A known server acceptance is visible even if local journal cleanup fails. Successful rename confirmations use the shared transient notification. Games selectors read display names independently of acceptance. Rename changes only the Catalog name and its receipt. Study presentation reads the current name separately. |

In schema 48, the addressed route editor returns the already-prepared line's
repertoire and practice color for view invalidation. This uses the existing
preparation read. The persisted route-edit receipt retains its encoding.
The Library invalidates the currently addressed affected repertoire, including
a page response still in flight. Opening another repertoire leaves the
accepted outcome independent of that view.

## Study recovery and tactical Answer replay

Study displays Current independently of browser journal delivery. The issued
view supplies its dataset and activity address. When Current is empty, the
application context query supplies the dataset with one addressed metadata
read. Desktop and private Study use the same contract. Existing Capture context
clients use the same point query through a separate read slot. Queue counts are display data.

| Operation and owner | Inputs and limits | Effects and failure |
| --- | --- | --- |
| Resume Study, browser | Match a pending Answer, puzzle Move, or opening action using dataset and the current attempt, play and step, or run and revision. Only the matching unresolved decision holds competing input. Journal admission checks the decision in the same browser transaction that saves the command, including across tabs. A matching key reuses its original envelope. | Read Current and, after a valid empty reply, Context. Each required read has a two-second deadline per delivery and one active browser delivery. A transport timeout, failed fetch, or HTTP 503 with `view_unavailable` permits up to three more deliveries after delays of 300, 900, and 1,800 ms. Cancel delivery and delay while hidden, covered, or unmounted. Resume an interrupted read when Study becomes visible and uncovered. After exhaustion, show Retry and allow one new burst when Study becomes available or the browser reports connectivity again. Keep the displayed board visible and locked during recertification. Reserve the board area while loading the first activity or returning from a saved Opening edit that retired the previous position. Only a valid empty Current and confirmed Context can begin Next. Keep the board visible on failure to deliver a matching command. Retain the immutable intent after an uncertain delivery or a stale-dataset rejection and recover it against its original dataset. A stale-dataset reply fences further Next requests for that dataset until Current or the empty-Study context is refreshed. An acknowledged Leave hands off to the same dataset-fenced Next operation. Only a successful response to that handoff’s Next, including an empty response, or its addressed successor status can settle it. A local cleanup failure leaves the confirmed successor visible. |
| Display the issued opening heading, browser | Address the active dataset and run. Ignore inline names, including retained payloads. Fresh Next, Current, resumed Next, grading, receipt replay and Queue validation never read or maintain a display name. Schema 127 retires the projection and name-copying triggers while preserving historical rows. | Show the generic heading until the addressed Catalog name arrives. No optional read can delay the board or change its input or acceptance. |
| Read the repertoire label, Study and Catalog | `GET /api/study/opening-label` takes dataset and issued run. Study projects the exact active repertoire and color from its already-issued exercise. Catalog performs one bounded addressed lookup. | One dedicated slot, immediate admission, no SQLite lock wait, and a 250 ms total deadline. Empty or stale results return null. The visible client reads at mount and on return to visibility, and cancels on hide, overlay or unmount. Catalog returns up to 4 KiB of valid text. A failure leaves the generic heading and input available. |
| Read an opening handoff, Study and Store | GET /api/study/opening-handoff takes dataset, run, and revision. In one read snapshot, verify the accepted Leave through indexed receipt lookups and return whether Study has a current activity. Read only metadata, the two bounded receipt relations and Study current identities. | Use a separate one-slot 250 ms reader. Unknown addresses return a typed conflict. Failure keeps cleanup pending and leaves Current, Next, and current decision input independent. |
| Recover other Study commands, browser | Same-dataset journal keys scoped to Study. At most eight examined entries for each command type per visible pass and one outstanding background delivery per mounted Study. Foreground input has its own delivery. | Preserve other datasets' envelopes. Recover unrelated entries independently of the current board and Next. A transient failure retains its exact envelope. A wakeup queued before the failure leaves Retry saved command available. A later automatic pass continues through the remaining entries without clearing a failure from an earlier page. Explicit Retry can revisit the original envelope without locking Study. A validated reply or typed terminal decision settles only the original entry. Navigation stops new background delivery and late replies never replace the current board. |
| Grade a single-answer tactic, Study and Chess | The addressed attempt's issued position and answer set. Study pins the answer set at issuance. | Schema 42 fills the answer set of the active, unaccepted predecessor single-answer attempt if its snapshot is missing. The stopped migration makes at most one addressed update. First acceptance uses the issued answer set with zero reads of the mutable Catalog answer set. A missing snapshot at runtime yields an attempt conflict. |
| Project accepted tactical Answer, Study and Store | Immutable Answer receipt, attempt address and saved position. An accepted versioned predecessor receipt may use one indexed lookup in the Study-owned archive. | A new Answer returns the existing nullable game-move field as null. A retained legacy receipt keeps its embedded value. Schema 42 freezes the predecessor's non-null representation for accepted versioned tactical receipts in the stopped migration. Current and Answer replay use this frozen field solely for wire compatibility. Interactive tactical Study has zero reads of the live game move or Games storage. Accepted replay never reads the mutable or issued answer set and retains zero durable effects. |
| Separate tactical titles from assessment, Study and Store | Current, Next, and Answer use the issued attempt and existing authoritative chess, Learning, and Queue facts. The legacy tactical Study view carries an empty title. A new Answer receipt omits the optional feedback title. | Current, fresh and resumed Next, first acceptance and replay read zero Catalog title fields. A predecessor accepted receipt retains its exact embedded title and wire reply. Pending commands keep their original envelope. No accepted receipt or journal is rewritten. |
| Apply addressed repeat eligibility, Queue and Catalog | The accepted target address and Catalog's current availability fact for that card. Availability derives from retirement, quarantine and published opening membership where applicable. | Queue consumes a narrow Catalog projection during repeat admission and addressed membership seeding. Availability reads do not expand the browsing view or read display columns. Queue still owns the pending obligation and its spacing draw. |
| Project accepted schedules, Learning, Queue and Store | The addressed Learning due time. An opening-only override comes from the exact current-version next-day obligation and is cached on that prepared membership row. | Schema 61 backfills the nullable override for matching openings only. All predecessor columns, pending and issued work, plan generations and receipts are preserved. Opening obligation changes maintain the override and addressed effective due. Learning's due trigger uses only the addressed Queue row and the newly accepted ordinary due time. Tactical acceptance and membership seeding read zero opening membership, rank or next-day obligation rows. |
| Read the disclosed tactical title, Study, Catalog and Store | The desktop and private `GET /api/study/tactic-title` query takes dataset and attempt. In one read-only snapshot Study verifies the current, accepted single-answer tactic before Catalog supplies that addressed title. | Return the existing dataset conflict for a mismatched dataset, null for an absent, stale, blind, full-line, invalid or oversized title, and `view_unavailable` for resource or projection failure. The title is at most 4 KiB of valid UTF-8, checked in SQL before projecting text and decoded defensively. Whitespace-only text yields null. Other valid titles retain their surrounding whitespace. Use one dedicated physical slot, immediate admission, zero SQLite lock wait, a 250 ms total deadline, two million SQL VM steps, and `Cache-Control: no-store`. No jobs or writes. |
| Show the tactical feedback heading, Study browser | The visible, accepted single-answer decision keyed by dataset and attempt. Prefer a saved title already in the accepted receipt. Otherwise show the generic heading immediately and request the optional title on entry and visible return. | Deliver at most one request at a time, with no polling. Cancel on hide, overlay, unmount, or decision change and ignore obsolete replies. A title failure changes only the heading. Acceptance, auto-advance, Next, Retry and journal cleanup do not wait for the lookup. |
| Correct the missed issued tactic, Study and full-line play | First accepted Again creates an addressed ungraded correction in the same transaction as the assessment. Retain its original position and remaining immutable issued route, including a previously selected solution branch. Correction commands carry dataset, attempt or play, correction ply and learner UCI. The owner checks the exact address, surface and current ply. Use the existing writer admission and request deadlines. Route size is bounded by 1,024 plies and every accepted command advances one learner move and at most one opponent reply. The cursor store receives only the addressed command and uses only its own cursor and receipt rows. | The original assessment and Queue effects commit once. Corrective input writes one cursor update and one receipt, without Learning, Queue, Catalog selection or optional source work. Wrong or stale input has no effect. Repeat delivery returns the original correction receipt with zero new writes. Study Current resumes the exact cursor; Next or a closing card action cannot bypass an unfinished correction. Tactics pack/game practice retains its addressed play, and first-play resume uses the play owner's bounded pending-correction interface even after enrollment. Schema 109 restores an active retained missed Study attempt without rewriting historical assessment receipts. |
| Show learning outcome, browser | Accepted terminal success, confirmed miss, repertoire mix-up, or completed guided correction from the owning exercise. One addressed visible decision; use the shared board surface. Fixed 500 ms hold and 200 ms fade. If visibility or coverage interrupts an unfinished cue, show a fresh full visible interval on return. | Green check for completed successful line/puzzle, red X for a miss. A guided correction uses an explicit on-board move and the issued answer arrow; no shortcut or automatic learner move. The board restores the missed position and retains the guide. A correct mix-up retry remains blind and explains that another repertoire contains the played move while the issued repertoire is being tested. Automatic continuation waits for settled visible feedback; optional annotation reads have no authority. |
| Drill correction and explicit Stop, Drill session owner | The existing addressed session/incarnation/revision and current offered move. A miss immediately reveals the prescribed move. Resume the saved session address across browser navigation and reload within the existing 30-minute idle lifetime. A revision conflict uses the bounded `POST /api/drill/resume` read of the addressed existing session; it cannot create or reset a session. Expiration permits a new session. | Require the guided move to continue; restart and filter cannot bypass it. The first blind miss or reveal records Again. Guided correction has no further grade or Learning effect. Stop sends the addressed session cursor, retains its address until acknowledgement, refreshes a stale revision through that existing-incarnation read, and retries failures. Expiry or an absent original incarnation settles the stopped session. |
| Review a Spar named-line departure, Spar game owner | The saved game's first departure ply, its issued named line, and actual game moves. | During gameplay the legal move is accepted and free play continues. Played moves and accepted command identities remain available independently of Study. Omit the embedded named route, its length, model-move provenance and match/free indicators from all game receipts and replay, including active games and predecessor receipts. Keep these facts in the stored game. When a named line extends beyond the fixed eight-ply evaluation exclusion, authorize its evaluated prefix through departure even for an empty engine report because coverage counts can identify matching moves. The separate finished-game note checks the issued prefix through departure, or the matched portion for no departure, against current Study positions before returning the expected move and ply. The saved-line page similarly withholds affected moves per line while keeping metadata usable. At most 51 lines of 64 plies. Hide affected edits privately during revalidation. Restore authorized detail after settlement. A refusal in either optional report cannot cancel the other report’s continuation. Optional engine report availability cannot gate the departure note or gameplay. |

Activity records fixed operation names for Next, Study decisions, Add More
admission and Add More receipt delivery. Preparing is an expected outcome and
writer Busy is tracked separately from other failures. Existing writer timings
still own queue wait, execution and SQLite commit. The observer carries no
dataset, command body, receipt contents or scheduling authority.

## Retired Study authoring and analysis

Schema 37 removes in-Study repertoire editing, engine review, optional Games
context and opponent-move lookups, including their routes and workers. Openings
owns the separate browser edit shortcut and its addressed save.
None of the retired paths participate in an answer or fallback.

Historical cutover: pending Study edit publications are closed as failed, and
their complete accepted payloads are retained in `retired_study_edits`.
Published edits remain published. The migration reports the number of
unpublished commands it closes. Preserving this evidence does not authorize
resuming the old editing worker or its oversized-publication exception.

## Exercise continuation after a correct result

Study presentation advances a server-confirmed correct completion using its
dataset and attempt address. Opening lines use their existing run revision
and Leave receipt. Pack presentation uses the accepted play, current catalog
revision and the selected pack's ordered members, preferring an unfinished
play before starting a new one. A completed pack returns to its own progress
view. Practice returns to browsing. Titles, game context and optional
analysis do not participate.

Every desktop and phone exercise with a successor uses one shared 1,500 ms
visible pause for a confirmed correct completion. Start after the final
staged move settles and include the check mark and fade within the interval.
Intermediate playback keeps its own pace. Keep at most one timer and one
continuation in flight for the issued result. Cancel on navigation, scope or
identity change. Restart the full pause after hiding, Capture, an open action
menu, a note editor, analysis or solution review. A pending or failed command
retains its own recovery. A miss or Reveal waits for explicit continuation
after the required correction, except in continuous random game practice.
There the same visible pause follows the completed correction. Preserve the first assessment.

Random game puzzle starts from the Tactics dashboard independently of saved
sets and chart filters. Games freezes the current local 30-day Trends missed
counts for this session, including verified partial history. Each disposable
draw chooses an available family in proportion to its misses and samples
uniformly across distinct published game puzzles in that family across history.
Exclude verification holds and avoid repeating the previous puzzle when possible
within that family. Return an empty result if no weighted family is available.
Schema 126 maintains indexed family slots and seeds retained history in resumable
128-row background pages. Until ready, return unavailable. One read worker and
two admitted deliveries share a 250 ms deadline and two million VM steps.
Read at most 270 daily totals, nine slot maxima and addressed previous and
selected rows. Draw has zero writes. Only ordinary versioned game practice
Start, answer and correction commands can change play or Learning. Retry the
same immutable request after uncertain delivery. Back to dashboard ends the
session and cancels automatic continuation.

A passed comparison shows both verdicts then submits Finish for the same
dataset, mode, pair and revision. Daily continues to Next. Practice returns
to the comparison. Game puzzles and motif drills use the verified current
collection, row revision and cursor for the next Start. Focused sets consume
one result per practice request and finish at the summary. Never infer a
successor for a stale list, a standalone exercise or a user choice.

Drill supplies `had_miss_or_reveal` from the addressed disposable session.
Set it for any miss or Reveal on the current line and preserve it through
correction, replay and resume. Reset on a new line. Only explicit false
on a complete line in a sequence permits automatic Restart at the current
session, incarnation and revision. A standalone line keeps Practice again.
No new persistent data or background reads are required for this fact.

Browser delivery limits include unresolved fetches and decoders, even when the
client deadline, an abort or a remount ends a visible request. Current, required
Context, counts, opening corrections, Games job status and the automatic Next
and Add more commands each have one independent physical slot per page.
Admission waiting counts against the read timeout. A cancelled waiter leaves
without sending. A superseded result cannot update the current scope. A held
scan may not block navigation, a separate disclosure check, or use of an
already loaded gap. A stale scan must settle before another scan can send.
Background recovery of saved Answer, puzzle and opening commands uses one
shared slot separate from foreground play. A busy recovery slot keeps the
original envelopes available for explicit retry. Never enqueue an automatic
command for later dispatch after its scope or visibility could have changed.
For Add more, preserve dataset, day, request, kind and quantity through a
five-second submission deadline. Once acknowledged, read the addressed
receipt with a one-second deadline. A missing receipt retries the original
command. Retry transient failures only while visible and mounted at 300, 750,
1,500, 3,000 and then 5,000 ms. Reconfirm the original profile on mismatch.

The Study note text and address queries check a settled tactic attempt,
its Catalog occurrence and original decision against current blind Study
positions in one read snapshot. Return 409 opening_answer_withheld for
a match before reading text. Include either board of a Daily comparison
until both guesses settle. Compare canonical positions regardless of
clocks. Games keeps its separate archived game and ply access. Neither
Study progression nor grading requires the optional note.

An open Study note pauses progression but permits Current verification.
Immediately conceal note contents and the game shortcut on hide or a
peer change. Recheck the address without reading private text on a hint,
return and every five seconds while available. Keep the unrelated editor
and draft. Close a matching editor without reopening it after grading.
Keep outstanding saves under their original request and revision.

The Study page treats a peer disclosure hint, hide or return as a loss
of permission to show an issued guide, played prefix, comparison or
assessment, including one still in delivery. Retire feedback, playback,
analysis links and continuation until GET Current verifies the exercise.
Use the same two-second Current slot across mounts. Recheck every five
seconds of visible idle time in case a hint is lost. Keep the same issued
view only for the same attempt, decision, correction, phase, role and
version. Adopt a new current activity or clear an ended one. An expired
opening can retain its run and revision to address Leave. The Changed
projection drops legal input, guide, role, nudge and feedback. Reading it
has no durable effect. The ordinary visible Changed flow owns Leave. An unavailable or inconsistent
projection stays concealed until a successful read. Preserve unrelated
Focus controls, drafts and exact unresolved commands. The check never
submits Answer, Next, correction or journal recovery.

Show a full-line tactical payoff on its own authorized board only. Do not
carry solution notation into a notification on another exercise. A hint
or loss of visibility retires permission to play answer and opponent cues
even during the first move or Reveal. Settle the exact accepted reply
independently. An uninterrupted Reveal keeps its ordinary feedback and
sound. The existing success pause and automatic Next are unchanged.

While Next is temporarily unavailable (preparation, writer or delivery failure),
Study retries the same addressed Next at 100, 250, 750, 1500, 3000 and then 5000 ms
between attempts. Each delivery has its own three-second deadline. It keeps at
most one Next in flight, pauses while hidden, covered or an action menu is open,
and retires the old retry on navigation, dataset or Focus change. Nontransient
failures and changed scope retain explicit recovery. Study retains the accepted
result or opening Leave identity through Next. Packs use the
existing indexed Start journal and save the accepted play before resolving
the matching command. After Start is accepted, read the exact play by dataset
and the accepted play identity before enabling input. Retry an unavailable
position read independently of the Start receipt.
Restore its selected pack against the current catalog revision and
matching membership. Catalog views have bounded reads and an unavailable
view does not block the issued play. Existing commands own
acceptance and replay. Presentation creates no grades, eligibility or
schedule updates.

On Pack entry, the addressed play, catalog visibility and durable command
recovery have independent lifetimes. Read the current dataset from the
application context for a journal scan. Recover only immutable commands
for that dataset. Keep every other dataset's command or predecessor
envelope available until its own service can settle it. A stale-dataset
reply leaves the original envelope in place. Wait for current application
context before replaying a move from an addressed play read. Each unrelated journal pass examines at most eight entries, including
skipped entries and addressed earlier receipts. Resume the indexed cursor in
later browser tasks while the tab is visible and Capture is closed. Preserve
failed envelopes for bounded explicit Retry, including across Pack navigation
within the tab. Deliver at most one unrelated background command at a time. The selected board's exact
unresolved move or Start may recover independently. A newly issued Start
holds its matching action immediately. A lost response keeps the same request
for Retry. If the addressed play advances during recovery, check each newly
issued step before unlocking it. If it advances again after three checks, keep
the latest board visible and offer Retry. An unavailable play read leaves
its own Retry available while catalog reads and unrelated commands proceed.
Catalog browsing can cancel obsolete play presentation. Hide, Capture, and
leaving Pack stop automatic replay before any new delivery and cancel pending
play and context reads. Returning resumes the bounded scan and checks the
addressed play before enabling input. An already sent command can settle its own
journal and is available for exact recovery across Pack mounts.

Pack keeps one selected and one unrelated physical delivery. Game
puzzles reserve two foreground Start slots and one saved Start slot.
Their Moves have one selected and one recovery slot. Retain the exact
command exclusion across lanes, timeout, hide and remount through physical
fetch and decoding. Use a five-second delivery deadline. An unresolved
transport cannot start a duplicate or apply a late board. Exact retry
remains available after it settles. Start and Move recovery do not gate
each other in the game collection.

## Board motion

Settings owns one opening move pause per Lean installation. The
GET and POST at `/api/settings/opening-playback` return the
confirmed `delay_ms`. POST accepts an integer from 100 to 750 in 25 ms
steps, within the existing 1 KiB body limit. The foreground writer updates
one addressed row. Repeating a save preserves that value. An interrupted
write response triggers a read-back. Desktop and authorized private Study and Drill
share a read-only lookup with one physical slot and a 250 ms deadline.
Schema 39 replaces the preset with the equivalent delay in one transaction.
The migrated values are 100, 500 and 750 ms. Fresh databases start at 100 ms.

Study and Drill use the confirmed pause before each automatic opening arrival,
reply or replay ply. They use 100 ms until the first successful read and keep the
last confirmed value when a read is unavailable. Mounted Study, Drill and
Settings read on entry and foreground return with no polling.
The shared board playback interface takes the issued position, opaque view
identity and revision, and up to two ordered plies. It previews a legal
learner move immediately and stages each remaining ply after the previous
one settles. An active glide keeps its captured duration and timer when a
receipt confirms the displayed move or delivery state changes. One pending
timer or frame belongs to the current playback. Hiding the page or opening
Capture holds playback. Leaving the activity cancels its timer, and a
superseded view has no effect. Study owns its sound cues, continuation
commands, grades and receipts. After the final glide, a correct completion uses the shared visible pause.
A corrected miss waits for Next card. Both send Leave and follow its receipt
to Next. Hidden
or covered Study and an open Study actions menu hold automatic continuation.

Desktop and private Settings also own a piece glide duration per browser
origin. The local preference accepts 80 to 500 ms in 20 ms steps and defaults
to 180 ms. The shared Board receives only the duration and respects the
system preference for reduced motion. Glide does not change move dispatch
or the opening pause. A newer position can supersede an in-flight glide.
Browser storage failures leave the chosen glide active for the current tab.

## Standalone position analysis

The Stockfish library owns position analysis and the CLI is its first
consumer. The Lean runtime does not depend on the library. Scope is standard
chess FEN and per-request analysis evidence. Callers own any blunder
threshold and product action. Repeating a request starts a fresh search and
does not create a saved result.

| Operation and owner | Inputs and effect | Independence, limits and lifetime |
| --- | --- | --- |
| Evaluate a position, Stockfish analysis | Accept one complete standard FEN and typed depth and coverage. All legal moves are the default. The caller may ask for the top 1–10 or a distinct legal candidate set. A successful reply carries the engine version, engine-ranked lines at one completed depth, and White-relative centipawns or mate winner and distance. Zero legal roots yield a terminal result without a process. | One physical slot per shared instance, immediate admission, five-second startup and search deadline, one Stockfish thread and 16 MiB hash. CLI input is capped at 16 KiB and engine output at 4 MiB. Cancellation and failures retain the slot until the child is reaped, including when the caller runtime shuts down. Results are transient. Callers own thresholds and product effects. |

Completed exact results may be reused across physical Stockfish lanes.
Only requests within the same physical lane can wait on an unfinished exact
search. An unavailable cache lookup is a miss and a failed cache write leaves
the computed result available. The client retains its existing 30 ms lookup
and write limits. Activity observes client waits, cache-side open, lookup and
write phases, and supervised restart delay. Those observations have no role
in engine admission or Study.

### Shared opening Move analysis

The shared Move analysis panel requests optional Stockfish evidence for its
visible board. Openings passes one complete standard FEN to
`POST /api/openings/engine-moves` with `move_analysis: true` and
`Accept: application/x-ndjson`. Stockfish owns
the search. The application streams complete sets of distinct legal root
scores at even milestones from depth 8 through 20 within a single search;
an exact cached depth-20 result may arrive directly. Scores are White-relative
centipawns or a typed mate. Success frames and terminal status frames use
newline-delimited JSON. Terminal, busy, unavailable and invalid results
supply no new root scores. The browser enforces 64 KiB per frame in bytes
before parsing, with a total budget for seven frames and their delimiters. The browser replaces the entire score set at each
new depth and retains the latest completed set if analysis stops early. This
mode belongs to the shared panel. Draft scored moves and saved-reply
comparisons keep depth 8 and their five-second server budgets.

The endpoint admits one body receive at a time with no queue, a 2 KiB body
cap and a one-second receive limit. Receive capacity is released after
extraction. The 90-second application deadline includes receiving the body,
validation and the companion exchange. The owner-checked socket bounds its
request to 1 KiB and each of at most seven response frames to 64 KiB. The companion uses one optional
physical slot, one engine thread, 16 MiB hash and a 4 MiB output cap.
An explicit threat, scored-move, move suggestion or saved-reply comparison
reserves the next optional turn within its original deadline. A competing
explicit request receives Busy. The reservation spans every pair in one
threat sequence. If automatic Move analysis is running, the application
half-closes its request and waits for companion acknowledgement after
physical cleanup. The bounded producer keeps the already delivered depths.
It may resume the same search once while the original stream is subscribed
and still within its deadline, delivering only greater depths. Closing the
response cancels outstanding analysis. An unread response cannot retain
the slot past the deadline.
Any cache reuse is for the exact search. The browser fences obsolete positions and bounds Stockfish
delivery to 91 seconds.

Browser operation limits apply across unmount, repeated disclosure hints,
changes of selection and page visibility. Each disposable operation below
holds one physical slot through actual fetch, decoding and stream cleanup.
Cancellation retires the waiter and fences the result. It cannot release
an unresolved transport. The admission wait counts against each attempt.
Only a current caller may proceed when the slot becomes free. Never cache
authorization in the slot.

Discarding a browser response includes awaiting cancellation of its
unread body, even when fetch returned headers after abort. This covers
unsuccessful status and incompatible media types before a stream reader
is opened. Abort during a stream read cancels the reader. Settlement
includes the original cancellation promise even if the read returns
earlier. The consumer still owns response validity, decoding and limits.
Transport cleanup grants no permission to show stale data or retry a
durable command.

The board sound service preloads only its seven packaged cue assets with
one outstanding download per cue and a five-second browser timeout.
Failure, including a rejected status, keeps that cue reserved through
response cleanup. A later preload may retry it independently. Neither
loading nor decoding gates Play, Study, Settings or any other cue.

* Repertoire Consistency gives all route callers one three-second slot.
  Offers and edit previews each have their own three-second slot. The
  optional engine comparison has its own 10.5-second slot.
* Move analysis uses independent Stockfish, Maia, similar moves, rated
  explorer and Masters deliveries. Their browser budgets per attempt are
  91, 9, 1.5, 5.5 and 5 seconds respectively. Nearby positions have their
  own 1.5-second query. A disclosure check never requires a provider.
* A user-requested continuation has a separate 12-second total limit and
  stops dispatch after seven seconds. Tactics import preview has ten
  seconds, opening replacement preview three. Games archive page reads
  have one second independently of job status.

Maia, repertoire distance, and explorer results are independent reads.
Each source may arrive, be empty or fail independently. The selected
repertoire or the known line or gap color supplies the practice color. The move
list uses Stockfish rank on the practice side’s turn and descending Maia move
probability on the opponent’s turn. Without a known practice color, Stockfish
ranks first. Unknown primary values follow known ones, with the other source
providing preliminary ranking.

Interim and interrupted Stockfish scores update the display and ordering.
An engine-based gap recommendation uses only complete depth-20 scores.
After an interruption, the gap can use its existing Masters fallback. Optional
scoring has no Study, Learning, Games acceptance or authoring effects. Legal
move entry and manual confirmation remain available during search or failure.

### Opposing threat on a disclosed analysis board

Chess receives the disclosed board's complete standard FEN. For each
playable position outside check, Chess swaps the side to move, clears en
passant rights and keeps the pieces, castling rights and clocks. Check or a
terminal position at the start yields an explicit outcome without engine
admission. The analysis operation sends the actual-turn and passed positions
to the companion each time. Under one explicit reservation, a pair compares both positions at depth 10 with
one principal variation and freshly cleared search state. Chess checks both
returned moves, applies the waiting side's move to the hypothetical board
and uses the resulting position for the next pair. The disclosed board and
saved drawings stay as they were.

One response contains up to five legal opposing moves in UCI and SAN, both
White-relative evaluations for each move with typed mate scores, and a stop
reason. The sequence stops when the passed evaluation reaches a 300-centipawn
advantage or a mate for the threatening side, when the resulting board is
terminal or in check, or after five moves. If a later comparison is busy or
unavailable, the response retains the completed prefix and its stop reason.
Each score assumes legal defense after the position being evaluated. The
sequence illustrates the effect of successive hypothetical passes.

The shared desktop and private router accept at most 2 KiB and admit one
threat request immediately or return busy. The five-second deadline for the
whole sequence covers receive, IPC, startup and search. Each pair uses the remaining time through the existing
optional companion. The companion uses a 1 KiB request frame, a 64 KiB reply
bound, and a 4 MiB UCI output bound. Closing the stream cancels the search,
and the physical slot remains held through child reaping. The companion's
verification and optional physical slots each use one Stockfish thread and
16 MiB of hash. The optional socket cannot dispatch paired verification.
The threat operation reads no application SQLite or provider state and
creates no durable product effects. The companion may reuse its existing
addressed analysis cache.

The opt-in overlay starts off for each board session. The common board
shortcut dispatcher handles X for its focused board or move navigation.
Disclosed analysis boards and explicit review viewers for completed puzzles
coalesce position changes for 110 ms. A visible, enabled threat read uses the
displayed FEN and board scope even while ordinary Stockfish or another
optional source is pending or unavailable. A competing explicit reservation
returns a typed busy result through server admission. Busy or unavailable results
offer an explicit retry. The browser holds at most one threat delivery per
board, fences obsolete replies by session, position and request generation,
and cancels on position or scope change, hiding or disabling threats.

Numbered arrows follow board orientation, and flips reuse the result. Arrow
width scales from 8 to 20 for a gain of 0–300 centipawns for the threatening
side. A favorable change into or out of a forced mate uses maximum width.
A favorable change in mate distance with the same winner counts as 100
centipawns per move. The list shows both evaluations and the centipawn
difference when both scores are centipawns. Threat results and failures
leave move entry, authoring, Study, Learning, Queue and Games acceptance
independent.

## Schema-3 handoff for Tempo #104

[Tempo #104](https://github.com/tempo-v2/tempo/pull/104) shipped schema 3 with
Core 0.2.2 and migrated from schema 2.

## Schema-4 follow-up operation rules

[Tempo #107](https://github.com/tempo-v2/tempo/pull/107) advances the managed
schema-3 predecessor `48328ad4b49bbd91fadf2bcd2aa83df9cbea1ede` to schema 4.
The [assembly manifest](current-assembly.json) records the qualified and
installed artifacts. The schema-4 merge is the managed predecessor to schema 5.

| Operation | Owner and permitted facts | Independence, limits and lifetime |
| --- | --- | --- |
| Pending repeat lookup | Queue reads its indexed pending obligations, saved spacing position and active card identities. | Lookup work does not grow with unrelated catalog data. Schema 37 uses Queue-owned pending work and leases; the predecessor repeat deck is retired. Every opening still enters the one contextual builder. |
| Games status | The reader reports durable Games jobs without advancing them. | Primary view admission with one physical slot, one waiting delivery, zero SQLite lock wait, a 750 ms deadline and a two-million-step budget. Failure or browser cancellation has no durable effect. The browser drops obsolete reads by identity or visibility. The predecessor Study context reader is retired in schema 37. |
| Games job turns | The runner owns rotation at one provider window, PGN record, scanned game, or publication batch. Store owns the indexed ready order and commits progress and requeue together. | Only ready order selects the next job. Restart retains jobs, checkpoints, and ordering. Archive acceptance, scanning and tactic publication remain separate. Provider inventory is frozen for the job after discovery, and the account checkpoint advances on job completion. |

A full archive rescan captures the archive high-water mark on its first turn.
Newly archived games receive their own scans. An interrupted claim retains its
previous place until a completed turn returns it to the tail. A provider
inventory is discovered in its own turn. A schema-3 Chess.com job that had
already advanced its ordinal revisits all applicable windows because the old
inventory is unavailable. Canonical game acceptance deduplicates replay, and
the final rejected total keeps the greater of the previously recorded total
and the replay count. Staged and predecessor inline PGN retain their byte
boundary across restart. The worker stages surviving inline data before the
next record and commits the representation change with requeue.

## Schema-5 operation bounds

[Tempo #108](https://github.com/tempo-v2/tempo/pull/108) preserves the schema-4
Learning and Study operation rules. The schema-5 merge is serving on the managed Mac.

| Operation | Owner and permitted facts | Independence, limits and lifetime |
| --- | --- | --- |
| Games turns | Games runs one inventory, provider download, PGN record, scanned game, or publication turn under the same 60-second deadline. The writer uses two-second admission for recovery and claims. | A provider download retains the 32 MiB cap. A nonempty window is staged durably before record processing. Game acceptance or rejection is atomic with its byte offset and ready order. An unsupported game counts once at its physical boundary. The next claim records a failed turn atomically. Unclaimed work expires while a claimed write resolves its result. Restart and Retry reuse the retained file and checkpoint. |
| Repertoire picker | Openings owns the existing repertoire and practice-color identity and the durable display name initialized from the first authored line. | The editor reads 50 choices per indexed page with primary view admission, a 750 ms deadline and a two-million-step SQL limit. A selected choice survives refresh, and branching uses the saved opening's exact repertoire and practice color. Migration seeds the durable projection and an opening save applies its projection row in the same transaction. The projection write counts toward the online row limit. |

The schema-5 implementation retained its physical worker until local
filesystem calls returned, and its deadline only prevented subsequent work.
That historical behavior does not meet the current whole-operation and
shutdown bound: an individual call can remain blocked. Games staging and
retained upload recovery remain blocked on a bounded physical completion or
an approved retirement and preservation path. A successful claimed write is
interpreted by its durable result.

An unfinished predecessor PGN upload with a saved rejection may point
inside the rejected record. Schema 5 keeps its existing staged bytes,
cursor and counters, and marks it for one-record turns from the beginning.
Archive identity deduplicates previously accepted records. Once replay
finishes, the job stores the physical rejection count.

## Schema-6 Games admission and Study count bounds

[Tempo #109](https://github.com/tempo-v2/tempo/pull/109) ships these rules on
schema 6. The [assembly manifest](current-assembly.json) records the serving
artifacts and the retained schema-5 predecessor.

| Operation | Owner and permitted inputs | Effect, independence and lifetime |
| --- | --- | --- |
| Games commands | Games accepts provider and operation for an import or archive scan on `POST /api/games/jobs`. PGN intake accepts player name and PGN on `POST /api/games/uploads`. | The ordinary endpoint enforces 16 KiB before decoding. Only PGN intake uses the existing upload slots, deadline and 64 MiB decoded PGN limit. Rejected requests leave no job or staged upload. Existing durable jobs retain their original identity, file and checkpoint. |
| Games admission | Store checks the four-job capacity using active top-level imports and archive scans. Provider imports and archive scans reuse a matching active provider, operation and player at available capacity. | Capacity checks stop at four matches. The keyed duplicate lookup and capacity check use a partial index over active user-started jobs. Queued children and finished jobs do not add lookup work. Retry uses the same capacity rule and keeps the original job. |
| Games worker readiness, application and Store | The Games worker becomes available after opening its reader and recovering pending jobs. Only remote fetches prepare a provider client. Failure uses the remote retry path and leaves local work available. Its readiness ends when the worker stops. Games staging or Games thread startup failures leave archive reads, Study and health available. Book recovery starts independently. | Availability gates new imports, uploads, comparisons, and retries before durable admission. A matching accepted import or comparison remains recoverable while the worker is unavailable. Live capacity still applies with a ready worker. The explicit deferred qualification mode keeps its existing admission behavior. |
| Daily game sync, Games and Store | The Settings toggle enables incremental import for saved provider accounts. At 11:45 p.m. server-local time, the Games worker targets the upcoming Study day. On wake or startup it can catch up for the current day. Each saved account gets one admitted incremental job per target day. Reuse a matching queued incremental job with no fixed cutoff unless it already served an earlier target day. Defer while that account has an import with a fixed cutoff or a full import active, or while capacity is unavailable. | Read at most two accounts per minute and use the existing two-second background admission and four-job capacity. Accept the job and day receipt together. Restart, duplicates and a backward clock keep the prior receipt. Provider failures use existing job Retry and the next day uses the retained checkpoint. Manual imports remain available. Study builds at its normal time using published effects available at the cutoff and applies later effects through existing eligibility rules. Study never reads game-sync status or waits for it. |
| Study counts | Queue reports remaining daily introductions, due reviews and committed work using published daily membership, pause, hold and reservation facts. Captured and game puzzle backlogs have separate counts and a combined immediate total. A quota-exempt Game introduction adds no daily slot, including when an independent daily commitment exists for the same card. Store uses one read snapshot. Rank, exercise payloads and display changes have no effect on totals. | The optional read has one physical slot, two admitted deliveries, a 750 ms end-to-end deadline and a two-million SQLite VM step budget. Read at most 10,001 candidates per kind and eligibility class plus bounded committed work, with zero writes. The wire uses exact numbers through 10,000 and `{"at_least":n}` for a lower bound or cap. Missing or stale enabled lanes and a saturated scan make affected totals lower bounds. The UI keeps the last confirmed value for the same dataset and Study day with an updating label. Without a confirmed value it shows a positive lower bound or an unknown marker. A successful `null` means the current day has no row and clears the previous snapshot. The legacy `preparing` field remains an aggregate readiness hint. This read never gates issuing or accepting a review. |
| Opening corrections from games, Queue and Store | General Study counts each unfinished forward Game route goal once. A valid matching issued Game lease stays visible while Study works on it. For unissued work, check the current active terminal reply and any required unseen authored parents against the Study day, holds and opening pause. Introduced contextual replies are optional. A temporary yield or another lease changes order without removing the correction. Historical backfill and manually prioritized work keep their ordinary paths. Completion addresses the issued goal generation. | `GET /api/study/opening-corrections` returns dataset, Study day, and exact, limited, updating or unavailable state. The independent reader has one physical slot, two admitted deliveries, a 250 ms deadline, two million SQLite VM steps, and limits of 256 eligibility candidates plus one indexed goal row to detect overflow, 4,096 reply addresses and 1 MiB of witness data. It writes zero rows. A confirmed zero requires complete evidence. It reads zero order, exercise, Study attempt or Games data. A failed count leaves grading and Next available. |
| Prepare opening-correction route evidence, Queue and Catalog | Capture the unfinished goal’s exact route and reply epoch against the current Catalog authoring revision. Verify the authored prefix, its canonical moves and current learner reply addresses. Keep only the addresses, position availability and route verdict. | One separate Queue preparation lane checks up to 12 indexed goals and 1 MiB in a 500 ms turn. Capture has up to 450 ms, reserving the rest for idle-only writer admission and a transaction of up to 25 ms. Publication rechecks the authoring revision and goal state. An exact lead-in proof has a 50 ms slice and checks up to 16 indexed prefix pages. An unsettled goal leaves later goals available. Each Queue lane retains up to 32 addressed prefix cursors for the same authoring revision and retires idle cursors after ten minutes. Queue retries incomplete count evidence after traversing the active index and a 60-second interval. Reclaim finished rows in pages of 12 and use evidence only at its current authoring revision. Schema 91 creates an empty disposable projection and retains all existing work and receipts. |


Queue checks correction preparation after coalesced change hints from committed
writer turns. Queue owns the goal and authoring basis check. An unchanged
basis exits before route capture, and deferred proof and reclamation retain
the 60-second sweep.

## Schema-7 Game and Answer representations

This increment starts from the installed schema-6 Lean release. The
following rules apply to its replacements and to the predecessor state
they interpret.

| Operation and owner | Inputs and effect | Independence and lifetime |
| --- | --- | --- |
| Archive, Games | Normalize one finished orthodox mainline from manual PGN, Lichess or Chess.com. Compare normalized players, learner side, full starting position and moves. Compare UTC day, UTC time paired with UTC day, local date and non-placeholder round only when both records know the same fact. Numeric and named rounds are normalized at intake. Select the compatible row with most shared facts, then lowest rowid. Conflicting known occurrence facts create a distinct game. | Links and display text cannot choose the game. Missing facts can be filled without rekeying. A known result fills a historical unknown; contradictory known results reject the incoming record and advance its checkpoint. Keep historical IDs and unlabelled dates. Encode moves in a bounded versioned binary payload and use at most 16 indexed occurrence probes. |
| Detection, Games runner | Give each versioned detector the addressed game. Comparison also receives a coherent set of authored reply/version facts from Openings. Capture uses only the game. Commit a sealed result and its cursor before applying batches. | Apply at most 117 observations and 128 affected rows per write, including queue trigger writes. Retrying a sealed turn uses its exact facts. Failed work does not undo its sibling. Versioned findings coexist; Tactics retains its original game/ply publication identity. Replay and the Stats qualification consumer use the same Game reader. |
| Answer, Study | Translate predecessor wire into a dataset, attempt and explicit play or reveal. Study accepts the first valid action once and replays exact intent. Store records a typed accepted receipt with the original repeat disposition in the Learning transaction. | A display edit and Games failure have no effect. Legacy receipts retain their original interpretation. The browser journals each intent durably before sending, clears only matching resolution, and retries Next separately. Incomplete success replies retain the intent; Study performs no Games enrichment. Imported predecessor envelopes retain their original request. |
| File staging in schema 7, Games I/O owner | Reserve bounded capacity before staging; pass only an ID and memory-only lease to the writer. Reclaim after all leases finish and a fresh indexed durable-reference check succeeds. | The predecessor allowed two foreground staging slots and one worker slot, with four provisional/orphan file reservations and at most 256 MiB. The current SQLite budget is specified in Registered game-tactic detectors. |

## Schema-7 bounded browsing

The application admits each interactive read into its own bounded reader.
Games owns archive and replay, Openings and Tactics own their catalogues,
Settings owns saved preferences, and Study owns current-attempt projection.
The route, cursor or record identity determines which addressed facts the
reader loads. Reads make no durable changes. Archive display text cannot
influence identity, grading, selection, or durable jobs. The UI owns
cancellation, invalidation, and the current page or selection.

Primary views use the bounded interactive-read admission above. Browsing uses
zero SQLite lock wait, a 750 ms deadline through serialization, two million
cumulative SQLite steps, and a 2 MiB JSON response limit. Schema 37 removes the optional
Study context and opponent-move lookup readers.
Busy, expired, and budget
failures return the existing typed unavailable reply. A cancelled caller
does not free a running slot early. Archive pages keep 50 rows and opening
and tactic pages keep 100. Game projections cap player labels at 256
characters and dates at 64 characters, and omit source URLs over 2 KiB.
The original archive and its semantic identities remain intact.

A page refresh supersedes earlier list reads. Only the current selection
may apply a replay response. A failed read preserves the last successful
view and cannot undo a saved command. Existing response shapes and pending
schema-6 Answer envelopes remain compatible.

## Schema-8 archive rescan cursor

Games owns a frozen archive rescan. The parent captures one inclusive
archive ordinal cutoff for both detector jobs. Store seeks by ordinal
within that cutoff. Games visits one new game per turn and advances that
lane's checkpoint with the final durable apply. Games arriving after the
cutoff get their own scans and add no work to this lookup. Ordinal defines
traversal only. Game identity, detector versions and published tactic
identity retain their existing meanings.

Schema 8 versions the durable cursor with the existing offline database
fence. Migration leaves the archive and job rows intact. A resumed
game-ID cursor retains its cutoff and completed ID prefix while the
runner walks pages of at most 64 ordinals. A plain predecessor ID
without a cutoff freezes one before resuming. A page of completed games
only advances that lane and returns it to the ready queue. An existing
sealed game finishes with its saved file, detector version and offset
before its legacy checkpoint is converted. The 60-second turn, writer
admission and apply budgets continue to cover the resumed work.

## Generated tactic qualification

The lane, root-depth, and precedence rules below describe schema 91 and
earlier accepted material work. Schema 92 uses the shared admission and
qualification contract in the next section.

| Operation | Owner and permitted facts | Independence, limits and lifetime |
| --- | --- | --- |
| Qualify one suggested solution | Chess accepts the validated position, proposed legal roots and scores for all legal moves from a single depth-10 search. An alternative at most 30 CP worse, or preserving the same forced mate, makes the position ambiguous. The best move must be a detector candidate. | The outcome is independent of the motif and display data. Incomplete, terminal or inconsistent evidence cannot establish a verdict. The same rule can serve other generated tactics. |
| Qualify a missed same-piece capture | Chess receives the same legal position, detector candidates and complete depth-10 score frame, plus the actual game move. The same-piece rule below can return an ordered set of accepted captures for one lesson. | The answer set is product policy for missed-capture publication. It uses neither Study nor Queue state. The ordinary unique-solution rule still applies outside this exception. |
| Apply one game finding | Games supplies the original game occurrence and move. Tactics qualifies a finding and may publish one lesson that differs from the played move. The existing writer validates the exact dataset, detector finding and rule identity, then commits evidence and the catalog or queue change together. | Fresh material findings wait for evidence. The current claim precedence below controls changes to an occupied occurrence. Capture-owned cards keep eligibility until evaluated. Retirement excludes future issuance and repeats, while answer-set changes preserve identity and old issued answers. Accepted receipts are replayable. An exact re-delivery or archive rescan retains the committed verdict. |
| Supply analysis | A separately launched worker shares one admitted engine slot with a five-second search deadline per position. Tempo exposes a private owner-only Unix socket with 64 KiB messages and background writer admission. | The server never launches Stockfish. Worker loss does not block Games acceptance or Study. A transient failure requeues with backoff, and late results are checked against the addressed work token. |

### Registered game-tactic detectors

| Operation and owner | Inputs and effects | Lifetime and limits |
| --- | --- | --- |
| Admit and scan, Games Runner and Chess | New archive acceptance and a new explicit archive scan schedule capture, fork, mate, skewer, pin and discovery through one registry. Chess receives legal learner decisions for one addressed canonical mainline. Its output supplies versioned observation values. | The current descriptor selects the revision on acceptance. An explicit scan saves up to 16 detector and revision pairs, then installs those lanes under its first frozen cutoff. Apply and Retry use the saved revision, occurrence, seal and byte offset. The legacy v1 mate seal carries v1 capture evidence. Schema 90 adds job roles and storage and pins unexpanded accepted scans to their predecessor lane set. It creates no archive backfill. |
| Finish or retry one scan, Games Runner and Store | Apply a bounded batch and update the exact checkpoint in the same transaction. Release the producer after the addressed game and physical reclamation, then rotate the job through admission. A failed unsealed turn relinquishes its capacity after reclaim. A complete failed seal parks at its original address. | One active detector produces up to 32 MiB in a 60-second turn over at most 1,024 plies. Apply up to 40 material or four mate observations within 128 affected rows including triggers. Park at most one 32 MiB seal per family and six seals in total. Each parked seal affects admission for its own family. Retry consumes that exact seal, and physical reclaim releases its charge. |
| Qualify and publish a new material motif, Chess and Tactics | A pin, skewer, discovered attack or discovered check needs a legal connected payoff against every defense within the bounded material proof. A later motif conversion must itself pay for the material lost after the root. A root capture that exploits a pin or revealed check must improve the guaranteed gain by denying the claimed recapture. Use the existing complete root frame and closer-capture comparison. | An already-played move, ambiguity or failed payoff retains the finding. Incomplete evidence retries. Proven misses share one card per game and ply. Short mates, hanging pieces and forks keep precedence over the new motifs. Resolve competing new motifs by shortest proved route, UCI order and the preference for identical routes of skewer, pin, discovered check, then discovered attack. |
| Issue and disclose, Study and Catalog | Study uses the existing game-tactic backlog and issued exercise version. After a settled result the optional game comparison reader supplies saved moves, scores and related glyphs for the issued root. Archived target and arrow fields have no authority over comparison publication, rebinding or delivery. Keep the existing archive intact. | Revisions preserve issued versions, grades and receipts. The [Queue game puzzle date policy](lean-daily-queue.md#game-puzzle-played-date-window) governs future eligibility. Detector, engine and feedback availability have no influence on Study acceptance or selection. |
| Explain a disclosed tactical miss, Study and Tactics presentation | A visible correction after an accepted miss or Reveal can request a lesson for an issued single answer or full line, including games, packs and captures. The optional reader validates the dataset, surface, activity and missed ply, then obtains the accepted decision and its immutable correction from the owning stores. Chess verifies the missed position, issued branch suffix and optional trial. Presentation draws clues beside the green correction and explains the move, contrasting a trial only with verified evidence. | One snapshot with up to six addressed selects for the correction and no writes. For a retained Tactics play, capture current blind Study positions in that snapshot. Release the snapshot before proof. Within the same deadline, withhold a lesson if its demonstrated moves, exchange sequences, trial, defense or displayed king replies disclose a move from a blind position. Restore access after settlement. Visible Practice lessons clear clues on Study invalidation or hiding and reauthorize independently of the play on return, on Study changes and five seconds after each completed read. One admitted delivery per reader, no queue, 250 ms total, at most 50,000 proof visits, 12 demonstrated plies and 16 KiB of output. Bind every frame to the displayed position and ply. Blind, unsupported, stale and failed reads supply no lesson. Neither explanation nor game comparison can gate grading, correction, replay, continuation or recovery. |

Archive and saved comparison computation share a 100 ms cooldown between
eligible turns. Other Games jobs can claim during the cooldown. Archive
intake, report staging, seal, and publication use idle-only writer admission
with at most 15 ms to claim and 10 ms of pre-commit transaction work. Apply
at most four detector observations or comparison decisions per paced turn
within the existing affected-row and output limits. Expiry before commit
leaves the last accepted checkpoint available for retry. A started commit
settles before the writer accepts the next proposal. Explicit comparison
acceptance and receipt recovery keep the same durable job identity.

### Fixed game-tactic discovery scope

Automated game-tactic discovery and qualification cover games whose canonical
archived source day is on or after 2026-09-01, inclusive. Games supplies that
addressed date fact, using its existing normalized occurrence chronology. The
Runner applies Tactics’ eligibility decision to detector admission, archive traversal, retries
and resumed work. Unknown dates cannot establish eligibility. Game acceptance,
archive replay, repertoire comparison, explicit interactive analysis, and Study
of published exercises retain their existing operation contracts.

Tactics owns automation eligibility for discovery and unfinished qualification. Before offering a new engine or detector turn, the owning
indexed work queue excludes out-of-scope occurrences regardless of their origin,
revision, cursor, retry date or publication phase. Accepted verdicts,
publications, issued content, Learning and replay receipts survive the
cutover. Schema 114 changes retention of material search inputs as below. A scope exclusion is distinct from a negative
finding or completed analysis. Preserve an excluded game's complete retained
seal as addressed archived observations while advancing its exact checkpoint.
This settlement has zero destination publication, withdrawal or new search
effects. A previously accepted command replays its receipt; a late unaccepted
delivery is fenced at its addressed work identity. No scan is required to
apply the cutoff during migration. An accepted chronology enrichment updates
scope and its revision. Bounded repair of an affected game's indexed work
may leave that lane preparing when its head is stale. Independent clean
heads remain available.

Activity reports only eligible remaining automated qualification work through
the existing bounded read and census operations. It has no admission authority.
The existing indexed head bounds and physical slot/deadline limits apply, and
unrelated archive size or out-of-scope pending work cannot extend a search
offer. Cutover preserves the previous dataset and verifies the eligible and
excluded counts independently before and after migration.

### Permanent material retirement and storage (schema 114)

At game acceptance, composition supplies the canonical Games source day to
Tactics in the same transaction. Tactics alone maintains current exclusions,
permanent material retirement, the revision and qualification repair needs.
Runner maps the detector to the eligibility decision and owns only its job
checkpoints and assignment repair. No qualification operation reads Runner
repair progress. Schema 114 seeds qualification_repair from each outstanding
predecessor repair, preserving its target, completion flags and reuse cursor.
Subsequent chronology changes reset the affected repair addresses atomically.
Bound each repair page to 24 addressed rows and roll back on failure.

Within the dataset, Tactics permanently retires shared material and independent
pin, skewer and discovery work for each game excluded at migration or on
subsequent import or chronology change. This includes unknown dates. Neither a
later corrected date, another scan, a new detector revision nor collection
reuse can reopen those lanes. Other detectors still use current chronology.
Tactics fences late deliveries and reclaims retired unfinished rows through
bounded repair. Preserve a compact retired receipt for any excluded unfinished
shared work with a positive cursor, exchange step, generation or previous
generation receipt. Keep every previous generation cursor unchanged.
Preserve accepted outcomes including mate facts, versioned
addresses and replay cursors. Never reuse a retired work id.

Store one copy of each candidate input. Eligible unfinished turns retain their
scores and checkpoints. Terminal settlement releases transient search payloads
while preserving outstanding accepted reuse until it resolves. Published
exercises, reviews, move feedback and Study effects retain their own lifetimes.
No interactive operation reads an offline archive.

Managed upgrade from schema 113 requires a consistent predecessor snapshot.
Before the stopped migration the installer compresses the full SQLite backup
and verifies a private restored copy against its digest, identity and counts.
The archive and restoration manifest stay alongside the stopped backup. Qualify
the same path on a disposable snapshot, compare every survivor and unchanged
table, check the old work-id high watermarks and measure table and index bytes.
Require at least 70% combined savings independently on the rehearsal and
stopped snapshots. Check the stopped result before candidate activation. A failure
before activation uses managed recovery. A failed survivor comparison blocks
activation. With a verified preactivation journal, matching registered file,
dataset and Study identity, archive the failed image and restore the independently
sealed predecessor. Compare the restored database to the backup before boot.
Once the candidate may have accepted writes, preserve it and the backup for
explicit recovery.

### Schema 92 shared material qualification and missed review

| Operation and owner | Permitted inputs and effects | Bounds and lifetime |
| --- | --- | --- |
| Admit material scan, Games Runner and Chess | New game acceptance and explicit archive scan admit one shared material detector beside the existing short-mate and repertoire lanes. Chess receives the archived learner decision and returns legal roots, safe captures, forks, pins, skewers and discovered attacks or checks. | The scan retains one addressed game, 1,024 plies, 60 seconds and 32 MiB per detector turn. Ordinary apply retains the 40-finding and 128-row bounds. Paced archive apply uses the smaller limit above. Schema 92 queues no archive scan and preserves earlier accepted lane plans and seals. |
| Score one root, Stockfish companion and Tactics | Offer the exact dataset, game, ply, detector revision, legal root, score cursor and engine generation. Accept only a complete exact depth-14 restricted-root result. Each root starts with fresh search state and the same engine configuration. Use every legal root and compare from the learner's perspective. | One physical engine slot, up to five seconds per root, 64 KiB per private frame and two seconds per server delivery. The shared lane examines at most six indexed ready heads. One accepted root advances one durable cursor. Engine changes fence a new generation. Replay has no new effects and incomplete evidence cannot publish. Unfinished Games review and subsequent Study work alternate preference after an addressed state change or a retry that postpones ready work. Within each phase, after eight accepted fresh turns, ready archive work gets preference until an accepted archive turn resets that phase's counter. A retry that postpones ready work gives the opposite origin the next preference within that phase when eligible. An exact accepted Submit replay spends no turn. A repeated Retry within the postponed interval leaves preference unchanged. Started Games qualification keeps priority over untouched positions within the same origin. |
| Select the miss, Chess and Tactics | Preserve proved shortest-mate precedence. A winning Stockfish mate score also suppresses material qualification. If the played move is within 30 CP of best, no material miss qualifies. Of proved tactics within 30 CP inclusive of best, prefer a safe immediate capture, then fewest plies needed against any legal defense, then score and canonical move order. A causal pin or discovery can explain the safety of a root capture. | One addressed legal position and complete aggregate frame. No provider, archive traversal, Queue, Study or Learning read. Save at most one missed-tactic projection per game and ply. Retain existing fork and better-capture review facts through the same addressed result. |
| Publish eligible Study content, Tactics and Catalog | Use the accepted root evidence and the existing unique-answer and decisive same-piece capture rules. Prove any required fork continuation separately. Preserve issued versions, accepted grades, holds and receipts. | Accepted review and follow-up scores commit independently of Queue pacing. Study publication or retirement uses the existing writer and 128-row limit. Late predecessor verdicts settle their own receipts without changing a newer owned result. Queue applies its [game puzzle date policy](lean-daily-queue.md#game-puzzle-played-date-window). |
| Browse missed tactics, Games | Read dataset, saved game headers and confirmed missed-tactic display facts. Selecting a row opens the exact game before the missed move and replays the saved continuation. | One physical optional reader and 25 rows per page, with the existing 250 ms, two-million-step and 2 MiB budgets. The visible page refreshes every five seconds and cancels obsolete requests. Games browse performs zero writes and reads no score work, Queue, Study or Learning state. Application delivery follows tactical report authorization. |
| Recover retained missed mates, Games Runner and Chess | Schema 94 freezes the greatest saved published or duplicate occurrence in a dedicated admission record. After startup the Runner atomically converts that record into one resumable repair when the optional writer is available. The Runner reads up to four indexed occurrences through the frozen key, addresses each learner move, and asks Chess to verify legality, the saved position and shortest mate. | The stopped migration preserves every existing job and its ready order. Admission waits independently of readiness, remains pending on an unavailable writer and can replay without duplicating work. Each subsequent turn uses the existing 60-second deadline and at most four 1,024-ply mainlines. The optional writer commits the Games review projection and exact checkpoint together. A replay adds zero projections. A failed proof leaves the last accepted checkpoint and surfaces as failed. No engine, Catalog, Queue, Study or Learning access. New mate acceptance publishes its own projection, including occurrences behind the cursor. |
| Read tactic scan status, Games Runner and qualification owner | `GET /api/games/tactic-scan-status` takes dataset. One snapshot reads a repair receipt or pending admission, the mate and material lane status and admitted revisions for the latest explicit scan, and two indexed existence probes for unfinished Games verdicts. The latter cover the current dataset. | Separate one-slot optional reader with the existing 250 ms, two-million-step and 2 MiB limits. Zero writes. Poll on the visible Missed tactics view every five seconds and cancel obsolete delivery. An unavailable status leaves the results list independent. An older revision cannot report a current completed candidate scan. |

### Schema 96 playable game puzzle collection

| Operation and owner | Authority and addressed effects | Bounds and recovery |
| --- | --- | --- |
| Fill the collection, Games Runner, Chess and Tactics Catalog | The stopped migration adds collection state and freezes the greatest archive ordinal. It leaves predecessor jobs, roots, issued versions and Learning intact. After readiness the Runner admits a mate and a material collection-only lane. Two independently paced collection lanes take successive ordinal windows for games above the frozen cutoff. Schema 96 keeps ordinary detector acceptance and review independent of its optional collection lanes. Schema 98 uses the shared verified exercise publication for new qualified results. The game occurrence and archived local game day identify the source. Chess exact mate proof owns all shortest roots. Material qualification reuses an exact active recipe or a compatible complete shared depth-14 root frame. Otherwise the existing worker qualifies one legal root at a time and proves the payoff. The actual played move determines Found only when it is an accepted root. The existing clear-margin and decisive same-piece rules exclude ungradable ambiguity. | Reuse the existing sealed per-game detector turns and 60-second, 32 MiB and 1,024-ply bounds. At most four observations per archive apply and 128 trigger-inclusive affected rows. One engine slot, five seconds per restricted root, 64 KiB frames and existing writer pacing. Accepted roots, sealed offsets and publication use the exact persisted work identity. Duplicate delivery creates no new effects. Schema 96 limits collection writes to its catalog, immutable full-line content and addressed qualification state. Later schemas add the addressed publication effects specified below. An independently committed, paced collection intake turn reads up to four addressed shared qualification receipts. Its failure leaves archive scan admission and checkpoint advancement independent. Incomplete evidence leaves the intake pending and never holds the ordinary verdict or the engine slot. |
| Read collection, Tactics Catalog | Dataset, optional motif, piece and inclusive date filters and an exclusive query-bound game-day/occurrence cursor use dedicated indexes, newest dated games first. Return up to 25 rows and read at most one additional row to determine whether another page exists. Return the playable version, classification and source address. The metadata carries no answer route. | One optional reader under the existing 250 ms, two-million-step and 2 MiB budgets. Zero writes. Only the visible collection polls the first page. Obsolete reads cancel. The saved list remains independent of scan progress, engine readiness, source archive reads and scheduling. |
| Play a game puzzle, Tactics and full-line attempt store | Dataset, opaque puzzle, selected version and immutable request identify Start. Issue practice against the published version and use the common Tactics Move, Reveal and Resume contract. The browser retains exact source-scoped pending intent. Reuse issued branches, move acceptance and terminal disclosure. Show game provenance and source replay after settlement. | Start reads one current publication and exact receipt. Move and reveal use the addressed issued version and receipt. Exact retry may settle a previously accepted version. Start, partial moves, and exact replay create no new Learning grade or Queue work. Schemas 96–98 accepted ungraded terminal results. Schema 99 uses the terminal settlement contract below. Scheduled Study continues through its separate view and contract. |
| Control archive qualification, Games Runner | A dataset and observed control revision address the archive pause or resume transition. Revision conflicts fence late requests. A successful control command returns its committed revision and pause state. Status composes the Runner’s admitted lane receipts with a bounded remaining-work fact supplied by Tactics in one read snapshot. The browser refreshes status after accepting a command receipt. | Pause prevents admission of new collection-only archive turns. An already admitted game drains before releasing staging, including a lease acquired before sealing. Status reports pausing until that lease drains. An in-flight engine result may commit its addressed score. Restart and resume use the same cutoff, jobs and score cursor. A failed collection seal releases physical capacity through bounded reclamation and resumes from the completed-game cursor, regenerating the unfinished game without duplicating published effects. Recent-lane recovery retries its exact checkpoint without changing archive pause. If pause control is unavailable, the Runner closes new archive admissions and still drains a collection job holding the addressed staging slot supplied by the Payload Store. Ordinary Games jobs and fresh qualification remain separately admissible. Status performs no writes. An unavailable status projection does not affect control acceptance or exact recovery. |

### Schema 98 shared verified exercises

The verified Catalog exercise supplies the answer version for Tactics, Study,
and Games review. Catalog may link several archived occurrences to an exact
shared exercise, including repeated shortest mates. Each occurrence retains
its own game, ply and day. Games owns the original move outcome. A shared exercise uses
one Study card. Stopped reconciliation preserves the accepted source facts,
issued content and command history. The active binding supplies the current
exercise version.

### Missed-only training membership (schema 113)

A played accepted first move excludes automatic training. Every other
qualified material miss and the earliest verified missed mate per game
can contribute a source. The same rule covers retained, reused and fresh
observations. An earlier delayed miss replaces at most one winner atomically.
Use one indexed earlier-miss probe and one newest-source seek per affected
exercise. Preserve Games findings when withdrawing only practice links.
Manual captures remain independent. A surviving exact occurrence keeps its
card. A later qualifying miss can restore the same card and Learning, subject
to individual holds. Browse returns eligible occurrences without outcome
metadata. Reject obsolete cursors with stale_puzzle_cursor and reload page one.

The stopped migration archives exclusions in batches of 250 and rechecks
the two bulk receipt ledgers by exact command commitment. Release only
verified, unambiguous bulk holds. Keep individual holds, accepted effects
and issued boards. Resume from the committed cursor before serving.

### Schema 99 game puzzle Study scheduling

| Operation and owner | Authority and addressed effects | Bounds and recovery |
| --- | --- | --- |
| Prepare game puzzle introductions, Catalog and Queue | Catalog enrolls the current verified exercise using its opaque puzzle key, immutable version, and current occurrence facts. When several occurrences teach the same exercise, use one card and the newest current occurrence day for automatic eligibility. This includes its canonical publication and at most one verified legacy alias from the card’s original game and ply. Reuse the exact Catalog binding when it exists. Newly registered collection cards have a neutral Study title, including on the Marked cards surface. The collection displays its motif after settlement. Queue prepares eligible unfamiliar games behind regular work and captured tactics using the last 90 local Study days. Scheduled collection cards remain eligible for due review regardless of the game date. | Catalog accepts a bounded intake marker alongside publication. An accepted date correction checks an existing exact enrollment or shared Catalog binding and the indexed latest date for that version before publishing one Queue date in the same transaction, including when the same publication also revises the binding. A retained scheduled card can receive the corrected date before optional enrollment. Changes to a shared occurrence preserve other current occurrences and their accepted work. A canonical publication and its exact legacy alias can each retain an existing enrollment when the other is withdrawn. The final withdrawal or binding replacement fences the old immediate work. A separate optional writer turn advances at most four retained collection records and enrolls at most four addressed publications. A failed turn preserves its cursor. A single index seek resumes after the saved key, including at the end of a busy game day. No Games history, detector, or engine access. |
| Settle a game puzzle, Tactics, Learning and Queue | The issued play stores its source binding. Chess scores the issued version. Only an accepted practice miss or reveal resolves the binding. If it is present, the composition validates the current publication and accepts at most one Tactics grade per shared Study card per local Study day. Correct practice leaves Learning, enrollment and Queue untouched. A miss or reveal can request immediate review even after the daily grade was accepted. Permanent removal allows the Tactics board and receipt to settle without any Study grading or eligibility effect. When identifying a retained card requires provisional enrollment, roll back that addressed enrollment before committing the board receipt. Bury delays the review until its hold expires. Queue prioritizes that addressed obligation after any active exercise and before regular or spaced work. | The exact move receipt stays with the Tactics play. Tactics records the first daily grade for the accepted card against that play and passes an opaque completion identity to Queue for an immediate obligation. When an exact legacy alias gains a canonical publication, the stable card carries its daily grade and addressed work. These effects and Learning commit in one transaction. A Tactics play creates zero Study attempts or Study disclosure authority. Re-delivery has zero new effects. A newer miss carries a new completion identity and survives finishing older issued work. Missing prepared order yields normal background preparation and does not prevent acceptance. Unavailable or superseded publications settle their issued board without awarding a different exercise credit. Catalog withdrawal or version replacement fences unissued work and the earlier immediate obligation. When a reused legacy binding changes independently, remove the collection-only exemption and immediate review for that binding while preserving the independent card's schedule. Rebuilding the Queue projection verifies the exact binding before restoring the exemption. If a revised canonical binding has no current occurrence, its addressed recovery slot can re-evaluate the surviving exact legacy alias after the intake cursor has passed. An intervening withdrawal preserves that recovery marker while the exact alias survives. Queue carries the immediate obligation through issuance and an ungraded close. An explicit hold delays eligibility. The surviving obligation regains immediate priority when eligible. A superseded binding removes that obligation whether it is pending or issued, while the issued board remains available to settle its receipt. Completed or active boards retain their issued solution. An active Study exercise can save its original completion after replacement, with scheduling credit reserved for the current available binding. An accepted current republication can restore an availability hold set by the collection during settlement before its optional intake turn. No grade on Start or partial moves. |
| Preserve existing plays, Store | The stopped additive migration carries game Study intent for unfinished game launches. Earlier accepted results, histories, and Learning remain authoritative. | Scope the one-time purpose conversion to saved collection launches. Other tables are introduced empty, beside the bounded introduction cursor. Completed predecessor receipts keep their existing result shape on replay. |

The stopped schema 99 migration projects the saved occurrence address, verified
exercise version and archived day under a 60-second transaction budget.
Catalog maintains one addressed projection row when it adds, updates or
withdraws an occurrence. Enrollment and corrected dates use those indexed
facts. A mate verdict can withdraw its obsolete material occurrence and
commit the addressed eligibility change without rereading the practice
collection. Its acceptance remains independent of background intake, raw
game history and Study attempt state.

After a retained automatic mate batch commits nonempty work, the Runner waits
500 ms before admitting another retained mate turn. The optional writer
retains foreground priority and sealed checkpoint recovery. A pending Study
order does not block Games review. The cooldown uses elapsed time and reads
no Queue state.

The stopped upgrade preserves depth-10 feedback keys and adds support for
depth-14 feedback. It preserves the schema-91 opening-correction projection.
Neither upgrade nor review launches an engine. Stockfish remains outside the
server.

Previously sealed repertoire comparisons apply their saved version and offset.
Revision 1 records its original mismatch facts. Revision 2 also applies the
addressed Drill prefix counts and records the true completed report version.
A completed report is current only when its version and authored basis match
the current comparator and repertoire. Stopped schema-0 and schema-1
migration restores unfinished imported games using the historical `scan_new`
job fields, then migrates those persisted jobs to the current Runner before
serving.

An absolute pin must deny an otherwise possible escape by the front piece.
For a relative pin or skewer, a legal escape by the front piece must expose
a proved rear capture. Both still require a material payoff against every
legal defense. A discovered check can support the moved piece's threat when
it prevents a legal defense, including interposition on the threatened ray.

Catalog decides the addressed publication effect inside the writer
transaction. A new or revised lesson uses the existing Queue offer interval.
An accepted verdict that only saves evidence commits while Queue is preparing,
including proof that ranks equally or lower than the current lesson.

Schema 90 retains the 256 MiB active SQLite payload pool. Manual intake
uses up to three slots and 191 MiB, including existing predecessor debt.
Provider and detector staging each use one 32 MiB slot. Four comparison
slots use 256 KiB each. Complete failed detector seals can occupy a
separate recovery charge of up to 192 MiB. The combined allowance for
new admissions is 448 MiB. Stop and migration preserve any already
accepted predecessor payloads under their existing recovery rules.

### Fork detection and retained capture positions

Games supplies one canonical mainline and learner side per turn. Chess uses
the existing tactics scan to find direct forks on learner turns, processing
knights, rooks, pawns, bishops, queens and kings in that order. A legal
move by the forking piece must create a double threat that guarantees a
profitable immediate capture against each legal reply. A direct check can
supply one threat. Promotions use the resulting piece. Tactics owns verdicts
and publication. The accepted Answer receipt supplies the piece category only after acceptance.

The existing runner assigns separate capture and fork scan jobs through
one detector interface. Each keeps its own version and checkpoint, and
existing capture work continues with its original identity. A new archive
scan reuses the frozen ordinal cutoff, and imports enqueue both scans.
Retain the 60-second turn, 32 MiB output, 40-finding batch, and 128
trigger-inclusive write limits. Each qualification request compares at most one indexed head from each
eligible fresh or retained work lane. The existing worker limits apply.
Status reads retained counters without advancing jobs.

The stopped schema 47 migration reconstructs missing capture FENs from
archived mainlines, verifies the original position and played move, and
stores them at the exact finding address in a Games-owned archive table.
Predecessor finding rows retain their original values.
Live qualification work discovery uses the finding and dataset identity.
Only capture-owned cards can be retired or narrowed by capture qualification.
The migration preserves retained verdicts, issued answers, and receipts.

### Retained results and puzzle previews

Application delivery checks the issued blind positions against the actual
pre-move positions of the following retained results. Never treat an earlier
assessment or a successful command replay as permission to reveal a later
exercise. Use the same read snapshot for facts and permission. Recheck
accepted command projections after commit. Fail closed if required facts
are unavailable. Do not change a receipt, practice effect or Learning grade.

* For pasted games preserve the raw played moves, command identity, expiry
  and state. Withhold the report boundary and records together if the
  compared book prefix, departure or an evaluated turn overlaps. The preview
  returns unavailable for protected book advice. Check at most 1,024 plies.
  For accepted commands use a separate optional read within the original
  five seconds, at most 750 ms and two million SQLite steps. The withheld
  acknowledgment remains usable if this read fails.
* Personal puzzle pages return at most 100 indexed active puzzles, or one
  selected personal puzzle. Resolve each published route once, at most
  1,024 plies apiece, checking cancellation per row and ply. Return just
  the ID, withheld flag and opaque disclosure basis for an overlapping
  item. Keep unaffected previews and pagination. Clear stale list and
  detail on hide or Study invalidation and recheck while visible. An empty
  appended puzzle page ends pagination without changing the disclosure basis
  of earlier rows. A visible poll compares against the basis of those rows.
* Historical feedback uses one settled root. A demonstration uses one
  selected version and at most 12 proof plies. Practice resume and visible refresh check the
  emitted prefix or terminal solution, at most 1,024 plies. Keep the one
  reader per operation, two million steps, 2 MiB, 250 ms for feedback and
  demonstration and 750 ms for play reads. Temporarily refuse overlapping
  historical detail reads with opening_answer_withheld. Fresh Study
  grading never depends on these projections.
* For an authenticated Study replay or committed Practice Start, a blocked
  or failed detail read returns HTTP 200 with only dataset, accepted=true,
  code (opening_answer_withheld or view_unavailable) and the exact address.
  Answer uses attempt, puzzle move uses play and step, both corrections use
  activity and step, and pack and game Start use request and play. Keep
  the original command and receipt identities. Resolve only a matching
  command. Recover Study through Current and Practice through the accepted
  play. Receipt recovery must not submit a new grade or create a new play.
  A malformed acknowledgement or transport failure leaves intent unresolved.
* Practice Moves and Corrections still commit. When the detail is held,
  acknowledge only the exact dataset, play or activity, step, acceptance
  and reason. Recover the view separately without issuing another grade.
  Reauthorize visible results and proofs after invalidation or return.
  Capture permission at the beginning of a Start, resume, Move or
  correction delivery. A disclosure hint or visibility change through
  first presentation retires it. An old reply can settle the matching
  receipt. Recheck the addressed play before exposing its answer,
  correction guide, annotations, demonstration or automatic continuation.
  The mounted play, game-puzzle restore and pack restore share one browser
  slot for addressed play reads, including manual retries. Hold the slot
  through fetch and decoding even across remounts. Keep journal delivery
  independent. A page cannot reuse the preceding view's permission.
  Do not treat a temporary detail refusal as a rejected durable effect.

* Reauthorize opening receipts, including archived replies, on a separate
  250 ms reader after releasing the writer. Check the retained guide,
  feedback, learner move and opponent playback using issued facts only.
  Authenticate the submitted opening action on the writer. Read and encode
  the retained reply on its reader, limiting each stored action and reply
  to 32 KiB before parsing. Bound feedback to two moves and resolve at most
  one preceding issued step per feedback move or arrival. If blocked or unavailable, return only acceptance,
  dataset, run, revision and reason. Do not replay the effects.
  A matching acceptance without a view settles the exact submitted command.
  For Leave, commit the usual handoff once. Recovery checks the stored action
  and current identities without decoding a retained board. Retry only Next
  after acknowledged Leave. A mismatch cannot settle the saved intent.
* Capture GET and both submission paths retain the request and puzzle ID
  even when the route is withheld. Confirm Capture against command and
  card ID, checking the submitted fingerprint on redelivery. Confirm Start
  against the original request, puzzle, practice intent, revision and play,
  including game Drill intent. A pre-13 Start with an unknown revision cannot
  authenticate a modern command. Return submission conflict, keep the saved
  play independently resumable and never substitute a current pack revision.
  Authenticate Move and Correction by their
  exact surface, activity, step and submitted action. Verify Answer against
  its saved submission and accepted result. Refuse a mismatch. Read archived
  move details, boards, corrections and retained replies only on the
  addressed reader after authentication. Limit stored Move, Correction
  and Capture detail to 2 MiB each before parsing. A malformed optional
  detail returns only the matching confirmation. Keep the original stored
  bytes and perform no new writes. Recheck the dataset and the immutable
  puzzle route on a separate personal puzzle reader within the original
  deadline. Keep stored replies intact. Historical tactic delivery and
  Practice command projections use a separate 250 ms reader after writer
  release. Each lane admits one physical read at a time, with two million
  SQLite steps and a 2 MiB response cap. Check cancellation per disclosed
  ply and encode retained projections within reader admission. A standalone
  correction authorizes only its one or two playback moves and the next
  guide if present. Unshown later moves do not block its delivery.
  No historical report authorization runs on the writer.
* Keep pasted review replay, position checks and JSON encoding in the
  admitted physical projection. If that projection cannot finish, return
  the bounded accepted identity independently of the optional report.

### Authorize tactical report details during Study

Application composition owns delivery of Better Captures, Forks, Missed
Tactics and Tactical Opportunities. Use one read snapshot for the addressed
Games report and, for nonempty recommendations, Study's issued blind
positions. With protected positions present, Games supplies the legal board
context from each distinct addressed canonical mainline once (at most 25
games per page or one game for up to 512 better captures). Use at most 1,024
plies per game and check before each recommended move, including all moves
in a missed-tactic continuation of at most 12 plies. Check cancellation per
game, row and ply within the existing reader, SQL, reply and time budgets.
No PGN, engine, provider, writes or grading. If any emitted recommendation
overlaps, return HTTP 409 opening_answer_withheld for that report page.
Unusable required context makes only the optional detail unavailable.
Earlier played moves, unrelated results, aggregate charts and plain replay
remain independent. Empty pages need no Study facts and without protected
positions no archive decoding is needed.

Analysis of a suggested tactical alternative stays within its live report
authorization. Games cannot pass such a branch or a nested comparison to
Library as an ordinary game draft. Analysis of recorded play keeps its
repertoire actions independently. New ordinary game drafts explicitly
declare a null analysisRef. A predecessor game draft with no such
declaration might include a suggestion. Use the existing conservative
draft check until no blind decision remains. Preserve its addressed
draft and any exact pending Save, including retry while concealed.

Bind visible lists, selected examples and hypothetical variations to the
dataset and exact report query. Clear stale display on Study invalidation,
hide or refusal, cancel obsolete reads, and revalidate visible reports on
return and during polling. Reacquire permission after settlement. Retain
the recorded game and its independent replay controls.

### Qualified fork review and better captures

Games Forks lists and counts only detector roots with the qualification
owner's committed verified move. A fork can qualify when another legal move
takes free material if the fork is the unique best under the all-move rule.
A verified fork already played appears in Games without creating an exercise.
Piece, import source, website, learner rating and time class remain review
filters. The read uses one snapshot and admits one physical read at a time,
with a 250 ms deadline, 2 million SQLite steps, a 2 MiB reply and 25 rows per
page. Exact totals can return view unavailable within those limits.

For a fork finding whose unique best legal move lies outside the proposed
forks, Tactics may publish a review fact when Chess identifies the best move
as a capture and it differs from the played move. The existing writer commits
that fact with the verdict at the exact game and ply. The accepted fact has
its own lifetime and has no Study effect. The stopped schema 51 migration
derives the same facts from completed retained evidence with the live
position and played-move validation. Invalid
evidence contributes no fact. Migration preserves all predecessor rows and
pending work. No additional engine search is required for the migration.

Games reads the explicit facts for one dataset and one archived game, in ply
order, up to 512 learner turns under an independent single-reader lane and the
same deadline, SQL and reply limits. The Games fact lookup has no writes, analysis calls,
mainline decoding or Study reads. Application delivery follows the tactical
report authorization above. The Better captures section reads only while
open and visible and refreshes every five seconds. The client matches the
application context, replay snapshot and result dataset, discarding obsolete
deliveries. A hypothetical branch suppresses archived-position feedback and
authoring until the recorded line is restored. Ordinary replay remains
available independently of the optional read.

## Schema-15 worker and coverage reads

The Store projects the seven exact tactic worker counters from durable
qualification changes. Migration seeds the projection while the service
is stopped. The status client uses a separate owner-only socket and one
250 ms request budget. Work delivery has its own socket and keeps the
existing writer admission and exact verdict replay. Detector batches
accept at most 40 findings and at most 128 affected rows with triggers.

The Coverage owner publishes indexed chunks of 30 gaps with the saved
forecast, keeping its identity, order, model and command receipts.
Pagination reads at most two chunks and no Learning. Personally studied
coverage reads the compact dependencies and current Learning in a separate
bounded snapshot. Only accepted reviews on saved paths affect that score.
Predecessor combined reads compose the same projections. Apply retains
its original model and revision fence. No Study write depends on these
coverage projections.

## Schema-16 tactic submissions and coverage model identity

A worker that has engine evidence retains the exact Submit message in
memory in drain and watch. A known verdict confirms the stored outcome.
An explicit stale-work reply releases the obsolete token. Explicit invalid
evidence uses the existing addressed retry. Busy admission, busy or locked
storage, a lost reply and an unrecognized acknowledgement keep the same
submission pending. Replaying a committed token returns its verdict without
another catalog or counter effect. Restart without a committed verdict can
reanalyze an eligible finding.

Each tactic-worker Submit or Retry has a two-second service deadline from
socket admission through response delivery. The qualification store uses the
existing background writer with zero SQLite lock wait. It checks the deadline
during SQL work and before commit. Locked or expired unaccepted work has no
durable effects. The writer retains its slot through transaction completion and
restores its ordinary connection policy. A commit that started in time resolves
normally. A lost verdict acknowledgement replays from the original work token.

Coverage persists the saved forecast model identity. The report read and
an unapplied rank change both compare that identity with the current model.
A saved Apply receipt continues to replay. Migration derives identities
from retained forecasts. Human-readable labels and inherited header flags
cannot affect model eligibility.

## Coverage scan lifetime and bounded Apply

A scan belongs to the Gaps request until publication. Leaving Gaps or losing
the request cancels uncommitted computation. A saved opening and a report
already committed retain their own identities. Coverage admits one physical
scan with a 300-second budget from admission through publication and 32 MiB
each for model input and output. On cancellation, expiry, failure, or service
shutdown the owner terminates and reaps its child before releasing admission.
A fresh cached report reuses its current dataset, repertoire revision, model
and normalized scan identity. A stale scan cannot publish.

Apply owns one atomic order change for the exact saved forecast, guarded by
saved model, repertoire revision and active rank bank. Only reached card IDs,
their existing effective slots, forecast probabilities, and the indexed
global maximum effective opening rank determine new placements. Ties retain
the existing slot order and deterministic card-ID order. Both ranked and
unranked reached cards keep the predecessor interpretation. Prior bank
differences are reconciled before staging any new placements, including after
interruption. Store writes at most 128 rows per turn and activates with the
command receipt. Replaying an accepted command uses the retained receipt.
Unrelated openings, display details, and tactics add no scan to rank preparation.

### Gaps command recovery

One confirmed Gaps reply replacement saves the replacement, its incoming PGN
variations and its receipt in one transaction. Openings owns the 256 affected-row
limit for this command, including retired and published replies, route changes,
Queue effects and the receipt. Preview and Store admission use the same bounded
estimate. The writer rechecks the addressed revisions and actual row changes
before committing. A stale edit or an overrun rolls back the command. Replay
returns the exact accepted receipt. Ordinary saves and resumable Gaps batch
turns use their 128-row limit and own their Save checkpoints. Replacement
confirmation uses its own receipt. Preview release rechecks the captured
dataset together with the repertoire and line revisions and current disclosure.

Gaps owns browser delivery and acknowledgement for the exact pending Save,
replacement or Apply command. Tempo's validated matching reply establishes
acceptance. The journal records the addressed outcome before removing that
pending command. A late reply can settle only its own journal entry. Labels,
draft edits, view navigation and optional scans do not establish acceptance.
An uncertain reply retains the original request for exact replay across
navigation or reload. Other mounted views observe journal changes without
sending commands. Transient delivery progress and errors expire when their
command settles. The mounted view that receives and records a valid Save
reply from its own delivery attempt may start the optional follow-up scan.
An explicit retry is a delivery attempt. A view that only observes an
acknowledgement displays the accepted Save and can retry the scan
independently. The 32 MiB model limits cover the JSON request and forecast
response streams. Service diagnostics use stderr.

## Schema-18 architecture follow-up

The approved follow-up starts from installed Tempo #137, schema 17, and
Core 0.2.2. It reconciles redundant authored lines in one managed cutover.

| Operation and owner | Allowed inputs and observable behavior | Bounds, lifetime and independence |
| --- | --- | --- |
| Gap review and picker, Coverage and Openings | An authorized report and gap address supplies the recorded lead-in to the shared position analysis workspace. Legal moves and imported PGN branches can stage a continuation. Malformed or unavailable evidence leaves the existing draft and manual authoring available. A repertoire choice is its saved ID and practice color. | Browse admits one 50-row keyset page at a time. Later pages require an explicit action, and an off-page choice or report label uses an addressed point read. Page and point results are disposable and cannot settle Save or Apply. The separate addressed gap ranking endpoint is retired. The shared Move analysis panel has its own operation budget. |
| PGN intake, Games and authored Tactics | Give each route one receive permit. Exhaustion returns a typed receive-capacity error on that route before writer admission. | Keep two aggregate durable receive permits. Games keeps its 64 MiB PGN content limit and ten-second receive deadline. Authored Tactics publication uses the quick-input limits in its import contract. Its optional preview owns a separate receive-to-parse slot. Schema 18 reserved each released file against the predecessor four-file and 256 MiB budget. The current SQLite bounds are in Registered game-tactic detectors. Cleanup checks leases and the indexed job reference before unlinking. Startup accounts for crash orphans in batches of at most 32 entries. Quota pressure uses the existing rotation with unchanged checkpoint. |
| Full-line activity and browser delivery, Study and Tactics | Every nonempty Study Current and Next projection carries the issued activity mode. Invalid or contradictory mode or payload displays recovery and emits no alternative command. Every full-line Move, Reveal and Tactics Start journals its exact immutable intent before delivery. Matching valid replies and typed terminal decisions settle only their own intents. Move replies add the addressed issued position before the submitted step. The browser verifies that the reported transition yields the returned board before accepting it. Full-line live projections carry the complete legal input for the current solver board. Terminal projections carry an empty input list. Display the issued solution at the reported step subject to the current disclosure rules for retained results. | Existing request shapes and saved receipts remain readable. The server reconstructs the before-position from the immutable issued route on exact replay. The new journal carries pending intents across tab close, and imports a surviving predecessor tab's exact journal before removing its session entry. A tab already closed before upgrade has no session envelope to import. Acceptance and subsequent reads or Next retry separately. Display titles and optional data do not determine commands. |
| Opening line identity, Chess and catalog | Chess supplies full canonical starting FEN and ordered canonical moves. Existing-line identity uses repertoire, practice color, canonical route and start ply. Equivalent submissions reuse one representative independently of display name. Explicit New creation retries with the same creation name and canonical route reuse the root. Distinct names on New retain deliberate separate repertoire creation. | Keep the root when present, otherwise the earliest saved row. A group with an active member retains one active line even when its representative was archived. Preserve the prior archive flag when transferring that state. Historical alias rows keep their IDs, names and routes and cannot independently authorize writes. Reconciliation does not change the accepted reply set, Learning, queued work, or semantic revisions. A distinct authored route or retirement still changes freshness. Stop managed cutover if inventory requires a cross-repertoire or Learning merge. |
| Gaps acceptance and batches, Openings and Store | Replay accepted Save, replacement and Apply receipts by original identity. A partially completed predecessor batch resumes from its saved cursor and original completed line IDs. New completed lines contribute the actual resolved IDs. | Keep the old accepted encoding. Progress and line IDs commit together, and the final receipt commits with completion under the existing 128 affected-row limit. A current authoritative repertoire change still fences an unaccepted replacement or batch. |

## Captured puzzle assessment in Lean

| Operation and owner | Allowed inputs and observable behavior | Bounds, lifetime and independence |
| --- | --- | --- |
| Interpret authored puzzle, Tactics and Chess | Interpret one original PGN route and its authored alternatives. Capture preview and new PGN Capture commands use the legal main line to propose setup when the first and last movers differ. A one-ply line starts with the solver. Comments, variations, move numbering, titles, `[SetUp]` and source links do not affect the proposal. The explicit setup choice in Import options takes precedence. A setup applies exactly one legal ply and selects answers from the resulting solver position. A final opponent reply remains legal and can make the proposal incorrect. Mechanical validation traverses the route and rejects checkmate of the selected solver. | Retain the original route and build both interpretations independently. Preview uses only the bounded PGN input and performs no verification or publication. A save records the inference policy in the immutable Capture command. Predecessor commands keep their original interpretation and receipt identity. A retained two-start Capture command with a supplied format and neither a start choice nor a parity policy takes the start convention from that supplied format. A one-move command uses its existing confirmation rule. Retained intake with an explicit Lichess format and neither start control keeps its main-line convention. Legacy authored intake defaults to solver-first. An inferred start requires near-best evidence and decisive evidence against the other start when both exist. When the inferred solve move is near-best and the evidence cannot distinguish the starts, ask the user to confirm the start. A confirmed start needs near-best evidence for all its authored first moves. Backlinks retain provenance and leave authored alternatives intact. Evidence of a decisive main-move loss and a near-best alternate can yield a reviewable proposal. Unresolved, invalid or unavailable verification retains the draft without publication. Use the same gate for authored Capture, HTTP and CLI intake. Provider-owned official payloads and game-generated tactics retain separate source contracts. |
| Compare solver starts, Tactics and existing Stockfish companion | Compare exact scores for all legal roots in one common-depth frame per position. Scores are White-relative across the wire and mover-relative in policy. Use 30 cp for near-best and 300 cp for decisive loss on centipawn pairs. A forced loss when the best root avoids forced loss is decisive. For same-winner mates use a two-move near-best tolerance, including delaying inevitable mate. Other mixed mate and centipawn comparisons are inconclusive. Equivalent authored roots are allowed. | At most two positions and 256 legal roots per position. Request up to 200 ms or 200,000 nodes per position, maximum depth 12, with a complete exact frame at depth 6 or higher. Missing, busy, malformed, incomplete or timed-out evidence cannot verify. Use the existing companion through the owner-only verification socket. Authored Capture, Tactics import and solution replacement use one reserved physical slot and independent connection admission with zero queue wait. Optional analysis, audits and generated tactics use the companion’s other physical slot. Automatic verification of two starts uses one bounded IPC request and one short-lived Stockfish process. Clear engine state between the positions. For an explicit start, evaluate the selected position first. Request the opposite position only if the selected main move loses decisively and the opposite interpretation can be proposed. Both requests share the original deadline and use the same physical admission. Comparing two starts requires complete frames for both positions. The import limits the authored request to 1 MiB, each engine request to 1 KiB and each engine response to 64 KiB. Preparation and verification have a 1.5-second deadline including IPC, startup and cleanup. An interrupted request retains its process slot until physical completion. Allow up to two seconds for delivery including writer admission, with receipt recovery once accepted. No engine check of later solution moves is implied. |
| Publish a Capture solution, Catalog and Store | Bind a verified solver-first route and its addressed card to one immutable solution version. Commit the catalog entry, binding, accepted Capture intake, decision provenance and receipt together. Each distinct provenance decision retains the original route or source, choices and detected convention, setup count, normalized identity, policy and engine identities, evidence coverage and verdict, and exact Capture command identity when present. | One addressed card and its bounded route. Deduplicating content preserves its earlier decision records. Check the original Capture receipt before verification and again in the writer. Exact replay has zero new engine calls and writes. Schema 30 backfills historical bindings from retained Capture receipts and authored routes without a verification claim. A new command cannot reactivate a retired original. |
| Recover a Capture command, Store and Capture UI | Read one accepted receipt using only the dataset and opaque request identity. This also recovers a predecessor command whose original body exceeds the current write limit. Use the original immutable command for retry after an unresolved delivery. A definitive rejection can move its input, options and verification explanation into an editable browser draft. | The addressed lookup accepts no PGN and performs no interpretation, engine admission or writes. A matching accepted receipt settles only its own command. An unavailable delivery keeps the unresolved journal entry. An editable rejected draft survives closing and reopening Capture in the same dataset. |
| Issue and grade a captured puzzle, Study, Chess and Learning | Study uses the published binding at issuance. Chess advances through the saved main line and accepts the existing equivalent final checkmate. A correct non-final move advances without a grade. Good requires completing the line. A legal miss or reveal saves Again and uses the existing repeat policy. | A new attempt pins one version. Titles, backlinks and import format do not choose the activity or award credit. The normal Study schedule updates once on terminal acceptance. Existing issued attempts retain their original command and replay contract. |
| Audit authored puzzles, Tactics | Read one indexed page of authored content, with bounded published solutions, import provenance and accepted repair receipts. Verify a repair against the addressed original and corrected Catalog identities, saved content and publications. For the already-retired original only, compare its addressed Learning snapshot with the pre-repair Learning saved in the receipt. The corrected card's Learning and capture order may advance independently of verification. | Zero writes. At most 16 items per page and two engine positions per item. Missing, malformed, oversized or mismatched repair evidence yields a typed invalid or unverified result for the affected row. Other rows remain auditable. Startup, Study, imports and recovery never start the audit. |

The page and both receipt-linked Catalog reads limit color to 8 bytes, position
identity to 64 bytes, FEN to 256 bytes, and route and answers to 16 KiB each.
Store publication reads for the audit limit the puzzle key and version to 1 KiB
each, FEN to 256 bytes, and encoded moves to `10 * MAX_PLIES + 2` bytes. Each
persisted repair mapping identity is limited to 64 bytes and each receipt to 64 KiB.
Unreadable UTF-8 affects only its own row, and each row's provenance read allows
up to four report entries plus one overflow marker, with a 64-byte limit per
BLAKE3 decision identity and a 1 MiB limit per JSON payload.

Completed incident repairs remain in the retained dataset. Their execution tools
are archived at `archive/2026-12-11-before-detector-cleanup`.

The engine and source decision belong to Tactics intake. Study, Queue and
Learning continue to consume the published content and ordinary availability
contracts, with zero reads of verification metadata or calls to the companion.
An import result describes legal route validation, verified solver orientation
and the set of engine-checked roots independently.

Generated tactic qualification retains its existing outcome and engine policy.
Catalog applies the addressed content change and returns the outcome, including
the card identity on removal. Application composition cancels addressed Queue
work for a removal in the same writer transaction. Narrowing changes the answer
set offered on future issuance. Study grades an existing attempt against the
answer set saved when it was issued. Catalog and qualification publication do
not access Study state on narrowing. Schema 38
adds empty import provenance and repair receipt tables. The managed migration
check requires every predecessor row to match and both tables to remain empty
until their respective commands accept work.

A PGN backlink supplies a detected convention. A Capture relying on a backlink
alone must resolve competing starts with comparable evidence. If both starts are
near-best, or the reported setup format may describe an already trimmed PGN,
retain the draft for an explicit choice. With a deliberate choice or the legacy
solver-first operation convention, verify the selected near-best start even
when both starts are plausible. A generic one-move PGN needs a deliberate solver-first
choice before engine verification. Selecting a PGN format does not supply that choice. Automatic H0 requires a non-forced first root, a near-best H0, and a
decisive loss at H1. A generic H1 supported by a decisive H0 loss proposes a
reviewable setup correction. The structured Lichess adapter checks its declared
setup ply using the provider's game and solution facts.

CLI tactic import reads a bounded local regular file without a pipe wait.
The stopped writer takes the existing exclusive library lock and uses no
SQLite busy wait, including schema and application identity checks.

Catalog verifies the full saved FEN, solver, route and accepted moves before
reusing an identity. The existing position key omits the FEN clocks. If an
identity matches but its full saved basis differs, intake returns a permanent
editable conflict before accepting a Capture. Exact content reuses existing
Learning and a retired identity stays unavailable.

Retained commands larger than the current write limit recover through an
addressed read of the accepted Capture reply keyed by dataset and opaque
command UUID. Fresh writes still require the current bounded request contract.
The browser reads that receipt before settling an oversize rejection and keeps
the journal on transient failure. Games PGN reception keeps its independent
transport limit and deadline.

## Schema-19 Games repertoire feedback

| Operation and owner | Inputs and durable effect | Bounds, lifetime and independence |
| --- | --- | --- |
| List eligible repertoires, Games and Openings | Address an archived game and use its learner color with Openings' repertoire choices. Read one color-indexed page and optionally the retained choice by ID. Titles label choices. | 50 choices and one lookahead, one addressed retained choice. No job or content mutation. |
| Request a comparison, Games | Address one game and eligible repertoire. The request carries the observed Openings revision and work generation. Reuse a queued or running pair. A stale request or already current result returns the latest identity without enqueuing. Retry resumes the pair's sealed work when present. Temporary file-access failures retain the sealed basis. Positively missing or invalid content can be recomputed on explicit retry. | At most four active pair jobs, a separate cap within the existing Games runner and writer. One work generation and one completed report per pair. Comparison cannot block archive acceptance or depend on capture analysis. |
| Compare and publish, Openings, Chess and Games | Snapshot the authoritative reply revision and the addressed replies for all learner occurrences. The pure comparator uses canonical positions and legal moves, with the existing single-active-authored-reply policy. Absent, unresolved, and unusable replies are unassessed. Publish a whole completed report with the original move and answer facts. | At most 512 learner decisions and 256 KiB sealed per pair. One existing Games turn per prepare or bounded apply. Checkpoint the legacy mismatch projection in batches of at most 40 decisions. Publish under the exact job generation and sealed checkpoint. A failed replacement preserves the completed report. Capture keeps its own boundary; Study does not read feedback. |
| Traverse and read, Games | Imports and explicit backfill feed the same pair work. Use the existing archive cutoff and indexed game and repertoire positions. Feedback reads compare the completed basis with the live authored-reply and comparator versions. Recent jobs' new-findings counts remain capture counters. | Visit one addressed pair per feeder turn and advance after it completes. A scoped Retry only requeues its own pair. A feedback GET reads one addressed result with the existing 250 ms, two-million-step and 2 MiB read bounds. Poll only for the visible game and repertoire; obsolete replies have no UI effect. Retain historical mismatch-only observations. Neither the read nor the Compare command consults them or reports their presence. Only a complete, authorized comparison supplies a verdict or denominator. |

A relevant reply edit can change outcomes and marks an older report outdated.
Display titles, rank, Learning, provenance, and equivalent moves into a position
leave the comparison basis unchanged. A repeated position at a new ply remains
a separate learner decision. The browser uses the archived learner side and
zero-based pre-move ply for replay. Ordinary Study Next and Answer never read
feedback. No comparison writes Learning, attempts, receipts or queue state.

## Private Lean web access

The managed Tailscale Serve deployment supports all Tempo browser workflows:
Study, Drill, Openings, Tactics, Games, Settings and Capture. Both listeners
register the same browser routes before applying their own admission rules.
The desktop router additionally serves the host's external opening-miss,
backfill and introduction-priority commands and raw tactic authoring API.
[Original deployment](https://github.com/tempo-v2/tempo/pull/150)

| Operation and owner | Authoritative inputs | Effect and lifetime |
| --- | --- | --- |
| Admit requests, Lean HTTP | The dedicated loopback listener checks the configured HTTPS authority against both Host and Serve’s forwarded Host, the forwarded HTTPS protocol, and the configured owner’s Serve login. Each required header must match exactly once. GET and HEAD accept absent Origin or one exact match. POST requires one exact configured Origin. | Invalid admission or a public Funnel request gets 403 before dispatch. Both listeners serve their packaged shell and the common browser operations, including health and application context. Private replies use `Cache-Control: no-store`. The retired Study review routes are absent from both listeners. |
| Browse and act, existing browser controllers and operation owners | Openings Library, line editing, Gaps and Review similar positions use the addressed Catalog, authoring, analysis and progress routes. Games uses archive, replay, feedback, import, jobs and retry. Study edit/add and puzzle-to-game links use those same workflows. | Viewport changes layout. Optional analysis and providers retain their existing separate admission and failure behavior. Each page uses its existing visible reads. Authoring retains its operation-specific input bounds and recovery. Games lists admitted imports and scans by job identity. Restart and explicit Retry of a failed job resume its retained file or checkpoint under that identity. |
| Change preferences, Settings | Both listeners use the same saved game accounts, game sync, daily queue, opening move pause and automatic opening-miss recovery. Board sounds and piece glide retain their existing browser-origin scope. | An interrupted pause save triggers read-back. Either listener can read the confirmed installation value. Browser-only saves update their own origin and survive reload where storage is available. Muting cancels pending and playing cues. |
| Resume and save, application and existing operation owners | Both interfaces use the same serving process, writer, dataset, active attempt, Learning, catalog and durable receipts. Each operation keeps its existing authoritative inputs, request limits and retry contract. | Workflows with pending-command journals keep their journals within the originating browser origin. On uncertain delivery those workflows recover the original command under their existing contract. After confirmed Study acceptance, retrying Next only requests Next. Viewport, tactic title and optional source presentation do not affect admission or accepted state. |

Qualify the shared router on a disposable dataset. Exercise the owned reads
and writes through private mobile, including cross-listener Settings read-back.
Change the requesting identity or Origin to prove the admission boundary.
Check that the host commands remain local and that switching phone tabs
mounts only the selected workflow. Cover narrow portrait and short landscape
layout, repertoire save and replay, optional analysis, archived games and
PGN upload, and shared Settings. Qualify the exact merged package with the
managed installer and verify private read-only navigation and dataset identity
after activation.

## Games archive freshness

| Operation and owner | Authoritative inputs | Effect and lifetime |
| --- | --- | --- |
| Browse archived games, Games and Store | The addressed game-ID cursor, the archive's current opaque basis and the saved replay projection. The existing dataset identity travels with replay rows. | Both browser surfaces serve up to 50 rows using the game-ID index. The reply supplies `x-tempo-archive-basis` from the same SQLite snapshot as the rows. For a first-page `known_basis` match, return 204 with that header and hydrate zero games. An absent basis preserves the existing 200 array reply. Both responses use `Cache-Control: no-store`. Use primary view admission with one physical archive read slot, one waiting delivery, zero SQLite lock wait, a 750 ms deadline, a two-million-step limit and a 2 MiB response limit. The archive page and addressed replay interpret only the saved route, learner color and fields needed by the replay projection. |
| Advance the basis, Games and Store | Game insert, delete or an actual change to saved game ID, player names, learner color, route, source URL or played date. | Schema 55 creates one revision row without rewriting retained games. The archive write changes the basis in the same SQLite transaction. Exact duplicates and changes only to occurrence, outcome or job progress preserve the basis. Rollback preserves the prior basis. Read failures have zero writes and start no jobs. |
| Refresh All games, Games browser | The first-page archive basis, its addressed pagination cursor, and whether All games is visible. | Refresh on entry and visible return, and every five seconds while visible. Share one pending read across refresh and pagination. An unchanged refresh or failed background read keeps the loaded rows and cursor. If an append comes from a different basis, discard that page and reload the first page. Hide, switching archive views and unmount cancel obsolete reads. Runner job status drives only status presentation. A malformed reply preserves the last valid status and leaves the archive usable. |

## Schema 127 and retained work

Store validates the required paste, impact, exchange, motif drill, practice, random slot and coverage layouts by SQL tokens and
index metadata and checks the eight tactical trigger definitions before
serving. Check schema metadata only. The random draw alone requires a
ready cursor. If its row is absent, return unavailable for that draw. Neither
startup nor the draw recreates or infers a cursor. Reject a changed predicate or trigger
effect. The stopped upgrade through schema 126 preserves the random practice index, practice purpose, Drill receipts, drill markers where present, exchange checks, tactical impact rows, saved defaults, attempts and receipts. A missing drill table on 124, exchange layout from 123 or impact table from 122 aborts the transaction. Older predecessors install the impact layout before activation.
For failed tactical projections Games coalesces completed lanes and candidate
plies by game in the accepting transaction, up to 1,024 plies and 5 KiB.
The existing archive turn recovers up to 40 plies of one game and publishes
completion only on its final page. Unknown predecessor losses stay incomplete.
Failure to retain repair facts rolls back the associated transaction.

## External opening misses

| Operation and owner | Authoritative inputs | Acceptance, recovery and bounds |
| --- | --- | --- |
| Deliver miss evidence, application | Compare the actual preview or retained receipt target with current blind positions in one read transaction. An authored-book first departure also confirms the preceding moves. Authorize that retained game prefix through the departure, including when another source addresses the same event. Use one addressed canonical Games mainline of at most 1,024 plies and no PGN. | Withhold overlapping previews or receipts with HTTP 409 and `opening_answer_withheld`. Authorize receipt display after acceptance and replay via a separate bounded read. Withholding or failure preserves accepted delivery type, dataset and request ID. The journal retains the finalized command and resumes by exact identity after settlement. |
| Display book backfill, application | For the 32-row status page and ordinal lookahead, authorize each identifying verdict against the target and all positions that its prefix confirms. Read at most one canonical Games mainline per displayed evaluated row during blind Study, at most 1,024 plies each. Stop at the recorded departure or matched length. Check the whole played line for older followed games without a recorded stop. No live reinterpretation of old verdicts against new repertoire lines. | Bound each stored detail to 32 KiB before decoding. Reduce affected, malformed or oversized items to ordinal and withheld status. A bad item must not remove its neighbors or interrupt pagination. Preserve the original stored value. Retain unrelated items, pagination, progress and independent chronology counts. While blind, show a cohort’s verdict counts only when the entire cohort is known safe on this page. Mark withheld totals explicitly. Prepare and apply return operational progress independently of verdict disclosure. A fresh status read restores withheld data after settlement. |
| Preview a selected miss, Games and Openings | An explicit manual event and active opening card, or a canonical archived game, explicit same-color repertoire, current completed comparison, and differing learner position. Use canonical chess position and move identities. | Read only. Return exact target, lifecycle, authored and Learning versions, and the introduced or unseen branch. Keep source dates and notes as evidence. A report may be absent or stale. Compare or refresh it explicitly. |
| Apply one miss, application, Learning, Queue and Store | Dataset, finalized request fingerprint, semantic event key, current exact target and Learning expectations. The semantic key uses manual event UUID or canonical game, repertoire and position. | Look up exact and semantic receipts before source preparation and again inside the single writer. A newly accepted introduced target uses ordinary FSRS Again at server acceptance time, coalesces repeat work and may add parent priority. An unseen target adds priority only. An open Study prompt does not affect acceptance. Commit the effects and immutable receipt together. An earlier issued Study answer clears only its own work and preserves a separately accepted, newer opening-miss obligation. Use 16 KiB inputs, 32 KiB receipts, 128 trigger-inclusive attempted row effects and 2 million SQLite VM steps. Save the original draw on deferral. |
| Read or cancel a goal, Queue and Store | Dataset and exact goal ID. Goal state is independent of its acceptance receipt. | Status reads bounded current progress, no more than 20 next cards and the total remaining. Cancellation is idempotent and withdraws authority over future uncommitted introductions. A grade, committed slot and historical receipt survive. |
| Apply a batch, Python HTTP client | A reviewed manifest of up to 1,000 explicit events and a journal of finalized payloads. | One request in flight. Preserve identity across uncertain delivery. Advance the known schedule version only from a newly accepted Again in this batch or its exact replay. Imports, comparisons, reports and browsing never apply misses. Manual acceptance and ordinary Study remain independent of Games, providers and optional ranking. |

The historical external-miss migration inventoried duplicate card obligations
and persistent deck/obligation overlap before changing queue constraints.
Schema 37 converts retained work to Queue-owned obligations and removes the
old deck. A restore may omit
later accepted receipts. Stop stale manifest replay and reconcile against the
retained ledger before explicitly preparing unresolved events again.

## Games opening review

| Operation and owner | Inputs and result | Bounds, freshness and independence |
| --- | --- | --- |
| Disclose opening reports, application and Study | Spar owns the report authorization callback contract. Application composition supplies an implementation that asks Study for current disclosure facts on the report snapshot. Spar supplies only that snapshot and the positions in its projection to the callback. The callback returns permission, refusal or failure. Spar depends on neither the application adapter nor Study implementation details. In the report read transaction, obtain the current blind positions from Study. Pass only those positions to the report consumer. Check the traversed opening prefix and departure, assessed decisions in the addressed completed comparison, Spar's postgame repertoire verdict and all returned exact mate positions even for unknown verdicts, or evidence in the requested Patterns window, provider and optional pattern. Independently check Spar engine review for the positions before each returned alternative or proof move in up to six moments and 1,024 positions total. Each visible report rechecks separately and clears displayed continuations on invalidation. Schema 127 stores canonical matched positions with prepared game evidence. A changed Games projection version requires fresh preparation before disclosure. Key the retained comparison trie by dataset, repertoire, color and authoritative numeric line revision. Never parse the serialized evidence version to recover this revision. A later first departure confirms the earlier matched replies. Include conditional deliveries and all rows contributing to totals, including fully matched games and correct Study plays. Background computation and game replay remain independent. | Withhold an affected report or detail with HTTP 409 and `opening_answer_withheld` until settlement. Keep unrelated reads available. Recheck within each route’s existing deadline and SQL budget, with zero writes. Unavailable facts cannot authorize cached display. Visible clients discard stale answers on refusal, read failure, hide and Study invalidation, then obtain fresh authorization. |
| Review the opening of one archived game, Games, Openings and Chess | Address the archived game and one explicit side-eligible repertoire (the only eligible choice may be preselected). Games reads the canonical mainline and learner side. Openings supplies only active canonical lines from the selected repertoire. Compare exact move prefixes from the canonical initial position, ignoring move counters for root identity. If no line starts there, return no matching line. If play reaches the end of the game or all remaining lines end, return followed. When the first played move has no matching continuation but at least one line continues, return its ply, side, and played and covered SAN. The board shows the position before a learner departure or after an opponent departure. | One read-only snapshot, at most two addressed game lookups, an indexed repertoire eligibility and line revision check, and an indexed route traversal capped at 2,000 lines plus one lookahead, 100,000 route plies, 4 MiB of canonical route bytes and 16 KiB per route. One dedicated physical reader, immediate admission, zero SQLite lock wait, a 250 ms whole-operation deadline, and a two-million-step SQL budget. Exhausted bounds return unavailable. No writes, engine, provider, learner comparison report, or private Study state in the comparator. Titles, rank and Learning state do not affect the outcome. |
| Display opening review, Games page | Read the eligible repertoire choices and request one addressed review for the visible game and repertoire. The Review button only changes the local replay ply. | Cancel obsolete deliveries on game/repertoire change, hide or unmount. Check immediately on game or repertoire selection and on return to visibility, then at five-second intervals while visible. The opaque basis binds dataset, game, repertoire, authored line revision and disclosure basis. Only with no withheld positions can a matching basis return unchanged without reading the mainline or routes. Allow explicit retry after failure. The optional comparison of learner moves polls only while separately expanded and does not gate this review or replay. |

## Opening book miss recovery

Application owns the Book Miss workflow and starts its worker independently
of the Games worker. Games supplies accepted archive facts. Application
coordinates the authored-book decision and opening-miss acceptance through
the existing Learning, Queue and Store interfaces.

| Operation and owner | Semantic inputs | Result and lifetime |
| --- | --- | --- |
| Evaluate a book departure, Application, Catalog and Chess | Canonical mainline with archived learner side, exact authored line prefixes for that side, and active versioned replies | A matching reply on any remaining line follows the book. An unfamiliar opponent move ends the walk. Only the first learner departure is eligible, and only when one reply identifies one exact active card. Repertoire titles, comparator reports and later transpositions do not decide the result. |
| Prepare a thirty-day backfill, Application Book Miss worker | Fixed study-local calendar window, preparation time, archive ordinal cutoff, and authoring generation | Read bounded archive pages and persist outcomes and exact candidate previews. Unknown dates are counted separately. A changed book invalidates an unfinished preparation. Status is a bounded read. |
| Apply a book miss, Application, Learning, Queue and Store | Exactly selected book event and current target, authoring and Learning preconditions through the existing opening-miss command | Reuse archived game, repertoire and position receipt identity. Application commits the miss effect, receipt and terminal book disposition in one writer transaction. Historical backfill retains ordinary Again and introduction priority, with stale Learning reported for human review. A forward miss revalidates the same archived departure when the saved book basis is stale, then uses current Learning facts in the acceptance transaction. If the selected departure changed, report it for human review. |
| Automatic processing, Settings and Application Book Miss worker | Explicit saved opt-in, frozen archive boundary and current book, restricted to newly archived games within the forward date rule | An unambiguous first miss supplies the exact authored line and canonical prefix through the intended reply. Commit one game-sourced FSRS Again for an introduced reply, or no assessment for an unseen reply, with a quota-exempt Queue goal and the immutable miss receipt. Use the existing archive event identity. Distinct games can refresh the same unfinished route goal, giving it a new completion generation. Disable stops new automatic acceptance. Archive acceptance, report publication and explicit miss APIs keep their separate readiness. |
| Prepare and settle an automatic miss goal, Queue and Store | Exact goal generation, current Catalog reply epoch and authored route, addressed Learning availability, current day, held cards and explicit Focus. | After an active activity, offer the oldest eligible goal's first required introduction or already-due review on its route, then the missed target. Correct contextual recalls use normal Study coverage. An opening pause defers new lessons. An unavailable route defers its goal and leaves other offers available. Accept only the generation named by the issued lease. Release leaves unfinished goals available, with any older accepted regular commitment retained. Publish through the existing prepared Study order and use the same Study exercise contract. |

## Study attempt ownership and recovery admission

| Operation and owner | Authoritative inputs | Effect, independence and lifetime |
| --- | --- | --- |
| Answer, Study and Store | The addressed attempt's stored assessment kind, the existing activity surface, and the operation's existing identity and acceptance checks. | An external opening-miss assessment is rejected with the existing wrong-surface conflict. An ordinary Answer or exact replay uses Study and Learning state independently of opening-miss receipts. Titles, source evidence, and the state of the recovery worker do not determine the surface. Store records the kind at creation; the fenced migration backfills from retained unique assessment links and verifies the predecessor marker agrees in both directions. Existing IDs, outcomes and wire replies survive. |
| Schedule book recovery, Application composition | The saved run, archive cursor and authoring basis, and the saved opt-in for automatic acceptance. | Application schedules one worker for recovery reads, computation, checkpointing and retries. It consumes accepted archive facts. Games import and comparison claim and publish their work independently. Recovery uses its existing 15-second turn, 32 MiB capture and page limits, and at most one outstanding proposal to the same application writer. Each recovery write turn has at most 128 trigger-inclusive effects and existing opening-miss acceptance retains its VM budget. Shutdown cancels unclaimed work and lets a claimed transaction resolve. Restart resumes the existing durable cursor and exact command. |


## HTTP storage access

| Operation and owner | Authoritative inputs | Result, bounds and recovery |
| --- | --- | --- |
| Dispatch an interactive command or read, HTTP and application | The route's typed command or addressed query, with the existing dataset, attempt, day, version and receipt rules. | Each HTTP route extracts only its named operation. Application handlers that coordinate reads and writes receive typed Store capabilities bound at composition. SQLite callbacks remain within the Store adapter and dedicated persistence owners. Existing writer admission, transactions and read budgets apply. Existing durable effects, replay and endpoint shapes apply. |

## Contextual opening Study

Queue's prepared head anchors an exercise along an exact current authored
route compiled by Openings and Chess through indexed target membership.
Prepare the addressed target on one valid route. The background planner groups
eligible targets on that route in board order before publication, bounded by the
prepared window and content budget. Each scheduled
review or introduction has its own attempt, assessment and completion identity.

| Operation and owner | Authoritative inputs and permitted effects | Independence and failure |
| --- | --- | --- |
| Prepare Queue opening offers | The captured Queue day, lanes and work versions, plus Catalog's indexed publication for the exact reply. A move before a saved continuation’s authored start requires an active line in that repertoire and color authorizing its exact root and prefix through the reply. Prepare one target first. Group up to 64 targets including the ordinary choice on one valid route within the captured window and byte and time budgets. Extend the exact authored suffix at or after its authored start with already allocated introductions whose outstanding prerequisites are earlier introductions in the presentation. Use addressed prerequisite records capped at 4 KiB per candidate, and the current waiting count. Catalog binds the current publication head and exact membership key before loading route bytes. A Game opening goal prepares together its eligible due reviews and unseen introductions through the last admissible authored occurrence, using its exact goal and generation. Its introductions remain exempt from the ordinary allowance. Ready retries and published Game opening work keep precedence. | Grouping is optional. Failure leaves the single-target offer available. A missing route defers only the affected target. Other prepared work can publish. Queue reads zero Study attempts, cursors or coverage. An issued exercise pins its route and target occurrences. |
| Compile authored Study content, Openings and Chess | Use the current route and its addressed Catalog positions, reply versions and accepted moves. Compile the canonical positions and authored plies through the last target. A compatible route match uses the same repertoire, color, canonical root and exact move prefix. | The compiler reads addressed Catalog facts within the existing Queue capture budget. The payload carries versioned content and legal board steps. Queue applies its own rules to decide today's targets. |
| Issue and advance, Queue and application | The prepared head or the retained pass's next addressed member. Revalidate day, availability, schedule, retry identity, holds, introduction eligibility and current priority. Acquire one lease and charge a regular introduction at issuance. Increment selection spacing and apply the projected mix effect for a current ordinary head. For an ordinary retained successor outside the head, compute the actual effect from maintained ready lane counters when their opening and due coverage versions are current. A retained ordinary or Game pass may issue its next already prepared member across expected membership invalidation from accepted earlier moves. Check current focus and priority, with the exact goal generation and immediate pending priority for Game work. When ordinary order readiness is lost, bounded indexed pending and possible retry readiness probes and the retained published Game offer govern deferral to preparation. Check pending availability, holds, Learning confirmation eligibility and matching route/retry deferrals on at most 65 indexed entries. The retry probe examines at most sixteen indexed checkpoint addresses per spacing range, excluding obsolete route identities; a full range remains uncertain. A retained Game candidate must have the same current Focus, one goal generation, current authored route and first published reply version, epoch and legal issued position before it can defer or preempt. The Catalog reply validation is shared with Study hydration. Unwitnessed possible opening priorities and unexamined pending tails return Preparing without accepting Advance so later publication can confirm or exclude them. Ordinary issuance outside the current head invalidates the regular prepared order including any captured but unpublished revision. Game issuance uses the existing membership-trigger and indexed retry-spacing fences, keeping unaffected ordinary work available. No goal or route rediscovery is required. Queue may apply at most twelve deferred prerequisite records for the addressed successor using durable accepted-parent markers and the preceding prepared targets. A still-pending unlock leaves Advance unaccepted. | Keep remaining work identities and spacing within Queue. Only the compiled authored content, route version, target occurrences and issued completion ticket cross to Study. A rejected member leaves unissued work in Queue and preserves any earlier accepted target. |
| Study progression | One current prepared exercise, addressed reply versions, current introduction facts and exact daily recall coverage. Learned contextual replies ask for first recall and replay after coverage. Unknown context is shown without introduction. A selected target remains a scheduled prompt even after prior contextual recall. | Use the same issuance path for ordinary, retry, Focus and Game opening work. Correct incidental recall is ungraded. A matching repertoire mix-up can consume one ungraded retry per issued blind prompt. Other incorrect blind replies use ordinary Again. The guided correction resumes the same route if its remaining work is still valid. |
| Prepare and issue repertoire branch evidence, Openings | Use live same-side authored replies and effective linked-variant overrides. Compare canonical root and exact preceding moves by both sides. A match requires distinct repertoire identities and different authored learner moves at that prefix. Names carry no authority. | One coalesced worker, a 60-second whole-operation deadline, 128 repertoire or linked variant scopes, 250,000 replayed plies, 100,000 reply reads and 65,536 witnesses. Stage and reclaim in at most 128 rows per transaction and publish only against the captured authored revision. Issue at most 16 KiB of addressed moves from the current projection. An unavailable projection leaves ordinary grading available. |
| Accept a repertoire reminder, Study | Require a capability-bearing legal Play, an issued matching alternative and an unspent scheduled or recall prompt. Store one run revision and the immutable receipt. Return the original board and the same blind prompt. A correct retry gets the normal Good or contextual coverage. | No assessment, coverage, queue effect or optional content read on the reminder. A second miss or Reveal uses ordinary Again. Schema 73 preserves existing runs and receipts. Predecessor commands keep their existing behavior. |
| Accept, leave or expire | Apply the addressed command, settle only its exact work, and store its immutable receipt together with accepted progression and Learning. | Replay precedes fresh validation. Plan and summary freshness never gate a valid issued answer. A lost or expired pass retains accepted grades and leaves unissued members in Queue. Schema upgrades preserve issued singleton exercises, issued grouped passes and all existing command receipts. |
| Present an opening exercise, Study page | Show the issued board, Study summary and repertoire name. Use the issued role, legal moves and guide for gated board input and answer cues. Put card, focus, correction and recovery actions in Study actions. | The title and optional feedback cannot determine commands or assessments. Saved card notes load while the menu is open and the issued answer can be disclosed. A failed optional read leaves board input and recovery independent. Routine playback and completion create no inline prompt or banner. An explicitly preparing Advance retries its immutable command at the existing bounded preparation retry intervals while its dataset, pre-delivery Focus identity and mounted activity remain current, visible and uncovered. The same classification applies when a retained journal entry is replayed after reload. |

Commands retain the 16 KiB input, 32 KiB receipt and 128 trigger-inclusive write
limits. Openings compiles a canonical authored route of at most 32 KiB encoded
and 1,024 plies into at most 1 MiB of prepared content. The pass carries at
most 256 KiB of route and Queue member metadata. Study loads one compiled
exercise, validates its addressed route and target versions, and reads current
introductory status in one bounded query. It stores an issued exercise of at
most 1 MiB. Background preparation shares the existing 32 MiB aggregate capture
budget. Queue checks route, answer and prerequisite byte lengths in SQL before
projecting their text and charges admitted bytes to the aggregate budget
before decoding. An over-budget target can be deferred while independent offers
remain available.
A pass ends on the last target rather than playing its opponent suffix.
Neither Study progression nor Queue selection consults Games, optional
analysis or model readiness.

Correct contextual recall creates exact move coverage without a Learning
assessment. A qualifying blind miss outside the repertoire reminder, or Reveal,
applies Again to that decision.
When an accepted alternate leaves the authored route, guide the route move
before continuing. Again keeps its content-versioned next local Study day
obligation through successful same-day retry. Retry spacing counts actual
target selections and can shorten only when the complete order certifies no
other eligible work. A stale or unavailable opening lane cannot certify an
empty day. Rollover and introduction carryover run through the background
planner.

### Verified game move display

Once the prepared answer is visible in Teach, correction or feedback for a
learner's answered move, the board may request one dated move through
`GET /api/study/game-departure`. Study checks the dataset, active run and
revision, issued step, answer version and Study day. Blind prompts and
automatic Show or Replay have no cue. This disclosure rule also applies when
restoring an exercise. The board draws the game move at the matching position.

The whole-book verifier owns the observation of the learner's first unambiguous
departure. The lookup uses its previously verified card, pre-move position,
answer version and current book revision. It selects the latest source-recorded
game day, breaking ties by game identity and ply. The read has one dedicated
slot, zero queue wait, a 250 ms server deadline and at most one indexed result.
It launches zero scans or verification jobs. No usable observation, a stale
version or an unavailable read leaves the exercise and its durable effects
unchanged.

On schema 43, Games re-verifies previously evaluated archive rows after a
change to the whole-book revision. The existing view immediately excludes
older revisions. A separate worker owns one bounded turn at a time, seeks
at most 12 retained rows per turn, and has a 15-second deadline including
writer admission. It persists the addressed cue results and next cursor
together against the captured revision and cursor. Publication uses zero
SQLite lock wait and checks the turn deadline and shutdown before commit.
A failed turn retries on its own lane. The verifier marks an evaluated row
only after it has checked its archived mainline. Schema 43 seeds that marker
from the predecessor’s known completed outcomes. The refresh reads archived
mainline, learner side and source date for each eligible row.
The worker’s writes are limited to the cue projection and cursor. Its
progress is independent of the automatic opening miss setting.

The board displays the dated move in legal SAN and draws a red arrow and
destination circle only on its pre-move position. The prepared move remains
visible. The cue expires after five seconds. A hidden board cancels this read
and the board discards stale replies when the step changes. Study commands
and automatic continuation proceed independently of this display.

### Verification of the current boundary

Exercise the real application consumer with fresh, retained and retry work,
including converted schema-36 reservations. Deny Queue storage reads from the
opening adapter and Study storage reads from Queue's actual planner and
selector. With target, content, Learning and daily Study coverage fixed,
selection origin must not change the exercise. Confirm zero coverage at issue,
zero new effects on receipt replay, zero unrelated selections or charges on
Again, preserved pending work on unfinished Leave, and no direct-position
fallback for invalid context. An expired exercise must not bypass a new day's
recall. The browser consumer must make zero retired source or authoring calls.

Existing checks for this contract include:

| Consumer check | Boundary exercised |
| --- | --- |
| `src/review.rs`: `next_uses_the_same_contextual_exercise_for_fresh_retained_and_retry_targets` | Real Next delivery uses the same contextual exercise across selection origins. |
| `src/opening_line/tests.rs`: `adapter_commands_are_independent_of_selection_and_generation_storage` and `missing_or_wrong_context_never_issues_a_direct_position_fallback` | Deny Queue reads through opening commands and reject invalid context without issuing another mode. |
| `src/queue_store.rs`: `opening_daily_preparation_and_selection_cannot_read_study_state` and `again_saves_only_the_failed_target_and_selects_no_unrelated_work` | Deny Study reads through actual preparation/selection and prohibit speculative filler during Again. |

Use `tools/check.sh` for the short Rust and Node suite and
`tools/check.sh boundary` before merging. Run affected Rust tests by name
and test changed client behavior with focused Node cases. The retired
seven-package scaffold checker documents the earlier architecture.

### Historical cutover and retained evidence

[Tempo #162](https://github.com/tempo-v2/tempo/pull/162) and subsequent schema-35
and schema-36 revisions used grouped rooted exercises and alternate opening
paths. Schema 37 removes their six-target claim windows, daily authored-route
projections, direct-opening setup/autoplay, full-route variants, singleton
flags, speculative filler decks and old repeat interpreter. Their historical
behavior is not an active requirement.

The finite migration retains Learning and content, converts pending targets
and retries into Queue-owned obligations, and gives an active tactical attempt
its own lease. Unaccepted direct openings are requeued for contextual Study.
Old opening controllers are not resumed. Transient legacy exposure is discarded
because predecessor issuance could mark unpractised context as seen.

Accepted opening commands are copied verbatim to `opening_command_archive`.
An exact retry returns the saved response without new effects. The browser
settles the old journal and reloads current state without interpreting a legacy
controller. Unaccepted commands for retired runs are stale. Ordinary accepted
answer receipts remain with their original attempts. Pending Study edits follow
the explicit failed-and-archived cutover above; no legacy worker remains.

### Grading by issued purpose

All blind practice uses the shared purpose decision. A successful practice
answer can advance its own exercise and save its receipt. It cannot enroll,
grade, advance a completion counter, update recall coverage, consume an
allowance, move a review or discharge pending work. A first wrong answer or
reveal records Again and routes the issued target to Study. A comparison is
one joint decision and affects only its pair. Learning includes scheduled
Study and first pack attempts. Guided walkthroughs, correction moves,
free analysis and demonstrations have no grade. In the chosen-move
walkthrough the board shows each prescribed move before accepting input.

Pasted-game review is free analysis. It offers no blind test or guess
submission. A request for repertoire responses supplies the game, revision
and ply to the read-only preview. A stale or protected response yields no
moves. Analyze uses the displayed board and free analysis sources only.
It requests no saved replies and needs no repertoire response or revision.
Saving a card or adding a line remains an explicit separate action.

Opening Drill binds the decision to the issuing dataset, session, incarnation, revision and
action. The read worker may prepare a miss but only the foreground writer
can commit it. Recheck disclosure, introduction, route and reply lifetimes.
Record one external assessment, Learning transition, normal route retry,
next-day review and receipt atomically within the original 250 ms admission
and 128 writes. A different outstanding ply retains its route pause while
the new target gets a spaced card repeat and next-day review. A failed
transaction cannot advance the cursor. Retry the tab's exact pending move
or reveal. After session expiry the same accepted command returns
drill_miss_accepted without disclosing an answer or grading again.
Both color and selected Drill pin the current dataset at issuance.
Reidentification invalidates pending commands and prevents acknowledging
the former dataset’s receipts, including on a copied store.

Game puzzles, dashboard sets and pack repeats use the same rule for all
new verdicts, including unanswered retained practices. Prior accepted
receipts remain immutable. A pack repeat requires the exact existing card
binding. Practice misses use the per-card local-day grade limit and a fresh
review identity even after the first grade. Existing eligibility and holds
still apply. Comparison practice uses the pair's normal spacing and pace.
The comparison Queue discards any stale offer for that pair when refreshing
the affected slot. All recovery remains scoped to the original dataset.

Comparison issuance stores purpose independently of delivery identity.
Only migration of predecessor attempts infers practice from the old request
field. When protected positions prevent redisplay, exact replay confirms an
accepted Drill or pair miss without disclosing answers. Position Review keeps
the session until any outstanding submission settles. Stop retries an
uncertain submission before disposing of its session. Even after disposal,
a queued duplicate resolves its exact committed receipt first.

### Introduced repertoire Drill

Both desktop and private mobile Drill start by learner color. In a running
session, the optional multi-select filter uses Openings' paged choice
operation with the session color and last displayed repertoire ID. The filter
reads choice labels when opened. It cancels that read on close, hide or
unmount. Choice failure affects only the filter list. While mounted and
visible, Drill reads the saved opening move pause on entry and focus. The
private router applies its existing owner and origin checks to each request.
A session starts with all repertoires for the chosen color. One repetition
is disposable and scoped to one repertoire and learner color.
Drill owns its cursor and random draws. Chess validates board positions and
moves. A session pins the authored route, reply revisions and the introduction
high-water mark at its root. An invalidating edit or reset starts a fresh
repetition. Advancing requires an introduced answer on the exact authored
prefix. An opponent continuation requires an introduced learner reply after
it. A miss holds the board. Reveal returns one eligible move. Completion
automatically restarts while the page is active.

Start accepts color and a random start identity. Its optional repertoire
list restores a confirmed filter after expiry. The predecessor's single
repertoire ID decodes to a one-member filter. Applying a filter takes the
displayed cursor and a list of IDs. An empty list selects all repertoires.
The client checks the encoded filter command against the request byte limit.
An oversized draft or a definitive size rejection keeps the current session
and lets the learner reduce the selection or choose all repertoires. While
Apply is pending, the filter editor cannot reopen or change its draft. A
confirmed reply updates the selected filter. An uncertain delivery retains
the original command for exact retry.
The filter and its preparation cursor live in the session. A filter change
starts a fresh repetition, and a retry of an accepted filter returns its
view while the authored and introduction basis remains valid.

After completion, the next repetition starts at the next eligible repertoire
in ID order and wraps once. A manual restart during play tries the current
repertoire first. Each preparation call checks one repertoire and up to four
distinct authored roots, choosing uniformly among eligible roots in that
repertoire across pages. A keyset seek reads only Openings repertoire IDs
for the selected color. A filtered search uses the submitted IDs and attempts
only the addressed color's current authored roots. An exhausted search
returns an empty result. Start, filter, continue, move, restart, reveal and
stop change session state. The server assigns a fresh incarnation
when it creates the session. Each subsequent command, including stop, carries
that incarnation and the displayed revision. A stale command cannot move or
close a replacement session. Retrying the latest accepted move returns the
same draw and playback. The response keeps the authoritative FEN and
optionally carries the transition's starting FEN and ordered plies. A
newly issued root carries zero or one automatic ply. An accepted move
carries the learner ply and at most one opponent ply. A miss or reveal
adds no plies. The reply contains only applied moves and the existing
explicitly revealed move. The browser uses the transition on its matching
session/incarnation and revision. A confirmed miss restores the issued
position. A failed delivery keeps the local preview through exact retry.
Unavailable playback adopts the authoritative position. Automatic restart
waits for the completed board to settle. The projection adds zero database
work. Correct answers and guidance have only session effects. After expiry the client starts with a
fresh identity. Leaving the page closes the last observed session after its
pending delivery settles. A session whose response was lost can expire. A hidden or unmounted
page owns no polling or autonomous repetitions.

Drill reserves one route immediately before reading the body. Serve the
reserved operation under primary view capacity with a 250 ms deadline from
HTTP body admission and the serving SQL work limit. Start and
filter accept up to 64 KiB per request. Other commands accept up to 1 KiB. An admitted reader retains its slot through physical
completion. It checks cancellation and deadline before publishing cursor state.
The service retains at most 32 sessions with 30 minutes of idle lifetime.
A step is bounded by the chess legal moves and the published route ply cap.
Read only the addressed authored path, current reply and introduction facts,
Games' versioned counts and Maia's saved move probabilities. The introduced
learner answer version keys the Games lookup for each eligible continuation.
If any count is unavailable, use the same weighting as when there are zero
misses across the fork. An unavailable prediction contributes zero weight. Drill makes zero engine
or provider calls and never writes Games. Only a first blind miss or reveal enters the durable practice command.

Games publishes counts by repertoire, canonical game prefix through the
opponent's move and current learner answer version. Each canonical game can
contribute once to that fork. Scope evidence to the immediate learner miss.
When both inputs exist, average normalized Maia and add-one-smoothed miss
shares equally. With no misses, use 99 percent normalized Maia and one
percent uniform. Without a complete usable Maia distribution, use smoothed
miss shares. A single eligible move needs neither source.

### Lean workflow presentation

The [task-based review](https://github.com/tempo-v2/.planning/pull/203)
sets the visual direction. Keep the existing accepted operations and receipts.

| Operation and owner | Allowed inputs and presentation | Bounds and recovery |
| --- | --- | --- |
| Opening instruction, correction and handoff, Study presentation | Use the issued role, repertoire, practice color, guide, accepted rating and delivered run identity. Teach uses the board with its shown move. Blind Reveal is explicit and describes the Again consequence. A displayed correction uses the issued guide and existing Play command. A next-opening cue requires a delivered different opening run. Present a Current read as the settled issued position. Fresh issuance retains its authored arrival. | Presentation has no new read or durable effect. Old Teach Reveal intents remain addressable and replayable. Failed Next never repeats a known accepted command. Optional Game Cue and counts cannot select a presentation role, delay a command, or expose a blind answer. |
| Study availability, Study shell and Queue order | Use the explicit Next outcome. The summary response carries a separate nullable `order_has_work` fact from published order metadata. True indicates a remaining published offer, including a Game-only offer. False indicates a complete exhausted order. Null indicates unconfirmed availability. A fresh true for the same dataset and day or a newer Study day retires the empty message and keeps Check again available. | The shell uses the existing coalesced Next. Temporarily unavailable Next (preparation, writer or delivery failure) retries the same identity while dataset and Focus are current and Study is visible and uncovered, one delivery at a time, with 100/250/750/1500/3000/5000 ms capped backoff and a three-second deadline per delivery. Preserve the accepted result during continuation. A Next response confirming exhaustion produces an empty session. Nontransient failures or scope changes can require explicit recovery. Never replay an accepted Answer or Leave to recover Next. |
| Browser Study recovery, Study client and its journals | Use the active dataset, each immutable saved command identity and the exact IndexedDB presence of commands with a failed delivery. Park a failed command or local handoff acknowledgement until explicit retry. A peer acknowledgement clears the corresponding local pending notice. | Each visible pass examines at most eight entries per command family across scanning, explicit retry and addressed reconciliation. Continue capped scans or reconciliation in later bounded passes while the same dataset is visible and foreground input is free. A deliberate retry retains parked entries beyond its budget for another explicit retry. Revalidate scope and visibility before delivering. Foreground practice and unrelated receipts continue. No server policy or Learning effects change. |
| Authored puzzle start preview, Tactics and Chess | An optional request flag extends the existing import-options reply with one or two mechanical start candidates for the submitted PGN. The candidates supply solver side, initial FEN and the setup SAN where applicable. Format and setup selection do not imply verified evidence. | Retain the 1 MiB input limit, one independent preview slot, zero wait and a ten-second receive-to-reply deadline. Admit before reading the request and retain the permit until physical parsing finishes. Bound parsing to the existing authored-puzzle ply and variation work limits. Zero engine calls, catalog reads or publication writes. Stale drafts discard their preview. |
| Confirm a captured puzzle, Capture and app navigation | An exact accepted receipt supplies the saved identity and destination. Return the puzzle detail only when authorized. Puzzle library rechecks the selected preview by ID. An inconclusive rejection keeps an editable draft. An unresolved delivery keeps the original immutable command. | No additional write or broad search from the success link. The receipt address and dataset keep their original meaning. Verification limits and the exact replay behavior above still apply. |
| Add a line and explain a conflict, Openings and Chess | Use exact selected repertoire and practice color, and the saved and proposed replies at the refused position. A conflicting reply stays a rejection and may include the two moves in legal SAN. An earlier conflicting reply within the submitted line is identified as such. Ambiguous or unavailable moves are omitted. | Reuse the addressed save query and existing online write bound. No Study or Learning reads, extra write, replacement or engine call on rejection. Supported replacements keep their existing preview and confirmation path. |
| Board mount and keyboard selection, Core | Render the supplied position on its first frame. Opted-in callers use orientation-aware arrows and existing square selection to move. The caller still supplies legal destinations and decides promotion. Choosing the resulting piece requires a new selection after the chooser opens. | Local presentation only. Retain the renderer's identity and revision fence, lock and readonly checks, and pending-input cancellation. No initial glide, command or cue. Accepted local moves still use the existing callbacks. |

### Replace a repertoire reply

Openings owns one learner reply for each canonical position in a repertoire.
Study exposes the issued reply reference after Teach or correction
has disclosed it. The explicit Edit action asks Openings for one representative
current saved route and its ply. Multiple routes are ordinary support for the
same reply. Saved lines may open the editor directly. The editor shows the
replacement as the final move, and Save authorizes the full repertoire change.

The immutable command identifies the dataset, route, repertoire line revision,
learner ply, legal canonical replacement move and a browser request UUID.
Openings resolves the authoritative current reply version from those facts and
Chess pins the canonical position. In the selected repertoire and practice
color, each route that played the old reply ends at its first such occurrence,
with the new reply as its last move. This includes transposed routes and a
continuation that depended on the reply in its lead-in. Such a dependent
continuation is archived if the cut leaves it without authored moves; the
explicitly selected replacement always supplies an authored occurrence. Publish
identical resulting route identities once, preferring the selected route's
label. Moves after the cut leave the published repertoire even when they could
still be played legally. A reply supported by an unaffected route stays active
with its existing Learning schedule and obtains a surviving context if its
previous context was severed. The old routes and accepted Study history remain
available as retained identities. A separate repertoire keeps its own response.
When the chosen move was held by an earlier migration, explicit replacement
can publish that exact version under the current repertoire generation. The
historical hold stays with the archived payload. Ordinary add, route edit and
import continue to enforce the current reply and their existing conflict rules.

Replacement plans come from one addressed authored snapshot. Use at most 2,000
routes, 100,000 aggregate route plies, 4 MiB of route payloads and
8,000,000 sum-of-squared route plies. Capture at most 100,000 current replies
and 32 MiB of addressed contexts with at most 32 KiB per context and 8,000,000
parsed context plies. The editor uses the ordinary 16 KiB body limit. One durable job may
be pending at a time, with a 120-second whole-operation deadline from admission
and at most two prior generations awaiting reclamation. Stage immutable payloads
and hidden current-membership indices through the existing writer in turns of
at most 128 affected rows. Activation verifies the completed checkpoint, original
line revision, reply revision and generation. It publishes one complete active
catalog, the addressed correction effects, Queue membership invalidation and the
receipt atomically. The previous catalog remains current while work is staged.
Learning and Queue invalidate removed content at publication. A newly authored
replacement earns practice credit only through Study. Reclamation withdraws obsolete
work in bounded turns and preserves accepted history. Optional engines, Games and
Study controller state supply no authoring decision.

Study pins the active catalog incarnation for each issued learner reply.
An unchanged published reply keeps its incarnation. A retired reply that is
authored again receives a fresh incarnation even when its moves and context
match an older version. The former open exercise expires and accepted receipts
remain replayable. The initial migrated membership and retained exercises use
the same predecessor incarnation.

`POST /api/openings/edit` admits a tagged `replace_reply` command and returns its
exact pending identity. `GET /api/openings/edit/status` reads that exact identity
without advancing publication. The latest matching outcome is pending, a saved
receipt or a typed failure. Browser recovery retains the original immutable
command across uncertainty and polls its status only while visible. Exact replay
returns the saved receipt with zero additional effects. A stale basis cannot
publish and requires reopening the editor. Restart resumes the pending job's
checkpoint within its original deadline when the original line revision, reply
revision and generation still match.

The tagged `edit_route` action still handles changes such as shortening a route,
extending it with valid replies or choosing a different opponent continuation.
It follows the addressed 1,024-ply, 2,048-support-reference and 128-write limits
and uses the same one-reply invariant. Previously accepted untagged edits replay
their original receipts. A pending untagged request without an accepted receipt
returns `superseded_opening_edit` so the user can reopen the changed workflow.

The stopped migration seeds the first published catalog from retained routes,
labels, current reply versions and any published import prefixes. Existing
receipts, attempts, Learning, upload progress and original content rows are
preserved. Qualification compares retained rows and effective catalog views.
Run the affected storage and HTTP tests for shared edits, staged publication,
competing authoring, lost delivery and restart recovery.

## Exact staged-package qualification

Run the [local verification suites](https://github.com/tempo-v2/tempo/blob/main/docs/verification.md)
on the exact reviewed integration tree. Repeat affected checks when the base,
head or tree changes. Record reports and independent review in the PR or ledger.

After Tempo merges, run from the assembled workspace with clean, current
Planning tooling. Set `commit` to the merged main commit, `tree` to its reviewed
tree and `schema` to its database schema.

```sh
python3 .planning/scripts/manage_lean.py stage tempo "$commit" "$tree"
python3 .planning/scripts/manage_lean.py qualify tempo "$commit" "$tree" "$schema"
```

Stage checks every extracted path, Git executable mode, and raw blob against
the reviewed tree before building. This includes `Cargo.lock`, the UI lockfile,
and the bundled Core package. A repeated stage and qualification verify every
tracked source file again and allow extras only at declared build,
dependency, or evidence paths. It verifies the finished package
and writes the first-build seal under the managed state lock, outside the
release directory. A repeated stage, rehearsal, or qualification verifies
the exact sealed package before use. A pending release with no seal requires
a clean first stage through the release procedure. Existing installed packages
continue to use their published installation record.

Qualification for native or schema changes uses the sealed package to migrate
a consistent copy of the installed database and its staged uploads. It verifies
retained rows, startup and clean stop. On success the manager writes
`qualification.json` and `qualification.log` for the rehearsal.
The ordinary `rehearse` command performs preservation and clean-stop
checks without issuing a qualification receipt.

A presentation-only release may instead use

```sh
python3 .planning/scripts/manage_lean.py qualify-presentation tempo "$commit" "$tree" "$schema"
```

The manager verifies that the installed predecessor and candidate have identical
Git tree entries outside `ui/`, including native source, dependencies, tests,
and build inputs. The schema and declared private browser surface must be equal.
It binds this comparison to the exact sealed candidate, predecessor, and current
Planning scripts. The affected UI and packaged browser checks belong to the
reviewed PR evidence. A native or schema difference requires ordinary
qualification.

The active manager compares published Planning, the local proof and log,
current Planning script digests, and the exact candidate artifact and input
inventory. It requires the same installed predecessor and exact current
Tempo main commit. For ordinary qualification it reruns disposable preservation
and stop rehearsal before live cutover. For a presentation-only qualification
it rechecks native source identity and switches the managed registrations,
preserving the registered database file and application dataset. This path
performs no database rehearsal, backup, migration, row comparison, cache
seeding or restore. The manager verifies the running process and served
assets through the existing health and context interfaces and records the
presentation activation in its receipt. An interrupted presentation activation
resumes the exact verified candidate or recovers the retained native-equivalent
predecessor registrations if the release selection or package is unavailable.
Neither recovery path replaces the database or replays a prior snapshot. Both paths protect the installed tree and sealed
package even when the PR merge commit differs from GitHub's merged commit.

## Game tactic payoff and position notes

### Exact short mates

For an archived learner decision, Chess uses the legal position and move
played to prove the shortest mate within two solver moves. Any immediate
mate makes the position M1. Otherwise a root qualifies for M2 only if
every legal defense leaves at least one immediate mate. Stalemate and
refutable lines produce no proof. Every shortest root is accepted.
The displayed defense and canonical finish are selected by UCI order.
The immutable exercise accepts any legal checkmate at its final step.

Games keeps every verified finding. The earliest missed mate by ply
is the sole automatic mating lesson per game, across every distance and
regardless of interruptions in the sequence. A played shortest root leaves
the next decision eligible. Catalog admits one active standalone mate start
per canonical legal position. An independent miss in a different game
can publish the same position as a standalone M1 even if it appears
inside another game's M2. The position's canonical key retains legal
castling and en passant rights. Game labels and import source play no
part. Mate distance is stored explicitly for future longer lessons.

Game-tactic qualification chooses M1, M2, hanging piece and fork in
that order at an occurrence. Material qualification independently
checks for exact short mates before applying its verdict. A complete
Stockfish evaluation reporting a learner mate also suppresses
material publication when the shortest distance exceeds the supported
range. The ordinary unique-best and 30 CP rules govern material answers
with the same-piece capture exception described below. A qualifying hanging capture takes precedence over a fork of
the same root. A material apply rechecks the addressed Catalog claim and accepted material scores
inside its writer transaction. Games may keep its findings independently
of publication. Queue introduction and review priority do not change.

The runner owns archive cutoff, game cursor, sealed batch and retry.
One preparation turn reads one archived mainline and its pending audit
plies under the existing 60 second, 1,024 ply and 32 MiB bounds. Mate
apply uses at most four records and 128 trigger-inclusive writes per
turn. Proof expiry leaves the job retryable. The mate scanner needs no
Stockfish slot. Study reads only the normal issued exercise version and
its generic finish rule. Optional comparison scores may be absent.

Schema 63 holds retained game-derived cards from future issuance, seeds
an addressed review of those occurrences and queues a frozen archive
scan. An accepted mate finding or completed material audit resolves
the corresponding hold. After a negative short-mate proof, the audit uses
the ordinary Capture observation for the same archived learner decision.
When a verified fork answer also qualifies as a hanging capture and its
capture finding is still absent, the audit delivers the observation
through Games intake. Later delivery of the same finding reuses the
existing qualification. A retained fork with a pending capture evaluation
at the same game and ply remains held while the Runner continues scanning.
Capture acceptance records its verdict and settles that addressed audit
in one writer transaction. When the capture scores yield no qualified
root, the retained audit may use qualifying scores already accepted for
that fork. Outside retained audit conversion, hanging-capture publication
requires qualifying Capture evidence. A validated learner-mate score supersedes either
material result. When the audit converts a fork, publish the new capture's
comparison under its single-move exercise identity and preserve feedback
for the issued fork.
Only applied Catalog versions and eligibility change. Issued attempts,
accepted effects, old routes, and Learning remain addressable. Migration
qualification verifies the exact held set, seeded jobs, and availability
projection before workers run.

### Material payoff and review

Chess qualifies material answers from all legal roots in a common depth-10
Stockfish evaluation. The ordinary rule uses the 30 CP and same-winner mate
ambiguity checks and requires a qualifying detector move missed in the game.
The fork publisher uses that exact root and requires a connected material
payoff against every legal defense. Certified endings on the displayed payoff
line still apply. If that root has no proved payoff, Games keeps the finding and
Study receives no new card.

Game-generated material answers require complete, comparable Stockfish
evidence at the depth declared by their qualification lane. A separate exact
Chess search rejects any prospective accepted move that gives the defender
a forced mate in one or two. The check applies to every accepted capture,
the solver's moves in a material line and its accepted final alternatives.
An engine score showing the solver is mated cannot qualify a material answer.
An expired proof leaves worker input unsettled for retry. Short-mate exercises
come from an exact proof against every legal defense and need no score frame.
These checks take place before Catalog publication. Study continues to use
the issued content version without loading Stockfish or game evidence.

Schema 95 checks the current retained game material versions under the stopped
migration lock. It reads bounded Catalog routes, accepted answers and published
branches one card at a time with a 100-second whole-audit deadline. For a
proved opponent mate, Catalog retires the card, the existing availability
projection invalidates its future offers, and the migration records the
retirement identity. The transaction rolls back on malformed content or an
expired audit. Issued content, accepted receipts and Learning remain available.
Release qualification obtains the expected withdrawals by running the
read-only safety audit on the predecessor before migration. This applies to
the serving layouts from schema 89 through 94, whose intervening migrations
preserve the game material versions and availability. Interrupted cutover can
reconstruct the same expected withdrawals from the sealed predecessor and
the verified candidate. It
requires exact equality with the committed retirement identities and replays
only those Catalog flags through the predecessor's existing triggers before
comparing every predecessor table. Late legacy releases prepare safety under
the worker deadline before entering the writer. Apply checks that the
addressed Catalog route, accepted moves and full-line version still match
the prepared safety evidence.

A missed-capture card teaches the learner to spot and safely take one hanging
piece. When the top move is a clean detector capture and its mover-relative
score is at least +300 CP, Chess forms the set of clean legal captures of
that same piece scoring at least +300 CP. A clean capture takes at least a
minor piece and has no immediate recapture, equal-or-greater countercapture,
or reply that checkmates the learner. The set qualifies when it contains at
least two moves, includes every root within 30 CP of the top move, and the
game move fails to take the piece with a qualifying capture. A forced learner
mate takes precedence. In other positions the ordinary rule applies.

Catalog publishes the accepted roots as one versioned single-move exercise.
The preferred root supplies the displayed solution and optional comparison.
The tactic writer records the prepared answer set with the committed evidence,
so a retained mate audit can use it without rerunning capture proof.
Study grades any member of the issued set as correct and reveals the valid
moves only after an answer. A later publication cannot change the issued set,
a grade or an accepted receipt.

The schema-72 migration seeds one finite recheck of committed capture findings.
The tactic worker reuses a complete saved score frame for its exact occurrence,
or obtains a new all-root frame through ordinary engine admission. Each turn
loads one addressed finding, applies at most one Catalog revision and commits
its recheck verdict within the existing deadline and 128-row budget. The
predecessor verdict and score frame retain their own identities and remain
replayable. Recheck applies the same-piece exception when proved and preserves
other verdicts. Catalog retains prior issued content and optional feedback.
An accepted learner mate retains authority for that occurrence. A newly proved
mate in a retained recheck records that fact and withdraws active material
through Catalog. Later material publications honor it. An exercise that
superseded a capture keeps its ownership when the recheck finds no mate.
A verified learner mate can settle an outstanding material audit. A recheck
that only offers material waits for an unsettled mate audit with ordinary
backoff. If the audit withdraws a capture for lack of verified
material, a complete later recheck can establish its eligibility. A recheck
that leaves Catalog unchanged settles without Queue admission. A permanent
Study hold survives a Catalog revision.

For a fork that attacks a piece the learner could take immediately, Chess
finds legal direct captures of the attacked piece, including the move
played. A direct capture must take at least a minor piece and allow no
immediate recapture, equal-or-larger countercapture, mate against the
learner, or stalemate. When such a capture exists, the tactic worker returns
one common depth-14 frame for the fork and all qualifying direct captures,
from the same starting FEN and engine as the initial frame. A direct
capture within 30 CP of the fork or stronger takes precedence. If the
learner already played that capture, no missed-fork exercise is created.
An independently qualified capture remains eligible through Capture's
existing publication path. Retained or fresh learner mate evidence takes
precedence once accepted, regardless of material submission order. An
occurrence already owned by another exercise can skip new fork analysis.
A missing, stale, incomplete or timed-out comparison cannot publish a fork.
Once the fork clears this comparison it still needs the same proved payoff.

One background worker turn handles the root frame, up to one comparison
frame and at most two payoff frames within 30 seconds, using the existing
one-slot Stockfish admission, five-second engine deadline and 64 KiB
worker frame limit. Authority stays with tactic publication. Study, Games
acceptance, and Queue continue through their existing interfaces while
analysis is absent or waiting. Qualification verifies the fork targets.
Publication commits the verdict, versioned exercise and immutable root
scores within the existing 128-row write budget. Publishing or rebinding a
comparison leaves the legacy target array empty and preserves prior rows.

Schema 68 holds currently active, published game-derived forks from future
issuance and requeues them through the existing addressed fork recheck.
Pending rechecks use the new rule and retain their retry state. Superseded
mate and unrelated cards are excluded. Cleared forks issue a new immutable
content version, and the previous content and comparison remain readable
for issued attempts. Already accepted older worker tokens resolve through
the archived receipt with zero new effects. Older unaccepted tokens are
stale. Learning and accepted Study results retain their existing identity.

Schema 68 also moves tactic-source initialization to the Catalog card
publication and the addressed Queue reseed. The Catalog card insert
projects only the newly published source. Only Queue's tactic reseed reads
an existing tactic's availability hold, and later hold changes continue
to project through the existing owner. Opening saves and restores do not
prepare a tactic-only hold lookup through a shared Queue insert trigger.

Through schema 75, a visible, settled Again on the first step may disclose
the saved game comparison for an accepted wrong move. Reveal returns empty.
The optional read matches the issued position and answer, including the
pinned full-line solution version.

Starting with schema 76, a visible settled tactic result may disclose the
saved comparison for the issued root, including a correct solve, explicit
reveal, and a later miss. Study authorizes this from the settled attempt or
play and supplies the exact issued version and normalized root to Catalog.
A compared learner move must come from that exact root decision's accepted
action. A later move uses its own positioned evidence. Unavailable pinned
facts or a missing comparison return empty. A blind attempt, partial
solution, or pending command supplies no disclosure.

The comparison read returns saved scores and their display glyphs, with
game and attempted moves distinguished by exact root and UCI. It neither
reads nor reconstructs archived annotations. The independent lesson supplies
board clues only for the accepted miss and matching correction or review
frame. Score requests key on dataset and accepted attempt identity,
use one optional reader with the 250 ms and 2 million SQLite-step
limits, and discard obsolete responses. Neither glyphs nor comparisons
change the accepted outcome or hold continuation. Their reads do not
consult Games jobs, the engine, Queue or Learning.

An explicit review of an already disclosed solution can step over its
issued plies and temporarily hold success continuation. Its cursor is
browser presentation state and issues no Move, Answer or other durable
command. Leaving that review resumes the existing automatic continuation
for a correct result. A blind puzzle has no solution cursor or glyph read.
On repertoire cards, a badge requires the opening owner's settled learner
play or reveal at the exact revision, never automatic replay or a
still-blind next step. This disclosure distinction survives a retained
Current read. Previous serialized command receipts stay unchanged.

Move judgments for Study attempts, puzzle plies and opening revisions
also require current permission. Within the same reader transaction,
resolve the exact settled move and check its pre-move position against
Study's blind positions before reading glyph or sacrifice evidence.
Return opening_answer_withheld (409) for overlap. An unresolved or
ungraded address returns no glyphs. Preserve nonoverlapping judgments.
The optional reader retains its 250 ms, two-million-step and 2 MiB
limits. The visible board clears the optional badges on a disclosure
hint or hide, then rechecks on return and at five-second intervals.
All addresses share a browser slot with a one-second deadline through actual decoding.
No judgment can affect grading, legal input, continuation or recovery.

Checkmate is a deterministic chess fact and needs no engine. Engine
judgments are optional and use one complete comparable root frame.
Tempo marks a blunder at a 30-percentage-point drop against the best
move, using mover-relative winning chances with cp clamped to ±1,000 and
forced mate mapped to 0 or 100. A slower mate for the same winning side
does not receive a blunder marker merely for being slower. Only-move
and sacrifice labels describe the shown move and cannot change
published answer policy. A sacrifice proof requires a best or equivalent
defense that accepts the material offered by the shown move. The defense
must capture the moved piece or use a newly opened attack on a different
friendly piece. A pre-existing attack on an unrelated piece supplies no
proof.

The host batch reads bounded normalized moves through the owning Catalog
and full-line interfaces. It does not participate in publication or
acceptance. It has separate admission and a bounded engine turn, writes
only its optional evidence and resumable progress through the application
writer, and retries unresolved sacrifice proof. A refreshed engine
assessment may supersede display evidence; root and defense scores from
different engine identities cannot make a proof. Installing the schema
creates storage without launching the optional batch.

Schema 62 evaluates retained game tactic eligibility from saved evidence
under the stopped migration lock. It publishes a new version for the
qualified first move of a retained fork and withdraws unqualified cards from
future Study. Pending captures can publish through ordinary qualification.
Existing full-line versions, issued attempts, accepted results and Learning
remain readable. The preservation check reproduces the authorized tactic
changes on a disposable database and checks unrelated rows unchanged. A
retained fork with a certified payoff for its qualified root cannot be
withdrawn.

Schema 64 requires new game-derived fork versions to qualify every graded
follow-up. Chess retains the all-defense material proof and representative
defense. At the resulting board, complete depth-10 scores for all legal moves
select the unique best using the existing ambiguity rule. The selected move must
be a verified capture by the forking piece or immediate mate. A required final
retake must also be uniquely best and pass the payoff proof. The original
target squares describe the fork and do not restrict legal post-defense moves.
An unproved or ambiguous line is unavailable for new issuance.

Tactics sends the exact next decision FEN for each required search. One worker
turn has at most three searches and two follow-up frames, with a 25-second turn
deadline, five-second search limit per position, 64 KiB socket messages and a
single shared engine slot. The writer retains its two-second delivery and
128-row apply limits. Missing or failed evidence retries with backoff. Only a
complete addressed result can change the Catalog or its Queue projection.
Study and Games acceptance do not wait for the worker.

For a pending material Submit whose writer path can change availability,
Tactics rechecks the Queue-owned maintenance state in the same writer
transaction. `Preparing` defers publication. `Offer(generation)` permits it
after the same opaque generation has been offered for 500 ms. Queue's
`NoTacticOffer` permits it immediately, including an independently coherent
empty tactic lane when opening routes are unavailable. The typed
`queue_deferred` reply leaves durable work and receipts untouched. A shared
schema-92 publication yields through the one-second Busy retry path, leaving
its saved scores and payoff intact. The companion has separate read-only
offers for current and retained work. Each offer reads only its own lane.
The companion starts with current work and alternates ready lanes at turn
boundaries. When one lane is waiting, the other can use the same single
physical engine slot. Each lane retains at most one unresolved Submit frame
and replays its exact bytes before discovering more work for that lane.
A definite retained Queue deferral retries after 250 ms. An uncertain
acknowledgement retries after two seconds. Either wait leaves the other lane
eligible. Watch polls an idle lane after five seconds. Drain returns once
both lanes have a still-current empty offer and all unresolved submissions
have settled. An empty offer expires at the next poll deadline. Queue preparation leaves Games review available. Committed verdicts,
stale work and writer locks use their existing dispositions.

The stopped migration holds currently eligible published game forks using the
Catalog retirement projection. A fork still held by the short-mate or
same-occurrence capture audit waits for that owner to settle. A retained fork
keeps its hold while the qualification worker rechecks the exact version.
A learner-mate fact accepted during that recheck remains authoritative for later
material publication at the same occurrence. The historical fork evidence
remains available with its prior verdict. Mate replacement, capture replacement
or mate-audit withdrawal closes a pending fork recheck as superseded. Later
submissions for that obsolete work return stale work. Previously accepted verdicts
still replay exactly. The schema-64 migration freezes the original address and
verdict of each already committed fork finding. Submit can recover that verdict
read-only with the exact predecessor token, position and depth. Older unfinished
work must be issued with a current token.
The worker retains the verified Games root and atomically installs a new version and
restores availability when the line qualifies. An unsuccessful recheck leaves
the old card out of future issuance. Issued versions, attempts, receipts, Games
verdicts and Learning remain available. Preservation verification compares the
exact held rows and their projections against the predecessor.

Notes owns private text, revision and exact save receipts at an archived
game and zero-based ply. Games supplies an addressed move anchor. A post-answer Study check uses a completed attempt and Catalog provenance
to resolve the address. Only opening the note reads its text. Note
loading has one addressed optional read, and saves use one addressed note and
receipt through the application writer with a 4 KiB text budget. Notes are
absent from blind payloads and require no calls during Study progression.

## Published opening route availability

Catalog supplies published canonical routes to the bounded Games, Openings,
Queue and Study readers. The historical original payload remains available to
the stopped identity migration. Missing canonical context returns the consuming
operation's unavailable result. Draft conflicts preserve saved and proposed
moves without an optional witness. Reply context can return limited results.
Queue defers the affected opening target and can publish independent ready
work. Study revalidates the published route for an issued opening and replays
an accepted command before checking current content.

Schema 77 replaces the published views and advances the opening and authoring
clocks. It invalidates the prepared and captured order identities. It advances
the Catalog line revision of each repertoire with an active missing or over-budget
canonical route, fencing older Games, Patterns, variant Coverage and Study branch
evidence. It preserves committed work, issued snapshots, Learning and receipts.
An exact accepted route-edit retry returns its retained receipt before checking
whether its canonical route is still available.

Queue preserves an already accepted focus request and its independently
addressed Stop. A new exact-line Start checks one bounded canonical publication
before changing focus. Exact-line preparation and availability use the same
published route and Catalog's exact lead-in witness. A withdrawn exact line
has no available moves. A still-published line with missing or over-budget
canonical context yields unavailable preparation or availability, leaving
focus status and Stop usable.

Catalog stores a NULL indexed root and path for a route with no canonical payload
within 32 KiB. Schema 77 repairs that derived membership across current and
staged generations without changing route payloads, identity or line visibility.
Indexed browse and Drill paths, including the selected line and its cursor
check, seek available roots directly. Focus availability finds incomplete
repertoires by the same indexed membership. Interactive exact-line availability
checks at most 128 matching paths and one lookahead per witness. If that page
cannot prove or disprove the prefix, availability is unavailable.
Background exact-line preparation and order publication can seek subsequent
Catalog pages under their existing captured basis and deadline. They use the
current repertoire, practice color, root and exact move prefix through the
reply. An incomplete search leaves the affected work preparing. Issuance uses
the published, versioned route and the existing addressed validation.

A route edit reads at most 32 KiB of its addressed saved route. Repertoire replacement
planning reads at most 4 MiB of saved route text across its bounded scope. It
checks each payload against the remaining allowance before materializing it.

## Manual Games upload receipts

Manual PGN intake uses the observed dataset and one client-generated request
identity. The receiver accepts at most 128 MiB plus 4 KiB of JSON and 64 MiB of
decoded PGN within its ten-second operation budget. The browser checks these
public limits before saving a new request and keeps its exact payload while
delivery is uncertain. The independent Games job controls and Study do not
wait for confirmation of the upload.

Job Store owns the upload identity and durable receipt. On exact replay, the
stored receipt takes precedence over worker availability and admission limits.
For a decoded payload with a valid address, a definite validation refusal is
HTTP 422 `game_upload_payload_rejected` with the dataset, request and error
message. Job Store can return it only after the existing bounded receipt
read confirms the same dataset and finds no durable receipt for that
request. It performs no writes. Failure to resolve the address or check the
receipt leaves the outcome unresolved. The browser releases only its exact
matching intent on that refusal and preserves the editable PGN. A transport
error, including a generic HTTP 413, leaves the journal available for exact
retry.


## Unified interactive analysis and continuation authoring

| Operation and owner | Allowed inputs and observable behavior | Bounds, lifetime and independence |
| --- | --- | --- |
| Interactive position analysis, Tempo UI, Chess, and source adapters | One common position workspace consumes the displayed legal route, repertoire identity and learner color. Board and candidate clicks explore legal moves; Stockfish ranks the learner turn and Maia ranks the opponent turn. Source evidence is advisory. Coverage supplies the addressed authorized gap and Openings supplies authoring authority. The original move in Games is annotation. | Each visible workspace uses the existing five independently fenced sources and explicit threat operation. Hidden or obsolete scopes cancel disposable deliveries. Manual selection and authored publication need no optional engine or provider success. A withheld report or dataset invalidation conceals its positions. |
| PGN import preview, Chess | The existing bounded `POST /api/openings/pgn` accepts optional `variations: true`, validates the input, and returns normalized `main` and `variations` routes. An ordinary request preserves the original single-route response. Analysis anchors every returned route to the selected legal lead-in and preserves distinct prior draft leaves when importing a later continuation. | Branch preview admits one request on the existing preview permit with ten-second deadline, at most 128 KiB of branch PGN, existing Chess legality and expanded-work limits. No Store, Learning or Queue writes. An invalid or unrelated branch blocks the import with the original draft available. |
| Confirm a gap continuation, Coverage, variant authoring and Openings | Confirm and next uses the recorded lead-in, selected destination, all entered branches, exact dataset/report/gap and authorized preview. Opponent alternatives may coexist. Different learner replies at a canonical position require resolution. Priority authoring checks outside marks for every relevant edge, including opponent continuation edges, and rechecks the publication basis before writing. | Existing authoring deadlines and 128 affected-row online write limit apply to the entire atomic quick save. Every fresh branch must reach the authorized gap, including a scan using a transposed lead-in. Quick confirmation sends an explicit atomic-write constraint; a fresh over-budget quick save publishes zero rows. The existing separately reviewed scoped batch command remains available and accepted batch checkpoints retain their original reconstruction and receipt recovery. Variant publication reserves its receipt and preflights each branch against the remaining physical write budget before mutation. A new or multi-branch variant continuation may inherit a retained shared tail; it must identify a tail that adds or changes shared learner replies for explicit review. A legacy single variant override retains its existing shared-reentry behavior. No optional analysis failure can reject otherwise authorized manual content. |
| Save an authored line with branches, Openings and Store | `POST /api/openings` accepts optional `variations` with the same canonical root and authored starting prefix as the primary route. Prepare all supplied routes and validate all disclosed positions. Save every branch to the same addressed repertoire in one transaction, under one exact identity. | Existing deadline, body, legal-route and 128-row publication budget apply to the complete command, including receipt. A conflict or overrun rolls back all branches. For legacy single-line commands the existing payload fingerprint and receipt encoding remain unchanged. Variant authoring uses its existing bounds and linked ownership policy. |
| Retained Study detail, Study and authoring | Card analysis, marked card detail, personal tactic edits and removal previews require fresh authorization for their addressed decision or content version. On a Study change, hiding or changed disclosure basis, conceal affected routes and dependent handoffs until authorized. Restore them after settlement without replaying a command. Library carries the issued address into parked and targeted drafts. For predecessor Study and Browser drafts with no recoverable address, require explicit same-dataset permission based on absence of protected positions. New independent Browser drafts carry an explicit empty address. A draft from saved analysis keeps its original Library page or editor address and line revision, including after importing branches, editing, parking or reloading. A Study editor also retains its issued analysis address when present. Recheck each required source before displaying the draft. Reuse the addressed page or editor read budgets, with one physical read per source. A refused or changed source conceals derived moves and names while keeping exact Save recovery available. Keep pending writes in their owning journals. | Share the visible workspace disclosure observer for these workspaces. Study feedback independently reads only addressed Study card notes on display, peer change, visibility return and every five visible seconds. Allow at most one outstanding addressed delivery per detail through settlement, with the existing reader deadline, SQL and byte limits. Cancel obsolete reads and remove listeners on exit. The shared visible observer also holds its slot until fetch and decoding settle, including after timeout. |
| Saved opening editor and Similar positions, Openings | Recheck the addressed saved version and similar replies on Study and visibility changes. Conceal the affected line, nested replies and comparison variations while unauthorized. Preserve drafts by identity. Restore authorized detail without replaying saves or explicit engine requests. | Visible observers share a disclosure check every five seconds after completion and stop on exit. Both similarity requests share one physical slot, no wait, 2 KiB input, 250 ms from before JSON extraction, two million SQL steps and 2 MiB output. |
| Visible comparisons, Openings and Study | Each scan supplies an opaque disclosure basis. GET `/api/openings/consistency/disclosure` reads only dataset and blind positions to check the whole page. A changed basis requires a fresh filtered scan and retires old analysis. Retry transient scan failures with bounded backoff while visible. A route refusal conceals the affected detail and dependent editor, leaving authorized rows and independent controls usable. POST `/api/study/contrast/practice/view` resumes only the addressed manual request, checking dataset, immutable address, retained state and blind positions. Neither check starts practice, writes, grades, scans authored content or runs an engine. | One optional slot each, no queue, 250 ms including body receipt, two million SQLite steps, 2 MiB output and 8 KiB maximum POST. Each visible controller rechecks on Study changes, return to visibility and five seconds after completion, one in flight with a one-second timeout. Conceal obsolete details on invalidation, hiding or failure. Preserve unresolved commands. Restore matching authorized content after settlement. |
| Repertoire comparison disclosure, Openings application | A report scan excludes positions protected by the current Study disclosure contract. An addressed comparison or saved route requires the current dataset, repertoire, reply/line basis and unprotected pair and route positions. The addressed pair routes response supplies the exact two editor targets from the same authorized snapshot. An authoring handoff rechecks the pair address and selected side, preserving the original comparison position and reply version. | Reserve scan, offers, routes and preview separately before receiving JSON, with no queue and two seconds total per read. Engine comparisons share one nine-second admission including request receipt and final authorization. Each search uses the remaining time capped at five seconds including cleanup. The scan rechecks the disclosure basis before returning the projected pair report. New replacement previews and writer claims check affected route positions, and exact accepted receipts settle before disclosure rechecks. Hiding a comparison retires its visible projection and optional source deliveries; returning with a matching fresh addressed pair may restore the local draft. |
| Refresh visible Priority Gaps, Coverage UI | Read the first page by dataset, the next page by dataset and generation, and a selected gap by dataset, generation and ordinal. Keep one physical delivery slot per operation until the response body settles. Issue no writes on behalf of a read. A failed refresh cannot interrupt an independent addressed retry or page advance. | Poll the first page after 1.8 visible seconds. Allow one second per read including admission, with one transient retry after 300 ms. Cancel obsolete requests on hide, exit or selection change, ignore stale responses and require fresh authorization after a changed disclosure basis. A failed addressed recheck hides the gap. Preserve accepted saves and the unresolved command journal independently. |
| Advance and Lichess handoff, UI and Coverage | Confirm and next settles an exact accepted command before opening another gap. Priority and scoped scan navigation immediately consume the next candidate in the existing authorized page while refreshing the retained scan scope and order independently. Addressed inspection revalidates the proposed route against current authored replies when its basis changed, returning stale or unavailable without disclosing a retired route. Scoped reports preserve their original forecast and revision; a current authorized gap can be authored against the current repertoire revision without a new scan. A linked variant requires current effective ownership and the recorded learner decisions through the gap; a changed destination or filled gap is stale. Stale ranks are skipped, including across a requested page boundary. A newly published order takes effect at navigation when the active position has an addressed rank in the loaded refreshed page, or at Back to list or accepted Save. If the active position is absent from an incomplete refreshed page, Previous and Skip continue through the retained authorized order and inspect each addressed candidate. If the active position is confirmed absent from the complete refreshed report, Skip starts at its first remaining candidate, while Previous continues through the retained authorized order. The current authorized board and unsaved draft stay in place until navigation. Opening Lichess makes a paste field available and keeps the unsaved draft in the original tab's authorized analysis scope. Imported branches can be inspected before publication. | Both page types contain at most 30 rows per delivery, with one continuation page and one addressed inspection in flight at a time. Scoped gap inspection uses a separate optional reader (250 ms including admission and delivery, 2 million SQLite VM steps); base revalidation reads only addressed learner decisions and the terminal reply for that repertoire. Linked variant inspection uses the owning effective repertoire resolver with its existing bounded selected-base and local-variant route budget, at most 100,000 replies, 100 local lines, 2,000 base routes and 100,000 base plies, and the same deadline. Expired or unresolvable work returns a neutral unavailable outcome without disclosing unrelated variant moves or positions; no model or provider is invoked. Candidate navigation is bounded by the published row count. Retained reports cannot apply a stale opening order or admit a new batched continuation against a stale revision; exact accepted batch and save receipts retain their existing recovery path. A changed generation during pagination requests the new authorized list; a changed disclosure basis or dataset retires the old view. Tab hiding retires disclosed positions and optional deliveries. Returning requires compatible addressed authorization before restoring the draft. Late receipt or optional results cannot replace another selection or clear a newer edit. A failed follow-up scan or ranked page read leaves the accepted receipt available and can be retried independently. |
