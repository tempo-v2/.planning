import copy
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import check_lean_release

from check_lean_release import (BINARIES, ENTRY_ASSETS, HISTORICAL_PACKAGES,
                                HistoricalPackage, SCHEMA_49, inventory_sha256, verify_historical_package,
                                MANIFEST, QUALIFICATION_SCOPE, qualification_footer,
                                qualification_identity, verify_candidate, verify_qualification)


AUDIO = "ui/dist/assets/move-self.mp3"
PIECE = "ui/dist/assets/bB-fixture.svg"


@contextmanager
def staged_release():
    commit, tree = "a" * 40, "b" * 40
    predecessor = "c" * 40
    receipt = {
        "commit": predecessor, "schema": 27, "binary_sha256": "old", "assets": {},
        "board_audio_assets": {"move-self.mp3": "old-audio"},
        "private_web": {"listener": "127.0.0.1:41824", "html_sha256": "old-private"},
        "tactic_worker": {"release": predecessor, "binary_sha256": "old-worker", "verified_pid": 1},
        "daily_queue_worker": {"release": predecessor, "binary_sha256": "old", "verified_pid": 2},
    }
    installed = {**copy.deepcopy(receipt), "sqlite_schema": receipt["schema"]}
    installed["daily_queue_worker"]["verified_pid"] = 3
    core = "0.2.2"
    inputs = {"Cargo.lock", "ui/package-lock.json", f"ui/vendor/tempo-v2-core-components-{core}.tgz"}
    artifacts = BINARIES | ENTRY_ASSETS | {AUDIO, PIECE}
    with tempfile.TemporaryDirectory() as root:
        release = Path(root) / commit
        for name in artifacts | inputs:
            path = release / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
            if name in BINARIES:
                path.chmod(0o700)
        (release / "staged-source-tree").write_text(tree)
        hashes = {name: hashlib.sha256(name.encode()).hexdigest() for name in artifacts | inputs}
        artifact_hashes = {name: hashes[name] for name in artifacts}
        (release / "artifact-hashes.json").write_text(json.dumps(artifact_hashes))
        candidate = {"commit": commit, "reviewed_tree": tree, "predecessor": predecessor,
                     "sqlite_schema": 28, "core_version": core, "artifacts": artifact_hashes,
                     "inputs": {name: hashes[name] for name in inputs}}
        yield {"profile": "lean", "installed": installed, "candidate": candidate}, receipt, release, commit, tree


