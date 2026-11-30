# Lean operation contract

Tempo #104 used `4f97e742b0f259ba3c26109d69aa365d570439f8` on Lean schema 2 as its baseline. Keep live data, first-answer Good/Again, FSRS, the repeat deck, opening preferences, provider imports, and scanner-driven tactic publication. This contract governs Lean. The older structural-cleanup contract remains evidence for the predecessor.

The [daily Study queue contract](lean-daily-queue.md) supersedes the prior selection and prepared-membership rules for the daily queue increment.

| Operation | Owner and permitted facts | Effect and lifetime |
| --- | --- | --- |
| Study resume and Next | Study identifies the active attempt. Queue uses the committed deck, prepared availability, due times, previous card kind and saved new-opening policy. | Resume first. Check at most 32 prepared entries and hydrate at most one definition. Missing or stale membership means preparing. Done requires a complete exhausted order. No catalog fallback. |
| Answer | Study validates dataset, attempt and immutable submission. Chess grades the issued moves. Learning computes FSRS. Queue draws and places Again. | Store atomically accepts one grade, schedule, receipt and repeat obligation. If fresh membership is unavailable, the obligation retains its original draw and blocks only subsequent issuance until placed once. Saved answers replay before current-attempt checks. Prior accepted response encodings remain readable. |
| Prepared membership | Store captures the revision and owns publication. Queue owns ordering. Use card identity, kind, active status, due or unseen state, saved rank and reservations. | Apply addressed deltas in the original mutation. Initial seeding and its cursor commit together in turns of at most 128 affected rows. While seeding, every authoritative mutation updates its addressed entry in the same transaction, including inserts behind the cursor. Only an exhausted cursor may mark the queue ready. Any future builder that computes from an independent snapshot must fence publication against that snapshot’s original revision. Never use stale membership to issue new work. Use exact Lean due times, with no new calendar or review policy. |
| Games | Provider adapters supply normalized games. Runner owns checkpoints and retries. Scanner returns versioned observations, and Tactics publishes puzzles through its existing intake. | Archive acceptance, scanning and publication have separate durable progress and retry. Status reads never advance jobs. No provider, scan or optional enrichment gates Study acceptance or issuance. |
| Content and settings | Chess validates submitted content. Openings owns the repertoire destination, position and one-active-reply rule. Settings saves one authoritative value per preference. | Ordinary online content saves that would change more than 128 rows reject atomically. The explicitly approved Study reply edit below has a separate background path. Settings and catalog mutations update only their addressed facts and affected projection. Large Games uploads retain the 64 MiB limit and run in bounded, resumable batches. |

The runtime has one write connection, at most eight waiting proposals, two seconds to enter execution, and at most four foreground turns ahead of a waiting background apply. A claimed proposal can finish after a disconnect. Parse, network, ranking, and scanning run outside write transactions. Offline writers acquire the same exclusive database lock as the service. Ordinary JSON uses the 16 KiB budget. Deliberate PGN inputs have a separate bounded path. Online applies count all affected rows, including projection changes.

Display titles, provenance, optional game metadata and equivalent representation do not change acceptance or queue policy. A changed authoritative due time, card availability, saved rank or committed repeat position may change selection. Qualification uses the real HTTP and browser consumers, read-only SQL access checks and row budgets, writer contention, restarted imports, and original pending Answer envelopes from the preceding installed build on disposable data.

## Explicit approval for oversized Study opening edits

Openings owns the requested reply change and its continuation impact. Preview
uses the currently displayed completed opening decision, stable repertoire,
saved reply and authored revisions. Its complete impact is addressed by a
preview digest of canonical before and after routes and their disposition,
and delivered in pages of 25 saved-line identities. Presentation
labels, optional analysis, provider data and unrelated repertoires have no
authority. The approval submit body is limited to 256 KiB and requires exactly
one approval for each affected continuation. The existing conservative writer
estimate determines whether Review requires approvals above 128 writes. If
that estimate falls within the ordinary limit before admission, the submit
is rejected as stale and Review can preview again. After admission a job may
still apply if its estimate falls below 128. Openings also uses that
conservative estimate for the 4,096-write admission and apply guard. An edit
above the estimate ceiling is unavailable even if it might perform fewer
actual writes.

Store accepts one queued or applying edit per dataset. The dataset and immutable
submission identity resolve retries before preview freshness checks. Approval
does not depend on which card Study displays after admission. The worker
revalidates the retained completed decision, active reply and authored revisions,
and prepares outside the writer using the existing opening planner work bounds.
If the worker is unavailable, new submissions are rejected before admission.
Preparation for preview, impact pages and admission checks the same
ten-second deadline through SQLite and route replay. Status only reads the
request record. Restart resumes an accepted request.

