#!/usr/bin/env python3
"""Verify the published Lean candidate against its staged release and predecessor."""

import argparse
from dataclasses import dataclass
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
    require(candidate["commit"] == commit and candidate["reviewed_tree"] == tree
            and candidate["predecessor"] == receipt["commit"] and commit != receipt["commit"]
            and type(candidate["sqlite_schema"]) is int
            and candidate["sqlite_schema"] >= receipt["schema"],
            "Candidate commit, reviewed tree, schema or installed predecessor differs")
    verify_artifacts(release, commit, tree, candidate["artifacts"],
                     candidate["core_version"], candidate["inputs"])
    return candidate

QUALIFICATION_SCOPE = "installed-predecessor-rehearsal"
QUALIFICATION_MARKER = b"Managed Lean package rehearsal passed."
SCHEMA_44 = "b1151743d6079c637b731621a20d564414af8236"
SCHEMA_37 = "e73bbe52098e4c5fdd7d8d06a91b32fc47b4fe2e"
SCHEMA_28 = "d19139d73ad0b6df439c67fa5db34e66b1bfbf18"
SCHEMA_49 = "31380aea677e978a48979cfaf4da40f34a329321"
SCHEMA_50 = "8f59b79a21321d45ef4735c02c59f0528e6d9598"
HISTORICAL_EDGES = {
    "intake-schema28": {SCHEMA_28},
    # The archived Games harness only supports the schema-18-to-19 transition.
    "games-retained": set(),
    "gaps-retained": {SCHEMA_49, SCHEMA_50},
    "opening-editor": {SCHEMA_49},
}


@dataclass(frozen=True)
class HistoricalPackage:
    tree: str
    binary_sha256: str
    inventory_sha256: str


# Inventory digests cover the canonical JSON of artifact_hashes (installed)
# or artifacts (candidate) in the named published Planning assembly record.
HISTORICAL_PACKAGES = {
    # 52e09672c16a77e426f9e96f8966b0b405db9d12 installed
    SCHEMA_44: HistoricalPackage(
        "8a42f2fa45843665239e7cad88ef08bd2ae57e34",
        "d932deca6512c76068278cfa039d828c2090570409f258dea3770d13d92505f6",
        "8562684814d01376d98b567f8c13aa27d8c4409a4f74db89dd763a1796094053"),
    # 0605d1a84d51f4edac152e2f6c1c4d5f06e54716 candidate
    SCHEMA_37: HistoricalPackage(
        "9da21ac8b96b6841cdc48b45ed5c9645522aa056",
        "ebeb0c5f5dc17ffb041121c6fe782b1c52063c890176a4cb9b714429345880e2",
        "ff04bc97321a9ab5f8645538ae195efd672653bf86b7ead7e1b1ffa4af06a0ad"),
    # c2be42ded6125c0261f180e8458108fc1281892d installed
    SCHEMA_28: HistoricalPackage(
        "6de652eae5d7d1a555bf7d424def4af1f2bcab0a",
        "cb0281ac9bf345b1760e3321605bb51e780bd8983621fe2841a1c6c5f11b3583",
        "6071d89f25761860534189bbf7264e16fa5bbd195bfb2df7f1bae3ea51bbf2b3"),
    # 74b16df6e3834cf46fc05b4602c9e0a9c3f54d20 installed
    SCHEMA_49: HistoricalPackage(
        "ca277c6c276efc86363a2fc9470acbc893c8c1bd",
        "3744bbb3da740deba843b985b442f42bdac0ea69a01b698adcbd2a1e17e07500",
        "eb311e38188355398895c209ecf2beeb2dfb1a5c16f7903c8e4699d4ad6cba2b"),
    # 93975d9b8d00d6dd335f52842e81ae55cb26329a installed
    SCHEMA_50: HistoricalPackage(
        "2dd63a5a1703385079a5d37acd4e551f65dbcde7",
        "76ac185730a4083a4acf0858ca6b6ece57a4d5389d7de00f3b6951810e940b66",
        "96dfe5ae92b0f922d1d143f3743f6c517c73c02e960dd04d4598cabb7221ac2c"),
}


