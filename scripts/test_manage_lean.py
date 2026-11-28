from contextlib import ExitStack
from dataclasses import replace
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lean_installation as host
import manage_lean as manage


class ManagedLeanTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        self.installation = host.Installation(self.workspace / "state", self.workspace / "agents")
        (self.installation.state / "backups").mkdir(parents=True)
        self.receipt = {"commit": "a" * 40, "schema": 28, "tactic_worker": {},
                        "daily_queue_worker": {}, "board_audio_assets": {}}
        host.write_json(self.installation.receipt, self.receipt)
        self.hashes = {path: "hash" for path in (
            "bin/tempo", "bin/tempo-tactic-worker", "ui/dist/index.html",
            "ui/dist/assets/app.js", "ui/dist/assets/app.css")}
        self.previous = manage.Release("a" * 40, "b" * 40, 28, "0.2.2", self.hashes, {})
        self.candidate = replace(self.previous, commit="c" * 40, schema=29)
        self.old = self.installation.release(self.previous.commit)
        self.new = self.installation.release(self.candidate.commit)
        self.old_specs = {"old": b"unchanged"}
        self.new_specs = {"new": b"replacement"}
        self.running = {label: idx for idx, label in enumerate(host.EXECUTABLES, start=1)}
        self.identity = {"schema": 28, "dataset": "retained", "active": 12}

    def mocks(self, stack, **mocks):
        return {name: stack.enter_context(patch.object(host, name, **options))
                for name, options in mocks.items()}

    def cutover_mocks(self, stack):
        stack.enter_context(patch.object(manage.Release, "verify"))
        stack.enter_context(patch.object(manage, "use_registrations"))
        return self.mocks(
            stack, rehearse={"return_value": {"predecessor_rows": 24}},
            registrations={"return_value": self.old_specs},
            registrations_match_live={"return_value": self.running},
            replacement_registrations={"return_value": self.new_specs},
            sqlite_backup={}, compare_database={"return_value": {"predecessor_rows": 24}},
            backup_uploads={"return_value": None}, upload_inventory={"return_value": None},
            migrate={}, restore={}, stop={}, boot={},
            readiness={"return_value": (self.running, {"unresolved": 0}, {})},
        )

    def cutover(self):
        manage.cutover(self.installation, self.receipt, self.previous, self.candidate,
                       self.old_specs, self.identity, (self.installation.receipt.read_bytes(), self.running))

    def test_root_setup_replaces_only_the_old_include_and_is_repeatable(self):
        scripts = self.workspace / ".planning/scripts"
        scripts.mkdir(parents=True)
        (scripts / "lean.mk").write_bytes(manage.INCLUDE)
        root_make = self.workspace / "Makefile"
        original = b"my-target:\n\t@true\n\ninclude tempo/tools/local.mk\n"
        root_make.write_bytes(original)
        with patch.object(manage, "MANIFEST", scripts.parent / "plans/release/current.json"):
            manage.setup(self.workspace)
            manage.setup(self.workspace)
        self.assertEqual(root_make.read_bytes(), original.replace(manage.LEGACY_INCLUDE, manage.INCLUDE))

    def test_no_pending_candidate_restarts_in_place_on_each_start(self):
        with ExitStack() as stack:
            manifest = self.workspace / "assembly.json"
            host.write_json(manifest, {})
            stack.enter_context(patch.object(manage, "MANIFEST", manifest))
            stack.enter_context(patch.object(manage, "clean_planning_checkout"))
            stack.enter_context(patch.object(manage, "read_selection", return_value=(self.previous, None)))
            stack.enter_context(patch.dict(os.environ, {}, clear=True))
            self.installation.database.touch()
            mocked = self.mocks(stack, registrations={"return_value": self.old_specs},
                                registrations_match_live={"return_value": self.running},
                                identity={"return_value": self.identity}, stop={}, boot={}, migrate={},
                                readiness={"return_value": (self.running, {}, {})})
            manage.start(self.installation)
            manage.start(self.installation)
        self.assertEqual(mocked["stop"].call_count, 2)
        self.assertEqual(mocked["boot"].call_count, 2)
        mocked["migrate"].assert_not_called()
        self.assertFalse(self.installation.journal.exists())

    def test_migration_failure_restores_the_stopped_predecessor(self):
        with ExitStack() as stack:
            mocked = self.cutover_mocks(stack)
            mocked["migrate"].side_effect = OSError("Migration failed")
            with self.assertRaisesRegex(OSError, "Migration failed"):
                self.cutover()
            mocked["restore"].assert_called_once()
            mocked["boot"].assert_called_once()
            mocked["readiness"].assert_called_once_with(
                self.installation, self.old, self.old_specs, self.previous.hashes, self.identity)
        self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"], "restored")
        self.assertEqual(json.loads(self.installation.receipt.read_bytes())["commit"], self.previous.commit)

    def test_failed_start_after_possible_acceptance_keeps_migrated_database(self):
        with ExitStack() as stack:
            mocked = self.cutover_mocks(stack)
            mocked["readiness"].side_effect = OSError("New service not ready")
            with self.assertRaisesRegex(OSError, "New service not ready"):
                self.cutover()
            mocked["restore"].assert_not_called()
            mocked["stop"].assert_called_with(self.new_specs, self.new)
            mocked["boot"].assert_called_once()
        self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"],
                         "retained_after_possible_acceptance")
        self.assertEqual(json.loads(self.installation.receipt.read_bytes())["commit"], self.previous.commit)

    def test_registered_upgrade_records_only_the_ready_candidate(self):
        with ExitStack() as stack:
            mocked = self.cutover_mocks(stack)
            self.cutover()
            mocked["migrate"].assert_called_once_with(self.new / "bin/tempo", self.installation.database)
            mocked["stop"].assert_called_once_with(self.old_specs, self.old)
            mocked["restore"].assert_not_called()
        record = json.loads(self.installation.receipt.read_bytes())
        self.assertEqual((record["commit"], record["schema"]), (self.candidate.commit, 29))
        self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"], "verified")

    def test_development_cannot_build_or_serve_at_managed_resources(self):
        source = self.workspace / "source"
        source.mkdir()
        self.installation.database.touch()
        alias = self.workspace / "other.sqlite3"
        alias.hardlink_to(self.installation.database)
        uploads = self.installation.database.with_suffix(".uploads")
        uploads.mkdir()
        (self.workspace / "trial.uploads").symlink_to(uploads)
        for overrides in (
            {"TEMPO_PORT": str(host.PORT)},
            {"TEMPO_PORT": str(host.PRIVATE_PORT)},
            {"TEMPO_DB": str(alias)},
            {"TEMPO_DB": str(self.workspace / "trial.sqlite3")},
            {"TEMPO_SOURCE": str(self.installation.state)},
        ):
            env = {"TEMPO_SOURCE": str(source), **overrides}
            with self.subTest(overrides=overrides), patch.dict(os.environ, env, clear=True):
                with patch.object(manage, "build") as build:
                    with self.assertRaisesRegex(ValueError, "managed Lean"):
                        manage.development(self.installation, self.workspace)
                    build.assert_not_called()


if __name__ == "__main__":
    unittest.main()
