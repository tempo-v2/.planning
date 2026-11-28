#!/usr/bin/env python3
"""Verify the published Lean candidate against its staged release and predecessor."""

import argparse
import hashlib
import json
from pathlib import Path
import re


MANIFEST = Path(__file__).resolve().parents[1] / "plans/usable-release/current-assembly.json"
ARTIFACTS = {
    "bin/tempo", "bin/tempo-tactic-worker",
    "ui/dist/index.html", "ui/dist/private.html",
    "ui/dist/assets/app.js", "ui/dist/assets/app.css",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_candidate(manifest, receipt, release, commit, tree):
    require(manifest["profile"] == "lean", "The manifest must describe Tempo Lean")
    recorded = manifest["installed"]
    require(recorded["commit"] == receipt["commit"]
            and recorded["sqlite_schema"] == receipt["schema"]
            and recorded["binary_sha256"] == receipt["binary_sha256"]
            and recorded["assets"] == receipt["assets"],
            "Planning's installed record differs from the runtime receipt")
    candidate = manifest["candidate"]
    require(isinstance(candidate, dict), "Planning has no pending Lean candidate")
    require(all(re.fullmatch(r"[0-9a-f]{40}", pin) for pin in (commit, tree))
            and candidate["commit"] == commit and candidate["reviewed_tree"] == tree
            and candidate["predecessor"] == receipt["commit"] and commit != receipt["commit"]
            and type(candidate["sqlite_schema"]) is int
            and candidate["sqlite_schema"] >= receipt["schema"],
            "Candidate commit, reviewed tree, schema or installed predecessor differs")
    release = release.resolve(strict=True)
    require(release.name == commit and (release / "staged-source-tree").read_text().strip() == tree,
            "Staged release does not identify the reviewed tree")
    hashes = candidate["artifacts"]
    require(set(hashes) == ARTIFACTS
            and json.loads((release / "artifact-hashes.json").read_text()) == hashes,
            "Staged artifact manifest differs from Planning's candidate")
    core = candidate["core_version"]
    require(re.fullmatch(r"\d+\.\d+\.\d+", core), "Invalid Core package version")
    inputs = candidate["inputs"]
    require(set(inputs) == {"Cargo.lock", "ui/package-lock.json",
                            f"ui/vendor/tempo-v2-core-components-{core}.tgz"},
            "Planning must pin both lockfiles and the Core package")
    for name, expected in (hashes | inputs).items():
        path = release / name
        require(path.resolve(strict=True).is_relative_to(release),
                f"Staged file is outside its release: {name}")
        with path.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        require(digest == expected, f"Staged file differs: {name}")
    return candidate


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
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Lean release preflight: {error}\n")
    print(f"Verified staged Lean {args.commit} on schema {candidate['sqlite_schema']}")


if __name__ == "__main__":
    main()