An explicitly approved background publish uses the existing fair writer and
checks at most 4,096 actual writes including downstream effects and the saved
receipt, including when a single rewritten line exceeds 128 writes. The worker
has one physical slot and a ten-second attempt budget from discovery through
publication. SQL work and route replay check the deadline, and each writer
admission waits at most two seconds within that attempt. Preparation reserves
the final two seconds for writer admission. A failed attempt records the
terminal status in a separate metered writer turn with no content writes. If
restart interrupts that turn, the pending job is revalidated before any apply.
Failure rolls back all authored, Learning and Queue changes. A changed basis
requires a new preview.
Successful publication archives affected lines, preserves retained Study history,
and retires a reply only when no surviving authored route supports it.

## Study and pack continuation after a correct result

Study presentation advances a server-confirmed correct completion using its
dataset and attempt address. Opening lines use their existing run revision
and Leave receipt. Pack presentation uses the accepted play, current catalog
revision and the selected pack's ordered members, preferring an unfinished
play before starting a new one. A completed pack returns to its own progress
view. Practice returns to browsing. Titles, game context and optional
analysis do not participate.

Each visible exercise has at most one 800 ms completion timer and one
continuation in flight. Capture, explicit review and hidden tabs suspend
timers. Navigation cancels them. Study retries the same addressed Next
after queue preparation at 300, 900 and 1800 ms, then exposes an explicit
retry. It retains its opening Leave identity through Next. Packs use the
existing indexed Start journal and save the accepted play before resolving
the matching command. Restore an issued play by dataset and play identity.
Restore its selected pack against the current catalog revision and
matching membership. Catalog views have bounded reads and an unavailable
view does not block the issued play. Existing commands own
acceptance and replay. Presentation creates no grades, eligibility or
schedule updates.

## Opening Study playback speed

Settings owns one saved speed per Lean installation. Desktop Settings writes
`normal`, `slow` or `very_slow` through `POST /api/settings/opening-playback`.
The request is at most 1 KiB and the foreground writer updates one addressed
row. Repeating the same value preserves that value. Desktop and authorized
private browsers use the same read-only GET. The read has its own physical
slot, 250 ms deadline and one indexed row lookup. Schema 34 seeds Normal
on first creation and upgrade from older releases.

Study presentation consumes the last confirmed speed and defaults to Normal
before the first successful read. Normal waits 260 ms per single-answer
lead-in ply and 100 ms per opening-line arrival, reply or replay ply.
Slow waits 500 ms and Very slow waits 750 ms in either path. A mounted
Study view or desktop Settings reads on entry and on returning to the foreground,
with at most one pending read and no polling. Interrupted and unavailable
reads retain the last confirmed value. Study keeps at most one pending ply
timer and cancels it for an obsolete position, closed view or suspended
playback. The issued move order, piece animation, answer and continuation
commands, grades, receipts and completion pause follow their existing rules.

## Standalone position analysis

The Stockfish library owns position analysis and the CLI is its first
consumer. The Lean runtime does not depend on the library. Scope is standard
chess FEN and per-request analysis evidence. Callers own any blunder
threshold and product action. Repeating a request starts a fresh search and
does not create a saved result.

| Operation and owner | Inputs and effect | Independence, limits and lifetime |
| --- | --- | --- |
| Evaluate a position, Stockfish analysis | Accept one complete standard FEN and typed depth and coverage. All legal moves are the default. The caller may ask for the top 1–10 or a distinct legal candidate set. A successful reply carries the engine version, engine-ranked lines at one completed depth, and White-relative centipawns or mate winner and distance. Zero legal roots yield a terminal result without a process. | One physical slot per shared instance, immediate admission, five-second startup and search deadline, one Stockfish thread and 16 MiB hash. CLI input is capped at 16 KiB and engine output at 4 MiB. Cancellation and failures retain the slot until the child is reaped, including when the caller runtime shuts down. Results are transient. Callers own thresholds and product effects. |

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
| Committed repeat lookup | Queue reads the saved repeat slots and active card identities. | Slot and active state determine the result. Catalog growth outside the deck adds no work. Next still hydrates one issued card. |
| Study context and Games status | Each reader serves only its own read operation. Context is addressed by attempt, and status reports durable jobs. | Each family has one physical slot, immediate admission, zero SQLite lock wait, a 250 ms deadline and a two-million-step budget. Failure or browser cancellation has no durable effect. The browser drops obsolete reads by identity or visibility. |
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
| Repertoire picker | Openings owns the existing repertoire and practice-color identity and the first authored line as its display example. | The editor reads 50 choices per indexed page with a separate physical read slot, 250 ms deadline and two-million-step SQL limit. A selected choice survives refresh, and branching uses the saved opening's exact repertoire and practice color. Migration seeds the durable projection and an opening save applies its projection row in the same transaction. The projection write counts toward the online row limit. |

