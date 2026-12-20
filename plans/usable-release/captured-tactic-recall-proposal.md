# Captured tactic recall: implementation proposal

Status: proposed; the installed application does not yet implement this behavior.

## User outcome

Every active captured puzzle remains outstanding until it has been solved from
scratch after other Study cards. This applies to existing captured puzzles as
well as new captures. Retired or explicitly held content is not reactivated.
The current exercise is not interrupted, and existing assessments and schedules
are retained. An accepted miss or reveal cannot complete the obligation.

## Owner contract

Catalog publishes an immutable exercise version and an explicit capture intake
fact. Learning owns the exact-version recall obligation and the transition from
introduction to confirmed recall; Queue owns its prepared offers and spacing;
Chess grades the issued full line; Study owns the issued attempt. Study must not
read Queue provenance, and Queue must not inspect Study attempts or phases.
Application composition delivers accepted, versioned outcomes and opaque work
identities to the owners atomically with the receipt.

For a new unscheduled capture, the first terminal Study assessment creates an
outstanding confirmation with a saved random threshold of 3–15 distinct other
completed Study cards, measured from that assessment. This introduction does
not create a normal FSRS schedule. A correct complete blind confirmation
creates the first FSRS Good schedule and closes only the matching obligation.
A miss or reveal retains the obligation, records the assessment, and starts a
new 3–15-card interval. A partial answer, ungraded close, duplicate delivery,
or display of a solution cannot confirm recall.

For already scheduled captured cards, finite, restartable backfill creates one
confirmation obligation per currently active exact publication, preserving the
existing Learning state, attempt history and receipts. The backfill starts a
new completion basis and random 3–15-card threshold; its eventual successful
confirmation updates the existing schedule using normal FSRS rather than
inventing a past grade. Existing scheduled work is not deleted. Before an
obligation is confirmed, no ordinary offer can bypass its spacing. Replays,
recaptures, repeated backfill, content replacement, holds and an active attempt
must not erase or incorrectly satisfy a newer obligation. Withdrawal or
replacement fences the old version and retains its history; a current version
is separately eligible. A held card remains pending until its hold ends.

One Queue preparation operation supplies both ordinary Study and Captured
practice. It publishes version-fenced, bounded prepared views of the same
eligibility facts; source-scoped consumption has its own cursor so using one
view does not hide or consume the other. A source-only refresh preserves an
unrelated usable mixed Study head. Both consumers revalidate the exact
obligation and use the same Study assessment path. Source selection is not a
separate scheduling policy. A fresh capture retains its one-shot introduction
priority and an active exercise is never displaced.

When completed cards make a recall ready after the daily plan was built, the
Queue worker publishes a bounded, version-fenced priority entry into that same
plan without replacing its remaining ordinary work. Captured and Games source
views prepare independently, so an unavailable optional source cannot block
the other view or ordinary Study. A retained attempt issued before this change
does not acquire scheduling authority from confirmation obtained later; normal
captured reviews retain the exact confirmation identity captured at issuance.
Opening-only Focus continues to offer openings; the separate Captured view can
still offer a ready recall while Focus is active. A Catalog-verified addressed
publication supplies Learning's exact puzzle and version. Learning validates
its own retained addresses without making unrelated Catalog writes depend on
Learning's private tables.

When an accepted Capture, replacement, or predecessor answer needs later
intake, its addressed Learning intent commits with the receipt. A bounded worker
drains that intent independently of the optional backfill cursor and rotates
among new intents, retained answers, and the historical scan. A failed optional
backfill operation cannot reject or duplicate an accepted command.

Spacing counts distinct other completed cards, not selections, context moves,
partial moves or the card itself. Do not shorten the threshold at queue
exhaustion or rollover. When insufficient other cards are available, expose the
outstanding count and continue unrelated eligible work. Queue performs bounded
indexed preparation and issuance checks, preserves active work and other daily
charges, and reports preparing rather than falling back to a live selector.
Normal scheduled work and durable accepted commands remain independent of a
failed backfill or optional count projection.

The implementation must declare precise per-command row, SQL and byte budgets,
version and completion identities, backfill checkpoints and startup behavior
before this proposal becomes a current contract. Backfill and per-completion
updates must not scan or write the full captured corpus in an interactive
transaction. Verify failed or interrupted batch work resumes without duplicates.

## Required evidence

Exercise fresh capture, first Good, first miss, successful and failed blind
confirmation, reveal, partial play, replay, content replacement, holds, active
attempt, restart, rollover, empty queues and insufficient distinct other cards
through the real Study consumer and SQLite. Demonstrate that repeated or
incomplete other cards do not satisfy spacing, and that the original early
ordinary retry implementation fails a controlled negative probe. Check exact
Learning, receipt, obligation and unrelated work effects. Rehearse backfill and
migration on a disposable copy of the retained database, including interrupted
progress and all eligible captured targets. Verify counts remain visible and
that attempts and Learning history are unchanged until accepted new work.
