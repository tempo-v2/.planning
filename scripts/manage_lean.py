"""Stage, activate, recover, restart or maintain the qualified Tempo Lean release."""

import argparse
import base64
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import sqlite3
from stat import S_ISREG
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic

from check_lean_release import (MANIFEST, artifact_inventory, regular_file, require, verify_artifact_bytes,
                                verify_artifacts)
from check_lean_release import (PRESENTATION_MARKER, PRESENTATION_SCOPE, QUALIFICATION_MARKER, QUALIFICATION_SCOPE,
                                QUALIFICATION_SCRIPTS, qualification_identity,
                                verify_candidate, verify_installed_identity, verify_qualification)
from check_lean_release import (SHARED_PRIVATE_BROWSER_SURFACE, candidate_private_browser_surface,
                                private_browser_surface)
import lean_installation as host

TEMPO_REMOTE = "https://github.com/tempo-v2/tempo.git"
PLANNING_REMOTE = "https://github.com/tempo-v2/.planning.git"
INCLUDE = b"include .planning/scripts/lean.mk"
LEGACY_INCLUDE = b"include tempo/tools/local.mk"
MIGRATED_INCLUDE = INCLUDE + b" .planning/scripts/lean-historical.mk"


@dataclass(frozen=True)
class Release:
    commit: str
    tree: str
    schema: int
    core: str
    hashes: dict
    inputs: dict
    private_browser_surface: str

    @classmethod
    def candidate(cls, record):
        return cls(record["commit"], record["reviewed_tree"], record["sqlite_schema"],
                   record["core_version"], record["artifacts"], record["inputs"],
                   candidate_private_browser_surface(record))

    @classmethod
    def installed(cls, manifest):
        record = manifest["installed"]
        return cls(record["commit"], record["reviewed_tree"], record["sqlite_schema"],
                   manifest["core_version"], record["artifact_hashes"], record["inputs"],
                   private_browser_surface(record))

    def verify(self, installation):
        verify_artifacts(installation.release(self.commit), self.commit, self.tree, self.hashes,
                         self.core, self.inputs)

    def verify_receipt(self, receipt):
        require(self.commit == receipt["commit"] and self.schema == receipt["schema"]
                and self.hashes == receipt["artifact_hashes"], "Installed receipt differs from the release pin")
        require(receipt["binary_sha256"] == self.hashes["bin/tempo"]
                and receipt["assets"] == self.entries()
                and receipt["private_web"]["html_sha256"] == self.hashes["ui/dist/private.html"],
                "Installed server or UI receipt differs")
        for key, name in (("tactic_worker", "bin/tempo-tactic-worker"), ("daily_queue_worker", "bin/tempo")):
            require(receipt[key]["release"] == self.commit
                    and receipt[key]["binary_sha256"] == self.hashes[name],
                    f"Installed {key} receipt differs")

    def entries(self):
        return {name: self.hashes["ui/dist/" + name]
                for name in ("index.html", "assets/app.js", "assets/app.css")}


def setup(workspace):
    planning = workspace / ".planning"
    require(planning.resolve() == MANIFEST.parents[2] and (planning / "scripts/lean.mk").is_file(),
            "Run setup with the Planning checkout at .planning in the workspace")
    root_make = workspace / "Makefile"
    require(not root_make.is_symlink(), "The workspace Makefile must be a regular file")
    original = root_make.read_bytes() if root_make.exists() else b""
    lines = original.splitlines()
    require(not re.search(br"(?m)^\s*(start|start-dev)\s*:", original),
            "The workspace has custom start targets. Resolve those targets before setup")
    known_includes = (INCLUDE, LEGACY_INCLUDE, MIGRATED_INCLUDE)
    includes = [line for line in lines if line in known_includes]
    require(len(includes) <= 1, "Resolve conflicting root Makefile includes before setup")
    if includes == [INCLUDE]:
        return
    if includes:
        old_include = includes[0]
        updated = b"".join(INCLUDE + line[len(old_include):]
                           if line.rstrip(b"\r\n") == old_include else line
                           for line in original.splitlines(keepends=True))
    else:
        separator = b"\n" if original and not original.endswith(b"\n") else b""
        updated = original + separator + INCLUDE + b"\n"
    mode = root_make.stat().st_mode & 0o777 if root_make.exists() else 0o644
    require((root_make.read_bytes() if root_make.exists() else b"") == original,
            "The workspace Makefile changed during setup")
    host.atomic_write(root_make, updated, mode)


def remote_main(url):
    value = host.command("git", "ls-remote", "--exit-code", url, "refs/heads/main").stdout.split()
    require(len(value) == 2 and value[1] == "refs/heads/main" and re.fullmatch(r"[0-9a-f]{40}", value[0]),
            f"Could not verify main at {url}")
    return value[0]


def published_planning(*, recovery=False):
    planning = MANIFEST.parents[2]
    if not recovery:
        require(not host.command("git", "--no-replace-objects", "-C", planning, "status", "--porcelain").stdout,
                "Use a clean published Planning checkout for managed start")
    require(host.command("git", "-C", planning, "remote", "get-url", "origin").stdout.strip()
            in (PLANNING_REMOTE, "git@github.com:tempo-v2/.planning.git"),
            "Planning does not identify its published repository")
    published = remote_main(PLANNING_REMOTE)
    if not recovery:
        head = host.command("git", "--no-replace-objects", "-C", planning, "rev-parse", "HEAD").stdout.strip()
        require(head == published,
                "Planning main advanced. Run git -C .planning pull --ff-only origin main before retrying make start")
    tracked = host.command("git", "--no-replace-objects", "-C", planning, "show",
                           f"{published}:{MANIFEST.relative_to(planning)}").stdout.encode()
    if not recovery:
        require(MANIFEST.read_bytes() == tracked, "The assembly manifest changed during preflight")
    return published, tracked

def verify_published_candidate(candidate):
    require(remote_main(TEMPO_REMOTE) == candidate.commit, "Tempo main differs from the qualified candidate")


def read_selection(installation, manifest, receipt):
    require(manifest["profile"] == "lean" and receipt["service"] == host.SERVER
            and receipt["database"] == str(installation.database), "Receipt does not identify the managed Lean installation")
    record = manifest["candidate"]
    candidate = Release.candidate(record) if record is not None else None
    if candidate is not None and candidate.commit == receipt["commit"]:
        # Activation completed and Planning still carries the pending record.
        installed = candidate
        candidate = None
    else:
        verify_installed_identity(manifest["installed"], receipt)
        installed = Release.installed(manifest)
    installed.verify_receipt(receipt)
    installed.verify(installation)
    if candidate is not None:
        path = installation.release(candidate.commit)
        record = verify_candidate(manifest, receipt, path, candidate.commit, candidate.tree)
        seal = read_stage_seal(installation, candidate.commit, candidate.tree)
        require(stage_identity(record) == seal, "Published candidate differs from its first-build seal")
        verify_qualification(record, path)
        verify_published_candidate(candidate)
    return installed, candidate