Local filesystem calls retain their physical worker until they return.
The turn deadline prevents new work after expiry. A successful claimed
write is interpreted by its durable result.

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
| Games worker readiness, application and Store | The Games worker becomes available after opening its reader, recovering pending jobs, and preparing the provider client. Its readiness ends when the worker stops. Games staging or Games thread startup failures leave archive reads, Study and health available. Book recovery starts independently. | Availability gates new imports, uploads, comparisons, and retries before durable admission. A matching accepted import or comparison remains recoverable while the worker is unavailable. Live capacity still applies with a ready worker. The explicit deferred qualification mode keeps its existing admission behavior. |
| Daily game sync, Games and Store | The Settings toggle enables incremental import for saved provider accounts. At 11:45 p.m. server-local time, the Games worker targets the upcoming Study day. On wake or startup it can catch up for the current day. Each saved account gets one admitted incremental job per target day. Reuse a matching queued incremental job with no fixed cutoff unless it already served an earlier target day. Defer while that account has an import with a fixed cutoff or a full import active, or while capacity is unavailable. | Read at most two accounts per minute and use the existing two-second background admission and four-job capacity. Accept the job and day receipt together. Restart, duplicates and a backward clock keep the prior receipt. Provider failures use existing job Retry and the next day uses the retained checkpoint. Manual imports remain available. Study builds at its normal time using published effects available at the cutoff and applies later effects through existing eligibility rules. Study never reads game-sync status or waits for it. |
| Study counts | Queue retains its current due, unseen, pause and committed-work semantics. Store uses one read snapshot. The UI renders each total as exact through 10,000 and as 10,000+ above it. | Read at most 10,001 candidates per kind and eligibility class, plus bounded committed work. The wire uses a number for an exact total and `{"at_least":10000}` for a capped total. Rank and display changes have no effect. This read is never required to issue or accept a review. |

## Schema-7 Game and Answer representations

This increment starts from the installed schema-6 Lean release. The
following rules apply to its replacements and to the predecessor state
they interpret.

| Operation and owner | Inputs and effect | Independence and lifetime |
| --- | --- | --- |
| Archive, Games | Normalize one finished orthodox mainline from manual PGN, Lichess or Chess.com. Compare normalized players, learner side, full starting position and moves. Compare UTC day, UTC time paired with UTC day, local date and non-placeholder round only when both records know the same fact. Numeric and named rounds are normalized at intake. Select the compatible row with most shared facts, then lowest rowid. Conflicting known occurrence facts create a distinct game. | Links and display text cannot choose the game. Missing facts can be filled without rekeying. A known result fills a historical unknown; contradictory known results reject the incoming record and advance its checkpoint. Keep historical IDs and unlabelled dates. Encode moves in a bounded versioned binary payload and use at most 16 indexed occurrence probes. |
| Detection, Games runner | Give each versioned detector the addressed game. Comparison also receives a coherent set of authored reply/version facts from Openings. Capture uses only the game. Commit a sealed result and its cursor before applying batches. | Apply at most 117 observations and 128 affected rows per write, including queue trigger writes. Retrying a sealed turn uses its exact facts. Failed work does not undo its sibling. Versioned findings coexist; Tactics retains its original game/ply publication identity. Replay and the Stats qualification consumer use the same Game reader. |
| Answer, Study | Translate predecessor wire into a dataset, attempt and explicit play or reveal. Study accepts the first valid action once and replays exact intent. Store records a typed accepted receipt with the original repeat disposition in the Learning transaction. | A display edit and optional Games failure have no effect. Legacy receipts retain their original interpretation. The browser journals each intent durably before sending, clears only matching resolution, and retries Next separately. Incomplete success replies retain the intent, and display context stays optional. Imported predecessor envelopes retain their original request. |
| File staging, Games I/O owner | Reserve bounded capacity before staging; pass only an ID and memory-only lease to the writer. Reclaim after all leases finish and a fresh indexed durable-reference check succeeds. | No cleanup I/O runs under writer admission or on the writer. Keep two foreground staging slots and one worker slot, with four provisional/orphan file reservations and at most 256 MiB. Retryable exhaustion affects staging; uncertain ownership retains the file. |

## Schema-7 bounded browsing

