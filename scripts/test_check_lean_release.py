import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from check_lean_release import ARTIFACTS, MANIFEST, verify_candidate


class LeanReleaseTest(unittest.TestCase):
    def test_pending_release_and_installed_transition(self):
        commit, tree = "a" * 40, "b" * 40
        receipt = {"commit": "c" * 40, "schema": 27, "binary_sha256": "old", "assets": {}}
        installed = {**receipt, "sqlite_schema": 27}
        core = "0.2.2"
        inputs = {"Cargo.lock", "ui/package-lock.json", f"ui/vendor/tempo-v2-core-components-{core}.tgz"}
        with tempfile.TemporaryDirectory() as root:
            release = Path(root) / commit
            for name in ARTIFACTS | inputs:
                path = release / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
            (release / "staged-source-tree").write_text(tree)
            hashes = {name: hashlib.sha256(name.encode()).hexdigest() for name in ARTIFACTS | inputs}
            artifacts = {name: hashes[name] for name in ARTIFACTS}
            (release / "artifact-hashes.json").write_text(json.dumps(artifacts))
            candidate = {"commit": commit, "reviewed_tree": tree, "predecessor": receipt["commit"],
                         "sqlite_schema": 28, "core_version": core, "artifacts": artifacts,
                         "inputs": {name: hashes[name] for name in inputs}}
            manifest = {"profile": "lean", "installed": installed, "candidate": candidate}
            self.assertEqual(verify_candidate(manifest, receipt, release, commit, tree), candidate)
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

    def test_superseded_lean_candidate_keeps_its_historical_record(self):
        records = json.loads(MANIFEST.with_name("manifest.json").read_text())
        self.assertEqual(records["lean-schema-20"]["sqlite_schema"], 20)
        self.assertEqual(records["lean-schema-20"]["merged_commit"],
                         "9ac6752731687e7089769c8754e01c70ba422847")
        self.assertIn("review", json.loads(MANIFEST.read_text())["predecessor_assembly"])


if __name__ == "__main__":
    unittest.main()