def locked_installation(installation):
    require(sys.platform == "darwin", "The managed Lean registration requires macOS")
    require(installation.state.resolve(strict=True) == installation.state and installation.state.is_dir(),
            "The managed Lean state directory is missing or redirected")
    fd = os.open(installation.state / ".managed-cutover.lock",
                 os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    lock = os.fdopen(fd, "w")
    try:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock.close()
        raise
    return lock


def build(source, target, *, release):
    started = monotonic()
    target = target.resolve()
    for relative in ("ui", "ui/dist", "ui/node_modules"):
        output = source / relative
        require(output.resolve() == output, f"Build output is redirected: {output}")
    subprocess.run(["npm", "--prefix", "ui", "ci"], cwd=source, check=True, timeout=240)
    subprocess.run(["npm", "--prefix", "ui", "run", "build"], cwd=source, check=True, timeout=120)
    bins = ["--workspace", "--bins"] if release else ["--bin", "tempo"]
    # A sealed optimized build can make progress slowly when the machine is busy.
    # Development keeps its shorter invocation budget.
    compile_timeout = 2700 if release else 600
    env = {**os.environ, "CARGO_TARGET_DIR": str(target), "CARGO_INCREMENTAL": "0"}
    subprocess.run(["cargo", "build", "--locked", "--release", *bins],
                   cwd=source, env=env, check=True, timeout=compile_timeout)
    print(f"Build completed in {monotonic() - started:.1f}s (UI setup/build and Rust build; target {target})", file=sys.stderr)
    return target / "release"


def read_installed_receipt(installation):
    directory = os.open(installation.state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fd = os.open(installation.receipt.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                         dir_fd=directory)
        except OSError as error:
            raise ValueError("Installed receipt is missing or redirected") from error
        with os.fdopen(fd, "rb") as receipt:
            require(S_ISREG(os.fstat(receipt.fileno()).st_mode), "Installed receipt must be a regular file")
            return receipt.read()
    finally:
        os.close(directory)


def reviewed_build_inputs(source, commit):
    lock = "ui/package-lock.json"

    def blob(name):
        return subprocess.check_output(["git", "--no-replace-objects", "-C", source, "cat-file", "blob", f"{commit}:{name}"], timeout=30)

    ui_lock = blob(lock)
    package = json.loads(ui_lock)["packages"]["node_modules/@tempo-v2/core-components"]
    core = package["version"]
    require(re.fullmatch(r"\d+\.\d+\.\d+", core), "Invalid reviewed Core package version")
    vendor = f"ui/vendor/tempo-v2-core-components-{core}.tgz"
    return core, {name: hashlib.sha256(data).hexdigest()
                  for name, data in (("Cargo.lock", blob("Cargo.lock")), (lock, ui_lock), (vendor, blob(vendor)))}


# Prune build output directories created by staging rather than walking them.
GENERATED_STAGE_DIRECTORIES = {Path(name) for name in ("bin", "ui/dist", "ui/node_modules")}
GENERATED_STAGE_FILES = {
    Path(name) for name in ("staged-source-tree", "artifact-hashes.json", "qualification.json", "qualification.log")
}


def verify_source_inventory(directory, expected, *, exact):
    def failed(error):
        raise error

    for base, directories, files in os.walk(directory, onerror=failed):
        for name in [*directories, *files]:
            path = Path(base) / name
            relative = path.relative_to(directory)
            if relative in expected:
                continue
            require(not exact and not path.is_symlink(), f"Unexpected staged source path: {relative}")
            if path.is_dir() and relative in GENERATED_STAGE_DIRECTORIES:
                directories.remove(name)
                continue
            require(path.is_file() and relative in GENERATED_STAGE_FILES,
                    f"Unexpected staged source path: {relative}")


def verify_reviewed_source(source, commit, directory, *, exact):
    entries = subprocess.check_output(
        ["git", "--no-replace-objects", "-C", source, "ls-tree", "-rz", "--full-tree", commit], timeout=30,
    ).split(b"\0")
    files = {}
    parents = set()
    for entry in entries[:-1]:
        identity, encoded = entry.split(b"\t", 1)
        mode, kind, digest = identity.split()
        name = Path(os.fsdecode(encoded))
        require(not name.is_absolute() and ".." not in name.parts and kind == b"blob"
                and mode in (b"100644", b"100755"), f"Unsupported reviewed source entry: {name}")
        files[name] = digest.decode("ascii")
        parents.update(parent for parent in name.parents if parent != Path("."))
        path = regular_file(directory, name)
        require(bool(path.stat().st_mode & 0o100) == (mode == b"100755"),
                f"Staged source mode differs from the reviewed tree: {name}")
    verify_source_inventory(directory, set(files) | parents, exact=exact)
    paths = list(files)
    for offset in range(0, len(paths), 128):
        names = paths[offset:offset + 128]
        actual = host.command("git", "--no-replace-objects", "-C", directory, "hash-object", "--no-filters",
                              "--", *names, timeout=30).stdout.splitlines()
        require(actual == [files[name] for name in names], "Staged source bytes differ from the reviewed tree")
    return files


def stage_identity(record):
    return {key: record[key] for key in ("commit", "reviewed_tree", "artifacts", "core_version", "inputs")}


def read_stage_seal(installation, commit, tree):
    release = installation.release(commit)
    require(release.parent.resolve(strict=True) == release.parent, "The managed releases directory is redirected")
    name = f"staged-{commit}.json"
    require(os.path.lexists(installation.state / name), "Missing first-build seal for the staged release")
    seal = json.loads(regular_file(installation.state, name).read_bytes())
    require(seal == stage_identity(seal) and seal["commit"] == commit and seal["reviewed_tree"] == tree,
            "First-build seal differs from the reviewed release")
    verify_artifacts(release, commit, tree, seal["artifacts"], seal["core_version"], seal["inputs"])
    return seal


def write_stage_seal(path, seal):
    with NamedTemporaryFile(dir=path.parent) as pending:
        pending.write((json.dumps(seal, indent=2) + "\n").encode())
        pending.flush()
        os.fsync(pending.fileno())
        # Link publishes the complete record without replacing an earlier seal.
        os.link(pending.name, path)
        host.sync_directory(path.parent)


def stage(installation, source, commit, tree, workspace):
    started = monotonic()
    require(re.fullmatch(r"[0-9a-f]{40}", tree), "Expected a full reviewed tree")
    require(remote_main(TEMPO_REMOTE) == commit, "Stage the reviewed Tempo main commit")
    path = installation.release(commit)
    seal_path = installation.state / f"staged-{commit}.json"
    require(path.parent.resolve(strict=True) == path.parent, "The managed releases directory is redirected")
    target = (workspace / "target/lean-managed-release").resolve()
    require(not target.is_relative_to(installation.state), "Build cache is inside the managed installation")
    source = source.resolve(strict=True)
    actual = host.command("git", "--no-replace-objects", "-C", source, "rev-parse", f"{commit}^{{tree}}").stdout.strip()
    require(tree == actual, "Source differs from the reviewed tree")
    core, inputs = reviewed_build_inputs(source, commit)
    receipt = json.loads(read_installed_receipt(installation))
    require(commit != receipt["commit"], "The requested release is already installed")
    fresh = not os.path.lexists(path)
    if fresh:
        require(not os.path.lexists(seal_path), "First-build seal exists without its staged release")
        path.mkdir(mode=0o700)
        try:
            with TemporaryDirectory(prefix="tempo-source-") as directory:
                archive = Path(directory) / "source.tar"
                subprocess.run(["git", "--no-replace-objects", "-C", source, "archive", "--format=tar",
                                f"--output={archive}", commit], check=True, timeout=30)
                host.command("tar", "-xf", archive, "-C", path)
            verify_artifact_bytes(path, inputs)
            verify_reviewed_source(source, commit, path, exact=True)
            built = build(path, target, release=True)
            (path / "bin").mkdir()
            for name in ("tempo", "tempo-tactic-worker"):
                shutil.copy2(built / name, path / "bin" / name)
            host.atomic_write(path / "staged-source-tree", (tree + "\n").encode())
            hashes = {name: host.sha256(regular_file(path, name)) for name in sorted(artifact_inventory(path))}
            host.write_json(path / "artifact-hashes.json", hashes)
            verify_artifacts(path, commit, tree, hashes, core, inputs)
            write_stage_seal(seal_path, {"commit": commit, "reviewed_tree": tree, "artifacts": hashes,
                                        "core_version": core, "inputs": inputs})
        except BaseException:
            # An interrupted first stage may leave a seal with no release.
            # Its identity is never reused to authorize a different build.
            shutil.rmtree(path)
            raise
    seal = read_stage_seal(installation, commit, tree)
    verify_reviewed_source(source, commit, path, exact=False)
    require(seal["core_version"] == core and seal["inputs"] == inputs,
            "First-build inputs differ from the reviewed Git blobs")
    mode = "new package" if fresh else "reused sealed package"
    print(f"Staged {commit} in {monotonic() - started:.1f}s ({mode})", file=sys.stderr)
    print(json.dumps({**seal, "predecessor": receipt["commit"]}, indent=2))


def rehearse_staged(installation, commit, tree, schema):
    """Qualify a sealed release on an online snapshot before candidate publication."""
    require(type(schema) is int and schema > 0, "Expected a positive candidate schema")
    path = installation.release(commit)
    seal = read_stage_seal(installation, commit, tree)
    release = Release.candidate({**seal, "sqlite_schema": schema,
                                 "private_browser_surface": SHARED_PRIVATE_BROWSER_SURFACE})
    verify_published_candidate(release)
    started = monotonic()
    binary = path / "bin/tempo"
    reconciliation = ({"reconciliation_binary": host.ReconciliationBinary(binary, release.hashes["bin/tempo"])}
                      if schema == host.GAME_TACTIC_RECONCILIATION_SCHEMA else {})
    with TemporaryDirectory(prefix="tl-", dir="/tmp") as directory:
        result = host.rehearse(installation, binary, schema, Path(directory).resolve(), **reconciliation)
    require(read_stage_seal(installation, commit, tree) == seal,
            "First-build seal changed during rehearsal")
    print(f"Rehearsed {commit} on schema {schema} in {monotonic() - started:.1f}s", file=sys.stderr)
    return {"commit": commit, "reviewed_tree": tree, "schema": schema, "preservation": result}


def qualify_staged(installation, source, commit, tree, schema):
    """Verify the sealed package and rehearse it against the installed database."""
    installed = json.loads(read_installed_receipt(installation))
    seal = read_stage_seal(installation, commit, tree)
    path = installation.release(commit)
    source = source.resolve(strict=True)
    require(host.command("git", "--no-replace-objects", "-C", source, "rev-parse", f"{commit}^{{tree}}").stdout.strip() == tree,
            "Qualification source differs from the staged tree")
    core, inputs = reviewed_build_inputs(source, commit)
    require(seal["core_version"] == core and seal["inputs"] == inputs,
            "First-build inputs differ from the reviewed Git blobs")
    verify_reviewed_source(source, commit, path, exact=False)

    rehearsal = rehearse_staged(installation, commit, tree, schema)
    record = {**seal, "sqlite_schema": schema, "predecessor": installed["commit"],
              "private_browser_surface": SHARED_PRIVATE_BROWSER_SURFACE}
    release = Release.candidate(record)
    require(read_stage_seal(installation, commit, tree) == seal,
            "First-build seal changed during qualification")
    verify_published_candidate(release)
    require(json.loads(read_installed_receipt(installation)) == installed,
            "Installed predecessor changed during staged qualification")
    transcript = json.dumps(rehearsal, sort_keys=True).encode() + b"\n" + QUALIFICATION_MARKER + b"\n"
    proof = {"identity": qualification_identity(record),
             "verification": "local",
             "log_sha256": hashlib.sha256(transcript).hexdigest(),
             "scope": QUALIFICATION_SCOPE,
             "preservation": rehearsal["preservation"]}
    host.atomic_write(path / "qualification.log", transcript)
    host.write_json(path / "qualification.json", proof)
    verify_qualification({**record, "qualification": proof}, path)
    return proof


def native_source_digest(source, predecessor, commit):
    """Require the complete tracked non-UI tree, including modes, to be identical."""
    def entries(revision):
        require(re.fullmatch(r"[0-9a-f]{40}", revision), "Expected an exact native comparison commit")
        raw = subprocess.check_output(
            ["git", "--no-replace-objects", "-C", source, "ls-tree", "-r", "-z", "--full-tree", revision],
            timeout=30)
        return b"".join(record + b"\0" for record in raw.split(b"\0") if record
                        and not record.split(b"\t", 1)[1].startswith(b"ui/"))

    old, new = entries(predecessor), entries(commit)
    require(old and old == new, "Presentation qualification requires identical non-UI source")
    return hashlib.sha256(new).hexdigest()


def qualify_presentation(installation, source, commit, tree, schema):
    """Qualify a staged UI-only update using source and package identities alone."""
    installed_bytes = read_installed_receipt(installation)
    installed = json.loads(installed_bytes)
    publication = published_planning()
    manifest = json.loads(publication[1])
    previous = Release.installed(manifest)
    verify_installed_identity(manifest["installed"], installed)
    previous.verify_receipt(installed)
    previous.verify(installation)
    require(type(schema) is int and schema == previous.schema
            and previous.private_browser_surface == SHARED_PRIVATE_BROWSER_SURFACE,
            "Presentation qualification requires unchanged schema and private browser surface")
    seal = read_stage_seal(installation, commit, tree)
    source = source.resolve(strict=True)
    path = installation.release(commit)
    require(host.command("git", "--no-replace-objects", "-C", source, "rev-parse", f"{commit}^{{tree}}").stdout.strip() == tree
            and host.command("git", "--no-replace-objects", "-C", source, "rev-parse",
                             f"{previous.commit}^{{tree}}").stdout.strip() == previous.tree,
            "Presentation source differs from the reviewed trees")
    core, inputs = reviewed_build_inputs(source, commit)
    require(seal["core_version"] == core and seal["inputs"] == inputs
            and inputs["Cargo.lock"] == previous.inputs["Cargo.lock"],
            "Presentation build inputs differ from the reviewed source or retained Cargo lock")
    verify_reviewed_source(source, commit, path, exact=False)
    digest = native_source_digest(source, previous.commit, commit)
    record = {**seal, "sqlite_schema": schema, "predecessor": previous.commit,
              "private_browser_surface": SHARED_PRIVATE_BROWSER_SURFACE}
    release = Release.candidate(record)
    require(commit != previous.commit, "The requested release is already installed")
    verify_published_candidate(release)
    require(read_stage_seal(installation, commit, tree) == seal
            and read_installed_receipt(installation) == installed_bytes
            and published_planning() == publication,
            "Installation or selection changed during presentation qualification")
    result = {"commit": commit, "reviewed_tree": tree, "schema": schema,
              "predecessor": previous.commit, "native_source_sha256": digest}
    transcript = json.dumps(result, sort_keys=True).encode() + b"\n" + PRESENTATION_MARKER + b"\n"
    proof = {"identity": qualification_identity(record), "verification": "local",
             "log_sha256": hashlib.sha256(transcript).hexdigest(), "scope": PRESENTATION_SCOPE,
             "native_source_sha256": digest}
    host.atomic_write(path / "qualification.log", transcript)
    host.write_json(path / "qualification.json", proof)
    verify_qualification({**record, "qualification": proof}, path)
    return proof


def live_receipt(receipt, release, observed):
    pids, private, study = observed
    tactic_worker = dict(receipt["tactic_worker"], release=release.commit,
                         binary_sha256=release.hashes["bin/tempo-tactic-worker"], verified_pid=pids[host.TACTICS])
    tactic_worker.pop("activation_counts", None)
    return dict(receipt, commit=release.commit, schema=release.schema, verified_pid=pids[host.SERVER],
                binary_sha256=release.hashes["bin/tempo"], assets=release.entries(),
                ui_assets=release.entries(), ui_sha256=release.entries()["assets/app.js"],
                artifact_hashes=release.hashes, private_web=private, study_readback=study,
                board_audio_assets={name: release.hashes[f"ui/dist/assets/{name}"]
                                    for name in receipt["board_audio_assets"]},
                tactic_worker=tactic_worker,
                daily_queue_worker=dict(receipt["daily_queue_worker"], release=release.commit,
                                        binary_sha256=release.hashes["bin/tempo"], verified_pid=pids[host.QUEUE]))


def use_registrations(installation, records):
    for label, data in records.items():
        host.atomic_write(installation.registration(label), data)
        host.command("/usr/bin/plutil", "-lint", installation.registration(label))


def verify_boot_registrations(installation, expected):
    actual = {label: regular_file(installation.agents, f"{label}.plist").read_bytes()
              for label in expected}
    require(actual == expected, "Lean registrations changed before boot")


def presentation_readiness(installation, release, records, candidate, dataset):
    """Verify the deployed presentation and addressed service through public HTTP."""
    def ready():
        running = host.registrations_match_live(installation, records, release)
        if (running.keys() != host.EXECUTABLES.keys()
                or any(host.listener_pids(port) != {running[host.SERVER]} for port in (host.PORT, host.PRIVATE_PORT))
                or host.get_json("/api/health") != host.HEALTH):
            return None
        host.verify_runtime_locks(installation.database, running)
        if not host.context_matches({"dataset": dataset}):
            return None
        return running

    running = host.wait_for(ready, "Registered Lean processes and presentation health did not settle")
    for path, digest in candidate.hashes.items():
        if not path.startswith("ui/dist/") or path.endswith("/private.html"):
            continue
        route = "/" if path.endswith("/index.html") else "/" + path.removeprefix("ui/dist/")
        status, body = host.get(route)
        require(status == 200 and hashlib.sha256(body).hexdigest() == digest, f"Served asset differs: {route}")
    private = host.verify_private(records, candidate.hashes, candidate.private_browser_surface)
    require(host.registrations_match_live(installation, records, release) == running,
            "Lean processes changed during presentation verification")
    return running, private, None


def presentation_cutover(installation, receipt, installed, candidate, old_specs, expected, context, source):
    receipt_bytes, running, publication, database_file = context
    record = json.loads(publication[1])["candidate"]
    proof = record["qualification"]
    require(candidate.schema == installed.schema and proof["scope"] == PRESENTATION_SCOPE
            and candidate.private_browser_surface == installed.private_browser_surface,
            "Presentation activation requires a qualified unchanged-schema release")
    digest = native_source_digest(source, installed.commit, candidate.commit)
    require(proof["native_source_sha256"] == digest, "Qualified native source differs")
    require(published_planning() == publication and read_installed_receipt(installation) == receipt_bytes,
            "Installation or selection changed before presentation activation")
    host.verify_database_file(installation, database_file)
    host.verify_runtime_locks(installation.database, running)
    entry = {"phase": "presentation_switch", "predecessor": installed.commit, "candidate": candidate.commit,
             "schema": candidate.schema, "dataset": expected["dataset"], "database_file": list(database_file),
             "native_source_sha256": digest, "planning_revision": publication[0],
             "manifest_sha256": hashlib.sha256(publication[1]).hexdigest(),
             "manifest": json.loads(publication[1]),
             "old_receipt": base64.b64encode(receipt_bytes).decode("ascii"),
             "old_specs": {label: base64.b64encode(raw).decode("ascii") for label, raw in old_specs.items()}}
    host.write_json(installation.journal, entry)
    resume_presentation(installation, entry, source)


def resume_presentation(installation, entry, source):
    """Recover a verified presentation switch using only local release evidence."""
    require(entry["phase"] in ("presentation_switch", "presentation_candidate_may_accept", "presentation_restoring"),
            "No interrupted presentation switch")
    manifest = entry["manifest"]
    installed = Release.installed(manifest)
    record = manifest["candidate"]
    candidate = Release.candidate(record)
    receipt_bytes = base64.b64decode(entry["old_receipt"], validate=True)
    receipt = json.loads(receipt_bytes)
    require(installed.commit == entry["predecessor"] and candidate.commit == entry["candidate"]
            and installed.schema == candidate.schema == entry["schema"]
            and installed.private_browser_surface == candidate.private_browser_surface
            and receipt["service"] == host.SERVER and receipt["database"] == str(installation.database),
            "Presentation journal differs from the selected installation")
    old_path, new_path = installation.release(installed.commit), installation.release(candidate.commit)
    verify_installed_identity(manifest["installed"], receipt)
    installed.verify_receipt(receipt)
    installed.verify(installation)

    def local_candidate_valid():
        try:
            verify_candidate(manifest, receipt, new_path, candidate.commit, candidate.tree)
            candidate.verify(installation)
            require(stage_identity(record) == read_stage_seal(installation, candidate.commit, candidate.tree),
                    "Published presentation candidate differs from its first-build seal")
            proof = record["qualification"]
            verify_qualification(record, new_path)
            require(proof["scope"] == PRESENTATION_SCOPE
                    and proof["native_source_sha256"] == entry["native_source_sha256"],
                    "Qualified presentation native source differs")
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"Retaining known native predecessor: {error}", file=sys.stderr)
            return False
        return True
    current_bytes = read_installed_receipt(installation)
    if current_bytes != receipt_bytes:
        current = json.loads(current_bytes)
        if entry["phase"] == "presentation_restoring" and current["commit"] == installed.commit:
            installed.verify_receipt(current)
            require(current["service"] == receipt["service"] and current["database"] == receipt["database"],
                    "Current receipt differs from the interrupted predecessor restoration")
        else:
            candidate.verify_receipt(current)
            require(entry["phase"] in ("presentation_candidate_may_accept", "presentation_restoring")
                    and current["presentation_activation"] == {
                        "predecessor": installed.commit, "native_source_sha256": entry["native_source_sha256"],
                        "dataset": entry["dataset"]}, "Current receipt differs from the interrupted presentation")
    old_specs = {label: base64.b64decode(raw, validate=True) for label, raw in entry["old_specs"].items()}
    require(old_specs.keys() == host.EXECUTABLES.keys(), "Presentation journal registration inventory differs")
    new_specs = host.replacement_registrations(old_specs, new_path)
    actual = {label: regular_file(installation.agents, f"{label}.plist").read_bytes() for label in old_specs}
    require(all(actual[label] in (old_specs[label], new_specs[label]) for label in actual),
            "Registered presentation differs from the retained or selected release")
    host.verify_registered_profile(old_specs, receipt)
    database_file = tuple(entry["database_file"])
    host.verify_database_file(installation, database_file)

    def verify_journal():
        require(read_installed_receipt(installation) == current_bytes
                and json.loads(regular_file(installation.state, installation.journal.name).read_bytes()) == entry,
                "Installation changed during presentation switch")

    def selection_still_current():
        try:
            publication = published_planning()
            require(publication[0] == entry["planning_revision"]
                    and hashlib.sha256(publication[1]).hexdigest() == entry["manifest_sha256"]
                    and json.loads(publication[1]) == manifest,
                    "Published presentation selection changed during activation")
            verify_published_candidate(candidate)
            require(native_source_digest(source, installed.commit, candidate.commit) == entry["native_source_sha256"],
                    "Qualified presentation native source differs")
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"Presentation selection no longer verifies: {error}. Retaining predecessor.", file=sys.stderr)
            return False
        return True

    # Only the first authorized activation needs fresh publication. Once the
    # candidate may have served requests, recovery is of that same local release.
    may_accept = entry["phase"] == "presentation_candidate_may_accept"
    advance = (entry["phase"] != "presentation_restoring" and local_candidate_valid()
               and (may_accept or selection_still_current()))
    observed = None
    if actual == old_specs:
        require(host.registrations(installation, old_path) == old_specs,
                "Predecessor registrations differ during presentation switch")
        running = host.registrations_match_live(installation, old_specs, old_path)
        host.verify_runtime_locks(installation.database, running)
        if not advance and running.keys() == host.EXECUTABLES.keys():
            try:
                observed = presentation_readiness(installation, old_path, old_specs, installed, entry["dataset"])
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                host.stop(installation, old_specs, old_path)
        else:
            host.stop(installation, old_specs, old_path)
    elif actual == new_specs:
        require(host.registrations(installation, new_path) == new_specs,
                "Candidate registrations differ during presentation switch")
        running = host.registrations_match_live(installation, new_specs, new_path)
        host.verify_runtime_locks(installation.database, running)
        if advance and may_accept and running.keys() == host.EXECUTABLES.keys():
            try:
                observed = presentation_readiness(installation, new_path, new_specs, candidate, entry["dataset"])
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                host.stop(installation, new_specs, new_path)
        else:
            require(may_accept or entry["phase"] == "presentation_restoring" or not running,
                    "Candidate ran before authorized presentation activation")
            host.stop(installation, new_specs, new_path)
    else:
        require(entry["phase"] != "presentation_switch",
                "Partial presentation registrations precede the activation marker")
        host.stop_mixed(installation, {
            label: (actual[label], old_path if actual[label] == old_specs[label] else new_path)
            for label in actual
        })

    if observed is None:
        host.verify_runtime_locks(installation.database, {})
        host.verify_database_file(installation, database_file)
        verify_journal()
        # A loss of publication after the old processes stopped must never
        # prevent restarting the still-authoritative predecessor.
        if advance and not may_accept:
            advance = selection_still_current() and local_candidate_valid()
        selected, path, specs = ((candidate, new_path, new_specs) if advance else (installed, old_path, old_specs))
        selected.verify(installation)
        host.verify_database_file(installation, database_file)
        phase = "presentation_candidate_may_accept" if advance else "presentation_restoring"
        if entry["phase"] != phase:
            entry = {**entry, "phase": phase}
            host.write_json(installation.journal, entry)
        # On reboot launchd can activate a persisted plist even before bootstrap;
        # the marker must precede the first persistent candidate registration.
        use_registrations(installation, specs)
        verify_boot_registrations(installation, specs)
        host.boot(installation)
        observed = presentation_readiness(installation, path, specs, selected, entry["dataset"])
    else:
        selected, path, specs = ((candidate, new_path, new_specs) if advance else (installed, old_path, old_specs))
        if not advance and entry["phase"] != "presentation_restoring":
            verify_journal()
            entry = {**entry, "phase": "presentation_restoring"}
            host.write_json(installation.journal, entry)

    verify_journal()
    require(host.registrations(installation, path) == specs
            and host.registrations_match_live(installation, specs, path) == observed[0],
            "Installation changed during presentation verification")
    host.verify_runtime_locks(installation.database, observed[0])
    host.verify_database_file(installation, database_file)
    if not advance:
        # Preserve prior database evidence and update only the recovered service metadata.
        updated = live_receipt(receipt, installed, observed)
        if "study_readback" in receipt:
            updated["study_readback"] = receipt["study_readback"]
        else:
            updated.pop("study_readback", None)
        host.write_json(installation.receipt, updated)
        host.write_json(installation.journal, {**entry, "phase": "restored"})
        print(f"Retained Tempo Lean {installed.commit}; presentation selection must be requalified")
        return

    updated = live_receipt(receipt, candidate, observed)
    # Old database evidence describes the previous backup, never a new preservation run.
    backup = updated.get("previous_database_backup")
    if backup is not None and "database_backup_predecessor" not in updated:
        updated["database_backup_predecessor"] = receipt.get("previous_commit")
    for key in ("preservation", "study_readback", "cutover_recovery"):
        updated.pop(key, None)
    updated.update(previous_commit=installed.commit,
                   presentation_activation={"predecessor": installed.commit,
                                            "native_source_sha256": entry["native_source_sha256"],
                                            "dataset": entry["dataset"]})
    host.write_json(installation.receipt, updated)
    host.write_json(installation.journal, {**entry, "phase": "verified"})
    print(f"Installed Tempo Lean presentation {candidate.commit} on unchanged schema {candidate.schema}")