The application admits each interactive read into its own bounded reader.
Games owns archive and replay, Openings and Tactics own their catalogues,
Settings owns saved preferences, and Study owns current-attempt projection.
The route, cursor or record identity determines which addressed facts the
reader loads. Reads make no durable changes. Archive display text cannot
influence identity, grading, selection, or durable jobs. The UI owns
cancellation, invalidation, and the current page or selection.

Each read family has one physical slot, immediate admission, zero SQLite
lock wait, a 250 ms deadline through serialization, two million cumulative
SQLite steps, and a 2 MiB JSON response limit. Study context and the optional opponent-move lookup use separate slots.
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

| Operation | Owner and permitted facts | Independence, limits and lifetime |
| --- | --- | --- |
| Qualify one suggested solution | Chess accepts the validated position, proposed legal roots and scores for all legal moves from a single depth-10 search. An alternative at most 30 CP worse, or preserving the same forced mate, makes the position ambiguous. The best move must be a detector candidate. | The outcome is independent of the motif and display data. Incomplete, terminal or inconsistent evidence cannot establish a verdict. The same rule can serve other generated tactics. |
| Apply one game finding | Games supplies the original game occurrence and move. The catalog publishes only a qualifying capture that differs from the played move. The existing writer validates the exact dataset, detector finding and rule identity, then commits evidence and the catalog or queue change together. | Fresh findings wait for evidence. Existing cards keep eligibility until evaluated. Retirement excludes future issuance and repeats, while narrowing preserves identity and old issued answers. Accepted receipts are replayable. An exact re-delivery or archive rescan retains the committed verdict. |
| Supply analysis | A separately launched worker shares one admitted engine slot with a five-second search deadline per position. Tempo exposes a private owner-only Unix socket with 64 KiB messages and background writer admission. | The server never launches Stockfish. Worker loss does not block Games acceptance or Study. A transient failure requeues with backoff, and late results are checked against the addressed work token. |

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
| Gap review and picker, Coverage and Openings | A report and gap address selects optional analysis. A valid reply can stage a legal move. Malformed or unavailable evidence leaves the existing draft and manual authoring available. A repertoire choice is its saved ID and practice color. | Browse admits one 50-row keyset page at a time. Later pages require an explicit action, and an off-page choice or report label uses an addressed point read. Page and point results are disposable and cannot settle Save or Apply. The Stockfish budget is five seconds within a 5.75-second review deadline. |
| PGN intake, Games and authored Tactics | Give each route one receive permit. Exhaustion returns a typed receive-capacity error on that route before writer admission. | Keep two aggregate receive permits, the existing byte limits and ten-second receive deadline. Completing a Games turn reserves the exact released file against the four-file and 256 MiB staging budget before clearing its durable reference. Cleanup checks leases and the indexed job reference before unlinking. Startup accounts for crash orphans in batches of at most 32 entries. Quota pressure uses the existing rotation with unchanged checkpoint. |
| Full-line activity and browser delivery, Study and Tactics | Every nonempty Study Current and Next projection carries the issued activity mode. Invalid or contradictory mode or payload displays recovery and emits no alternative command. Every full-line Move, Reveal and Tactics Start journals its exact immutable intent before delivery. Matching valid replies and typed terminal decisions settle only their own intents. Move replies add the addressed issued position before the submitted step. The browser verifies that the reported transition yields the returned board before accepting it. Full-line live projections carry the complete legal input for the current solver board. Terminal projections carry an empty input list and display the issued solution at the reported step. | Existing request shapes and saved receipts remain readable. The server reconstructs the before-position from the immutable issued route on exact replay. The new journal carries pending intents across tab close, and imports a surviving predecessor tab's exact journal before removing its session entry. A tab already closed before upgrade has no session envelope to import. Acceptance and subsequent reads or Next retry separately. Display titles and optional data do not determine commands. |
| Opening line identity, Chess and catalog | Chess supplies full canonical starting FEN and ordered canonical moves. Existing-line identity uses repertoire, practice color, canonical route and start ply. Equivalent submissions reuse one representative independently of display name. Explicit New creation retries with the same creation name and canonical route reuse the root. Distinct names on New retain deliberate separate repertoire creation. | Keep the root when present, otherwise the earliest saved row. A group with an active member retains one active line even when its representative was archived. Preserve the prior archive flag when transferring that state. Historical alias rows keep their IDs, names and routes and cannot independently authorize writes. Reconciliation does not change the accepted reply set, Learning, deck, or semantic revisions. A distinct authored route or retirement still changes freshness. Stop managed cutover if inventory requires a cross-repertoire or Learning merge. |
| Gaps acceptance and batches, Openings and Store | Replay accepted Save, replacement and Apply receipts by original identity. A partially completed predecessor batch resumes from its saved cursor and original completed line IDs. New completed lines contribute the actual resolved IDs. | Keep the old accepted encoding. Progress and line IDs commit together, and the final receipt commits with completion under the existing 128 affected-row limit. A current authoritative repertoire change still fences an unaccepted replacement or batch. |

