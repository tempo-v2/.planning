#!/usr/bin/env python3
"""Verify the published Lean candidate against its staged release and predecessor."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from stat import S_ISDIR, S_ISREG


MANIFEST = Path(__file__).resolve().parents[1] / "plans/usable-release/current-assembly.json"
BINARIES = {"bin/tempo", "bin/tempo-tactic-worker"}
ENTRY_ASSETS = {
    "ui/dist/index.html", "ui/dist/private.html",
    "ui/dist/assets/app.js", "ui/dist/assets/app.css",
}
PREDECESSOR_PRIVATE_BROWSER_SURFACE = "study-drill-tactics"
SHARED_PRIVATE_BROWSER_SURFACE = "shared-browser"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def private_browser_surface(record):
    surface = record.get("private_browser_surface")
    require(surface in (PREDECESSOR_PRIVATE_BROWSER_SURFACE, SHARED_PRIVATE_BROWSER_SURFACE),
            "Release must pin a supported private browser surface")
    return surface


def candidate_private_browser_surface(record):
    surface = private_browser_surface(record)
    require(surface == SHARED_PRIVATE_BROWSER_SURFACE,
            "A new release must qualify the shared private browser surface")
    return surface


def regular_file(release, name):
    path = release / name
    require(path.resolve(strict=True) == path and path.is_file(),
            f"Staged path is not a regular release file: {name}")
    return path


def artifact_inventory(release):
    binary_dir = release / "bin"
    require(binary_dir.resolve(strict=True) == binary_dir and binary_dir.is_dir(),
            "Invalid staged bin directory")
    require({entry.relative_to(release).as_posix() for entry in binary_dir.iterdir()} == BINARIES,
            "Staged binaries differ from the supported inventory")

    dist = release / "ui/dist"
    require(dist.resolve(strict=True) == dist and dist.is_dir(), "Invalid staged UI directory")
    assets = set()
    pending = [dist]
    while pending:
        for entry in pending.pop().iterdir():
            mode = entry.lstat().st_mode
            name = entry.relative_to(release).as_posix()
            if S_ISDIR(mode):
                pending.append(entry)
            else:
                require(S_ISREG(mode), f"Staged path is not a regular release file: {name}")
                assets.add(name)
    require(ENTRY_ASSETS <= assets, "Staged UI entry files are incomplete")
    return BINARIES | assets


def verify_installed_identity(recorded, receipt):
    private_browser_surface(recorded)
    require(recorded["commit"] == receipt["commit"]
            and recorded["sqlite_schema"] == receipt["schema"]
            and recorded["binary_sha256"] == receipt["binary_sha256"]
            and recorded["assets"] == receipt["assets"]
            and recorded.get("artifact_hashes") == receipt.get("artifact_hashes")
            and recorded["board_audio_assets"] == receipt["board_audio_assets"],
            "Planning's installed record differs from the runtime receipt")
    for surface, fields in (
        ("private_web", ("listener", "html_sha256")),
        ("tactic_worker", ("release", "binary_sha256")),
        ("daily_queue_worker", ("release", "binary_sha256")),
    ):
        require(all(recorded[surface][field] == receipt[surface][field] for field in fields),
                f"Planning's installed {surface} differs from the runtime receipt")


def verify_artifacts(release, commit, tree, hashes, core, inputs):
    require(all(re.fullmatch(r"[0-9a-f]{40}", pin) for pin in (commit, tree)),
            "Expected exact release commit and reviewed tree")
    require(not release.is_symlink(), "Release directory must not be a symlink")
    release = release.resolve(strict=True)
    require(release.name == commit and regular_file(release, "staged-source-tree").read_text().strip() == tree,
            "Staged release does not identify the reviewed tree")
    require(set(hashes) == artifact_inventory(release)
            and json.loads(regular_file(release, "artifact-hashes.json").read_text()) == hashes,
            "Staged artifact manifest differs from Planning's candidate")
    require(re.fullmatch(r"\d+\.\d+\.\d+", core), "Invalid Core package version")
    require(set(inputs) == {"Cargo.lock", "ui/package-lock.json",
                            f"ui/vendor/tempo-v2-core-components-{core}.tgz"},
            "Planning must pin both lockfiles and the Core package")
    verify_artifact_bytes(release, hashes | inputs)


def verify_artifact_bytes(release, hashes):
    for name, expected in hashes.items():
        path = regular_file(release, name)
        if name in BINARIES:
            require(os.access(path, os.X_OK), f"Staged binary is not executable: {name}")
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        require(digest == expected, f"Staged file differs: {name}")


def verify_candidate(manifest, receipt, release, commit, tree):
    require(manifest["profile"] == "lean", "The manifest must describe Tempo Lean")
    verify_installed_identity(manifest["installed"], receipt)
    candidate = manifest["candidate"]
    require(isinstance(candidate, dict), "Planning has no pending Lean candidate")
    candidate_private_browser_surface(candidate)
    require(candidate["commit"] == commit and candidate["reviewed_tree"] == tree
            and candidate["predecessor"] == receipt["commit"] and commit != receipt["commit"]
            and type(candidate["sqlite_schema"]) is int
            and candidate["sqlite_schema"] >= receipt["schema"],
            "Candidate commit, reviewed tree, schema or installed predecessor differs")
    proof = candidate.get("qualification")
    if isinstance(proof, dict) and proof.get("scope") == PRESENTATION_SCOPE:
        require(candidate["sqlite_schema"] == receipt["schema"],
                "Presentation qualification requires the installed schema")
        require(candidate_private_browser_surface(candidate) == private_browser_surface(manifest["installed"]),
                "Presentation qualification requires the installed private browser surface")
        installed_lock = manifest["installed"].get("inputs", {}).get("Cargo.lock")
        require(isinstance(installed_lock, str) and re.fullmatch(r"[0-9a-f]{64}", installed_lock)
                and installed_lock == candidate["inputs"].get("Cargo.lock"),
                "Presentation qualification requires the installed Cargo.lock")
    verify_artifacts(release, commit, tree, candidate["artifacts"],
                     candidate["core_version"], candidate["inputs"])
    return candidate

QUALIFICATION_SCOPE = "installed-predecessor-rehearsal"
QUALIFICATION_MARKER = b"Managed Lean package rehearsal passed."
PRESENTATION_SCOPE = "unchanged-native-presentation"
PRESENTATION_MARKER = b"Managed Lean unchanged-native presentation qualification passed."

QUALIFICATION_SCRIPTS = ("check_lean_release.py", "lean_installation.py", "manage_lean.py")


def qualification_identity(candidate):
    identity = {key: candidate[key] for key in (
        "commit", "reviewed_tree", "sqlite_schema", "predecessor", "artifacts", "inputs")}
    identity["private_browser_surface"] = candidate_private_browser_surface(candidate)
    scripts = Path(__file__).resolve().parent
    sources = [regular_file(scripts, name) for name in QUALIFICATION_SCRIPTS]
    identity["planning_scripts"] = {
        source.name: hashlib.sha256(source.read_bytes()).hexdigest() for source in sources
    }
    return identity



def validate_qualification_proof(proof):
    require(proof.get("verification") == "local", "Qualification requires a local run")
    scope = proof.get("scope")
    if scope == PRESENTATION_SCOPE:
        require(set(proof) == {"identity", "verification", "scope", "native_source_sha256", "log_sha256"},
                "Presentation qualification requires its exact proof fields")
        digest = proof["native_source_sha256"]
        require(isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest),
                "Presentation qualification requires the native source digest")
        return
    require(scope == QUALIFICATION_SCOPE, "Qualification requires the managed rehearsal or presentation scope")
    preservation = proof.get("preservation", {})
    require(all(type(preservation.get(key)) is int and preservation[key] >= 0
                for key in ("predecessor_tables", "predecessor_rows")),
            "Qualification requires installed predecessor preservation")


def verify_qualification(candidate, release):
    require("qualification" in candidate, "Candidate is missing staged qualification evidence")
    proof = candidate["qualification"]
    require(not release.is_symlink(), "Release directory must not be a symlink")
    release = release.resolve(strict=True)
    local = json.loads(regular_file(release, "qualification.json").read_bytes())
    require(proof == local and proof["identity"] == qualification_identity(candidate),
            "Qualification evidence differs from the exact candidate or current gate")
    validate_qualification_proof(proof)
    marker = QUALIFICATION_MARKER
    expected = {"commit": candidate["commit"], "reviewed_tree": candidate["reviewed_tree"],
                "schema": candidate["sqlite_schema"]}
    if proof["scope"] == PRESENTATION_SCOPE:
        marker = PRESENTATION_MARKER
        expected.update(predecessor=candidate["predecessor"], native_source_sha256=proof["native_source_sha256"])
    else:
        expected["preservation"] = proof["preservation"]
    log = regular_file(release, "qualification.log")
    with log.open("rb") as output:
        require(hashlib.file_digest(output, "sha256").hexdigest() == proof["log_sha256"],
                "Qualification log differs from its receipt")
        require(output.tell() >= len(marker) + 1, "Qualification output is missing")
        output.seek(0)
        record = json.loads(output.readline())
        require(record == expected, "Qualification rehearsal log differs from its receipt")
        require(output.read() == marker + b"\n", "Qualification completion is missing")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("commit")
    parser.add_argument("tree")
    args = parser.parse_args()
    try:
        candidate = verify_candidate(
            json.loads(MANIFEST.read_text()), json.loads(args.receipt.read_text()),
            args.release, args.commit, args.tree,
        )
        verify_qualification(candidate, args.release)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Lean release preflight: {error}\n")
    print(f"Verified staged Lean {args.commit} on schema {candidate['sqlite_schema']}")


if __name__ == "__main__":
    main()