def cutover(installation, receipt, installed, candidate, old_specs, expected, context):
    host.require_migration_predecessor(installed.schema, candidate.schema)
    old_path = installation.release(installed.commit)
    new_path = installation.release(candidate.commit)
    binary = new_path / "bin/tempo"
    reconciliation = (
        {"reconciliation_binary": host.ReconciliationBinary(binary, candidate.hashes["bin/tempo"])}
        if host.game_tactic_reconciliation_upgrade(installed.schema, candidate.schema) else {}
    )
    new_specs = host.replacement_registrations(old_specs, new_path)
    receipt_bytes, running, publication, database_file = context
    host.verify_database_file(installation, database_file)
    started = monotonic()
    with TemporaryDirectory(prefix="tl-", dir="/tmp") as directory:
        rehearsal = host.rehearse(installation, binary, candidate.schema, Path(directory).resolve(), **reconciliation)
    print(f"Rehearsed {candidate.commit} with {rehearsal['predecessor_rows']} predecessor rows "
          f"in {monotonic() - started:.1f}s", file=sys.stderr)
    require(published_planning() == publication, "Published Planning changed during rehearsal")
    verify_published_candidate(candidate)
    require(read_installed_receipt(installation) == receipt_bytes
            and host.registrations(installation, old_path) == old_specs
            and host.registrations_match_live(installation, old_specs, old_path) == running,
            "Installation changed during rehearsal")
    installed.verify(installation)
    candidate.verify(installation)
    host.verify_registered_profile(old_specs, receipt)
    host.verify_runtime_locks(installation.database, running)

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    backups = installation.state / "backups"
    require(backups.resolve(strict=True) == backups and backups.is_dir(), "Managed backup directory is redirected")
    directory = backups / (stamp + "-before-managed-cutover")
    directory.mkdir(mode=0o700)
    host.sync_directory(backups)
    backup = directory / installation.database.name
    host.atomic_write(directory / "installed.json", receipt_bytes)
    for label, data in old_specs.items():
        host.atomic_write(directory / f"{label}.plist", data)

    def record(phase):
        entry = {"phase": phase, "backup": str(backup), "upgraded_schema": candidate.schema,
                 "candidate": candidate.commit, "predecessor": installed.commit,
                 "predecessor_dataset": expected["dataset"], "database_file": list(database_file)}
        if backup_sha is not None:
            entry.update(backup_sha256=backup_sha, uploads=inventory, retained=retained)
        if phase in ("candidate_may_accept_writes", "retained_after_possible_acceptance", "verified"):
            entry["preservation"] = preserved
        host.write_json(installation.journal, entry)
        return entry

    backup_sha = None
    migration_attempted = False
    activation_marker_started = False
    activation_attempted = False
    inventory = None
    retained = None
    capture_fens = None
    fork_payoffs = None
    material_withdrawals = None
    started = monotonic()
    host.verify_database_file(installation, database_file)
    material_upgrade = installed.schema < host.MATERIAL_STORAGE_SCHEMA <= candidate.schema
    if material_upgrade:
        projected = rehearsal["material_storage_after"]["database_bytes"]
        host.require_material_space(directory, installation.database.stat().st_size
                                    + rehearsal["material_archive"]["bytes"]
                                    + max(installation.database.stat().st_size, projected * 3))
    record("stopping")
    try:
        host.stop(installation, old_specs, old_path)
        host.verify_database_file(installation, database_file)
        host.sqlite_backup(installation.database, backup)
        with host.sealed_stopped_backup(backup) as (sealed, fingerprint):
            retained = host.identity(sealed)
            require(retained["dataset"] == expected["dataset"] and retained["schema"] == installed.schema,
                    "Stopped backup differs from the preflight dataset or schema")
            host.compare_database(installation.database, sealed, installed.schema)
            inventory = host.backup_uploads(installation.database, backup, sealed_database=sealed)
            if inventory is not None:
                require(host.backup_uploads(backup, sealed) == inventory, "Sealed upload inventory differs")
            backup_sha = fingerprint
            backup_entry = record("backup_verified")
            if host.game_puzzle_upgrade(installed.schema, candidate.schema):
                # A new binding can arrive after online rehearsal. Refuse before
                # live writes if the stopped snapshot cannot prove recovery.
                with closing(host.read_db(sealed)) as db:
                    host.validate_game_puzzle_predecessor(db)
            candidate.verify(installation)
            capture_fens = host.capture_expectation(binary, sealed, installed.schema, candidate.schema)
            fork_payoffs = host.fork_payoff_expectation(binary, sealed, installed.schema, candidate.schema)
            material_withdrawals = host.material_withdrawal_expectation(
                binary, sealed, installed.schema, candidate.schema)
            candidate.verify(installation)
            host.verify_database_file(installation, database_file)
            migration_attempted = True
            material_evidence = {}
            if material_upgrade:
                material_evidence = host.migrate_material_storage(
                    binary, installation.database, sealed, directory, installed.commit, fingerprint,
                    prior_size=projected)
            else:
                host.migrate(binary, installation.database)
            host.verify_database_file(installation, database_file)
            preserved = host.compare_database(sealed, installation.database, candidate.schema,
                                              capture_fens=capture_fens, fork_payoffs=fork_payoffs,
                                              material_withdrawals=material_withdrawals, **reconciliation)
            if material_upgrade:
                host.require_material_reduction(material_evidence, "stopped migration")
                preserved.update(material_evidence)
            activated_identity = host.migration_identity(sealed, candidate.schema)
            host.seed_stockfish_cache(binary, installation.database, sealed, installed.schema, candidate.schema)
        require(host.upload_inventory(installation.database.with_suffix(".uploads")) == inventory,
                "Staged uploads changed during migration")
        use_registrations(installation, new_specs)
        candidate.verify(installation)
        verify_boot_registrations(installation, new_specs)
        host.verify_database_file(installation, database_file)
        activation_marker_started = True
        record("candidate_may_accept_writes")
        host.verify_database_file(installation, database_file)
        activation_attempted = True
        host.boot(installation)
        observed = host.readiness(installation, new_path, new_specs, candidate.hashes,
                                  activated_identity, private_browser_surface=candidate.private_browser_surface)
        updated = live_receipt(receipt, candidate, observed)
        for key in ("cutover_recovery", "presentation_activation", "database_backup_predecessor"):
            updated.pop(key, None)
        updated.update(previous_commit=installed.commit, previous_database_backup=str(backup), preservation=preserved)
        host.verify_database_file(installation, database_file)
        host.write_json(installation.receipt, updated)
        host.verify_database_file(installation, database_file)
        record("verified")
    except BaseException:
        if activation_attempted:
            try:
                host.stop(installation, new_specs, new_path)
            finally:
                record("retained_after_possible_acceptance")
                print(f"Preserved the migrated database and verified predecessor backup {backup}", file=sys.stderr)
        else:
            if activation_marker_started:
                # Atomic replacement can land before its directory sync fails.
                # Only the exact preactivation journal still permits rollback.
                try:
                    journal = regular_file(installation.state, installation.journal.name)
                    rollback_allowed = json.loads(journal.read_bytes()) == backup_entry
                except (OSError, ValueError):
                    rollback_allowed = False
                if not rollback_allowed:
                    raise
            host.verify_database_file(installation, database_file)
            host.stop(installation, old_specs, old_path)
            host.verify_database_file(installation, database_file)
            if migration_attempted:
                database_file = host.restore(
                    installation, backup, directory / "failed-migration", inventory, candidate.schema,
                    capture_fens=capture_fens, fork_payoffs=fork_payoffs,
                    material_withdrawals=material_withdrawals, expected_sha256=backup_sha,
                    expected_identity=retained, database_file=database_file, **reconciliation)
            if retained is None:
                retained = host.identity(installation.database)
            restart_predecessor(installation, installed, receipt, old_specs, retained, database_file, record)
        raise
    print(f"Activated {candidate.commit} in {monotonic() - started:.1f}s", file=sys.stderr)
    print(f"Installed Tempo Lean {candidate.commit} on schema {candidate.schema}. Backup {backup}")


