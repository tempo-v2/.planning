# Tempo workspace and development


Before refreshing an assembled workspace's copy of `AGENTS.md`, preserve applicable
workspace-specific additions in `AGENTS.local.md` and read that companion
with the tracked guidance. Archive superseded instructions separately. The
tracked guidance and the accepted release contract govern ownership, behavior
and applicable checks. The root copy matches
`.planning/agent-guidance/AGENTS.md` byte for byte. Check it with
`python3 .planning/scripts/check_guidance_identity.py AGENTS.md`.

## Tempo Lean

The [assembly manifest](current-assembly.json) records the observed managed
installation. Its `candidate` is either the exact merged Lean release staged
for cutover or `null` when no release is pending. Superseded candidates are
kept in the [historical manifest](manifest.json). Lean builds from one Tempo
checkout with the UI and packaged Core inside it.

### Managed start

From a workspace with published Planning at `.planning`, run
`python3 -B .planning/scripts/manage_lean.py setup` once to install the root Make
targets. In an assembled workspace, `make build-ui` and `make init-dev`
still invoke the historical tools. Root `make start` owns the existing macOS
Lean registration. It reads the
qualified candidate and installed receipt, then activates the exact staged
candidate or restarts the verified installed release. Its authority is the
registered Lean service and its two workers, the retained database and
the published artifact pins. A historical checkout or a local development
build does not select managed artifacts. A stale candidate, conflicting
listener or mismatched registration stops preflight before shutdown.
Keep the workspace's Planning checkout current with
`git -C .planning pull --ff-only`. Preflight verifies published Planning
main and checks that the registered services can boot. It verifies the
private web profile against the retained receipt and validates the worker
commands and configured Stockfish path. Engine readiness belongs to the
tactic worker. Managed preflight launches zero engine processes.
Before shutdown and after activation, it verifies lock ownership for the
database writer, tactic worker, and daily queue worker. When a registered
process is down, another process holding its lock blocks startup before
shutdown or a journal write.

The published release record pins `private_browser_surface`. Current
candidates qualify `shared-browser` and activation verifies that the
admitted owner's Games jobs and book-miss Settings routes respond with 200
or a 503 with the typed view_unavailable response. A retained
study-drill-tactics predecessor requires 404 for both reads on restart or
rollback. Both surfaces verify the private HTML and require 403
for unauthenticated requests to that entry and the two routes. Opening-miss
backfill remains a host-only route and must return 404 even for the admitted
private owner. Verification performs seven local GETs with a four-second
socket timeout per request and performs no writes or job dispatch. An
unexpected response fails verification for that release.

Stage a reviewed merge from the workspace with
`python3 -B .planning/scripts/manage_lean.py stage TEMPO_CHECKOUT COMMIT REVIEWED_TREE`.
Publish the resulting artifact and input hashes in the Planning candidate.
The staging and startup commands share the installation lock. Before a
schema upgrade, the launcher rehearses migration and startup on a copy.
It preserves the stopped database, staged uploads and registrations before
migration. A failed atomic migration leaves the predecessor database in place.
Before restoring an upgraded database, recovery takes the exclusive database
lock and verifies that the predecessor rows and retained attempt still match
the stopped backup. Once the candidate may have accepted work, recovery
retains its database and cutover journal, including when the schema is
unchanged. During disposable
startup and after boot, `/api/context` independently confirms the dataset.
Study queue preparation and tactic reporting are separate operational
observations. Each Study verification probe compares one read of
`/api/study` with the indexed Study rows in a read-only SQLite snapshot. The
installer records ordinary attempts and opening-line run, revision and phase
separately. An ordinary advance requires the retained attempt's durable
result. An opening-line advance requires a higher persisted revision and the
command receipt for the exact retained run and revision. Leaving or replacing
that run also requires its final Leave or Repeat receipt. A changing view is
retried within the existing readiness poll.

### Finalize a candidate after an interrupted cutover

When the managed journal records that the candidate may have accepted writes,
run `python3 -B PATH_TO_PLANNING/scripts/manage_lean.py finalize-cutover` from
the checkout containing this command. The command takes the managed
installation lock and reads the current published selection from Planning
main. It requires the same still-selected candidate on Tempo main, the sealed
package, the qualification from the Planning revision identified by the
published proof's log digest, and the stopped predecessor database, receipt
and registrations.

