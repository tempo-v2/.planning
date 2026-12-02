"""Stage, activate, restart or maintain the qualified Tempo Lean release."""

import argparse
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
import signal
import sqlite3
from stat import S_ISREG
import subprocess
import sys
import time
from tempfile import NamedTemporaryFile, TemporaryDirectory

from check_lean_release import (MANIFEST, artifact_inventory, regular_file, require, verify_artifact_bytes,
                                verify_artifacts)
from check_lean_release import (HISTORICAL_EDGES, HISTORICAL_PACKAGES, HISTORICAL_PINS,
                                QUALIFICATION_MARKER, QUALIFICATION_SUITES, qualification_identity,
                                verify_candidate, verify_historical_package, verify_installed_identity,
                                verify_qualification)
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

    @classmethod
    def candidate(cls, record):
        return cls(record["commit"], record["reviewed_tree"], record["sqlite_schema"],
                   record["core_version"], record["artifacts"], record["inputs"])

    @classmethod
    def installed(cls, manifest):
        record = manifest["installed"]
        return cls(record["commit"], record["reviewed_tree"], record["sqlite_schema"],
                   manifest["core_version"], record["artifact_hashes"], record["inputs"])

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
    installed_includes = lines.count(INCLUDE) + lines.count(MIGRATED_INCLUDE)
    if installed_includes == 1 and LEGACY_INCLUDE not in lines:
        return
    require(lines.count(LEGACY_INCLUDE) <= 1 and not installed_includes,
            "Resolve conflicting root Makefile includes before setup")
    if LEGACY_INCLUDE in lines:
        updated = b"".join(MIGRATED_INCLUDE + line[len(LEGACY_INCLUDE):]
                           if line.rstrip(b"\r\n") == LEGACY_INCLUDE else line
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


def published_planning():
    planning = MANIFEST.parents[2]
    require(not host.command("git", "--no-replace-objects", "-C", planning, "status", "--porcelain").stdout,
            "Use a clean published Planning checkout for managed start")
    require(host.command("git", "-C", planning, "remote", "get-url", "origin").stdout.strip()
            in (PLANNING_REMOTE, "git@github.com:tempo-v2/.planning.git"),
            "Planning does not identify its published repository")
    head = host.command("git", "--no-replace-objects", "-C", planning, "rev-parse", "HEAD").stdout.strip()
    require(head == remote_main(PLANNING_REMOTE),
            "Planning main advanced. Run git -C .planning pull --ff-only origin main before retrying make start")
    manifest = MANIFEST.read_bytes()
    tracked = host.command("git", "--no-replace-objects", "-C", planning, "show", f"{head}:{MANIFEST.relative_to(planning)}")
    require(manifest == tracked.stdout.encode(), "The assembly manifest changed during preflight")
    return head, manifest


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
    target = target.resolve()
    for relative in ("ui", "ui/dist", "ui/node_modules"):
        output = source / relative
        require(output.resolve() == output, f"Build output is redirected: {output}")
    subprocess.run(["npm", "--prefix", "ui", "ci"], cwd=source, check=True, timeout=240)
    subprocess.run(["npm", "--prefix", "ui", "run", "build"], cwd=source, check=True, timeout=120)
    bins = ["--workspace", "--bins"] if release else ["--bin", "tempo"]
    env = {**os.environ, "CARGO_TARGET_DIR": str(target), "CARGO_INCREMENTAL": "0"}
    subprocess.run(["cargo", "build", "--locked", "--release", *bins],
                   cwd=source, env=env, check=True, timeout=600)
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


# These paths are created by stage or qualification. Prune dependency and
# build output directories rather than walking their full contents.
GENERATED_STAGE_DIRECTORIES = {
    Path(name) for name in (
        "bin", "ui/dist", "ui/node_modules", "tools/node_modules", "tools/python/.venv",
        "tools/__pycache__", "tools/lichess-packs/__pycache__",
    )
}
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
            require(path.is_file() and (relative in GENERATED_STAGE_FILES
                    or re.fullmatch(r"qualification-[a-z0-9_]+\.log", str(relative))),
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
    if not os.path.lexists(path):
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
    print(json.dumps({**seal, "predecessor": receipt["commit"]}, indent=2))


def rehearse_staged(installation, commit, tree, schema):
    """Qualify a sealed release on an online snapshot before candidate publication."""
    require(type(schema) is int and schema > 0, "Expected a positive candidate schema")
    path = installation.release(commit)
    seal = read_stage_seal(installation, commit, tree)
    release = Release.candidate({**seal, "sqlite_schema": schema})
    verify_published_candidate(release)
    with TemporaryDirectory(prefix="tl-", dir="/tmp") as directory:
        result = host.rehearse(installation, path / "bin/tempo", schema, Path(directory).resolve())
    require(read_stage_seal(installation, commit, tree) == seal,
            "First-build seal changed during rehearsal")
    return {"commit": commit, "reviewed_tree": tree, "schema": schema, "preservation": result}


def merged_tree_run(commit):
    repository = "tempo-v2/tempo"
    workflow = ".github/workflows/checks.yml"
    checks = json.loads(host.command(
        "gh", "api", f"repos/{repository}/commits/{commit}/check-runs"
        "?check_name=merged-tree&filter=all&per_page=100",
    ).stdout)
    for check in checks["check_runs"]:
        if (check.get("head_sha") != commit or check.get("name") != "merged-tree"
                or check.get("status") != "completed" or check.get("conclusion") != "success"
                or (check.get("app") or {}).get("slug") != "github-actions"):
            continue
        match = re.fullmatch(
            rf"https://github\.com/{repository}/actions/runs/([0-9]+)/job/([0-9]+)",
            check.get("details_url") or "",
        )
        if not match:
            continue
        run_id, job_id = match.groups()
        run = json.loads(host.command("gh", "api", f"repos/{repository}/actions/runs/{run_id}").stdout)
        if (run.get("id") != int(run_id) or run.get("head_sha") != commit
                or run.get("head_branch") != "main" or run.get("event") != "push"
                or run.get("path") != workflow or run.get("status") != "completed"
                or run.get("conclusion") != "success"
                or (run.get("repository") or {}).get("full_name") != repository):
            continue
        details = json.loads(host.command(
            "gh", "run", "view", run_id, "--repo", repository, "--json", "jobs",
        ).stdout)
        if any(job.get("databaseId") == int(job_id) and job["name"] == "merged-tree"
               and job["conclusion"] == "success"
               and any(step["name"] == "Verify complete opening and private mobile matrix on a free listener"
                       and step["conclusion"] == "success" for step in job["steps"])
               for job in details["jobs"]):
            return f"https://github.com/{repository}/actions/runs/{run_id}"
    raise ValueError(f"No successful merged-tree opening matrix for Tempo main {commit}")


def qualification_group_running(group):
    listing = host.command("/bin/ps", "-o", "pgid=,stat=", "-g", str(group), timeout=1)
    return any(int(pgid) == group and not state.startswith("Z")
               for pgid, state in (line.split() for line in listing.stdout.splitlines()))


def wait_qualification_group(group, seconds):
    deadline = time.monotonic() + seconds
    while qualification_group_running(group):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)
    return True


def signal_qualification_group(group, signum):
    try:
        os.killpg(group, signum)
    except ProcessLookupError:
        pass
    except PermissionError:
        # The leader stays unreaped. An empty group can consist only of
        # zombies, which Darwin may refuse to signal.
        if qualification_group_running(group):
            raise


def run_qualification(args, output, env, cwd, timeout):
    checks = subprocess.Popen(args, cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT,
                              start_new_session=True)
    deadline = time.monotonic() + timeout
    try:
        # Keep the exited leader unreaped until cleanup to protect the
        # numeric group ID from reuse by an unrelated process.
        while os.waitid(os.P_PID, checks.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is None:
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(args, timeout)
            time.sleep(0.02)
    finally:
        try:
            survivors = qualification_group_running(checks.pid)
            if survivors:
                signal_qualification_group(checks.pid, signal.SIGTERM)
                if not wait_qualification_group(checks.pid, 1):
                    signal_qualification_group(checks.pid, signal.SIGKILL)
                require(wait_qualification_group(checks.pid, 5),
                        f"Qualification process group did not stop. See {output.name}")
        except BaseException:
            signal_qualification_group(checks.pid, signal.SIGKILL)
            raise
        finally:
            status = checks.wait(timeout=5)
    require(not survivors, f"Qualification supervisor left processes (exit {status}). See {output.name}")
    require(status == 0, f"Qualification failed with exit {status}. See {output.name}")


def historical_checks(review, installation, staged, output, env):
    candidate = staged / "bin/tempo"
    evidence = {}
    for edge, decision in sorted(review.items()):
        reason = decision["reason"]
        if decision["status"] == "not_applicable":
            evidence[edge] = {"status": "not_applicable", "reason": reason}
            continue
        pin = decision["predecessor"]
        predecessor = verify_historical_package(installation.release(pin), pin)
        published = HISTORICAL_PACKAGES[pin]
        entry = {"status": "passed", "reason": reason, "predecessor": pin,
                 "binary_sha256": published.binary_sha256, "inventory_sha256": published.inventory_sha256}
        if edge == "opening-editor":
            args = ["node", "tools/qualify_opening_line.cjs", candidate, "--predecessor", predecessor]
            markers = (b"PASS desktop: predecessor edit accepted with lost delivery",
                       b"PASS desktop: predecessor edit not delivered")
        else:
            snapshot = Path(decision["snapshot"]).resolve(strict=True)
            require(snapshot.is_file() and not any(Path(str(snapshot) + sidecar).exists()
                    for sidecar in ("-wal", "-shm")), f"Use a stopped snapshot for {edge}")
            entry["snapshot_sha256"] = host.sha256(snapshot)
            if edge == "intake-schema28":
                args = [sys.executable, "tools/qualify_study_intake.py", candidate, predecessor, snapshot]
                markers = (b"Schema-28 migration, rollover and exact request replay passed.",)
            else:
                require(edge == "gaps-retained", f"No current retained harness for {edge}")
                args = ["node", "tools/qualify_gap_resolution.cjs", "--predecessor-only", candidate, predecessor, snapshot]
                markers = (b"Both previous-release Gaps Save, Replace, and Apply delivery states passed",)
        with open(output.name, "rb") as log:
            log.seek(0, os.SEEK_END)
            run_qualification(args, output, env, staged, timeout=600)
            result = log.read()
        require(all(marker in result for marker in markers), f"Missing {edge} completion in {output.name}")
        verify_historical_package(installation.release(pin), pin)
        if edge != "opening-editor":
            require(host.sha256(snapshot) == entry["snapshot_sha256"], f"Snapshot changed for {edge}")
        evidence[edge] = entry
    return evidence


def qualify_staged(installation, source, commit, tree, schema, stockfish, workspace, review_file):
    """Run the mandatory broad suites on the exact staged package."""
    review = json.loads(review_file.read_bytes())
    require(set(review) == set(HISTORICAL_EDGES), "Review the applicability of each historical edge")
    for edge, decision in review.items():
        require(decision.get("status") in ("run", "not_applicable")
                and isinstance(decision.get("reason"), str) and decision["reason"].strip(),
                f"Historical applicability is unresolved for {edge}")
        if decision["status"] == "run":
            require(HISTORICAL_EDGES[edge], f"No current retained harness for {edge}")
            require(decision.get("predecessor") in HISTORICAL_EDGES[edge],
                    f"Predecessor lacks a published package identity for {edge}")
    installed = json.loads(read_installed_receipt(installation))
    seal = read_stage_seal(installation, commit, tree)
    path = installation.release(commit)
    source = source.resolve(strict=True)
    require(host.command("git", "--no-replace-objects", "-C", source, "rev-parse", f"{commit}^{{tree}}").stdout.strip() == tree,
            "Qualification source differs from the staged tree")
    core, inputs = reviewed_build_inputs(source, commit)
    require(seal["core_version"] == core and seal["inputs"] == inputs,
            "First-build inputs differ from the reviewed Git blobs")
    paths = verify_reviewed_source(source, commit, path, exact=False)
    require(Path("tools/qualify_release.sh") in paths, "Candidate does not carry the staged qualification suite")
    hosted = merged_tree_run(commit)

    rehearsal = rehearse_staged(installation, commit, tree, schema)
    record = {**seal, "sqlite_schema": schema, "predecessor": installed["commit"]}
    release = Release.candidate(record)
    predecessors = [verify_historical_package(installation.release(pin), pin) for pin in HISTORICAL_PINS]
    predecessor_hashes = {pin: HISTORICAL_PACKAGES[pin].binary_sha256 for pin in HISTORICAL_PINS}
    predecessor_inventories = {pin: HISTORICAL_PACKAGES[pin].inventory_sha256 for pin in HISTORICAL_PINS}
    stockfish_hash = host.sha256(stockfish)

    env = {**os.environ, "CARGO_TARGET_DIR": str(workspace / "target/lean-managed-release"),
           "CARGO_INCREMENTAL": "0", "PYTHONOPTIMIZE": ""}
    with (NamedTemporaryFile(prefix="qualification-", suffix=".log", dir=path, delete=False) as output,
          TemporaryDirectory(prefix="tempo-pycache-") as cache):
        env["PYTHONPYCACHEPREFIX"] = cache
        print(f"Staged qualification log {output.name}", file=sys.stderr, flush=True)
        planning = Path(__file__).resolve().parent
        for suite in QUALIFICATION_SUITES:
            with open(output.name, "rb") as log:
                log.seek(0, os.SEEK_END)
                run_qualification([sys.executable, "-m", "unittest", "discover", "-s", planning, "-p", suite],
                                  output, env, path, timeout=120)
                require(re.search(rb"^Ran [1-9][0-9]* tests?", log.read(), re.MULTILINE),
                        f"Planning suite ran no tests: {suite}")
        run_qualification(["bash", path / "tools/qualify_release.sh", *predecessors, stockfish],
                          output, env, path, timeout=2400)
        marker = b"Lean staged qualification passed.\n"
        with open(output.name, "rb") as log:
            require(log.seek(0, os.SEEK_END) >= len(marker), f"Missing completion in {output.name}")
            log.seek(-len(marker), os.SEEK_END)
            require(log.read() == marker, f"Missing completion in {output.name}")
        for pin in HISTORICAL_PINS:
            verify_historical_package(installation.release(pin), pin)
        historical = historical_checks(review, installation, path, output, env)
        require(host.sha256(stockfish) == stockfish_hash, "Stockfish changed during qualification")
        output.write(QUALIFICATION_MARKER + b"\n")
        output.flush()
        require(read_stage_seal(installation, commit, tree) == seal,
                "First-build seal changed during qualification")
        verify_published_candidate(release)
        require(json.loads(read_installed_receipt(installation)) == installed,
                "Installed predecessor changed during staged qualification")
        proof = {"identity": qualification_identity(record),
                 "merged_tree_run": hosted,
                 "log_sha256": host.sha256(Path(output.name)),
                 "historical_binary_sha256": predecessor_hashes,
                 "historical_inventory_sha256": predecessor_inventories,
                 "historical_review": historical,
                 "stockfish_sha256": stockfish_hash,
                 "preservation": rehearsal["preservation"]}
        os.replace(output.name, path / "qualification.log")
        host.write_json(path / "qualification.json", proof)
    verify_qualification({**record, "qualification": proof}, path)
    return proof


def live_receipt(receipt, release, observed):
    pids, status, private, study = observed
    return dict(receipt, commit=release.commit, schema=release.schema, verified_pid=pids[host.SERVER],
                binary_sha256=release.hashes["bin/tempo"], assets=release.entries(),
                ui_assets=release.entries(), ui_sha256=release.entries()["assets/app.js"],
                artifact_hashes=release.hashes, private_web=private, study_readback=study,
                board_audio_assets={name: release.hashes[f"ui/dist/assets/{name}"]
                                    for name in receipt["board_audio_assets"]},
                tactic_worker=dict(receipt["tactic_worker"], release=release.commit,
                                   binary_sha256=release.hashes["bin/tempo-tactic-worker"],
                                   verified_pid=pids[host.TACTICS], activation_counts=status),
                daily_queue_worker=dict(receipt["daily_queue_worker"], release=release.commit,
                                        binary_sha256=release.hashes["bin/tempo"], verified_pid=pids[host.QUEUE]))


def use_registrations(installation, records):
    for label, data in records.items():
        host.atomic_write(installation.registration(label), data)
        host.command("/usr/bin/plutil", "-lint", installation.registration(label))


def cutover(installation, receipt, installed, candidate, old_specs, expected, context):
    old_path = installation.release(installed.commit)
    new_path = installation.release(candidate.commit)
    binary = new_path / "bin/tempo"
    new_specs = host.replacement_registrations(old_specs, new_path)
    with TemporaryDirectory(prefix="tl-", dir="/tmp") as directory:
        rehearsal = host.rehearse(installation, binary, candidate.schema, Path(directory).resolve())
    print(f"Verified disposable rehearsal for {rehearsal['predecessor_rows']} predecessor rows", flush=True)
    receipt_bytes, running, publication = context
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
        host.write_json(installation.journal, {"phase": phase, "backup": str(backup),
                                              "candidate": candidate.commit, "predecessor": installed.commit})

    migration_attempted = False
    activation_attempted = False
    inventory = None
    retained = None
    capture_fens = None
    record("stopping")
    try:
        host.stop(installation, old_specs, old_path)
        host.sqlite_backup(installation.database, backup)
        retained = host.identity(backup)
        require(retained["dataset"] == expected["dataset"] and retained["schema"] == installed.schema,
                "Stopped backup differs from the preflight dataset or schema")
        host.compare_database(installation.database, backup, installed.schema)
        inventory = host.backup_uploads(installation.database, backup)
        record("backup_verified")
        capture_fens = host.capture_expectation(binary, backup, installed.schema, candidate.schema)
        migration_attempted = True
        host.migrate(binary, installation.database)
        preserved = host.compare_database(backup, installation.database, candidate.schema, capture_fens=capture_fens)
        activated_identity = host.migration_identity(backup, candidate.schema)
        require(host.upload_inventory(installation.database.with_suffix(".uploads")) == inventory,
                "Staged uploads changed during migration")
        use_registrations(installation, new_specs)
        record("candidate_may_accept_writes")
        activation_attempted = True
        host.boot(installation)
        observed = host.readiness(installation, new_path, new_specs, candidate.hashes,
                                  activated_identity)
        updated = live_receipt(receipt, candidate, observed)
        updated.update(previous_commit=installed.commit, previous_database_backup=str(backup), preservation=preserved)
        host.write_json(installation.receipt, updated)
        record("verified")
    except BaseException:
        if activation_attempted and candidate.schema != installed.schema:
            try:
                host.stop(installation, new_specs, new_path)
            finally:
                record("retained_after_possible_acceptance")
                print(f"Preserved the migrated database and verified predecessor backup {backup}", file=sys.stderr)
        else:
            if activation_attempted:
                host.stop(installation, new_specs, new_path)
            else:
                host.stop(installation, old_specs, old_path)
                if migration_attempted:
                    host.restore(installation, backup, directory / "failed-migration", inventory, candidate.schema,
                                 capture_fens=capture_fens)
            use_registrations(installation, old_specs)
            if retained is None:
                retained = host.identity(installation.database)
            host.boot(installation)
            observed = host.readiness(installation, old_path, old_specs, installed.hashes, retained)
            host.write_json(installation.receipt, live_receipt(receipt, installed, observed))
            record("restored")
        raise
    print(f"Installed Tempo Lean {candidate.commit} on schema {candidate.schema}. Backup {backup}")


def start(installation):
    require(not any(os.environ.get(key) for key in ("TEMPO_DB", "TEMPO_PORT", "TEMPO_SOURCE")),
            "Use make start-dev for a checkout, database or port override")
    if installation.journal.exists():
        pending = json.loads(installation.journal.read_bytes())
        require(pending["phase"] in ("verified", "restored"),
                f"An interrupted cutover requires recovery from {installation.journal}")
    publication = published_planning()
    receipt_bytes = read_installed_receipt(installation)
    receipt = json.loads(receipt_bytes)
    installed, candidate = read_selection(installation, json.loads(publication[1]), receipt)
    old_path = installation.release(installed.commit)
    old_specs = host.registrations(installation, old_path)
    database = regular_file(installation.state, installation.database.name)
    running = host.registrations_match_live(installation, old_specs, old_path)
    host.verify_runtime_locks(database, running)
    host.verify_registered_profile(old_specs, receipt)
    expected = host.identity(database)
    require(expected["schema"] == installed.schema, "The retained database schema differs from its registered release")
    if candidate is not None:
        cutover(installation, receipt, installed, candidate, old_specs, expected,
                (receipt_bytes, running, publication))
        return
    require(published_planning() == publication, "Published Planning changed during preflight")
    running = host.registrations_match_live(installation, old_specs, old_path)
    host.verify_runtime_locks(database, running)
    host.stop(installation, old_specs, old_path)
    retained = host.identity(database)
    require(retained["dataset"] == expected["dataset"] and retained["schema"] == installed.schema,
            "Stopped database differs from the preflight dataset or schema")
    host.boot(installation)
    observed = host.readiness(installation, old_path, old_specs, installed.hashes, retained)
    host.write_json(installation.receipt, live_receipt(receipt, installed, observed))
    print(f"Restarted verified Tempo Lean {installed.commit} on schema {installed.schema}")


def repair_captured_puzzles(installation, manifest, *, mate_reversal=False):
    """Apply an explicitly selected repair using the registered writer and a stopped backup."""
    require(not any(os.environ.get(key) for key in ("TEMPO_DB", "TEMPO_PORT", "TEMPO_SOURCE")),
            "Managed Capture repair accepts only the registered database")
    if installation.journal.exists():
        phase = json.loads(installation.journal.read_bytes())["phase"]
        require(phase in ("verified", "restored"),
                f"An interrupted cutover requires recovery from {installation.journal}")
    with regular_file(manifest.parent.resolve(strict=True), manifest.name).open("rb") as file:
        request = file.read(64 * 1024 + 1)
    require(0 < len(request) <= 64 * 1024, "Capture repair manifest exceeds its byte limit or is empty")
    selected = json.loads(request)
    require(isinstance(selected, dict), "Expected a Capture repair manifest object")
    publication = published_planning()
    receipt_bytes = read_installed_receipt(installation)
    receipt = json.loads(receipt_bytes)
    installed, candidate = read_selection(installation, json.loads(publication[1]), receipt)
    repair_schemas = (53, 54) if mate_reversal else (38, 39, 40, 41, 42, 43)
    require(candidate is None and installed.schema in repair_schemas,
            "Activate the qualified Capture repair release with make start first")
    dry_run_mode = "dry-run-mate-reversal" if mate_reversal else "dry-run"
    release = installation.release(installed.commit)
    records = host.registrations(installation, release)
    host.verify_registered_profile(records, receipt)
    database = regular_file(installation.state, installation.database.name)
    expected = host.identity(database)
    require(expected["schema"] == installed.schema, "The database schema differs from its registered release")
    binary = release / "bin/tempo"

    def dry_run():
        current = json.loads(host.command(binary, "repair-captured-puzzles", database, dry_run_mode,
                                          timeout=10).stdout)
        require(isinstance(current, dict) and type(current.get("complete")) is bool,
                "The installed Capture repair command did not return a valid dry-run status")
        return current

    current = dry_run()
    require(type(selected.get("complete")) is bool, "Invalid Capture repair completion status")
    if current["complete"]:
        require({**selected, "complete": True} == current,
                "Capture repair is already complete. Read the current dry-run receipts")
    else:
        require(selected == current, "Capture repair state changed. Review a fresh dry-run manifest")
    require(published_planning() == publication and read_installed_receipt(installation) == receipt_bytes,
            "Installation changed during repair preflight")
    running = host.registrations_match_live(installation, records, release)
    host.verify_runtime_locks(database, running)

    def resume():
        # Use the post-command identity. An interrupted delivery may have committed.
        host.verify_runtime_locks(database, {})
        retained = host.identity(database)
        require(all(retained[key] == expected[key] for key in ("dataset", "schema")),
                "Repair changed the registered dataset or schema")
        host.boot(installation)
        observed = host.readiness(installation, release, records, installed.hashes, retained)
        host.write_json(installation.receipt, live_receipt(receipt, installed, observed))

    if current["complete"]:
        if running.keys() == host.EXECUTABLES.keys():
            host.readiness(installation, release, records, installed.hashes, expected)
            print("Capture repair is complete. Verified the running managed service.")
        else:
            host.stop(installation, records, release)
            resume()
            print("Capture repair is complete. Restarted and verified the managed service.")
        return

    backups = installation.state / "backups"
    require(backups.resolve(strict=True) == backups and backups.is_dir(), "Managed backup directory is redirected")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    directory = backups / (stamp + "-before-capture-repair")
    directory.mkdir(mode=0o700)
    host.sync_directory(backups)
    backup = directory / database.name
    sealed_manifest = directory / "repair-manifest.json"
    host.atomic_write(sealed_manifest, request)
    host.atomic_write(directory / "installed.json", receipt_bytes)
    for label, data in records.items():
        host.atomic_write(directory / f"{label}.plist", data)

    def record(phase):
        host.write_json(directory / "repair-status.json", {
            "phase": phase, "commit": installed.commit, "dataset": expected["dataset"],
            "schema": installed.schema, "backup": str(backup),
        })

    record("stopping")
    stopped = False
    applied = False
    try:
        host.stop(installation, records, release)
        stopped = True
        host.verify_runtime_locks(database, {})
        host.sqlite_backup(database, backup)
        retained = host.identity(backup)
        require(all(retained[key] == expected[key] for key in ("dataset", "schema")),
                "Stopped repair backup differs from the registered database")
        host.compare_database(database, backup, installed.schema)
        host.backup_uploads(database, backup)
        record("applying")
        result = host.command(binary, "repair-captured-puzzles", database, "apply", sealed_manifest,
                              timeout=30, check=False)
        require(result.returncode == 0, f"Capture repair stopped: {result.stderr.strip()[:4096]}")
        host.atomic_write(directory / "repair-reply.json", result.stdout.encode())
        require(dry_run()["complete"], "Capture repair receipts did not verify after apply")
        applied = True
        record("applied")
    finally:
        if not stopped:
            # A partially stopped launchd profile must be stopped fully before boot.
            host.stop(installation, records, release)
        resume()
        record("verified" if applied else "resumed_after_error")
    print(f"Verified running Tempo Lean after Capture repair. Backup and repair reply: {directory}")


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
    for operation in ("setup", "start", "start-dev"):
        commands.add_parser(operation)
    staging = commands.add_parser("stage")
    staging.add_argument("source", type=Path)
    staging.add_argument("commit")
    staging.add_argument("tree")
    rehearsal = commands.add_parser("rehearse")
    rehearsal.add_argument("commit")
    rehearsal.add_argument("tree")
    rehearsal.add_argument("schema", type=int)
    qualification = commands.add_parser("qualify")
    qualification.add_argument("source", type=Path)
    qualification.add_argument("commit")
    qualification.add_argument("tree")
    qualification.add_argument("schema", type=int)
    qualification.add_argument("stockfish", type=Path)
    qualification.add_argument("--historical-review", type=Path, required=True)
    for operation in ("repair-captured-puzzles", "repair-capture-mate-reversal"):
        commands.add_parser(operation).add_argument("manifest", type=Path)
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
            elif options.operation == "rehearse":
                print(json.dumps(rehearse_staged(installation, options.commit, options.tree, options.schema), indent=2))
            elif options.operation == "qualify":
                print(json.dumps(qualify_staged(installation, options.source, options.commit, options.tree,
                                                options.schema, options.stockfish.resolve(strict=True), workspace,
                                                options.historical_review),
                                 indent=2))
            elif options.operation in ("repair-captured-puzzles", "repair-capture-mate-reversal"):
                repair_captured_puzzles(installation, options.manifest,
                                        mate_reversal=options.operation == "repair-capture-mate-reversal")
            else:
                stage(installation, options.source, options.commit, options.tree, workspace)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error, plistlib.InvalidFileException,
            subprocess.SubprocessError) as error:
        sys.exit(f"Tempo Lean: {error}")