def verify_recovery_qualification(publication, candidate, backup_receipt, release):
    """Read the immutable gate associated with the still-published selection."""
    planning = MANIFEST.parents[2]
    revision, manifest = publication
    relative = MANIFEST.relative_to(planning)
    git = ("git", "--no-replace-objects", "-C", planning)
    selected = json.loads(manifest)["candidate"]
    log_digest = selected["qualification"]["log_sha256"]
    require(re.fullmatch(r"[0-9a-f]{64}", log_digest), "The selected qualification has an invalid log digest")
    gate = host.command(*git, "log", "-1", "--format=%H", "-S", log_digest, revision, "--", relative).stdout.strip()
    require(re.fullmatch(r"[0-9a-f]{40}", gate), "The published candidate qualification revision is missing")
    original = host.command(*git, "show", f"{gate}:{relative}").stdout.encode()
    require(json.loads(original)["candidate"] == selected,
            "The published candidate qualification revision has a different candidate")
    with TemporaryDirectory(prefix="tl-qualification-") as work:
        root = Path(work)
        path = root / relative
        path.parent.mkdir(parents=True)
        path.write_bytes(original)
        scripts = root / "scripts"
        scripts.mkdir()
        for name in QUALIFICATION_SCRIPTS:
            data = host.command(*git, "show", f"{gate}:scripts/{name}").stdout.encode()
            (scripts / name).write_bytes(data)
        check = host.command(sys.executable, "-IB", scripts / "check_lean_release.py",
                             release, backup_receipt, candidate.commit, candidate.tree, check=False)
        require(check.returncode == 0, check.stderr.strip() or "Published candidate qualification did not verify")
    return gate


