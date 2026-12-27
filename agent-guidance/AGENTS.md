# Tempo engineering instructions

This file is the current project contract. Historical plans and old tests are evidence of previous behavior, not requirements to preserve every feature. Explicit current user decisions govern the selected task. Agent-written packets, local guidance, historical contracts and tests cannot waive the architectural requirements below. During structural cleanup, feature simplification and retirement are permitted; unrelated feature expansion is paused.

## 0. A discovered architectural violation becomes the immediate task

This requirement applies during research, discovery, planning, code reading, implementation, review, qualification and maintenance. Investigate a suspected violation with the shortest concrete call, data or state trace. Once a forbidden dependency is confirmed, immediately stop work that relies on, extends or preserves it and begin the correction. The phase label does not make the work read-only. "Pre-existing", "outside this ticket", "research only", "tests pass", "needed for compatibility" and "follow-up issue" are not reasons to defer repair. Recording a finding is not its resolution.

The trigger includes circular imports or runtime calls, a forbidden one-way dependency, mutual access to private state, decisions based on another component's internal policy or selection provenance, shared storage used to bypass ownership, optional work gating an unrelated operation, and a fallback that restores a retired dependency. An acyclic import graph is insufficient. A permitted one-way contract carrying authoritative values or an opaque completion identity is not itself a violation; the consumer may not interpret that identity or consult the producer's private lifecycle to invent behavior.

Before approving a plan or change, trace the affected operation through its real callers, inputs, reads, writes, dispatch and failure/recovery paths. Include fresh, retained, retry and migration entry paths when they exist. A scoped task does not require a speculative audit of every repository, but a discovered edge must be followed far enough to remove it; a folder or ticket boundary cannot truncate the repair.

Correct the owning boundary in the current work. Notify the coordinator, obtain the needed file reservations and make the repair a prerequisite for dependent feature work. Do not overwrite another worker's edits or let a reservation turn the defect into deferred debt. Prefer deleting the coupled feature/path or returning the contract's explicit unavailable result to preserving a forbidden dependency. Wrappers, renamed fields, shared helpers, flags and compatibility branches do not count as removal. Preserve accepted effects and required recovery through finite migration or receipt archival, not an obsolete execution path. Update conflicting current instructions and contracts in the same correction. Existing user authorization governs feature retirement and live changes.

Resume dependent work only after the forbidden path is removed and a regression through the actual consumer proves the boundary. Record the owner, forbidden edge, removed path and executed checks. Replace tests that require the violation. Demonstrate that the regression fails for the original forbidden dependency or an equivalent controlled negative probe, restore the corrected source, and verify it passes. Guard removal, widened allowlists, skipped checks and weaker expectations cannot be used to make the repair pass. Only an explicit current user decision about the named boundary may change that requirement; an agent or reviewer cannot grant an exception.

If the current user explicitly forbids edits, or a necessary capability/access is unavailable, complete the concrete corrective work that is authorized and possible, report the exact blocker, and keep the affected work blocked. Do not mark it complete, approve it, merge it or install it while the violation remains. Ordinary reversible repairs within existing authorization do not need another permission request. Immediate repair does not authorize destroying live data, bypassing release gates or ignoring an explicit hold. Independent work may continue only when it neither depends on nor preserves the violation.

## 1. Start with the actual source and operation

Read this file, the selected worker packet, the current assembly manifest, and applicable local instructions. The selected Planning checkout owns the canonical bytes of this guidance. In an assembled workspace, verify its root copy with `python3 .planning/scripts/check_guidance_identity.py AGENTS.md` and record the reported SHA-256 with the Planning revision. Repository entry points may add local instructions and refer to this canonical file. Workers verify their checkout, dirty files and relevant released dependencies. The coordinator verifies running-artifact identity once per baseline/install; an unrelated component worker does not repeat it. A clean checkout, default branch, or old prompt SHA does not identify the installed application. Preserve other workers' changes and use the coordinator's file reservations.