## Captured puzzle assessment in Lean

| Operation and owner | Allowed inputs and observable behavior | Bounds, lifetime and independence |
| --- | --- | --- |
| Publish a Capture solution, Catalog and Store | A validated solver-first main line and the card identity from the accepted Capture bind one immutable solution version to that card. Commit the catalog entry, binding, capture priority and receipt together. | One addressed card and its bounded route. Repeat delivery resolves the original receipt. Schema 30 backfills from retained Capture receipts and their authored routes. Preserve active attempt identity, previously accepted grades, due dates and queue order. Missing or conflicting saved routes abort the upgrade. |
| Issue and grade a captured puzzle, Study, Chess and Learning | Study uses the published binding at issuance. Chess advances through the saved main line and accepts the existing equivalent final checkmate. A correct non-final move advances without a grade. Good requires completing the line. A legal miss or reveal saves Again and uses the existing repeat policy. | A new attempt pins one version. Titles, backlinks and import format do not choose the activity or award credit. The normal Study schedule updates once on terminal acceptance. Existing issued attempts retain their original command and replay contract. |

## Schema-19 Games repertoire feedback

| Operation and owner | Inputs and durable effect | Bounds, lifetime and independence |
| --- | --- | --- |
| List eligible repertoires, Games and Openings | Address an archived game and use its learner color with Openings' repertoire choices. Read one color-indexed page and optionally the retained choice by ID. Titles label choices. | 50 choices and one lookahead, one addressed retained choice. No job or content mutation. |
| Request a comparison, Games | Address one game and eligible repertoire. The request carries the observed Openings revision and work generation. Reuse a queued or running pair. A stale request or already current result returns the latest identity without enqueuing. Retry resumes the pair's sealed work when present. Temporary file-access failures retain the sealed basis. Positively missing or invalid content can be recomputed on explicit retry. | At most four active pair jobs, a separate cap within the existing Games runner and writer. One work generation and one completed report per pair. Comparison cannot block archive acceptance or depend on capture analysis. |
| Compare and publish, Openings, Chess and Games | Snapshot the authoritative reply revision and the addressed replies for all learner occurrences. The pure comparator uses canonical positions and legal moves, with the existing single-active-authored-reply policy. Absent, unresolved, and unusable replies are unassessed. Publish a whole completed report with the original move and answer facts. | At most 512 learner decisions and 256 KiB sealed per pair. One existing Games turn per prepare or bounded apply. Checkpoint the legacy mismatch projection in batches of at most 40 decisions. Publish under the exact job generation and sealed checkpoint. A failed replacement preserves the completed report. Capture and optional Study context keep their existing boundaries. |
| Traverse and read, Games | Imports and explicit backfill feed the same pair work. Use the existing archive cutoff and indexed game and repertoire positions. Feedback reads compare the completed basis with the live authored-reply and comparator versions. Recent jobs' new-findings counts remain capture counters. | Visit one addressed pair per feeder turn and advance after it completes. A scoped Retry only requeues its own pair. A feedback GET reads one addressed result with the existing 250 ms, two-million-step and 2 MiB read bounds. Poll only for the visible game and repertoire; obsolete replies have no UI effect. Historical mismatch-only evidence supplies no denominator. |

A relevant reply edit can change outcomes and marks an older report outdated.
Display titles, rank, Learning, provenance, and equivalent moves into a position
leave the comparison basis unchanged. A repeated position at a new ply remains
a separate learner decision. The browser uses the archived learner side and
zero-based pre-move ply for replay. Ordinary Study Next and Answer never read
feedback. No comparison writes Learning, attempts, receipts or queue state.

## Review an opening move from Study