def stopped_cutover_path(installation, entry):
    path = Path(entry["backup"])
    require(path.name == installation.database.name
            and path.parent.parent == installation.state / "backups"
            and re.fullmatch(r"\d{8}T\d{6}\.\d{6}Z-before-managed-cutover", path.parent.name)
            and path.parent.resolve(strict=True) == path.parent,
            "Cutover journal does not identify a managed stopped backup")
    return path


def restart_predecessor(installation, installed, receipt, specs, retained, database_file, record):
    use_registrations(installation, specs)
    installed.verify(installation)
    verify_boot_registrations(installation, specs)
    host.verify_database_file(installation, database_file)
    record("predecessor_may_accept_writes")
    host.verify_database_file(installation, database_file)
    host.boot(installation)
    release = installation.release(installed.commit)
    observed = host.readiness(installation, release, specs, installed.hashes, retained,
                              private_browser_surface=installed.private_browser_surface)
    host.verify_database_file(installation, database_file)
    host.write_json(installation.receipt, live_receipt(receipt, installed, observed))
    host.verify_database_file(installation, database_file)
    record("restored")


def recover_pre_activation(installation, entry):
    phase = entry["phase"]
    require(phase in ("stopping", "backup_verified", "predecessor_may_accept_writes"),
            "The managed journal does not allow predecessor recovery")
    backup = stopped_cutover_path(installation, entry)
    saved_receipt = regular_file(backup.parent, "installed.json").read_bytes()
    predecessor = json.loads(saved_receipt)
    current_receipt = read_installed_receipt(installation)
    publication = published_planning(recovery=True)
    manifest = json.loads(publication[1])
    installed = Release.installed(manifest)
    require(manifest["profile"] == "lean" and entry["predecessor"] == installed.commit
            and predecessor["service"] == host.SERVER and predecessor["database"] == str(installation.database),
            "The interrupted cutover does not identify the published predecessor")
    verify_installed_identity(manifest["installed"], predecessor)
    installed.verify_receipt(predecessor)
    installed.verify(installation)
    if phase == "predecessor_may_accept_writes":
        current = json.loads(current_receipt)
        installed.verify_receipt(current)
        require(current["service"] == predecessor["service"] and current["database"] == predecessor["database"],
                "Current receipt does not identify the restored predecessor")
    else:
        require(current_receipt == saved_receipt, "Predecessor receipt differs from the stopped cutover")
    specs = {label: regular_file(backup.parent, f"{label}.plist").read_bytes() for label in host.EXECUTABLES}
    release = installation.release(installed.commit)
    host.verify_registered_profile(specs, predecessor)
    evidence = backup.parent / "failed-migration"
    resuming_restore = phase == "backup_verified" and evidence.is_dir()
    database_file = host.registered_database_file(installation, allow_missing=resuming_restore)
    if "database_file" in entry and not resuming_restore:
        require(list(database_file) == entry["database_file"], "Registered database file differs from the cutover journal")
    host.stop(installation, specs, release)
    host.verify_runtime_locks(installation.database, {})
    host.verify_database_file(installation, database_file)
    if phase == "backup_verified":
        saved = regular_file(backup.parent, backup.name)
        retained = entry["retained"]
        require(retained["schema"] == installed.schema and retained["dataset"] == entry["predecessor_dataset"]
                and re.fullmatch(r"[0-9a-f]{64}", entry["backup_sha256"]),
                "Stopped backup differs from the verified cutover snapshot")
        upgraded = entry["upgraded_schema"]
        require(type(upgraded) is int and upgraded >= installed.schema, "Invalid interrupted candidate schema")
        material_withdrawals = None
        reconciliation = {}
        if not evidence.exists() and (current_schema := host.identity(installation.database)["schema"]) != installed.schema:
            schema98_reconciliation = host.game_tactic_reconciliation_upgrade(installed.schema, upgraded)
            if current_schema == upgraded and (schema98_reconciliation
                                               or host.material_mate_safety_upgrade(installed.schema, upgraded)):
                require(isinstance(manifest["candidate"], dict), "No published candidate for the interrupted game migration")
                candidate = Release.candidate(manifest["candidate"])
                require(candidate.commit == entry["candidate"] and candidate.schema == upgraded,
                        "The interrupted game migration differs from the published candidate")
                candidate.verify(installation)
                binary = installation.release(candidate.commit) / "bin" / "tempo"
                if schema98_reconciliation:
                    reconciliation = {
                        "reconciliation_binary": host.ReconciliationBinary(binary, candidate.hashes["bin/tempo"])
                    }
                else:
                    with host.sealed_stopped_backup(saved, entry["backup_sha256"]) as (sealed, _):
                        material_withdrawals = host.material_withdrawal_expectation(
                            binary, sealed, installed.schema, upgraded)
                candidate.verify(installation)
            else:
                # Schema 114 commits atomically. Restore quarantines the journal-bound
                # compact image and verifies the predecessor before reboot.
                require(installed.schema < host.GAME_PAYLOAD_SCHEMA <= upgraded
                        or (installed.schema == host.MATERIAL_STORAGE_SCHEMA - 1
                            and current_schema == upgraded == host.MATERIAL_STORAGE_SCHEMA)
                        or (host.game_puzzle_upgrade(installed.schema, upgraded)
                            and current_schema in (upgraded, host.MISSED_GAME_PUZZLES_INCOMPLETE))
                        or (host.material_mate_safety_upgrade(installed.schema, upgraded)
                            and current_schema == host.GAME_MATERIAL_MATE_SAFETY_SCHEMA - 1),
                        "The interrupted older migration requires its original comparison")
        database_file = host.restore(
            installation, saved, evidence, entry["uploads"], upgraded,
            material_withdrawals=material_withdrawals,
            expected_sha256=entry["backup_sha256"], expected_identity=retained,
            database_file=database_file, cutover_database_file=entry.get("database_file"), **reconciliation)
    else:
        # The old process may have accepted writes since the last boot attempt.
        # Use its current state and never restore the stopped backup over it.
        retained = host.identity(installation.database)
        require(retained["schema"] == installed.schema and retained["dataset"] == entry["predecessor_dataset"],
                "The registered predecessor database changed")
    restart_predecessor(installation, installed, predecessor, specs, retained, database_file,
                        lambda next_phase: host.write_json(installation.journal, {
                            **entry, "phase": next_phase, "database_file": list(database_file)}))
    print(f"Recovered verified Tempo Lean {installed.commit} on schema {installed.schema}")