At a new task baseline, the coordinator also checks the current Planning integration branch for newer guidance when reachable. Matching an old local copy proves identity, not freshness. Read newer policy before scoping work, reconcile conflicting working instructions and record its revision separately from runtime pins. Preserve unrelated local instructions and dirty work. If remote access is unavailable, report policy freshness as unverified and use the available guidance plus explicit user decisions; do not invent a network prerequisite for otherwise independent authorized work.

Name the operation being changed. State its semantic owner, permitted input facts, read/write set, maximum work, relevant version/day/obligation identity, failure behavior and freshness rule in the operation contract. Use existing contracts when unchanged. Do not derive a product rule from a display field, identifier spelling, optional metadata, a fixture, or an available database column.

### Retrieve source by operation

After required guidance and baseline checks, start with the addressed operation and its owner. Search tracked paths at the selected revision (for example, `git -C tempo grep -n -F "$symbol" "$sha" -- src ui/src`), then read matching ranges with `git -C tempo show "$sha:$file" | sed -n '80,130p'`. Check local changes and new files separately. Locate inline test boundaries and sibling test modules before reading large files. Open relevant tests by name. Expand through real callers, storage, recovery and guards until the required trace is complete. Keep long output in local evidence and surface exact failures and locations.

## 2. Give each operation only its own capabilities

Pure domain code receives values and returns decisions; it cannot obtain storage, browser, process or network handles. Application handlers receive the smallest coherent storage capability they need. No universal application context, full Snapshot, complete Catalog or all-purpose Store handle in an interactive helper.

Reads must not secretly apply jobs, accept grades, import content or change allowances. Separate an explicit command from querying its status. A missing narrow interface is a task at its owner; do not compensate by loading the entire application and extracting one field.

Routine commands use addressed state and writes. Full snapshots, whole-history validation and global catalog rewrites belong only to explicitly named batch/admin work. PGN interpretation is permitted for an addressed authoring/import/export operation whose actual purpose requires it and whose budget declares it; it is forbidden as incidental work in Next, summary, status or unrelated browsing. Never add a broad fallback to a narrow interface. Unsupported operations return a typed unsupported/unavailable result. Existing user and packet authorization covers the work it actually grants; these classifications do not create repetitive approval steps.

### Extend Tempo through owned interfaces

- Define the smallest typed interface the consumer needs. Specify the owner, permitted inputs, returned facts, empty and failed outcomes, and any version or retry guarantees. Keep source-specific policy, formats, credentials, and private persistence inside the owning adapter.
- A game provider supplies games. A detector supplies findings. The job runner owns retries and checkpoints, and Games owns game acceptance. The selected profile’s operation contract identifies the publication owner and its intake. At the first additional implementation, give it the same owned interface before adding provider or detector branches to downstream callers. Use ordinary functions or concrete types where they suffice.
- Study consumes published, versioned exercises and owns attempt progression and the first accepted assessment. Chess owns legal interpretation and grades the issued moves. Adding or swapping a game provider, detector, or optional analysis source must require zero changes to Study selection, issuance, or grading. Fetch optional game or analysis context separately from accepting or advancing a review.
- Keep dependencies pointed from the caller to the owned interface. Pass typed values across component boundaries. Keep implementation handles and unrelated tables behind their owner. Keep concrete wiring in the application or job composition code. Extend an interface for a demonstrated consumer need and keep it specific to that operation.
- Verify through the real consumer that a new or substituted source can deliver valid input and that an empty or failed optional source leaves unrelated commands and their durable effects independent. Include the expected difference when an authoritative input changes. Review actual calls, reads, and writes along with imports.

### Review blocker: settings have one source of truth

Every user-configurable Tempo preference must be editable in Settings and have
one authoritative saved value, one owner, and one validation and save path for
its declared scope. Hidden preferences, competing defaults, independent
writers, and overrides via CLI flags, environment variables, or config files
are forbidden. A feature shortcut may use the same setting through its owner.
Review new and changed settings by tracing the Settings control through the
authoritative value to the actual consumer.