| Operation and owner | Accepted rule | Version, work and failure |
| --- | --- | --- |
| Mark and open, Study UI and Study | Marking only holds the addressed opening card after its accepted answer. Existing Reveal grades Again. The active, completed opening attempt supplies its issued answer. Title, authorship and evidence never determine grading or scheduling. | The mark is in-memory and attempt-scoped. No new wire fields on existing Study commands or receipts. The optional review starts only when opened. |
| Compare saved reply, Openings and analysis readers | Show the current authored reply only when it matches the issued answer and a saved route proves authorship in this repertoire. Show a score for every legal root and similarity from another canonical position in the same repertoire and practice color. Route labels are display data. | Fence each independent optional source by dataset, attempt, answer identity and the reply and line revisions. Existing 250 ms optional reads and five-second engine slot apply. Missing evidence has no effect on grading, preview or Save. |
| Preview and confirm changed reply, Openings and Store | A legal different reply uses the existing continuation and conflict rules. Removal truncates every route which authors the addressed reply before its first owned occurrence. Retire only unsupported reply versions. The user confirms the exact before/after impact. | Requests are at most 16 KiB. Reuse the bounded content preparation slots, ten-second preparation wait, route limits and one 128-write transaction. An over-budget or stale plan has no durable effect. Verify the completed attempt and revisions again at commit. Commit the receipt with the change. Exact replay resolves before current-state checks and produces zero new writes. Accepted Study history is retained. |

## Private Lean web access