def finalize_cutover(installation):
    """Verify or resume the same candidate after an interrupted cutover."""
    require(not any(os.environ.get(key) for key in ("TEMPO_DB", "TEMPO_PORT", "TEMPO_SOURCE")),
            "Managed cutover recovery accepts only the registered database")
    journal = regular_file(installation.state, installation.journal.name)
    journal_bytes = journal.read_bytes()
    entry = json.loads(journal_bytes)
    phase = entry["phase"]
    if phase in ("presentation_switch", "presentation_candidate_may_accept", "presentation_restoring"):
        resume_presentation(installation, entry, Path.cwd() / "tempo")
        return
    if phase == "verified" and "native_source_sha256" in entry:
        candidate = Release.candidate(entry["manifest"]["candidate"])
        receipt = json.loads(read_installed_receipt(installation))
        candidate.verify_receipt(receipt)
        candidate.verify(installation)
        path = installation.release(candidate.commit)
        records = host.registrations(installation, path)
        host.verify_database_file(installation, tuple(entry["database_file"]))
        presentation_readiness(installation, path, records, candidate, entry["dataset"])
        print(f"Verified running Tempo Lean presentation {candidate.commit}")
        return
    require(phase in ("candidate_may_accept_writes", "retained_after_possible_acceptance", "verified"),
            "The managed journal does not identify a verifiable candidate activation")
    publication = published_planning(recovery=True)
    manifest = json.loads(publication[1])
    require(manifest["profile"] == "lean" and isinstance(manifest["candidate"], dict),
            "Planning has no pending Lean candidate")
    installed, candidate = Release.installed(manifest), Release.candidate(manifest["candidate"])
    require(entry["predecessor"] == installed.commit and entry["candidate"] == candidate.commit
            and entry.get("upgraded_schema", candidate.schema) == candidate.schema
            and candidate.schema >= installed.schema,
            "Cutover journal differs from the published candidate")
    backup = stopped_cutover_path(installation, entry)
    backup = regular_file(backup.parent, backup.name)
    backup_receipt = regular_file(backup.parent, "installed.json")
    predecessor_bytes = backup_receipt.read_bytes()
    predecessor = json.loads(predecessor_bytes)
    require(predecessor["service"] == host.SERVER and predecessor["database"] == str(installation.database),
            "Stopped receipt does not identify the managed Lean installation")
    verify_installed_identity(manifest["installed"], predecessor)
    installed.verify_receipt(predecessor)
    installed.verify(installation)
    release = installation.release(candidate.commit)
    qualification_revision = verify_recovery_qualification(publication, candidate, backup_receipt, release)
    require(stage_identity(manifest["candidate"]) == read_stage_seal(installation, candidate.commit, candidate.tree),
            "Published candidate differs from its first-build seal")
    verify_published_candidate(candidate)

    receipt_bytes = read_installed_receipt(installation)
    receipt = json.loads(receipt_bytes)
    if receipt["commit"] == candidate.commit:
        candidate.verify_receipt(receipt)
        require(receipt["service"] == host.SERVER and receipt["database"] == str(installation.database)
                and receipt["previous_commit"] == installed.commit and receipt["previous_database_backup"] == str(backup),
                "Candidate receipt does not match the stopped predecessor")
    else:
        require(phase != "verified" and receipt_bytes == predecessor_bytes,
                "Current receipt differs from the stopped predecessor")

    old_specs = {label: regular_file(backup.parent, f"{label}.plist").read_bytes()
                 for label in host.EXECUTABLES}
    records = host.registrations(installation, release)
    require(records == host.replacement_registrations(old_specs, release),
            "Candidate registrations differ from the stopped predecessor configuration")
    host.verify_registered_profile(records, predecessor)
    database = regular_file(installation.state, installation.database.name)
    database_stat = database.stat(follow_symlinks=False)
    if "database_file" in entry:
        require([database_stat.st_dev, database_stat.st_ino] == entry["database_file"],
                "Registered database file differs from the cutover journal")
    if "backup_sha256" in entry:
        with host.sealed_stopped_backup(backup, entry["backup_sha256"]) as (sealed, _):
            require(host.identity(sealed) == entry["retained"] and entry["retained"]["schema"] == installed.schema,
                    "Stopped backup differs from the verified cutover identity")
            expected = host.migration_identity(sealed, candidate.schema)
    else:
        # Journals written before the physical backup seal retain their older verification scope.
        require(host.identity(backup)["schema"] == installed.schema, "Stopped backup has the wrong predecessor schema")
        expected = host.migration_identity(backup, candidate.schema)
    def check_database_file(message):
        current = regular_file(installation.state, database.name)
        require(os.path.samestat(database_stat, current.stat(follow_symlinks=False)), message)

    resumed = (phase != "verified"
               and host.registrations_match_live(installation, records, release).keys() != host.EXECUTABLES.keys())
    if resumed:
        # The candidate may already have durable writes. Start only this
        # verified release against the retained candidate database.
        retained = host.identity(installation.database)
        require(all(retained[key] == expected[key] for key in ("dataset", "schema")),
                "Retained candidate database differs from the verified cutover")
        host.stop(installation, records, release)
        host.verify_runtime_locks(installation.database, {})
        check_database_file("Retained candidate database file was replaced before boot")
        stopped = host.identity(database)
        require(all(stopped[key] == expected[key] for key in ("dataset", "schema")),
                "Retained candidate database changed while stopping")
        require(published_planning(recovery=True) == publication
                and read_installed_receipt(installation) == receipt_bytes
                and journal.read_bytes() == journal_bytes
                and host.registrations(installation, release) == records,
                "The managed installation changed before candidate recovery")
        verify_published_candidate(candidate)
        candidate.verify(installation)
        check_database_file("Retained candidate database file was replaced before boot")
        verify_boot_registrations(installation, records)
        host.boot(installation)
    observed = host.readiness(installation, release, records, candidate.hashes, expected,
                              private_browser_surface=candidate.private_browser_surface)
    require(published_planning(recovery=True) == publication, "Published Planning changed during recovery")
    verify_published_candidate(candidate)
    require(read_installed_receipt(installation) == receipt_bytes and journal.read_bytes() == journal_bytes
            and host.registrations(installation, release) == records
            and host.registrations_match_live(installation, records, release) == observed[0],
            "The managed installation changed during recovery")
    host.verify_runtime_locks(installation.database, observed[0])
    check_database_file("Retained candidate database file was replaced before recording readiness")

    if phase != "verified":
        if receipt["commit"] != candidate.commit:
            updated = live_receipt(predecessor, candidate, observed)
            updated.update(previous_commit=installed.commit, previous_database_backup=str(backup))
            for key in ("presentation_activation", "database_backup_predecessor"):
                updated.pop(key, None)
            # Older journals prove that the comparison passed by recording the activation phase.
            # Rehearsal row counts describe a different snapshot, and live workers can advance rows.
            updated.pop("preservation", None)
            if "preservation" in entry:
                updated["preservation"] = entry["preservation"]
            updated["cutover_recovery"] = {"activation_phase": phase, "qualification_revision": qualification_revision}
            host.write_json(installation.receipt, updated)
        elif resumed or observed[0] != {
                host.SERVER: receipt.get("verified_pid"),
                host.TACTICS: receipt["tactic_worker"].get("verified_pid"),
                host.QUEUE: receipt["daily_queue_worker"].get("verified_pid"),
        }:
            host.write_json(installation.receipt, live_receipt(receipt, candidate, observed))
        check_database_file("Retained candidate database file was replaced before recording readiness")
        host.write_json(journal, {**entry, "phase": "verified"})
    print(f"Verified running Tempo Lean {candidate.commit} on schema {candidate.schema}. Backup {backup}")