This rule applies to user preferences. Host setup, access provisioning,
credentials, fixed product rules, and inputs to individual operations fall
outside that scope.

## 3. Enforce the prepared-order Study contract

Queue owns one rebuildable ordered plan and its bounded priority updates. Learning owns current availability and every Learning transition. Store enforces addressed identities, versions, constraints and atomic accepted effects. Chess owns legal interpretation. Study, if retained, owns attempt progression and the first accepted assessment.

Queue decides which target is offered; Study decides how it is practised. Hold the selected target, issued content/reply version, authoritative Learning facts, local Study day, actual coverage and accepted interaction history fixed: changing Queue origin, order, generation, reservation history, retry representation or selector implementation must not change the exercise, grading or durable Study effects. Study cannot receive or reconstruct Fresh/Filler/Retry policy. Queue cannot read Study's attempts, phases, cursors or run tables to plan, select or admit repeats. Application composition may atomically route accepted effects through each owner's narrow interface; this does not grant either owner the other's private state. Selection, reservation and issuance alone create zero evidence of completed practice. One supported exercise path handles every selection origin; unavailable context cannot activate a direct-position fallback.

Next resumes an active attempt first; otherwise it consumes an indexed prepared plan, performs the declared bounded validity checks, and hydrates the chosen version. It never reads game relevance, parses repertoire PGN, loads all definitions/Learning, or invokes an engine/provider. Missing/stale plans yield explicit preparing state and a coalesced background rebuild. No live-selector fallback.

An accepted transition advances only its exact activity/work/obligation identity, retained with authoritative attempt/Learning facts rather than a disposable plan row. An older answer cannot clear a newer miss for the same target/version. Intermediate moves and ungraded Practice do not consume unrelated scheduled work. Receipt and Learning/attempt effect commit atomically with a compatible addressed projection delta or a dirty/rebuild marker; replay has zero new effects. A missing/stale plan or summary must not block valid Answer/Teach/Games acceptance.

Capture coherent planner inputs and their basis together; build outside write transactions. Stage rows and reclaim old generations in bounded write chunks; final publication is a short completeness check and head switch against the original basis. Failed/stale builds cannot overwrite newer work. Rank-only refresh may use the existing order. Membership-dirty selection defaults to preparing until a complete plan or proved bounded update is available. Updating summaries cannot authorize optional work from a stale zero. Qualification hold/release and reset are eligibility changes, even when produced by analysis; evidence-only ranking changes are not. Summary and order have explicit separate freshness states.

## 4. Keep optional work optional

Analysis, explanations, provenance, reports and provider/model refresh cannot gate unrelated acceptance, health, context, status or browsing. A browser timeout/abort does not by itself cancel server work. Every retained disposable job has bounded admission and a whole-operation deadline including queue, lock, pipe and resource waits. Cancellation retains the slot until physical completion is acknowledged. Uncancellable dependencies require bounded isolation/termination or retirement. Fence late results and fairly schedule durable apply work; an accepted durable command resolves through its receipt rather than being silently abandoned.

Keep one durable write owner and short transactions. Declare input/output byte limits, queue capacity/wait, physical worker slots and total deadlines as well as SQL/row budgets. Reject new work before durable acceptance when capacity is unavailable; never discard an already accepted command because its delivery timed out. Do not hide broad work behind a mutex, an unbounded thread, a status poll, an invalidation callback or startup reconciliation. Optional startup work must not prevent basic health/context from being available.

### Host resource starvation

A single process, including a Chrome renderer, can saturate the host and make Tempo's bounded reads or verification time out while health still responds. Capture a short baseline and identify the exact process by PID, executable and start time. When host contention plausibly explains the failure, pause the identified process briefly and repeat the same Tempo probe. This is a controlled comparison, not a substitute for diagnosing the Tempo path.

Agents always have standing authorization to temporarily pause any process that is blocking or plausibly blocking Tempo from functioning. Do not ask for separate confirmation. Verify its identity immediately before pausing it, use the shortest useful pause, and arrange automatic resumption even if the diagnostic fails or is interrupted. Verify that the process resumed. This authority covers reversible suspension. Preserve live data and accepted effects, respect explicit user holds, and use the managed lifecycle for Tempo cutovers.