class LeanReleaseTest(unittest.TestCase):
    def test_historical_package_rejects_self_consistent_replacement_and_changed_ui(self):
        with staged_release() as (manifest, _, release, commit, tree):
            hashes = manifest["candidate"]["artifacts"]
            authority = HistoricalPackage(tree, hashes["bin/tempo"], inventory_sha256(hashes))
            with patch.dict(HISTORICAL_PACKAGES, {commit: authority}):
                self.assertEqual(verify_historical_package(release, commit), release.resolve() / "bin/tempo")
                asset = release / "ui/dist/assets/app.js"
                original = asset.read_bytes()
                asset.write_bytes(b"substitute UI")
                with self.assertRaisesRegex(ValueError, "Staged file differs"):
                    verify_historical_package(release, commit)
                asset.write_bytes(original)
                binary = release / "bin/tempo"
                binary.write_bytes(b"substitute executable")
                replacement = {**hashes, "bin/tempo": hashlib.sha256(binary.read_bytes()).hexdigest()}
                (release / "artifact-hashes.json").write_text(json.dumps(replacement))
                with self.assertRaisesRegex(ValueError, "Historical inventory differs from the published identity"):
                    verify_historical_package(release, commit)

    def test_qualification_requires_the_rehearsal_implementation_in_its_identity(self):
        with tempfile.TemporaryDirectory() as directory, staged_release() as (manifest, *_):
            scripts = Path(directory)
            for name in check_lean_release.QUALIFICATION_SCRIPTS:
                if name == "lean_installation.py":
                    continue
                (scripts / name).write_bytes(b"test fixture")
            with patch.object(check_lean_release, "__file__", str(scripts / "check_lean_release.py")):
                with self.assertRaisesRegex(FileNotFoundError, "lean_installation.py"):
                    qualification_identity(manifest["candidate"])
                (scripts / "lean_installation.py").write_bytes(b"rehearsal suite")
                identity = qualification_identity(manifest["candidate"])
                self.assertIn("lean_installation.py", identity["planning_scripts"])
                (scripts / "check_guidance_identity.py").write_bytes(b"unrelated review tool")
                self.assertEqual(qualification_identity(manifest["candidate"]), identity)

    def test_qualification_requires_passing_output_for_exact_package(self):
        with staged_release() as (manifest, _, release, _, _):
            candidate = manifest["candidate"]
            with self.assertRaisesRegex(ValueError, "missing staged qualification"):
                verify_qualification(candidate, release)
            report = release / "qualification.json"
            log = release / "qualification.log"
            preservation = {"predecessor_tables": 1, "predecessor_rows": 2}
            rehearsal = {"commit": candidate["commit"], "reviewed_tree": candidate["reviewed_tree"],
                         "schema": candidate["sqlite_schema"], "preservation": preservation}
            rehearsal_line = json.dumps(rehearsal).encode() + b"\n"
            completed = rehearsal_line + qualification_footer({})
            for output in (b"", b"Stopped before completion\n", completed):
                log.write_bytes(output)
                proof = {"identity": qualification_identity(candidate),
                         "log_sha256": hashlib.sha256(output).hexdigest(),
                         "verification": "local",
                         "scope": QUALIFICATION_SCOPE,
                         "historical_review": {},
                         "preservation": preservation}
                candidate["qualification"] = proof
                report.write_text(json.dumps(proof))
                if output == completed:
                    verify_qualification(candidate, release)
                else:
                    with self.assertRaisesRegex(ValueError, "Qualification (output|completion)"):
                        verify_qualification(candidate, release)
            for field, replacement in (("commit", "d" * 40), ("artifacts", {}), ("predecessor", "e" * 40)):
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "exact candidate"):
                    verify_qualification({**candidate, field: replacement}, release)
            for field in ("historical_review", "verification", "scope", "preservation"):
                incomplete = dict(proof)
                del incomplete[field]
                report.write_text(json.dumps(incomplete))
                with self.subTest(missing=field), self.assertRaisesRegex(ValueError, "Qualification requires"):
                    verify_qualification({**candidate, "qualification": incomplete}, release)
            changed_preservation = {**proof, "preservation": {"predecessor_tables": 50, "predecessor_rows": 99}}
            report.write_text(json.dumps(changed_preservation))
            with self.assertRaisesRegex(ValueError, "rehearsal log differs"):
                verify_qualification({**candidate, "qualification": changed_preservation}, release)
            package = HISTORICAL_PACKAGES[SCHEMA_49]
            selected = {"status": "passed", "reason": "Verify changed old journal path",
                        "predecessor": SCHEMA_49, "binary_sha256": package.binary_sha256,
                        "inventory_sha256": package.inventory_sha256, "snapshot_sha256": "f" * 64}
            unlogged = {**proof, "historical_review": {"gaps-retained": selected}}
            report.write_text(json.dumps(unlogged))
            with self.assertRaisesRegex(ValueError, "historical summary"):
                verify_qualification({**candidate, "qualification": unlogged}, release)
            historical_log = rehearsal_line + b"Actual historical completion output\n" + qualification_footer({"gaps-retained": selected})
            log.write_bytes(historical_log)
            for entry in (selected, {**selected, "inventory_sha256": "a" * 64}):
                review = {**proof["historical_review"], "gaps-retained": entry}
                evidenced = {**proof, "historical_review": review,
                             "log_sha256": hashlib.sha256(historical_log).hexdigest()}
                report.write_text(json.dumps(evidenced))
                if entry == selected:
                    verify_qualification({**candidate, "qualification": evidenced}, release)
                else:
                    with self.assertRaisesRegex(ValueError, "Historical evidence differs"):
                        verify_qualification({**candidate, "qualification": evidenced}, release)
            unsupported = {**proof, "historical_review": {**proof["historical_review"], "games-retained": selected}}
            report.write_text(json.dumps(unsupported))
            with self.assertRaisesRegex(ValueError, "unresolved for games-retained"):
                verify_qualification({**candidate, "qualification": unsupported}, release)
            report.write_text(json.dumps(proof))
            log.write_bytes(b"Changed transcript\n")
            with self.assertRaisesRegex(ValueError, "log differs"):
                verify_qualification(candidate, release)

    def test_pending_release_and_installed_transition(self):
        with staged_release() as (manifest, receipt, release, commit, tree):
            self.assertEqual(verify_candidate(manifest, receipt, release, commit, tree), manifest["candidate"])
            for field, wrong in (("predecessor", "d" * 40), ("sqlite_schema", 20), ("reviewed_tree", "e" * 40)):
                with self.subTest(field=field):
                    stale = copy.deepcopy(manifest)
                    stale["candidate"][field] = wrong
                    with self.assertRaisesRegex(ValueError, "Candidate .* differs"):
                        verify_candidate(stale, receipt, release, commit, tree)
            with self.assertRaisesRegex(ValueError, "installed record differs"):
                verify_candidate(manifest, {**receipt, "assets": {"index.html": "different"}},
                                 release, commit, tree)
            (release / "ui/dist/assets/app.js").write_text("different")
            with self.assertRaisesRegex(ValueError, "Staged file differs"):
                verify_candidate(manifest, receipt, release, commit, tree)
            with self.assertRaisesRegex(ValueError, "no pending"):
                verify_candidate({**manifest, "candidate": None}, receipt, release, commit, tree)

    def test_stage_rejects_unpinned_or_altered_files(self):
        for missing in (AUDIO, PIECE):
            with self.subTest(missing=missing), staged_release() as args:
                manifest, _, release, _, _ = args
                # Even matching hash manifests cannot omit a staged asset.
                hashes = manifest["candidate"]["artifacts"]
                del hashes[missing]
                (release / "artifact-hashes.json").write_text(json.dumps(hashes))
                with self.assertRaisesRegex(ValueError, "Staged artifact manifest differs"):
                    verify_candidate(*args)
        for name in (AUDIO, PIECE):
            with self.subTest(altered=name), staged_release() as args:
                release = args[2]
                path = release / name
                path.write_text("altered")
                with self.assertRaisesRegex(ValueError, f"Staged file differs: {name}"):
                    verify_candidate(*args)
                path.unlink()
                with self.assertRaisesRegex(ValueError, "Staged artifact manifest differs"):
                    verify_candidate(*args)
        with staged_release() as args:
            (args[2] / "bin/helper").write_text("extra")
            with self.assertRaisesRegex(ValueError, "Staged binaries differ"):
                verify_candidate(*args)

    def test_stage_rejects_symlinked_files_and_directories(self):
        for name in (PIECE, "ui/dist/assets", "ui/vendor", "bin/tempo", "staged-source-tree"):
            with self.subTest(symlink=name), staged_release() as args:
                release = args[2]
                path = release / name
                outside = release.parent / "outside"
                path.rename(outside)
                path.symlink_to(outside)
                with self.assertRaisesRegex(ValueError, "not a regular release file"):
                    verify_candidate(*args)

    def test_installed_surface_drift_prevents_cutover(self):
        with staged_release() as args:
            manifest, receipt, release, commit, tree = args
            for surface, field in (
                ("private_web", "listener"),
                ("private_web", "html_sha256"),
                ("tactic_worker", "release"),
                ("tactic_worker", "binary_sha256"),
                ("daily_queue_worker", "release"),
                ("daily_queue_worker", "binary_sha256"),
                ("board_audio_assets", "move-self.mp3"),
            ):
                with self.subTest(surface=surface, field=field):
                    changed = copy.deepcopy(receipt)
                    changed[surface][field] = "different"
                    with self.assertRaisesRegex(ValueError, "installed .*differs"):
                        verify_candidate(manifest, changed, release, commit, tree)

    def test_stage_rejects_each_binary_without_execute_permission(self):
        for name in sorted(BINARIES):
            with self.subTest(binary=name), staged_release() as args:
                (args[2] / name).chmod(0o600)
                with self.assertRaisesRegex(ValueError, f"Staged binary is not executable: {name}"):
                    verify_candidate(*args)

    def test_full_installed_inventory_matches_once_recorded(self):
        with staged_release() as (manifest, receipt, release, commit, tree):
            manifest["installed"]["artifact_hashes"] = {AUDIO: "old-audio"}
            with self.assertRaisesRegex(ValueError, "installed record differs"):
                verify_candidate(manifest, receipt, release, commit, tree)
            receipt["artifact_hashes"] = {AUDIO: "altered"}
            with self.assertRaisesRegex(ValueError, "installed record differs"):
                verify_candidate(manifest, receipt, release, commit, tree)
            receipt["artifact_hashes"][AUDIO] = "old-audio"
            self.assertEqual(verify_candidate(manifest, receipt, release, commit, tree), manifest["candidate"])

    def test_superseded_lean_candidate_keeps_its_historical_record(self):
        records = json.loads(MANIFEST.with_name("manifest.json").read_text())
        self.assertEqual(records["lean-schema-20"]["sqlite_schema"], 20)
        self.assertEqual(records["lean-schema-20"]["merged_commit"],
                         "9ac6752731687e7089769c8754e01c70ba422847")
        self.assertIn("review", json.loads(MANIFEST.read_text())["predecessor_assembly"])


if __name__ == "__main__":
    unittest.main()