def inventory_sha256(hashes):
    canonical = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(canonical).hexdigest()


def verify_historical_package(release, commit):
    published = HISTORICAL_PACKAGES[commit]
    require(not release.is_symlink() and release.name == commit,
            "Historical release directory differs from the published identity")
    release = release.resolve(strict=True)
    require(regular_file(release, "staged-source-tree").read_text().strip() == published.tree,
            f"Historical tree differs from the published identity for {commit}")
    hashes = json.loads(regular_file(release, "artifact-hashes.json").read_bytes())
    require(inventory_sha256(hashes) == published.inventory_sha256
            and hashes["bin/tempo"] == published.binary_sha256,
            f"Historical inventory differs from the published identity for {commit}")
    require(set(hashes) == artifact_inventory(release), f"Historical package inventory changed for {commit}")
    verify_artifact_bytes(release, hashes)
    return regular_file(release, "bin/tempo")

QUALIFICATION_SCRIPTS = ("check_lean_release.py", "lean_installation.py", "manage_lean.py")


def qualification_identity(candidate):
    identity = {key: candidate[key] for key in (
        "commit", "reviewed_tree", "sqlite_schema", "predecessor", "artifacts", "inputs")}
    scripts = Path(__file__).resolve().parent
    sources = [regular_file(scripts, name) for name in QUALIFICATION_SCRIPTS]
    identity["planning_scripts"] = {
        source.name: hashlib.sha256(source.read_bytes()).hexdigest() for source in sources
    }
    return identity



def validate_qualification_proof(proof):
    require(proof.get("verification") == "local", "Qualification requires a local run")
    require(proof.get("scope") == QUALIFICATION_SCOPE, "Qualification requires the managed rehearsal scope")
    preservation = proof.get("preservation", {})
    require(all(type(preservation.get(key)) is int and preservation[key] >= 0
                for key in ("predecessor_tables", "predecessor_rows")),
            "Qualification requires installed predecessor preservation")
    reviewed = proof.get("historical_review")
    require(isinstance(reviewed, dict) and reviewed.keys() <= HISTORICAL_EDGES.keys(),
            "Qualification requires valid selected historical edges")
    for edge, result in reviewed.items():
        require(isinstance(result, dict) and isinstance(result.get("reason"), str) and result["reason"].strip(),
                f"Historical applicability requires a reason for {edge}")
        if result.get("status") == "not_applicable":
            continue
        pin = result.get("predecessor")
        require(result.get("status") == "passed" and pin in HISTORICAL_EDGES[edge],
                f"Historical qualification is unresolved for {edge}")
        published = HISTORICAL_PACKAGES[pin]
        require(result.get("binary_sha256") == published.binary_sha256
                and result.get("inventory_sha256") == published.inventory_sha256
                and (edge == "opening-editor" or re.fullmatch(r"[0-9a-f]{64}", result.get("snapshot_sha256", ""))),
                f"Historical evidence differs from the published identity for {edge}")



def qualification_footer(historical):
    summary = {"historical_review": historical}
    return json.dumps(summary, sort_keys=True).encode() + b"\n" + QUALIFICATION_MARKER + b"\n"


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
        footer = qualification_footer(proof["historical_review"])
        require(output.tell() >= len(footer), "Qualification historical summary is missing")
        output.seek(-len(footer), os.SEEK_END)
        require(output.read() == footer, "Qualification historical summary differs from its receipt")
        output.seek(0)
        rehearsal = json.loads(output.readline())
        require(rehearsal == {"commit": candidate["commit"], "reviewed_tree": candidate["reviewed_tree"],
                              "schema": candidate["sqlite_schema"], "preservation": proof["preservation"]},
                "Qualification rehearsal log differs from its receipt")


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