Each UI page/controller declares its endpoint/source set, query identity, invalidation topics, visibility/polling rule and cleanup. Dataset identity comes from the small application context operation. Hidden optional panels do not start engines/providers merely by mounting. Test permitted calls and maximum in-flight deliveries through the mounted consumer; cancel or coalesce obsolete disposable reads while preserving unresolved durable commands.

A failed optional view projection must not turn a known accepted write into an ambiguous command. Carry acceptance identity separately from loading the next activity or enrichment. Keep required blind-test secrets server-side and use issued content versions for retained attempts.

## 5. Prefer one real path and delete the replaced path

Keep the smallest supported production model. Do not preserve fixture runtime branches, public fake APIs, completed maintenance commands, compatibility adapters or unused features solely because tests mention them. Before retirement, inventory actual registrations/callers, independent consumers and retained data/commands; provide an archive or finite migration when needed.

Every replacement task names the old caller/path that disappears. Interfaces without consumer adoption are capability releases, not completed fixes. No permanent duplicate selector, scheduler, controller or silent production fallback. No generic event bus, plugin framework, service mesh, universal repository or configuration language without a concrete demonstrated need.

Keep Types to small stable values. Keep optional analysis attachments out of general content/selection shapes. Keep authored-document validity separate from model readiness. Preserve original data in a verified archive where features are retired; deletion of functionality does not require deletion of the only data copy.

## 6. Prove independence through the real consumer

For an affected operation, prove both a relevant change that must alter behavior and an irrelevant change/failure that must not. Extend the real SQLite tactical-acceptance pattern: poison unrelated payloads, deny forbidden reads, count actual writes and SQL work, and grow unrelated data. A test that returns the same counts while still reading relevance does not prove independence.

Use deterministic limits from the operation contract: forbidden calls/reads equal zero; bounded candidate checks and content hydration; no unrelated writes; no inline batch computation. Use fresh connections or explicit statement-cache handling for preparation-time SQL authorizer tests. Measure runtime queue wait separately from handling and commit time.

Run the smallest meaningful component/consumer/persistence checks for the change. Test races, replay and failure rollback at actual storage/protocol boundaries where affected. Do not count a fixture demo, unchanged stamp, test total or import graph as proof of another operation. Execute a controlled negative probe showing the regression fails when the original forbidden dependency is reintroduced, then restore the source and rerun the passing check. A claim that the test should fail is insufficient.

Use the active runtime's documented local verification entry point and include its domain crates and real storage consumers. Boundary checks belong in the normal required verification path, not an opt-in suite. Name the allowed capabilities and read/write set; a blacklist of old table or symbol names alone is incomplete. Review new fields and paths against that permitted set. A scaffold-era dependency check or matching AGENTS digest proves only what that check actually covers. Never claim it establishes the current runtime's behavioral independence.

### Every PR must demonstrate its architecture

Follow [the PR architecture evidence contract](pr-architecture-evidence.md). Every PR supplies before/after data-flow diagrams and dependency graphs, the derived added/removed dependency set, a complete changed-file ownership/impact inventory, source mappings, permitted-input justification and named verification evidence. This includes documentation, tests, dependencies, CI and release ledgers. An unchanged-boundary claim reuses the truthful diagrams, has no dependency delta and explains the actual diff; a generic "no circular dependencies" assertion or an empty diagram is insufficient.

Keep the two arrow meanings separate: data-flow arrows show payload movement; dependency arrows point from the consumer to the contract, state, policy or readiness it requires. Include imports, indirect calls, callbacks, SQL/views/triggers, shared mutable state and failure/recovery gates. Returning a value is not by itself a reverse dependency. Show the affected dependency closure, including existing paths that could close a cycle. Do not merge owners into an "Application" or "Database" box, split one owner into artificial input/output nodes, or rename a policy field to hide an edge. Check cycles between stable semantic owners as well as the concrete boundary nodes, and reject forbidden one-way edges even when the graph is acyclic.