Recovery preserves the candidate database for both schema upgrades and
same-schema changes. If the candidate's registered services are stopped or
only partially running, recovery stops the remaining services and rechecks
the retained database, pinned artifacts and exact registrations before
booting that candidate. It verifies the candidate and retained Study activity
through the normal activation readback. It records the installed receipt
before completing the cutover journal and can finish the journal on retry if
interrupted between those writes.

The stopped backup remains the predecessor recovery point. The recorded
activation phase establishes that the stopped preservation comparison
passed before boot. A journal written before that comparison evidence was
retained cannot supply its exact row counts. The receipt records the
qualification revision and activation phase in that case. Live queue
preparation can change projections after the recorded comparison.

### Apply the confirmed Capture repairs

After managed activation of the qualified schema-38 release, obtain the
registered commit and database path from `installed.json` in the Tempo Lean
state directory. Run its release binary with
`repair-captured-puzzles DATABASE dry-run` and save the emitted JSON outside
the repository. Review all four addressed identities, normalized content,
retirement effects, and affected work in the manifest. Apply with the same
published Planning checkout used for managed start.

```sh
python3 -B .planning/scripts/manage_lean.py repair-captured-puzzles /path/to/repair-manifest.json
```

The launcher verifies the registered release, uses the installation lock and
stops the managed processes. It takes one verified stopped backup, seals the
manifest beside it, calls the installed Catalog command and restarts the same
release. The backup directory records the completion phase and exact apply
reply. A failed apply may have committed earlier entries. The launcher keeps
those effects and restarts the service. Use a fresh dry-run to determine the
remaining work and retry after checking any changed precondition. After an
interruption, retry the managed command with the exact manifest if all repair
receipts were committed. The launcher verifies the healthy service or
restarts the same registered release if any process remained stopped. This
recovery uses the existing backup. If the repair is incomplete, use `make
start` to restore the registered service and review a fresh dry-run. Keep the
stopped backup as the recovery point.

Use the installed release binary with `audit-authored-puzzles DATABASE [AFTER]`
while the tactic companion is running. The audit is read-only. Keep separate
counts for confirmed, verified, suspicious and unavailable evidence.

### Apply the confirmed Capture mate reversal

For the confirmed incident, the managed command supports installed schemas 53
and 54. Check the current ledger and use the registered executable with `repair-captured-puzzles DATABASE dry-run-mate-reversal`
to derive a fresh manifest for the one confirmed incident. Verify the scoped
card, attempt and play, dataset and schema, corrected route and existing
Learning and work effects against a disposable rehearsal. If the dry run
reports completion, verify the retained receipt. Save an outstanding manifest
outside the repository and use the managed command.

```sh
python3 -B .planning/scripts/manage_lean.py repair-capture-mate-reversal /path/to/repair-manifest.json
```

The same managed backup and restart path verifies the current manifest
before stopping the services, seals it beside the stopped backup, and
applies it through the installed Catalog command. The dry run and native
transaction check the exact incident and its preconditions. Replay verifies
the existing receipt and the registered service.

### Development

Use `make start-dev TEMPO_SOURCE=/path/to/lean-checkout` for a separate
checkout and disposable database. It defaults to port 42823 and
`.local/lean-dev.sqlite3`. Set `TEMPO_DB` or `TEMPO_PORT` to select other
development resources. The equivalent standalone commands are:

```sh
npm --prefix ui ci
npm --prefix ui run build
cargo build --release --locked
target/release/tempo serve /path/to/disposable.sqlite3 42823 --no-worker
```

Run migration checks against a consistent copy of the predecessor database
and its staged upload directory. The registered service and retained dataset
belong to the managed release. Before stopping the service, verify the staged
artifacts against the published Planning candidate and the runtime receipt.
Both manifests must pin the two supported executable binaries and every regular file in
`ui/dist`, including piece artwork and board sounds. Extra files, missing
files, and symlinked paths within the release fail preflight. The installed receipt must
match the recorded private listener and HTML, both worker releases and
binaries, board audio hashes, and the full artifact inventory once recorded:

```sh
python3 -B scripts/check_lean_release.py RELEASE_DIR INSTALLED_JSON MERGE_COMMIT REVIEWED_TREE
```

After verifying the running release, publish the observed `installed` record
and clear the matching `candidate` in the same Planning change. The
instructions below reconstruct the retired multi-repository runtime in isolation.

## Historical multi-repository tooling

Use the matching Tempo and UI tooling in an assembled workspace. The
root Makefile includes `tempo/tools/local.mk`. With the single-service
launcher from [Tempo #17](https://github.com/tempo-v2/tempo/pull/17),
`make start` builds the checkout and restarts the registered Mac service
on its existing database and port. It closes verified development copies.
`make start-dev` defaults to port 41823 and
`.local/development/study.sqlite`. For a separate existing development
database, use `make start-dev TEMPO_DB=PATH`.
Create a new explicit development file with `make init-dev TEMPO_DB=PATH`.
`make build-ui` checks the output before installing packages or building.
See [Mac operating instructions](https://github.com/tempo-v2/tempo/blob/main/OPENING.md)
for development and the explicit installed lifecycle.

## Assemble the predecessor review candidate

From an empty workspace with this Planning checkout at `.planning`, run
`python3 -B .planning/scripts/current_workspace.py .`. Its
[manifest](current-assembly.json) records the exact review revisions and
separately identifies the installed baseline. The same program's `--verify`
mode checks those revisions, the locks, packaged Core and canonical guidance
without changing the workspace. Use that check before any review build.

Repeat `--source COMPONENT=PATH` to use existing local Git object stores.
`--offline` reports missing pinned commits without contacting remotes.
Re-running assembly reuses already verified, exact checkouts and rejects
dirty or mismatched inputs. The recipe uses the predecessor's pinned
guidance and assembly files.

## Reconstruct the historical interface candidate

Use the `interface-execution-2026-11-19` entry in [manifest.json](manifest.json)
with the workspace template and `workspace-corrective-portability.Cargo.lock`.
Fetch each listed feature branch or main, then check out the exact commit in
an isolated sibling-repository assembly. Verify the recorded trees, Cargo
lock, UI lock and vendored Core package before using the candidate. Use the
recorded qualification profile for reproducible test inputs.

```sh
cargo build --locked -p tempo --bin tempo --example game_detection_contract_host
make build-ui
node --test tempo/tests/game_detection_http.mjs
```

The browser acceptance command takes the production binary, external example
and dist directory as inputs. Use the project browser tooling and disposable
SQLite data. Production uses SQLite schema 11, Study wire 5, content wire 4
and portable format 5. Uploaded PGN follows normal legality and content
validation. Large pending commands can use the existing per-tab IndexedDB
pointer and inline session envelopes remain supported.

For inspection or recovery of current data, use the binary and UI associated
with the managed registration and a verified backup compatible with those
artifacts. The historical checkpoints below are for reconstructing their own
datasets and source. Keep a recovery copy outside the served UI directory and
start it separately from the managed listener.

The instructions below reproduce historical source pins in isolated
directories. Keep their database and build outputs separate and use current
tooling for development startup. In these older trees, `make start`
can displace installed Tempo.

## Reconstruct checkpoint 04

The [manifest](manifest.json) pins the component commits, toolchain, Core tarball and original installed artifact hashes. The [ledger](STATE.md) records which evidence applies to checkpoint 04.

Use an empty directory. Keep any existing workspace and its database in place. This example uses Git, Python 3, Make, Rust 1.98.1 and Node 26.12.0 as recorded in the manifest.

```sh
git clone --branch feat/installed-release-handoff https://github.com/tempo-v2/.planning.git .planning
python3 - <<'PY'
from pathlib import Path
import json
import shutil
import subprocess

planning = Path(".planning")
release = planning / "plans" / "usable-release"
with (release / "manifest.json").open() as source:
    checkpoint = json.load(source)["04"]
for repo, revision in checkpoint["repositories"].items():
    if repo == ".planning":
        continue
    branch = "feat/readable-modules" if repo == "tempo-types" else "feat/consolidated-release"
    subprocess.run(["git", "clone", "--no-checkout", "--single-branch", "--branch", branch,
                    f"https://github.com/tempo-v2/{repo}.git", repo], check=True)
    subprocess.run(["git", "-C", repo, "checkout", "--detach", revision], check=True)
shutil.copyfile(planning / "workspace.template.toml", "Cargo.toml")
shutil.copyfile(release / "workspace-04.Cargo.lock", "Cargo.lock")
guidance = planning / "agent-guidance" / "AGENTS.md"
if guidance.exists() and not Path("AGENTS.md").exists():
    shutil.copyfile(guidance, "AGENTS.md")
Path("Makefile").write_text("include tempo/tools/local.mk\n")
PY
```

The checked-in UI lock consumes the Core tarball bundled in `tempo-ui/vendor`. It needs no sibling source override. These are the commands for producing the optimized binary and UI used for the release.

```sh
cargo build --release --locked -p tempo
make build-ui
```

The original binary and served web hashes identify the recorded Mac
installation. A build from a different checkout path or host can have
different native binary bytes.

See the [Mac operations and recovery instructions](https://github.com/tempo-v2/tempo/blob/cf94c79cc69820e1819ad32a4112a20b452ca1d6/OPENING.md).

## Reconstruct the November 18 main candidate

Use an empty directory with the Rust and Node versions recorded for
`main-candidate-2026-11-18` in the manifest. This candidate uses the same
workspace Cargo lock as checkpoint 04 and consumes the Core 0.2.2 tarball from
the UI repository.

```sh
git clone https://github.com/tempo-v2/.planning.git .planning
git -C .planning fetch origin refs/pull/4/head
git -C .planning checkout --detach FETCH_HEAD
python3 - <<'PY'
from pathlib import Path
import json
import shutil
import subprocess

planning = Path(".planning")
release = planning / "plans" / "usable-release"
candidate = json.loads((release / "manifest.json").read_text())["main-candidate-2026-11-18"]
for repo, revision in candidate["repositories"].items():
    url = f"https://github.com/tempo-v2/{repo}.git"
    subprocess.run(["git", "clone", "--no-checkout", url, repo], check=True)
    pull = candidate["pull_requests"][repo]
    subprocess.run(["git", "-C", repo, "fetch", "origin", f"refs/pull/{pull}/head"], check=True)
    subprocess.run(["git", "-C", repo, "checkout", "--detach", revision], check=True)
shutil.copyfile(planning / "workspace.template.toml", "Cargo.toml")
shutil.copyfile(planning / candidate["workspace_lock"]["path"], "Cargo.lock")
Path("Makefile").write_text("include tempo/tools/local.mk\n")
PY
cargo build --locked -p tempo
make build-ui
```

## Build the shared Study candidate

Use a separate assembled workspace with the revisions in the [shared Study
ledger](STATE.md#shared-study-decision-contracts-november-18-2026). For each
changed component, clone its repository and fetch its linked PR head using
`git fetch origin refs/pull/PR_NUMBER/head`. Check out the listed commit. For
reused components, check out the listed main commit.

Use the workspace template, Cargo lock and Core package described above.
Run `cargo build --release --locked -p tempo` and, in the UI repository, run
`npm ci` and `npm run build`. For local qualification, serve that UI build with
the matching binary and a disposable SQLite database.

## Remaining audit release

Use the `remaining-audit-release-2026-11-20` entry in the
[manifest](manifest.json) to assemble the merged component revisions,
workspace template, Cargo lock and packaged Core 0.2.4 in an isolated
workspace. The merged trees match the reviewed candidate trees.
Build the binary with `cargo build --release --locked -p tempo` and the
paired UI with `make build-ui`. The [run ledger](STATE.md#remaining-audit-release-november-20-2026)
records the evidence against that assembly and the registered installation.

The diagnostic tests use disposable data. Run
`python3 -B tempo/tests/runtime_diagnostics.py -v` and
`node --test tempo/tests/diagnostics_recovery.mjs` with `TEMPO_BIN` pointing
to the built binary and `TEMPO_UI` pointing to the built UI. Run the bounded
collector checks with
`python3 -B -m unittest discover -s tempo/tools/tests -p test_diagnose.py`.
