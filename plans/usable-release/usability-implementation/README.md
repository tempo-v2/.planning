# Lean usability implementation evidence

The [task-based review](https://github.com/tempo-v2/.planning/pull/203) identified
T01–T09. The first implementation candidate was Tempo
`7af381c4ab0e0e8d161af8431c642ac6f9ec83ed`. At that baseline, the installed
receipt and served home page identified Tempo
`47a6d993648280d23302fbe661bca3957773e125` on schema 41. All walkthrough
actions used disposable data. The release review below records subsequent
changes to the candidate. [Tempo #188](https://github.com/tempo-v2/tempo/pull/188)

## Independent walkthroughs

GPT-6.1 Terra reviewers used independent browser contexts and synthetic data.
The initial walkthrough build was `877f9d6e9ed63bf325de7a582886bc6ca7a226b0`.
Chrome viewport was 1366 × 900 unless noted. Screenshots depict observed UI.

| Task | Observed result | Evidence and limit |
| --- | --- | --- |
| Begin daily Study · T01, T07 | Started from the board, identified the named White repertoire and played e4. The next prompt displayed Nf3. | [Study](study.png) |
| Learn from a mistake · T02 | d4 produced “Marked for review,” the saved e4 move and its arrow. “Play shown move” advanced to “Next opening move.” | [Correction](correction.png). One reviewer still found the briefly repeated position ambiguous. |
| Follow an opening · T07, T08 | In touch WebKit at 390 × 844, identified the long repertoire title and White. Played e4 and Nf3 by tapping and saw subsequent authored prompts. | Two prompts exercised. |
| Find help · T01 | Teach supplied the move and arrow. In a separate blind run, the reviewer read the consequence, revealed e4, then played the shown move and continued to Nf3. | Durable grade and receipt behaviour covered by automated checks. |
| Interrupt and return · T09 | Visited Games and returned to the same e4 prompt and count. After acceptance, a second return displayed Nf3 with the decreased count. | Same-session UI. Reload and retained commands are covered separately. |
| Add a tactic · T03 | Capture rejected the first, illegal fixture. With corrected PGN, switching starts showed Black to move and fxg7 as setup. Verification completed and the saved puzzle was found in the library. | [Solver choice](capture.png). The native journey uses the exact receipt destination. |
| Manage an opening · T04 | Castling at move 4 conflicted with saved c3. A compatible 4. c3 Nf6 5. d4 line saved and reopened with nine plies. | [Conflict](openings-conflict.png). The authoring field now marks the separate line name as required. |
| Empty Study · T05 | Saw a confirmed zero, followed Add an opening and reached authoring. Rechecked at `35d97cc` and found the required name and board/PGN instruction clear. | [Final authoring](empty-opening.png). A zero is availability evidence. It cannot establish why no cards are ready. |

Keyboard-only Teach, blind recall and promotion were driven through the
mounted board. The narrow suite includes standard and 160-character repertoire
names, visible correction playback, and an actual board tap without scrolling.
The board-audio harness observes decoded Web Audio starts, retries and
cancellation. Physical audio output and actual phone hardware remain outside
these observations. Andy received disposable preview links. His own task trial
has no recorded result.

## Ownership and verification

| Affected path | Before | Candidate and permitted effects |
| --- | --- | --- |
| Opening instruction, correction and next | Issued role and guide rendered with a duplicate Teach Reveal. Correction and scheduling cues competed with the board. | Study uses issued role, accepted rating, guide and delivered run. Optional title lookup is addressed by dataset and run and can fail without affecting input or accepted receipts. Correction dispatches one existing Play. Queue owns work selection and Learning owns accepted storage effects. |
| Retained board and keyboard | The renderer mounted before it received the retained FEN. | Core creates the board from the issued FEN, orientation and turn. Keyboard selects the same legal squares as pointer input. The controller owns promotion selection and submits through the normal command. |
| Capture preview and save | The start was implicit. Comparing two generic starts could spawn two processes within one deadline. | Preview uses bounded authored PGN interpretation and has zero engine or publication effects. Save needs exact independent root frames. The sidecar admits one subprocess for a pair, resets it between positions and waits for physical reap before releasing the slot. An accepted receipt supplies the exact library address. |
| Capture transport and maintenance audit | The listener used a shared pre-parse Busy status. The audit recorded separately delivered evidence. | The paired reader accepts that same status, and HTTP still returns a retryable overload. The maintenance audit receives starts separately under its original bounded deadline and retains already completed evidence when the second transport fails. Neither audit diagnostics nor failed comparison can authorize publication. |
| Browser recovery | A subsequent automatic pass could clear a transient failure notice or silently retry a failed command. | Park the failed local journal identity. Allow separate receipts and handoffs to recover. Retry revisits a bounded page of parked identities using exact replay. Unprocessed commands retain their pending notice, and a peer tab’s committed acknowledgement clears the matching notice. A failed handoff cleanup retains its acknowledged identity. |
| Opening add and refusal | A conflict reported the position without both concrete replies. | Openings prepares and saves the addressed line. Chess formats the existing and proposed moves as legal SAN on refusal. The existing replacement confirmation retains ownership of changes to saved replies. |

```mermaid
flowchart LR
  Issued["Issued Study exercise and receipt"] --> Previous["Earlier Study rendering"]
  Previous --> Duplicate["Teach move and Reveal action"]
  Draft["Submitted Capture PGN"] --> OldSave["Save interprets starts"]
  OldSave --> OldEngine["One process per compared start"]
```

```mermaid
flowchart LR
  Exercise["Issued Study exercise and receipt"] --> Study["Study action and board"]
  Label["Addressed repertoire name"] -.-> Study
  Study --> Play["Existing durable Study command"]
  PGN["Draft PGN"] --> Preview["Bounded Chess preview"]
  PGN --> Verify["Capture Save"]
  Verify --> Pair["One process, two independent root frames"]
  Pair --> Receipt["Exact accepted puzzle receipt"]
  Receipt --> Library["Saved puzzle in library"]
```

Controlled negatives used the actual HTTP Capture/engine consumer: the previous
paired decoder converted the real listener Busy frame into 422, and the
paired audit lost its first result on a second-position disconnect. The fixed
cases expect 503 with no receipt and preserve the first audit evidence,
respectively. The physical cancellation test holds one process into the second
search, checks occupied admission, cancels and confirms both reaping and
subsequent reuse. A mounted recovery probe holds an Answer until Study is
hidden. It fails on the old dataset-wide halt. The fixed browser settles a
separate opening receipt after visibility returns, then clears the failed
Answer only after an explicit retry. A second negative aborts an opening
handoff's local deletion and observes an unintended repeat lookup on focus.
The fixed test observes one lookup until explicit retry. Both browser checks
wait for the exact IndexedDB transaction. Separate browser tests cover a peer
acknowledgement, including a 503 arriving after that acknowledgement, and a
ninth failure beyond the eight-command retry budget.

Local verification covered 203 Rust workspace tests, the two normally ignored
Stockfish 19 tests, the 12 repository Python tests, the native Capture flow,
the seven desktop real-server opening journeys, 148 mounted browser
journeys, and the native replay and Capture receipt recovery from the
retained schema-37 release. Core's packed-board keyboard and retained position checks passed in
Chromium. Its complete macOS test run had a WebKit tooltip-hover failure that
also reproduces on Core 0.2.6. The managed private listener occupied the native
private-test port on macOS. Mounted private-mobile tests use an independent
surface and hosted native tests run on their own listener.

Both hosted Lean jobs passed on the pinned candidate, including native private
Study, Capture and schema-37 recovery, mounted Chromium, and board Web Audio.
[Hosted verification](https://github.com/tempo-v2/tempo/actions/runs/46723427019)

The candidate is composed from open Tempo workstreams #183, #185, #186 and
#187 with exact pins recorded in the Tempo draft. It must be reconciled with
those final heads before release. This evidence qualifies the pinned composition.

## Release review follow-through

The release candidate combines the usability work with the merged Study
recovery, Game Cue, and shared playback changes. Core 0.2.7 is the package
from [Core #11](https://github.com/tempo-v2/tempo-core-components/pull/11),
merged at `9a6e04c058eaf3ac3adbb4b0e8675514715b244a`. Its tree is
`6da7eafc06fc432164cc6535a393c212c646683a`. The packed standalone
consumer checks passed in Chromium and WebKit. The SHA-256 of the packed
and vendored tarball is
`8c09911394fb07105d7a8b25b8c488522b256ed3db3274874dd22bcda2940362`.

| Consumer | Reproduced before the release repair | Corrected decision |
| --- | --- | --- |
| Authored puzzle preview and Capture | A held preview body used the Save slot and expired at two seconds. | Tactics preview owns one physical receive-to-parse slot and an absolute ten-second deadline. Capture keeps its own admission and deadlines. |
| Generic one-move Capture | The browser or an explicit PGN format could supply solver-first without a solver choice. | Capture requires the deliberate choice before engine verification. Existing accepted receipts keep the original replay contract. |
| Capture verification | A paired result could include a busy status and still publish. | Complete paired evidence and a typed failure have disjoint shapes. A contradictory reply yields a retry from the editable draft with zero publication effects. |
| Retained opening display | Current could replay a revision-zero arrival from the opening’s initial position. | Study projects a settled Current or resumed Next. Fresh issuance still carries the arrival. Core renders the issued FEN immediately. |
| Keyboard promotion | The key that selected the destination could repeat into the focused promotion control. | Enter and Space require fresh activation after the chooser opens. The existing submission and grading command remains the only acceptance path. |
| Background Study recovery | One visible wake could settle the eighth journal entry and strand a ninth. | Capped families continue through bounded pages, one delivery at a time. Completed families and inactive scopes stay idle. |
| Opening save refusal | A newly submitted line that revisited a position reported a saved repertoire conflict with neither move. | Catalog identifies the earlier draft reply and both legal SAN values when available. It preserves the existing saved-repertoire response and rejects both without writes. |
| Pack entry and recovery | A failed addressed play lookup blocked an unrelated saved command, and recovery could send a command for a different dataset and discard it on the rejection. | The selected play, catalog, and background recovery have independent lifetimes. Only current-dataset commands can be delivered, and a stale-dataset rejection preserves the immutable envelope. |

The first combined release review examined `da9e2c050f39258771c9819df2a7fcc16ed7b87d`
against Tempo main `f33988c603d68846524a7329a5aac771541d58e7`. Its tree is
`c0be42bd16935733ccaa1811cef743bf985d099a`. The existing [Tempo draft](https://github.com/tempo-v2/tempo/pull/188)
records the review, qualification, and any subsequent pin change.

The next review examined `1190c890cfac1fd07692626cdbe7d86c1c209261`,
tree `c8f3b1e81ea51be09b9dbd7c80d44aa362edadf3`. It retires an earlier
empty Study response on fresh positive counts or a day change, and keeps
Check again explicit. A generic one-move PGN still requires a solver choice
after a format override. The corresponding hosted assessment test checks
that fresh issuance includes arrival and settled Current omits only that
presentation field. [Tempo #188](https://github.com/tempo-v2/tempo/pull/188)

### Pack recovery boundary

The Pack controller previously awaited the saved play before scanning pending
commands. The scan used the Tactics prefix across all datasets. A rejection
from a different dataset happened before the server consulted its receipt and
could trigger browser journal deletion.

The controller now loads Pack browsing and the saved play independently. The
application context supplies the dataset key for unrelated recovery. The exact
selected move and saved Start keep their original acceptance identities. An
obsolete addressed read cannot choose the current dataset or cancel recovery
for an unrelated play. The journal deletes a matching settled command and
keeps an envelope when the service reports a dataset change.

An earlier combined review examined `7d7aac64c1f41c38da0bb93fb775c117d06f6cc1`
at tree `d189144fe9eafa1d5bae61760bcd9bae2aef56a3`. It incorporates the
reviewed Pack activation work through `bc70d357a875c138f192f29bb0d24643211db3e8`
and the recovery scenarios from `737fddac4ef6bbd286ff9bcd872ff7db5246cdba`.
On both mounted surfaces, the controlled probes cover a held or failed play
lookup alongside browsing and a sibling receipt, one delivery per recovery
lane, a dataset switch, and resuming the original command when its dataset
returns. The Add more regression uses a secure intercepted test origin, as
loopback and private HTTPS do in service. The earlier insecure fixture failed
before the submission could create its request ID. That hosted run passed 226
mounted journeys. Its audio fixture needed the current dataset and an empty
Pack index from their owned endpoints. With those responses, the original
audio assertions passed on the same build. [Tempo #188](https://github.com/tempo-v2/tempo/pull/188)

That review reproduced early replay from a previous dataset, duplicate
delivery after navigation, a second request on a lost Start response, and
unlocking the next decision while its command was still unresolved. It also
held a selected Start while independent work waited and let an obsolete
catalog response issue a read after leaving Pack.

```mermaid
flowchart LR
  Play[Saved play read] --> Old[Prior Pack controller]
  Old --> Sweep[Cross-dataset scan, selected Start first]
  Sweep --> Wire[Durable POST]
  Reentry[New controller] --> Sweep
```

```mermaid
flowchart LR
  Context[Application Context dataset] --> Selected[Exact selected decision]
  Context --> Journal[Addressed dataset journal scan]
  Play[Bounded saved play read] --> Selected
  Selected --> OwnedDelivery[Tab-owned durable delivery]
  Journal --> OwnedDelivery
  OwnedDelivery --> Receipt[Exact server receipt]
  Catalog[Independent catalog reads] --> Browse[Pack browser]
```

The next combined candidate is `55dc4a8dcaecd883cb61dac9fea4429f29b2a047`
at tree `b6b4c1543e336dc2b6016d90f136780530f55e1d`. Its mounted checks
replay the original lost Start, hold Context in both arrival orders, remount
with a physical request still unresolved, and open a pack while an independent
receipt is pending. They also check the exact redirected move before unlocking,
require explicit Retry after three consecutive decision changes, and verify
that late catalog pagination cannot dispatch after navigation. Both Lean
jobs passed on that candidate. [Hosted verification](https://github.com/tempo-v2/tempo/actions/runs/46738997635)

Review of that candidate found that a foreground Start or Move could still
bypass the delivery owner. The repair routes interactive Pack commands through
the same selected lane as recovery. The durable Start receipt records its
exact request with the accepted play before local journal cleanup. A returning
Pack can adopt that play even if Context arrives after cleanup. Mounted probes
held the original Start and Move through navigation and verified one physical
POST, then verified the accepted play with delayed Context. A separate probe
replayed twelve commands and observed zero abort listeners left on the active
Pack request after settlement.

The next review candidate was `ff5ec7c16e5a1b6f47e0a0905820432f19903ca8`
at tree `05aa0fd40b53d42cf59b01f336ccb393e128e14c`. The last Study repair
shares the eight-entry allowance per command type across scans, explicit
Retry and peer acknowledgement checks. The negative build examined 16
Answer identities in one mounted pass. The repair continues unfinished
scans and acknowledgements in later bounded passes. Failed commands still
need explicit Retry. The focused cases cover both desktop and private mobile.

The next review candidate was `54f06b63cca828b6d7ba678f51687b64b6ac54c9`
at tree `963b77c49efa322108e07bc3f6d304fddec5d1d9`. The last Pack change
checks the exact pending key before a fresh POST. If a Move settled while a
returning view waited for Context, it reads the accepted position and sends
no second POST. Study charges a retained Answer or Puzzle compatibility
decision check to the same eight-entry allowance. The controlled predecessor
probes observed a ninth distinct indexed identity on the old build. With the
repair, an ordinary pass without retained work still scans up to eight.

The reconciled release candidate is `bf9906e89bc6937b535c0ea962b07e3e020f9937`
at tree `69441193ad37177f8c5ed2482e7b8aa8050d4935`, against the merged
Tempo `c9d03b8b2bd715c66607c640252821333fdfdfd5`. It preserves the merged
Pack navigation and redirected-Retry behavior. If a play read overlaps a
same-play Move that settles before its captured response arrives, Pack
refreshes the addressed view before unlocking its input. A mounted negative
held the stale response until after the original receipt cleared the journal.
It exposed Reveal a second time on the graded position. The corrected check
requires the accepted position and one physical POST. [Tempo #187](https://github.com/tempo-v2/tempo/pull/187)

The follow-on candidate is `5de05f5e94a45401f7aa4dc07b05c6c5bb3d314a` at
tree `9f6f1e43b66f598f26fee737e21229e9fd2ae461`. Both manual Resume and
Start that returns an existing play fence the issued snapshot against a Move
that settled while it was outstanding. Start acknowledgement stays separate
from reading the accepted position, so a failed position read retries only
that read. A redirected position's Retry checks its actual issued step.
Mounted negatives reproduced each stale activation or missing current-step
delivery. The corrected cases passed on both desktop and private mobile.

Candidate `b26b483ffd53104c49c6ee76632bbea234a7f7b8` at tree
`7440cdef49659f576342c7d1072f2426cbf0bcd3` removes the puzzle-level Start
observer. A credited Start always loads the current view for its exact play
before enabling input. A known accepted Start remains credited if that read
fails. The board stays held until a successful Retry of the view. The same
Practice case behaves identically with and without an older play of the same
puzzle settling. A terminal same-play `answer_conflict` still leads to the
current authoritative board. These mounted regressions cover both surfaces.

Candidate `888884f871c7465ea8750036513857786d787225` at tree
`f48f6c167b2ca0639e2a3b00a1df7b0fb8469d50` applies that same read hold to
the in-board Next puzzle action when Start returns a terminal Again. The
mounted regression permits Back to pack and explicit read Retry, keeps the
single credited Start during the hold, then verifies the normal successor
after the read succeeds.