The active Lean profile exposes the private Study, Tactics and Capture
workflows approved for the managed Tailscale Serve deployment.
[Tempo #150](https://github.com/tempo-v2/tempo/pull/150) · [Study additions](lean-daily-queue.md#add-new-cards-for-today)

| Operation and owner | Authoritative inputs | Effect and lifetime |
| --- | --- | --- |
| Admit requests, Lean HTTP | The dedicated loopback listener checks the configured HTTPS authority against both Host and Serve’s forwarded Host, the forwarded HTTPS protocol, and the configured owner’s Serve login. Each required header must match exactly once. GET and HEAD accept absent Origin or one exact match. POST requires one exact configured Origin. | Invalid admission or a public Funnel request gets 403 before dispatch. The private router exposes the packaged shell and assets, health, and the shared Study, Tactics and Capture routes. Its Study routes include the Add more POST and addressed receipt GET. Games, Settings, opening review and authoring, and other desktop-only routes stay on the local listener. |
| Board sounds, browser Settings | One boolean per browser origin, stored under the existing Board sounds preference. Both shells use the same sound controller and Settings control. | Private Settings is browser-only and makes zero Settings API calls. A successful save updates open tabs on that origin and survives reload. If browser storage is unavailable, the change applies in the current tab. Other origins and durable Study state are independent. Muting cancels pending and playing cues. |
| Resume and save, Study, Tactics and UI | Both interfaces use the same serving process, writer, dataset, active attempt, Learning, catalog and durable receipts. Existing addressed commands, request limits and authorization for Study feedback apply. | The browser keeps pending journals within their origin. Lost delivery retries the original command. After confirmed acceptance, retrying Next only requests Next. Viewport, tactic title and optional source presentation do not affect admission or accepted state. |

## External opening misses

| Operation and owner | Authoritative inputs | Acceptance, recovery and bounds |
| --- | --- | --- |
| Preview a selected miss, Games and Openings | An explicit manual event and active opening card, or a canonical archived game, explicit same-color repertoire, current completed comparison, and differing learner position. Use canonical chess position and move identities. | Read only. Return exact target, lifecycle, authored and Learning versions, and the introduced or unseen branch. Keep source dates and notes as evidence. A report may be absent or stale. Compare or refresh it explicitly. |
| Apply one miss, application, Learning, Queue and Store | Dataset, finalized request fingerprint, semantic event key, current exact target and Learning expectations. The semantic key uses manual event UUID or canonical game, repertoire and position. | Look up exact and semantic receipts before source preparation and again inside the single writer. A newly accepted introduced target uses ordinary FSRS Again at server acceptance time, coalesces repeat work and may add parent priority. An unseen target adds priority only. A same-target introduced unanswered attempt blocks acceptance. Commit the effects and immutable receipt together. Use 16 KiB inputs, 32 KiB receipts, 128 trigger-inclusive attempted row effects and 2 million SQLite VM steps. Save the original draw on deferral. |
| Read or cancel a goal, Queue and Store | Dataset and exact goal ID. Goal state is independent of its acceptance receipt. | Status reads bounded current progress, no more than 20 next cards and the total remaining. Cancellation is idempotent and withdraws authority over future uncommitted introductions. A grade, committed slot and historical receipt survive. |
| Apply a batch, Python HTTP client | A reviewed manifest of up to 1,000 explicit events and a journal of finalized payloads. | One request in flight. Preserve identity across uncertain delivery. Advance the known schedule version only from a newly accepted Again in this batch or its exact replay. Imports, comparisons, reports and browsing never apply misses. Manual acceptance and ordinary Study remain independent of Games, providers and optional ranking. |

The schema migration inventories duplicate card obligations and persistent
deck/obligation overlap before changing queue constraints. A restore may omit
later accepted receipts. Stop stale manifest replay and reconcile against the
retained ledger before explicitly preparing unresolved events again.

## Opening book miss recovery

| Operation and owner | Semantic inputs | Result and lifetime |
| --- | --- | --- |
| Evaluate a book departure, Games adapter and Chess | Canonical mainline with archived learner side, exact authored line prefixes for that side, and active versioned replies | A matching reply on any remaining line follows the book. An unfamiliar opponent move ends the walk. Only the first learner departure is eligible, and only when one reply identifies one exact active card. Repertoire titles, comparator reports and later transpositions do not decide the result. |
| Prepare a thirty-day backfill, Games worker | Fixed study-local calendar window, preparation time, archive ordinal cutoff, and authoring generation | Read bounded archive pages and persist outcomes and exact candidate previews. Unknown dates are counted separately. A changed book invalidates an unfinished preparation. Status is a bounded read. |
| Apply a book miss, existing application, Learning, Queue and Store | Exactly selected book event and current target, authoring, Learning and Study preconditions through the existing opening-miss command | Reuse archived game, repertoire and position receipt identity. Persist one terminal book disposition per game. Ordinary Again and introduction priority keep their existing owners and retry semantics. An active question or stale Learning is reported for human review. |
| Automatic processing, Settings and Games worker | Explicit saved opt-in, frozen archive boundary and current book, restricted to newly archived games within the forward date rule | Prepare and apply through the same commands. Disable stops new automatic acceptance. Neither import nor its comparison publication depends on Learning or recovery. Existing explicit miss APIs remain available. |

## Study attempt ownership and recovery admission

| Operation and owner | Authoritative inputs | Effect, independence and lifetime |
| --- | --- | --- |
| Answer and context, Study and Store | The addressed attempt's stored assessment kind, the existing activity surface, and the operation's existing identity and acceptance checks. | An external opening-miss assessment is rejected with the existing wrong-surface conflict. An ordinary Answer or exact replay uses Study and Learning state independently of opening-miss receipts. Titles, source evidence, and the state of the recovery worker do not determine the surface. Store records the kind at creation; the fenced migration backfills from retained unique assessment links and verifies the predecessor marker agrees in both directions. Existing IDs, outcomes and wire replies survive. |
| Schedule book recovery, Games and application composition | The saved run, archive cursor and authoring basis, and the saved opt-in for automatic acceptance. | One separately scheduled worker owns recovery reads, computation and retries. Games import and comparison claim and publish their work independently. Recovery uses its existing 15-second turn, 32 MiB capture and page limits, and at most one outstanding proposal to the same application writer. Each recovery write turn has at most 128 trigger-inclusive effects and existing opening-miss acceptance retains its VM budget. Shutdown cancels unclaimed work and lets a claimed transaction resolve. Restart resumes the existing durable cursor and exact command. |


## Study context isolation and HTTP storage access

| Operation and owner | Authoritative inputs | Result, bounds and recovery |
| --- | --- | --- |
| Read completed Study context, Study | Addressed attempt, its stored assessment kind and completed result, and the issued opening context or source identity. | Establish eligibility before any Games lookup. Serialize the base context within the existing 250 ms read budget and 2 MiB reply limit. Reserve 50,000 of the existing two million SQLite VM steps for Games enrichment. Preserve the existing response fields and wrong-surface decision. |
| Enrich completed Study context, Games | The exact position, repertoire and answer version from that issued context. | Search the indexed mismatch projection with a distinct reader slot, zero SQLite lock wait, the reserved 50,000 SQLite VM steps and the remaining context time, capped at 50 ms. A matching result can supply game, ply and played move. An absent, failed or unavailable lookup returns the authorized base response. The browser reads the preceding move independently. Neither read accepts or advances Study. |
| Dispatch an interactive command or read, HTTP and application | The route's typed command or addressed query, with the existing dataset, attempt, day, version and receipt rules. | Each HTTP route extracts only its named operation. Application handlers that coordinate reads and writes receive typed Store capabilities bound at composition. SQLite callbacks remain within the Store adapter and dedicated persistence owners. Existing writer admission, transactions and read budgets apply. Existing durable effects, replay and endpoint shapes apply. |

## Rooted daily opening Study

[Tempo #162](https://github.com/tempo-v2/tempo/pull/162) introduced rooted
opening Study on desktop and private web. The position card and exact issued
answer own Learning. The original release ended at the final eligible review
or introduction. Andy's November 30 clarification restores that boundary:
practice the tested move in its learned context and stop there. The corrected
contract below supersedes schema-35's full authored endpoint requirement.

| Operation and owner | Authority, effects and recovery |
| --- | --- |
| Prepare authored membership, Openings and Chess | Use the saved repertoire, canonical legal route, practice color, authored start ply, position and active reply version. Keep known replies before the authored start playable. Only the authorized training scope can teach a new card. The required daily worker captures within 32 MiB, processes 15-second slices, writes in bounded batches and publishes a fenced due generation. An incomplete route projection leaves opening work preparing. |
| Select an opening exercise, Queue | Resume active and then committed work first. Use ordinary mix, kind alternation and rank for the fresh anchor. Read at most 32 indexed candidate routes, each within the existing 1,024-ply authoring limit. Choose most eligible work, then fewer other prompts and canonical route order. A blocked original can end or disqualify a candidate. A fresh opening without a safe route uses its prepared direct position. Unrelated ready work remains available while opening preparation is pending. |
| Issue or advance, Study and Queue | Hold up to six exact original due versions at a time. Renew the bounded window inside the same exercise. Only the current prompt is issued. Charge an eligible guided introduction at issue after its exact selected parents are learned. Leaving preserves an already-issued Teach and releases still-valid unvisited claims. Changing a future member preserves completed effects and fences the affected continuation. |
| Accept and grade, Study, Learning and Store | Due and guided steps apply normal Good or Again. First blind recall of an introduced non-due reply accepts correct input without Learning and grades a qualifying miss with ordinary Again. Setup without a licensed card, correction, implicit replay and explicit practice have no Learning, repeat or allowance effects. Opening Study Again also records the next local Study day for the exact reply version. A successful same-day retry preserves it. |
| Resolve and present, Study and Browser | Exact accepted receipt lookup precedes live checks. Each accepted assessment, its progress, accounting, repeat and receipt commit together. A rooted Current read hydrates its addressed step. The browser animates the first opponent move from the saved root and replays only same-day exact presented moves. Reveal exposes one current move. Desktop marks edits for completion, and private Study uses the same controller without desktop edit authority. |

Commands use the existing 16 KiB limit, 32 KiB stored receipt limit and
128 trigger-inclusive effects per accepted step. Current and progression
use one addressed published position and the held window. Explicit
practice validates the addressed route it repeats. First-blind presentation
is scoped to dataset, authoritative local day, exact reply version and
played or shown movement. A predecessor record without exact move and
version evidence permits only ungraded practice for that day. Schema 33
preserves preexisting schedules, committed work, command envelopes and
receipts. Study work remains independent of optional models, engines and
Games.

### Context through the final tested move

Queue chooses the fresh anchor from due reviews and eligible introductions.
Among its bounded candidate routes, prefer the existing eligible-work rank
through the final included review or selected introduction. Neither a learned
nor an unlearned suffix adds required prompts. End on the tested learner move,
without its following opponent reply. Missing route preparation yields the
existing preparing result; an already issued step keeps its acceptance rules.

Selection reads prepared route membership and addressed Learning, version,
obligation and daily exposure facts. An unintroduced, unselected learner move
cannot become blind rehearsal. Stop at the first unsafe contextual position
or unassessable original. Keep preceding work only if it includes the selected
anchor; otherwise use the existing safe direct-position path. Preserve the
32 candidate, 1,024 authored ply, six held review, 32 MiB preparation and
128 attempted-write limits. No new scheduler, graph service or optional
model dependency is introduced.

New runs start at the saved root and use per-position contextual replay.
On the first blind occurrence of an introduced, non-due reply, correct recall
saves progress only; a qualifying miss uses ordinary Again. Accepted progress
records exact local-day exposure immediately. Later shared prefixes and
transpositions replay automatically, even if the first branch was left before
its target. The record is exposure, not proof of successful recall: teaching,
Reveal and correction can also show an answer. Scheduled work takes precedence
over contextual replay, which cannot consume a separately owed Again retry.
An accepted alternate in a new bounded run keeps its grade, ends the current
exercise and releases untouched work; no opponent continuation is invented.

No new schema or wire mode is required. New runs use the established bounded
rooted mode and do not consult or publish whole-route completion for skipping.
Retained schema-35 runs keep their issued prompt counts, roles, boards and
exact receipts. After their final selected target is accepted, a newly
delivered Advance uses the existing Changed continuation result instead of
issuing another suffix prompt. An already issued suffix question or cached
receipt remains recoverable; Leave can end it without undoing accepted grades.
Their legacy alternate correction and completion records retain their old
contract and bounded cleanup. No live Learning reset is part of the correction.
A predecessor tab may submit a command after the server upgrade. On reload,
the current client resolves that exact journaled command. An older journal
without a mode flag takes its mode from the validated receipt. Journals
with an explicit mode require it to match the receipt.
