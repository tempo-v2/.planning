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


def require(condition, message):
    if not condition:
        raise ValueError(message)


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
    for name, expected in (hashes | inputs).items():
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
    require(candidate["commit"] == commit and candidate["reviewed_tree"] == tree
            and candidate["predecessor"] == receipt["commit"] and commit != receipt["commit"]
            and type(candidate["sqlite_schema"]) is int
            and candidate["sqlite_schema"] >= receipt["schema"],
            "Candidate commit, reviewed tree, schema or installed predecessor differs")
    verify_artifacts(release, commit, tree, candidate["artifacts"],
                     candidate["core_version"], candidate["inputs"])
    return candidate

QUALIFICATION_MARKER = b"Managed Lean qualification passed."
HISTORICAL_PINS = ("b1151743d6079c637b731621a20d564414af8236", "e73bbe52098e4c5fdd7d8d06a91b32fc47b4fe2e")
HISTORICAL_EDGES = {"intake-schema28", "games-retained", "gaps-retained", "opening-editor"}

QUALIFICATION_SUITES = ("test_check_lean_release.py", "test_manage_lean.py")
QUALIFICATION_SCRIPTS = ("check_lean_release.py", "lean_installation.py", "manage_lean.py")


def qualification_suites():
    scripts = Path(__file__).resolve().parent
    # The separate rehearsal module is part of the gate when the shutdown
    # change has been integrated. test_lean_schema37 is a historical pair.
    rehearsal = "test_lean_rehearsal.py"
    return (*QUALIFICATION_SUITES, rehearsal) if (scripts / rehearsal).is_file() else QUALIFICATION_SUITES


def qualification_identity(candidate):
    identity = {key: candidate[key] for key in (
        "commit", "reviewed_tree", "sqlite_schema", "predecessor", "artifacts", "inputs")}
    scripts = Path(__file__).resolve().parent
    sources = [scripts / name for name in QUALIFICATION_SCRIPTS]
    sources.extend(scripts / name for name in qualification_suites())
    identity["planning_scripts"] = {
        source.name: hashlib.sha256(source.read_bytes()).hexdigest() for source in sources
    }
    return identity



def validate_qualification_proof(proof):
    require(re.fullmatch(r"https://github\.com/tempo-v2/tempo/actions/runs/[0-9]+",
                         proof.get("merged_tree_run", "")), "Qualification requires the merged-tree run")
    for key in ("historical_binary_sha256", "historical_inventory_sha256"):
        historical = proof.get(key, {})
        require(set(historical) == set(HISTORICAL_PINS)
                and all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in historical.values()),
                f"Qualification requires {key}")
    require(re.fullmatch(r"[0-9a-f]{64}", proof.get("stockfish_sha256", "")),
            "Qualification requires the Stockfish digest")
    preservation = proof.get("preservation", {})
    require(all(type(preservation.get(key)) is int and preservation[key] >= 0
                for key in ("predecessor_tables", "predecessor_rows")),
            "Qualification requires installed predecessor preservation")
    reviewed = proof.get("historical_review", {})
    require(set(reviewed) == HISTORICAL_EDGES, "Qualification requires review of each historical edge")
    for edge, result in reviewed.items():
        require(isinstance(result.get("reason"), str) and result["reason"].strip(),
                f"Historical applicability requires a reason for {edge}")
        if result.get("status") == "not_applicable":
            continue
        require(result.get("status") == "passed"
                and re.fullmatch(r"[0-9a-f]{40}", result.get("predecessor", ""))
                and re.fullmatch(r"[0-9a-f]{64}", result.get("binary_sha256", ""))
                and (edge == "opening-editor" or re.fullmatch(r"[0-9a-f]{64}", result.get("snapshot_sha256", ""))),
                f"Historical qualification is unresolved for {edge}")


def verify_qualification(candidate, release):
    require("qualification" in candidate, "Candidate is missing staged qualification evidence")
    proof = candidate["qualification"]
    require(not release.is_symlink(), "Release directory must not be a symlink")
    release = release.resolve(strict=True)
    local = json.loads(regular_file(release, "qualification.json").read_bytes())
    require(proof == local and proof["identity"] == qualification_identity(candidate),
            "Qualification evidence differs from the exact candidate or current gate")
    validate_qualification_proof(proof)
    log = regular_file(release, "qualification.log")
    with log.open("rb") as output:
        require(hashlib.file_digest(output, "sha256").hexdigest() == proof["log_sha256"],
                "Qualification log differs from its receipt")
        require(output.tell() >= len(QUALIFICATION_MARKER) + 1, "Qualification output is missing")
        output.seek(-len(QUALIFICATION_MARKER) - 1, os.SEEK_END)
        require(output.read() == QUALIFICATION_MARKER + b"\n", "Qualification completion is missing")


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
