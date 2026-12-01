#!/usr/bin/env python3
"""Run one explicit stage of the Tempo Lean PR176 installation on the Mac.

Stages: prepare, rehearse, qualify, publish, install, verify.
The live migration belongs to the canonical managed install operation. Rehearse
only migrates a consistent copy. No stage accepts Study answers on the live DB.
"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import importlib
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import sqlite3
import subprocess
import sys
import time


COMMIT = "e73bbe52098e4c5fdd7d8d06a91b32fc47b4fe2e"
TREE = "9da21ac8b96b6841cdc48b45ed5c9645522aa056"
SCHEMA = 37
TEMPO = "https://github.com/tempo-v2/tempo.git"
PLANNING = "https://github.com/tempo-v2/.planning.git"
REPOSITORY = "tempo-v2/.planning"
MANIFEST = "plans/usable-release/current-assembly.json"
STAGES = ("prepare", "rehearse", "qualify", "publish", "install", "verify")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args, cwd=None, env=None, capture=False, timeout=900, owned=False):
    args = [str(arg) for arg in args]
    print("$ " + shlex.join(args), flush=True)
    if owned:
        require(not capture, "Owned fixture commands stream their output")
        process = subprocess.Popen(args, cwd=cwd, env=env, start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
            if code:
                raise subprocess.CalledProcessError(code, args)
        finally:
            # Fixture servers inherit this process group. Reap the command and
            # kill any residual group before restoring the managed listener.
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=5)
        return None
    result = subprocess.run(args, cwd=cwd, env=env, check=True, text=True,
                            capture_output=capture, timeout=timeout)
    return result.stdout.strip() if capture else None


def git(path, *args):
    return run("git", "-C", path, *args, capture=True)


def github(endpoint):
    return json.loads(run("gh", "api", endpoint, capture=True))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def clean(path):
    require(not git(path, "status", "--porcelain"),
            f"Uncommitted work in {path}. Preserve it before continuing.")


def checkout(path, remote):
    if not path.exists():
        run("git", "clone", "--depth", "1", remote, path)
    require(not path.is_symlink() and git(path, "remote", "get-url", "origin") == remote,
            f"Unexpected checkout at {path}")
    clean(path)
    run("git", "-C", path, "fetch", "origin", "main")
    run("git", "-C", path, "checkout", "main")
    run("git", "-C", path, "merge", "--ff-only", "origin/main")


@contextmanager
def stage_lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    require(directory.resolve() == directory, "The cutover working directory is redirected")
    with (directory / "stage.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Cutover:
    def __init__(self, workspace):
        self.workspace = workspace.resolve(strict=True)
        self.work = self.workspace / ".local/pr176-cutover"
        self.planning = self.work / "planning"
        self.source = self.work / "tempo"
        self.progress_path = self.work / "progress.json"
        self.state = Path.home() / "Library/Application Support/Tempo Lean"
        self.release = self.state / "releases" / COMMIT
        self.progress = (json.loads(self.progress_path.read_text())
                         if self.progress_path.exists() else {})

    def modules(self):
        require((self.planning / "scripts/pr176_cutover.py").is_file(), "Run prepare first")
        sys.path.insert(0, str(self.planning / "scripts"))
        self.host = importlib.import_module("lean_installation")
        self.manage = importlib.import_module("manage_lean")
        self.check = importlib.import_module("check_lean_release")
        self.installation = self.host.Installation(self.state, Path.home() / "Library/LaunchAgents")

    def save(self):
        self.host.write_json(self.progress_path, self.progress)

    def candidate(self):
        require("candidate" in self.progress, "Run prepare first")
        candidate = self.progress["candidate"]
        require(candidate["commit"] == COMMIT and candidate["reviewed_tree"] == TREE
                and candidate["sqlite_schema"] == SCHEMA, "Unexpected saved candidate")
        self.manage.Release.candidate(candidate).verify(self.installation)
        return candidate

    def publication(self):
        revision, raw = self.manage.published_planning()
        return revision, json.loads(raw)

    def required(self, stage):
        require(self.progress.get(stage) == digest(self.candidate()),
                f"Run {stage} successfully against these exact artifacts first")

    def current(self):
        receipt = json.loads(self.installation.receipt.read_text())
        identity = self.host.identity(self.installation.database)
        require(identity["schema"] == receipt["schema"],
                "Live schema differs from installed.json. An interrupted cutover needs recovery; "
                "do not run an old binary or change user_version.")
        if self.installation.journal.exists():
            journal = json.loads(self.installation.journal.read_text())
            require(journal["phase"] in ("verified", "restored"),
                    f"Interrupted cutover requires recovery from {self.installation.journal}")
        return receipt, identity

    def prepare(self):
        missing = [name for name in ("git", "cargo", "node", "npm", "uv", "gh")
                   if shutil.which(name) is None]
        require(not missing, "Missing prerequisite(s): " + ", ".join(missing))
        run("gh", "auth", "status", "--hostname", "github.com")
        checkout(self.planning, PLANNING)
        require((self.planning / "scripts/pr176_cutover.py").read_bytes()
                == Path(__file__).read_bytes(), "Download the current published pr176_cutover.py")
        self.modules()
        receipt, _ = self.current()
        if receipt["commit"] == COMMIT:
            return self.verify()
        require(receipt["schema"] in (34, 35, 36), "This cutover expects a schema34–36 predecessor")
        _, manifest = self.publication()
        self.check.verify_installed_identity(manifest["installed"], receipt)
        existing = manifest.get("candidate")
        require(existing is None or existing["commit"] == COMMIT,
                "A different release candidate is already published")
        checkout(self.source, TEMPO)
        require(git(self.source, "rev-parse", "HEAD") == COMMIT
                and git(self.source, "rev-parse", "HEAD^{tree}") == TREE,
                "Tempo main is no longer the PR176 release; do not install a stale target")
        with self.manage.locked_installation(self.installation):
            self.manage.stage(self.installation, self.source, COMMIT, TREE, self.workspace)
        hashes = json.loads((self.release / "artifact-hashes.json").read_text())
        packages = json.loads((self.release / "ui/package-lock.json").read_text())["packages"]
        core = packages["node_modules/@tempo-v2/core-components"]["version"]
        inputs = {name: self.host.sha256(self.release / name) for name in (
            "Cargo.lock", "ui/package-lock.json", f"ui/vendor/tempo-v2-core-components-{core}.tgz")}
        candidate = {"commit": COMMIT, "reviewed_tree": TREE, "sqlite_schema": SCHEMA,
                     "predecessor": receipt["commit"], "artifacts": hashes,
                     "core_version": core, "inputs": inputs}
        if self.progress.get("candidate") != candidate:
            self.progress = {"candidate": candidate}
        self.save()
        run("npm", "--prefix", "tools", "ci", cwd=self.release)
        run("npm", "--prefix", "tools", "run", "browser:install", cwd=self.release)
        run("uv", "sync", "--project", "tools/python", "--python", "3.12.12",
            "--locked", cwd=self.release)
        self.candidate()
        print("PREPARE PASSED. Exact binaries/UI are staged; the live database is unchanged.")

    def rehearse(self):
        self.modules()
        self.current()
        self.candidate()
        with self.manage.locked_installation(self.installation):
            self.manage.rehearse_staged(self.installation, COMMIT, TREE, SCHEMA)
        self.progress["rehearse"] = digest(self.candidate())
        self.save()
        print("REHEARSE PASSED. Schema37 was verified on a copy; the live schema is unchanged.")

    def qualify(self):
        self.modules()
        self.required("rehearse")
        _, manifest = self.publication()
        receipt, expected = self.current()
        require(receipt["commit"] == self.candidate()["predecessor"],
                "Installed predecessor changed; prepare and rehearse again")
        self.check.verify_installed_identity(manifest["installed"], receipt)
        old = self.manage.Release.installed(manifest)
        old.verify(self.installation)
        old_path = self.installation.release(old.commit)
        python = self.release / "tools/python/.venv/bin/python3"
        require(python.is_file(), "Run prepare to install the pinned qualification Python")
        env = {key: value for key, value in os.environ.items()
               if key not in ("TEMPO_LEAN_WEB_ORIGIN", "TEMPO_LEAN_WEB_TAILSCALE_LOGIN")}
        env["PATH"] = str(python.parent) + os.pathsep + env.get("PATH", "")
        with self.manage.locked_installation(self.installation):
            records = self.host.registrations(self.installation, old_path)
            self.host.readiness(self.installation, old_path, records, old.hashes, expected)
            print("Stopping the managed app temporarily so private test port 41824 is exclusive.", flush=True)
            frozen = expected
            try:
                self.host.stop(self.installation, records, old_path)
                stopped_identity = self.host.identity(self.installation.database)
                require(stopped_identity["schema"] == old.schema and stopped_identity["dataset"] == expected["dataset"],
                        "Stopped predecessor schema or dataset changed")
                frozen = stopped_identity
                require(not self.host.listener_pids(self.host.PRIVATE_PORT), "Private test port is occupied")
                for script in ("qualify_opening_line.cjs", "qualify_study_feedback.cjs", "qualify_board_audio.cjs"):
                    args = ["node", "tools/" + script]
                    if script == "qualify_opening_line.cjs":
                        args.append(self.release / "bin/tempo")
                    run(*args, cwd=self.release, env=env, owned=True)
                for script in ("qualify_study_assessment.py", "qualify_book_miss.py"):
                    run(python, "tools/" + script, self.release / "bin/tempo", cwd=self.release, env=env, owned=True)
                self.candidate()
            finally:
                print("Restarting and verifying the unchanged predecessor installation.", flush=True)
                restored = self.host.identity(self.installation.database)
                require(restored["schema"] == old.schema and restored["dataset"] == expected["dataset"],
                        "Live schema or dataset changed during qualification. The old binary remains stopped.")
                # Also handles a stop that failed after unloading only some jobs.
                def stopped_again():
                    self.host.stop(self.installation, records, old_path)
                    return not self.host.listener_pids(self.host.PRIVATE_PORT)

                self.host.wait_for(stopped_again, "Qualification processes did not release the listeners", seconds=10)
                self.host.boot(self.installation)
                observed = self.host.readiness(self.installation, old_path, records, old.hashes, frozen)
                self.host.write_json(self.installation.receipt, self.manage.live_receipt(receipt, old, observed))
        self.progress["qualify"] = digest(self.candidate())
        self.save()
        print("QUALIFY PASSED. Desktop/private-mobile fixtures passed; live Study was not graded.")

    def publish(self):
        self.modules()
        self.required("rehearse")
        self.required("qualify")
        candidate = self.candidate()
        receipt, _ = self.current()
        require(receipt["commit"] == candidate["predecessor"], "Installed predecessor changed")
        clean(self.planning)
        run("git", "-C", self.planning, "fetch", "origin", "main")
        remote_manifest = json.loads(git(self.planning, "show", "origin/main:" + MANIFEST))
        if remote_manifest.get("candidate") == candidate:
            checkout(self.planning, PLANNING)
            _, published = self.publication()
            require(published.get("candidate") == candidate, "Published candidate changed")
            self.progress["publish"] = digest(candidate)
            self.save()
            print("PUBLISH PASSED. Exact candidate already exists on Planning main.")
            return
        publication = self.progress.get("publication")
        if publication is None:
            revision, manifest = self.publication()
            self.check.verify_installed_identity(manifest["installed"], receipt)
            existing = manifest.get("candidate")
            require(existing is None or existing == candidate, "Published candidate differs")
            if existing == candidate:
                self.progress["publish"] = digest(candidate)
                self.save()
                print("PUBLISH PASSED. Exact candidate already exists on Planning main.")
                return
            branch = "install/pr176-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            run("git", "-C", self.planning, "checkout", "-b", branch)
            manifest["candidate"] = candidate
            self.host.write_json(self.planning / MANIFEST, manifest)
            run("git", "-C", self.planning, "add", "--", MANIFEST)
            run("git", "-C", self.planning, "commit", "-m", "Pin qualified PR176 Mac release for managed cutover")
            head = git(self.planning, "rev-parse", "HEAD")
            publication = {"branch": branch, "head": head, "base": revision}
            self.progress["publication"] = publication
            self.save()
        require(git(self.planning, "rev-parse", "HEAD") == publication["head"],
                "Local publication branch changed")
        run("git", "-C", self.planning, "push", "origin", "HEAD:refs/heads/" + publication["branch"])
        prs = github(f"repos/{REPOSITORY}/pulls?state=all&head=tempo-v2:{publication['branch']}")
        if prs:
            require(len(prs) == 1, "Ambiguous candidate publication PR")
            url = prs[0]["html_url"]
        else:
            body = self.work / "candidate-pr-body.md"
            body.write_text(
                "Publish the exact Mac artifact hashes for Tempo PR176 after successful schema37 "
                "copy rehearsal and desktop/private-mobile qualification. This prepares the "
                "existing managed installer; no live migration or installation is claimed yet.\n\n"
                f"Source: {COMMIT}\nReviewed tree: {TREE}\nPredecessor: {candidate['predecessor']}\n")
            url = run("gh", "pr", "create", "--repo", REPOSITORY, "--head", publication["branch"],
                      "--base", "main", "--title", "Pin qualified PR176 Mac release",
                      "--body-file", body, capture=True)
        publication["url"] = url
        self.save()
        pr = github(f"repos/{REPOSITORY}/pulls/{url.rsplit('/', 1)[-1]}")
        require(pr["head"]["sha"] == publication["head"], "Publication PR head changed")
        if not pr["merged"]:
            self.wait_checks(publication["head"])
            run("gh", "pr", "merge", url, "--repo", REPOSITORY, "--merge",
                "--match-head-commit", publication["head"])
        checkout(self.planning, PLANNING)
        _, published = self.publication()
        require(published.get("candidate") == candidate, "Exact candidate is not published on main")
        self.progress["publish"] = digest(candidate)
        self.save()
        print(f"PUBLISH PASSED. Qualified artifact pins merged: {url}")

    @staticmethod
    def wait_checks(head):
        for _ in range(120):
            checks = github(f"repos/{REPOSITORY}/commits/{head}/check-runs")["check_runs"]
            status = github(f"repos/{REPOSITORY}/commits/{head}/status")
            require(not any(c["status"] == "completed" and c["conclusion"] not in
                            ("success", "neutral", "skipped") for c in checks), "Publication CI failed")
            require(not status["total_count"] or status["state"] not in ("failure", "error"),
                    "Publication commit status failed")
            if (all(c["status"] == "completed" for c in checks)
                    and (not status["total_count"] or status["state"] == "success")):
                return
            print("Waiting for publication checks...", flush=True)
            time.sleep(10)
        raise ValueError("Publication checks are still pending; rerun publish after they finish")

    def install(self):
        self.modules()
        self.required("rehearse")
        self.required("qualify")
        self.required("publish")
        receipt, _ = self.current()
        if receipt["commit"] == COMMIT:
            return self.verify()
        _, manifest = self.publication()
        require(manifest.get("candidate") == self.candidate(), "Published candidate changed")
        print("Installing: managed stop, fresh backup, live migration, registration update, restart and read-back.",
              flush=True)
        # Keep canonical recovery in the same process; a wrapper timeout or
        # KeyboardInterrupt must not kill it while it restores a predecessor.
        with self.manage.locked_installation(self.installation):
            self.manage.start(self.installation)
        self.verify()
        print("INSTALL PASSED. Live database and all three managed processes use PR176/schema37.")

    def verify(self):
        if not hasattr(self, "host"):
            self.modules()
        with self.manage.locked_installation(self.installation):
            receipt, expected = self.current()
            require(receipt["commit"] == COMMIT and receipt["schema"] == SCHEMA,
                    "PR176/schema37 is not the installed release")
            _, manifest = self.publication()
            installed, candidate = self.manage.read_selection(self.installation, manifest, receipt)
            require(candidate is None and installed.commit == COMMIT, "A different activation is pending")
            records = self.host.registrations(self.installation, self.release)
            observed = self.host.readiness(self.installation, self.release, records, installed.hashes, expected)
            self.host.write_json(self.installation.receipt, self.manage.live_receipt(receipt, installed, observed))
            self.progress["verified"] = {"commit": COMMIT, "schema": SCHEMA,
                                         "dataset": expected["dataset"], "pids": observed[0]}
            self.save()
        print(json.dumps(self.progress["verified"], indent=2))
        print("VERIFY PASSED. Desktop/private assets, dataset, schema, Study read-back and managed workers match.")
        print("Open http://127.0.0.1:41823 and the existing phone URL for the final visual check.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=STAGES)
    parser.add_argument("--workspace", type=Path, default=Path.home() / "Developer/tempo-v2")
    args = parser.parse_args()
    require(sys.platform == "darwin", "Run this script on the Mac hosting Tempo Lean")
    require(sys.version_info >= (3, 11), "Use Python3.11 or newer, such as /opt/homebrew/bin/python3")
    os.umask(0o077)
    runner = Cutover(args.workspace)
    with stage_lock(runner.work):
        getattr(runner, args.stage)()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error, subprocess.SubprocessError) as error:
        if isinstance(error, subprocess.CalledProcessError):
            for output in (error.stdout, error.stderr):
                if output:
                    print(output, file=sys.stderr)
        sys.exit(f"PR176 cutover stopped: {error}\nNo later stage was run.")