def start(installation):
    require(not any(os.environ.get(key) for key in ("TEMPO_DB", "TEMPO_PORT", "TEMPO_SOURCE")),
            "Use make start-dev for a checkout, database or port override")
    if installation.journal.exists():
        pending = json.loads(regular_file(installation.state, installation.journal.name).read_bytes())
        if pending["phase"] in ("presentation_switch", "presentation_candidate_may_accept", "presentation_restoring"):
            resume_presentation(installation, pending, Path.cwd() / "tempo")
            return
        if pending["phase"] in ("stopping", "backup_verified", "predecessor_may_accept_writes"):
            recover_pre_activation(installation, pending)
            return
        require(pending["phase"] in ("verified", "restored"),
                f"An interrupted cutover requires recovery from {installation.journal}. "
                "Use finalize-cutover to verify or resume the retained candidate")
    publication = published_planning()
    receipt_bytes = read_installed_receipt(installation)
    receipt = json.loads(receipt_bytes)
    installed, candidate = read_selection(installation, json.loads(publication[1]), receipt)
    old_path = installation.release(installed.commit)
    old_specs = host.registrations(installation, old_path)
    database = installation.database
    database_file = host.registered_database_file(installation)
    running = host.registrations_match_live(installation, old_specs, old_path)
    host.verify_runtime_locks(database, running)
    host.verify_registered_profile(old_specs, receipt)
    record = json.loads(publication[1])["candidate"]
    if candidate is not None and record["qualification"]["scope"] == PRESENTATION_SCOPE:
        require(host.get_json("/api/health") == host.HEALTH, "Predecessor must be ready for presentation activation")
        context = host.get_json("/api/context")
        require(isinstance(context, dict) and isinstance(context.get("dataset"), str) and context["dataset"],
                "Predecessor context did not identify its dataset")
        presentation_cutover(installation, receipt, installed, candidate, old_specs, context,
                             (receipt_bytes, running, publication, database_file), Path.cwd() / "tempo")
        return
    expected = host.identity(database)
    require(expected["schema"] == installed.schema, "The retained database schema differs from its registered release")
    if candidate is not None:
        cutover(installation, receipt, installed, candidate, old_specs, expected,
                (receipt_bytes, running, publication, database_file))
        return
    require(published_planning() == publication, "Published Planning changed during preflight")
    running = host.registrations_match_live(installation, old_specs, old_path)
    host.verify_runtime_locks(database, running)
    host.verify_database_file(installation, database_file)
    host.stop(installation, old_specs, old_path)
    host.verify_database_file(installation, database_file)
    retained = host.identity(database)
    require(retained["dataset"] == expected["dataset"] and retained["schema"] == installed.schema,
            "Stopped database differs from the preflight dataset or schema")
    installed.verify(installation)
    verify_boot_registrations(installation, old_specs)
    host.verify_database_file(installation, database_file)
    host.boot(installation)
    observed = host.readiness(installation, old_path, old_specs, installed.hashes, retained,
                              private_browser_surface=installed.private_browser_surface)
    host.verify_database_file(installation, database_file)
    host.write_json(installation.receipt, live_receipt(receipt, installed, observed))
    print(f"Restarted verified Tempo Lean {installed.commit} on schema {installed.schema}")


