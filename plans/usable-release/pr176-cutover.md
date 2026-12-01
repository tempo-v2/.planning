# PR176: staged Mac cutover

Use `scripts/pr176_cutover.py` on the Mac that hosts Tempo Lean. It targets Tempo
commit `e73bbe52098e4c5fdd7d8d06a91b32fc47b4fe2e`, reviewed tree
`9da21ac8b96b6841cdc48b45ed5c9645522aa056`, and schema37. It refuses to substitute
a newer or different Tempo main commit.

The supported sequence rehearses migration on a database copy before live
activation. The live migration and replacement of its matching binary are one
managed installation operation. Do not manually migrate the live database and
then leave the schema36 server registered against it.

## Run one command at a time

Save the script as `~/Downloads/pr176_cutover.py`. Python3.11 or newer, the existing
Rust/Node/uv toolchain, Git, and authenticated GitHub CLI are required. The script
checks prerequisites before staging. Use `gh auth login` if the CLI is not yet
authenticated. It defaults to `~/Developer/tempo-v2`; an explicit `--workspace`
argument can select the actual workspace path.

```sh
export PATH="/opt/homebrew/bin:$HOME/.cargo/bin:$PATH"
python3 "$HOME/Downloads/pr176_cutover.py" prepare
python3 "$HOME/Downloads/pr176_cutover.py" rehearse
python3 "$HOME/Downloads/pr176_cutover.py" qualify
python3 "$HOME/Downloads/pr176_cutover.py" publish
python3 "$HOME/Downloads/pr176_cutover.py" install
python3 "$HOME/Downloads/pr176_cutover.py" verify
```

Each invocation performs one stage and exits. Continue only after its PASSED
message. The commands are intentionally not joined into one automatic chain.

| Stage | Work | Live database |
| --- | --- | --- |
| prepare | Uses isolated clean checkouts, verifies exact source/tree, builds in the final release directory, pins binary/UI hashes, installs qualification dependencies | No schema change |
| rehearse | Captures a coherent SQLite/upload snapshot, migrates its copy, verifies preservation and idempotence, starts candidate on the copy and checks Current | No schema change |
| qualify | Temporarily stops the registered app/workers, runs disposable desktop/private-mobile and feedback/audio/assessment/book-miss fixtures, then restores and verifies predecessor | No live grades or schema change |
| publish | Creates and merges a Planning PR containing the qualified Mac artifact hashes | No schema change |
| install | Uses the canonical managed installer: rechecks published pins, rehearses again, stops workers, takes a fresh verified backup, migrates live, replaces registrations, restarts and reads back | Schema37 activated |
| verify | Checks receipt/source/schema/dataset, exact served desktop/private assets, Study readback and all managed workers | Readback and local installation receipt |

Qualification needs exclusive ownership of port41824 because the private mobile
harness uses that fixed listener. The wrapper stops only the verified managed
installation and cleans up owned fixture processes before restoring it.

## Persistence and failure behavior

Progress is recorded under `~/Developer/tempo-v2/.local/pr176-cutover`; existing
development checkouts are not reset or edited. Later stages require successful
rehearsal and qualification of the exact artifact hashes. The staged release is
under `~/Library/Application Support/Tempo Lean/releases/<commit>`.

The canonical installer retains a verified predecessor backup of SQLite, staged
uploads, installation receipt and LaunchAgent registrations under Tempo Lean's
`backups` directory. A failed qualification attempts to restore the unchanged
predecessor. A live migration/activation failure follows the canonical journal
and recovery rules: once the new candidate might have accepted writes, it does
not silently restore an older database. An interrupted managed-cutover journal
stops further activation until recovery is resolved.

Schema37 intentionally retires the old opening controllers, transient exposure
and pending Study editor execution. The finite preservation check verifies exact
Learning/content/attempt rows, archived command responses and edit payloads,
retained retry/lease identities and every unrelated predecessor table. It does
not treat a missing table as automatically acceptable.

The publication command requires repository write/merge access. It does not
force a branch or bypass GitHub merge requirements. A matching already-published
candidate is accepted on retry. Planning's existing `read_selection` recognizes
successful activation from the matching candidate plus the local installed
receipt; publishing a candidate alone does not assert a completed installation.

## Verification performed before delivery

Installer checks ran against a schema36 database created by the real predecessor
binary and migrated by the actual schema37 binary. Rehearsals covered a retained
tactical attempt and a retired/requeued ordinary opening. Corruption tests reject
changes to Learning, content, receipts, archived edits, Queue obligations and
other protected data. Wrapper tests cover failed/partial stops, schema/dataset
fences, process cleanup, same-process canonical recovery and publication retry.

Actual launchd registration, runtime receipt and phone rendering must still be
verified on the Mac. A successful source test or downloaded script is not an
installation result.
