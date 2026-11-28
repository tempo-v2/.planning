from contextlib import ExitStack
from dataclasses import replace
import fcntl
import json
import os
from pathlib import Path
import plistlib
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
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
        self.publication = ("b" * 40, b'{"candidate": null}')
        self.study_readback = {"retained_attempt": 12, "observed_active_attempt": 12}

    def mocks(self, stack, **mocks):
        return {name: stack.enter_context(patch.object(host, name, **options))
                for name, options in mocks.items()}

    def cutover_mocks(self, stack):
        stack.enter_context(patch.object(manage.Release, "verify"))
        stack.enter_context(patch.object(manage, "use_registrations"))
        stack.enter_context(patch.object(manage, "published_planning", return_value=self.publication))
        stack.enter_context(patch.object(manage, "verify_published_candidate"))
        return self.mocks(
            stack, rehearse={"return_value": {"predecessor_rows": 24}},
            registrations={"return_value": self.old_specs},
            registrations_match_live={"return_value": self.running},
            replacement_registrations={"return_value": self.new_specs},
            verify_registered_profile={}, identity={"return_value": self.identity},
            sqlite_backup={}, compare_database={"return_value": {"predecessor_rows": 24}},
            backup_uploads={"return_value": None}, upload_inventory={"return_value": None},
            migrate={}, restore={}, stop={}, boot={},
            readiness={"return_value": (self.running, {"unresolved": 0}, {}, self.study_readback)},
        )

    def cutover(self):
        manage.cutover(self.installation, self.receipt, self.previous, self.candidate,
                       self.old_specs, self.identity,
                       (self.installation.receipt.read_bytes(), self.running, self.publication))

    def test_root_setup_replaces_only_the_old_include_and_is_repeatable(self):
        scripts = self.workspace / ".planning/scripts"
        scripts.mkdir(parents=True)
        for name in ("lean.mk", "lean-historical.mk"):
            (scripts / name).write_bytes(Path(manage.__file__).with_name(name).read_bytes())
        root_make = self.workspace / "Makefile"
        custom = b"# Formerly: include tempo/tools/local.mk\nmy-target:\n\t@true\n\n"
        original = custom + manage.LEGACY_INCLUDE + b"\n"
        root_make.write_bytes(original)
        with patch.object(manage, "MANIFEST", scripts.parent / "plans/release/current.json"):
            manage.setup(self.workspace)
            manage.setup(self.workspace)
        self.assertEqual(root_make.read_bytes(), custom + manage.MIGRATED_INCLUDE + b"\n")
        output = subprocess.run(["make", "-n", "build-ui", "init-dev", "my-target"], cwd=self.workspace,
                                capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(output, ["python3 -B tempo/tools/local_development.py build-ui",
                                  "python3 -B tempo/tools/local_development.py init-dev",
                                  "true"])

    def test_stale_planning_without_candidate_cannot_restart_the_installation(self):
        results = [SimpleNamespace(stdout=value) for value in ("", manage.PLANNING_REMOTE, "b" * 40)]
        manifest = self.workspace / ".planning/plans/release/current.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_bytes(self.publication[1])
        with (patch.object(manage, "MANIFEST", manifest),
              patch.dict(os.environ, {}, clear=True),
              patch.object(manage, "remote_main", return_value="c" * 40),
              patch.object(host, "command", side_effect=results),
              patch.object(host, "stop") as stop):
            with self.assertRaisesRegex(ValueError, "Planning main advanced"):
                manage.start(self.installation)
            stop.assert_not_called()

    def test_changed_publication_after_rehearsal_cannot_stop_the_old_service(self):
        with ExitStack() as stack:
            mocked = self.cutover_mocks(stack)
            manage.published_planning.return_value = ("c" * 40, b"{}")
            with self.assertRaisesRegex(ValueError, "Published Planning changed"):
                self.cutover()
            mocked["stop"].assert_not_called()
        self.assertFalse(self.installation.journal.exists())

    def test_no_pending_candidate_restarts_in_place_on_each_start(self):
        with ExitStack() as stack:
            manifest = self.workspace / "assembly.json"
            host.write_json(manifest, {})
            stack.enter_context(patch.object(manage, "MANIFEST", manifest))
            stack.enter_context(patch.object(manage, "published_planning", return_value=self.publication))
            stack.enter_context(patch.object(manage, "read_selection", return_value=(self.previous, None)))
            stack.enter_context(patch.dict(os.environ, {}, clear=True))
            self.installation.database.touch()
            mocked = self.mocks(stack, registrations={"return_value": self.old_specs},
                                registrations_match_live={"return_value": self.running},
                                verify_registered_profile={},
                                identity={"side_effect": [self.identity, {**self.identity, "active": 13}] * 2},
                                stop={}, boot={}, migrate={},
                                readiness={"return_value": (self.running, {}, {}, self.study_readback)})
            manage.start(self.installation)
            manage.start(self.installation)
        self.assertEqual(mocked["stop"].call_count, 2)
        self.assertEqual(mocked["boot"].call_count, 2)
        mocked["migrate"].assert_not_called()
        mocked["readiness"].assert_called_with(self.installation, self.old, self.old_specs,
                                              self.previous.hashes, {**self.identity, "active": 13})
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
            mocked["identity"].return_value = {**self.identity, "active": 13}
            self.cutover()
            mocked["migrate"].assert_called_once_with(self.new / "bin/tempo", self.installation.database)
            mocked["stop"].assert_called_once_with(self.old_specs, self.old)
            mocked["restore"].assert_not_called()
            mocked["readiness"].assert_called_once_with(
                self.installation, self.new, self.new_specs, self.candidate.hashes,
                {**self.identity, "schema": 29, "active": 13})
        record = json.loads(self.installation.receipt.read_bytes())
        self.assertEqual((record["commit"], record["schema"]), (self.candidate.commit, 29))
        self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"], "verified")

    def test_loaded_private_configuration_must_match_the_saved_registration(self):
        args = [str(self.old / "bin/tempo"), "serve", str(self.installation.database), str(host.PORT)]
        origin = "https://study.example"
        env = {"TEMPO_LEAN_WEB_ORIGIN": origin, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "fixture"}
        state = ("\targuments = {\n\t\t" + "\n\t\t".join(args) + "\n\t}\n"
                 f"\tworking directory = {self.old}\n\tenvironment = {{\n"
                 + "".join(f"\t\t{key} => {value}\n" for key, value in env.items())
                 + "\t\tXPC_SERVICE_NAME => fixture\n\t}\n")
        with patch.object(host, "launch_state", return_value=state), patch.object(host, "listener_pids", return_value=set()):
            for saved in (env, {**env, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "different"},
                          {"TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "fixture"}):
                records = {host.SERVER: plistlib.dumps({"ProgramArguments": args, "EnvironmentVariables": saved})}
                if saved == env:
                    self.assertEqual(host.registrations_match_live(records, self.old), {})
                else:
                    with self.assertRaisesRegex(ValueError, "Loaded Lean registration differs"):
                        host.registrations_match_live(records, self.old)

    def test_registered_private_profile_and_engine_match_receipt(self):
        origin = "https://study.example"
        banner = "Stockfish 19 by the Stockfish developers"
        receipt = {"private_web": {"origin": origin}, "tactic_worker": {"engine": banner}}
        env = {"TEMPO_LEAN_WEB_ORIGIN": origin, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "fixture"}
        for saved, output, error in (
            (env, banner + "\nuciok\n", None),
            ({"TEMPO_LEAN_WEB_ORIGIN": origin}, "", "private Lean profile"),
            ({**env, "TEMPO_LEAN_WEB_ORIGIN": "https://different.example"}, "", "private Lean origin"),
            (env, "Stockfish 18\nuciok\n", "Stockfish engine"),
        ):
            with self.subTest(error=error), patch.object(host, "command", return_value=SimpleNamespace(stdout=output)):
                records = {host.SERVER: plistlib.dumps({"EnvironmentVariables": saved}),
                           host.TACTICS: plistlib.dumps({"ProgramArguments": [""] * 6 + ["/opt/stockfish"]})}
                if error is None:
                    host.verify_registered_profile(records, receipt)
                else:
                    with self.assertRaisesRegex(ValueError, error):
                        host.verify_registered_profile(records, receipt)

    def test_study_readback_allows_only_a_retained_or_durably_completed_attempt(self):
        with sqlite3.connect(self.installation.database) as db:
            db.executescript("CREATE TABLE study (singleton INTEGER PRIMARY KEY, active INTEGER);"
                             "CREATE TABLE attempts (id INTEGER PRIMARY KEY, result TEXT);"
                             "INSERT INTO study VALUES (1,12); INSERT INTO attempts VALUES (12,NULL),(13,NULL);")
            with patch.object(host, "get", return_value=(200, b'{"dataset":"retained","attempt":12}')):
                self.assertEqual(host.observed_study(self.installation.database, self.identity), self.study_readback)
            db.execute("UPDATE study SET active=13")
            db.commit()
            with patch.object(host, "get", return_value=(200, b'{"dataset":"retained","attempt":13}')):
                with self.assertRaisesRegex(ValueError, "without a durable result"):
                    host.observed_study(self.installation.database, self.identity)
                db.execute("UPDATE attempts SET result='accepted' WHERE id=12")
                db.commit()
                self.assertEqual(host.observed_study(self.installation.database, self.identity),
                                 {"retained_attempt": 12, "observed_active_attempt": 13})
                db.execute("DELETE FROM attempts WHERE id=12")
                db.commit()
                with self.assertRaisesRegex(ValueError, "lost its retained attempt"):
                    host.observed_study(self.installation.database, self.identity)

    def test_restore_waits_for_writer_ownership_and_refuses_newer_accepted_data(self):
        database = self.installation.database
        backup = self.installation.state / "backups/previous.sqlite3"
        evidence = self.installation.state / "backups/recovery"
        with sqlite3.connect(database) as db:
            db.executescript("PRAGMA application_id=1414352946; PRAGMA user_version=28;"
                             "CREATE TABLE metadata (dataset TEXT); INSERT INTO metadata VALUES ('retained');"
                             "CREATE TABLE study (singleton INTEGER PRIMARY KEY, active INTEGER);"
                             "CREATE TABLE attempts (id INTEGER PRIMARY KEY, result TEXT);"
                             "INSERT INTO study VALUES (1,12); INSERT INTO attempts VALUES (12,NULL);")
        host.sqlite_backup(database, backup)

        with database.with_suffix(".worker.lock").open("w") as writer:
            fcntl.flock(writer, fcntl.LOCK_EX)
            with self.assertRaisesRegex(ValueError, "Another writer owns"):
                host.restore(self.installation, backup, evidence, None, 29)
        host.restore(self.installation, backup, evidence, None, 29)
        self.assertFalse(evidence.exists())

        with sqlite3.connect(database) as db:
            db.execute("PRAGMA user_version=29")
            db.execute("UPDATE attempts SET result='accepted' WHERE id=12")
        with self.assertRaisesRegex(ValueError, "Retained rows differ"):
            host.restore(self.installation, backup, evidence, None, 29)
        self.assertFalse(evidence.exists())
        self.assertEqual(host.identity(database)["schema"], 29)

        with sqlite3.connect(database) as db:
            db.execute("UPDATE attempts SET result=NULL WHERE id=12")
        host.restore(self.installation, backup, evidence, None, 29)
        self.assertEqual(host.identity(database)["schema"], 28)
        with sqlite3.connect(database) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone(), ("wal",))
        self.assertTrue((evidence / database.name).is_file())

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