def development(installation, workspace):
    selected = os.environ.get("TEMPO_SOURCE")
    require(selected, "Set TEMPO_SOURCE to a separate Lean checkout")
    source = Path(selected).resolve(strict=True)
    database = Path(os.environ.get("TEMPO_DB") or workspace / ".local/lean-dev.sqlite3").resolve()
    port = int(os.environ.get("TEMPO_PORT") or "42823")
    managed = installation.state.resolve()
    target = (workspace / ".local/lean-dev-build").resolve()
    require(0 < port <= 65535 and port not in (host.PORT, host.PRIVATE_PORT)
            and all(not path.is_relative_to(managed) for path in (source, database, target)),
            "Development must use resources separate from the managed Lean installation")
    def resources(path):
        return [path, *(path.with_suffix(ext) for ext in (".dq", ".tq", ".uploads", ".worker.lock")),
                *(Path(str(path) + ext) for ext in ("-wal", "-shm", "-journal"))]

    protected = resources(installation.database)
    for path in resources(database):
        require(not path.is_symlink() and not path.resolve().is_relative_to(managed)
                and not (path.exists() and any(old.exists() and path.samefile(old) for old in protected)),
                f"Development database resource overlaps managed Lean: {path}")
    require((source / "src/daily_store.rs").is_file() and (source / "ui/package-lock.json").is_file(),
            "The selected checkout is not Lean")
    binaries = build(source, target, release=False)
    database.parent.mkdir(parents=True, exist_ok=True)
    env = {key: value for key, value in os.environ.items()
           if key not in ("TEMPO_LEAN_WEB_ORIGIN", "TEMPO_LEAN_WEB_TAILSCALE_LOGIN")}
    args = [str(binaries / "tempo"), "serve", str(database), str(port), "--no-worker"]
    os.execve(args[0], args, env)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for operation in ("setup", "start", "start-dev", "finalize-cutover"):
        commands.add_parser(operation)
    staging = commands.add_parser("stage")
    staging.add_argument("source", type=Path)
    staging.add_argument("commit")
    staging.add_argument("tree")
    rehearsal = commands.add_parser("rehearse")
    rehearsal.add_argument("commit")
    rehearsal.add_argument("tree")
    rehearsal.add_argument("schema", type=int)
    for operation in ("qualify", "qualify-presentation"):
        qualification = commands.add_parser(operation)
        qualification.add_argument("source", type=Path)
        qualification.add_argument("commit")
        qualification.add_argument("tree")
        qualification.add_argument("schema", type=int)
    options = parser.parse_args()
    workspace = Path.cwd().resolve()
    installation = host.Installation(Path.home() / "Library/Application Support/Tempo Lean",
                                     Path.home() / "Library/LaunchAgents")
    if options.operation == "setup":
        setup(workspace)
    elif options.operation == "start-dev":
        development(installation, workspace)
    else:
        os.umask(0o077)
        with locked_installation(installation):
            if options.operation == "start":
                start(installation)
            elif options.operation == "finalize-cutover":
                finalize_cutover(installation)
            elif options.operation == "rehearse":
                print(json.dumps(rehearse_staged(installation, options.commit, options.tree, options.schema), indent=2))
            elif options.operation == "qualify":
                print(json.dumps(qualify_staged(installation, options.source, options.commit, options.tree,
                                                options.schema),
                                 indent=2))
            elif options.operation == "qualify-presentation":
                print(json.dumps(qualify_presentation(installation, options.source, options.commit, options.tree,
                                                      options.schema), indent=2))
            else:
                stage(installation, options.source, options.commit, options.tree, workspace)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error, plistlib.InvalidFileException,
            subprocess.SubprocessError) as error:
        sys.exit(f"Tempo Lean: {error}")