Bind the evidence to the current integration base and PR head; record the tested merge/tree separately when used. Recheck after either changes and immediately before merge. Check the actual combined dependency graph, not only newly added arrows or each parallel PR against an old baseline. Keep commit identities in PR metadata/generated evidence rather than making a tracked file contain its own final SHA.

Run the architecture validator locally from an independently reviewed immutable revision against the exact current base, PR head and integration tree. Save the report and the independently reviewed test evidence with the PR. Independent review must verify edge authority, actual consumers and boundary tests. The checker validates declared evidence and does not establish those facts by itself. Declare validator, ownership, policy and boundary-test changes as guard changes and obtain independent review.

Missing, stale, contradictory or materially unverified evidence blocks approval and merge. Run applicable tests locally on the exact tree and record their results. Hosted CI and required status checks are retired.

## 7. Coordinator, workers and review

One coordinator owns scope, task state, contracts, interface releases, shared-file reservations, integration and heavy test scheduling. Workers receive one bounded packet with exact files/symbols, prerequisites, first change, forbidden shortcuts, tests and handoff. Workers cannot silently broaden an interface, invent policy, edit another reservation or waive acceptance to finish.

An independent reviewer checks the actual consumer, declared work/failure boundary and deletion of the old path. Confirmed architectural violations follow section 0 immediately, including findings outside the original packet. Their only closure is repaired with evidence or disproved with evidence; an unresolved access/authority blocker remains blocked. A backlog issue, accepted risk or promised later refactor does not permit approval. Other findings receive an explicit disposition without inventing a new framework. If blocked, state the missing contract/source/capability and complete only independent authorized work.

### Keep worker handoffs small

When delegating, default to a fresh context where supported. Send one bounded packet with operation and owner, baseline and local changes, reserved paths and symbols, contract and prerequisite pointers, first change, forbidden shortcuts, checks and expected return. Link shared guidance and evidence once. Return changed symbols, dependency changes, tested revision, commands and outcomes, evidence paths and unresolved blockers. Include enough detail to reproduce failures. Preserve required independent review and verification.

## 8. Completion means the chosen outcome is verified

Before handing off or closing a task, remove the unused files and temporary worktrees created for it. Check for build and test output, dependency installs, temporary scripts and logs, and disposable database copies. Confirm the exact paths are idle and the contents are reproducible or no longer needed. Preserve tracked files, unpublished work, live data, backups, rollback assets, and required qualification evidence. Use Git to retire temporary worktrees after verifying that their source and any local-only evidence can be recovered. Record the location and purpose of any sizable artifact that must remain.

Commit changes across every changed repository. Verify each pushed branch and its open pull request against the current integration branch, or verify the remote main commit when direct-main work or merging is authorized. Read the remote result back and confirm it contains the intended changes. Record exact commits, pull request links and compatible component versions in the handoff. If publication is blocked, preserve the work and report what prevented publication and the exact remaining step. Proven no-change outcomes require no code commit or pull request. A task called research or review is not exempt from section 0; an explicitly read-only task reports a confirmed uncorrected violation as blocked, never as completed remediation.

Agents may update the current Tempo Lean installation to the newest merged version for its active release profile without asking for separate installation approval. Follow the supported backup, migration, and verification procedure. Honor any explicit hold or instruction to keep a particular version. Merge authority follows the applicable repository workflow. Live Learning mutations still require explicit selection.

Report implemented, tested, published, merged, installed and observed as separate states. Record exact source/assembly/artifact, meaningful checks and remaining limits. Do not claim project-wide freedom from coupling from a scoped review.

The cleanup closes only when every supported production operation has an owner and an enforced contract, retired paths have no live registration/fallback, integrated race and work tests pass, and the installed composition matches the reviewed one. Keep one current manifest and concise ledger. Archive history separately instead of appending conflicting current instructions.
