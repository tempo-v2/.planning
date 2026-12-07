from contextlib import ExitStack, closing, nullcontext, redirect_stdout
from dataclasses import replace
import fcntl
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import json
import os
from pathlib import Path
import plistlib
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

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
        self.previous = manage.Release("a" * 40, "b" * 40, 28, "0.2.2", self.hashes, {},
                                       host.PREDECESSOR_PRIVATE_BROWSER_SURFACE)
        self.candidate = replace(self.previous, commit="c" * 40, schema=29,
                                 private_browser_surface=host.SHARED_PRIVATE_BROWSER_SURFACE)
        self.old = self.installation.release(self.previous.commit)
        self.new = self.installation.release(self.candidate.commit)
        self.old_specs = {"old": b"unchanged"}
        self.new_specs = {"new": b"replacement"}
        self.running = {label: idx for idx, label in enumerate(host.EXECUTABLES, start=1)}
        self.identity = {"schema": 28, "dataset": "retained", "active": 12}
        self.publication = ("b" * 40, b'{"candidate": null}')
        self.study_readback = {"retained_attempt": 12, "observed_active_attempt": 12}

    def reviewed_source(self):
        source = self.workspace / "source"
        (source / "ui/vendor").mkdir(parents=True)
        (source / "Cargo.lock").write_bytes(b"reviewed Rust lock")
        (source / "ui/reviewed.js").write_text('const source = "$Format:%H$";\n')
        (source / "ui/package-lock.json").write_text(json.dumps({
            "packages": {"node_modules/@tempo-v2/core-components": {"version": "0.2.9"}}
        }))
        (source / "ui/vendor/tempo-v2-core-components-0.2.9.tgz").write_bytes(b"reviewed Core bytes")
        manifest = source / "plans/usable-release/current-assembly.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text('{"published":true}\n')

        def git(*args):
            return subprocess.check_output(["git", "-C", source, *args], text=True, timeout=10).strip()

        git("init", "--quiet", "--template=")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "Reviewed stage inputs")
        (self.installation.state / "releases").mkdir()
        return source, git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}")

    def fixture_build(self, source, target, *, release):
        output = target / "release"
        output.mkdir(parents=True)
        self.assertTrue(release)
        for name in ("tempo", "tempo-tactic-worker"):
            binary = output / name
            binary.write_bytes(b"first build")
            binary.chmod(0o700)
        for name in ("index.html", "private.html", "assets/app.js", "assets/app.css"):
            asset = source / "ui/dist" / name
            asset.parent.mkdir(parents=True, exist_ok=True)
            asset.write_bytes(b"first build asset")
        return output

    def test_git_archive_attributes_cannot_omit_or_rewrite_reviewed_ui_source(self):
        source, commit, tree = self.reviewed_source()
        release = self.installation.release(commit)
        attributes = source / ".git/info/attributes"
        attributes.parent.mkdir(exist_ok=True)
        for attribute, exception, message in (
            ("export-ignore", FileNotFoundError, "reviewed.js"),
            ("export-subst", ValueError, "Staged source bytes differ"),
        ):
            attributes.write_text(f"ui/reviewed.js {attribute}\n")
            with self.subTest(attribute=attribute), patch.object(manage, "remote_main", return_value=commit), \
                 patch.object(manage, "build", side_effect=self.fixture_build) as build, redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(exception, message):
                    manage.stage(self.installation, source, commit, tree, self.workspace)
                build.assert_not_called()
                self.assertFalse(release.exists())
                self.assertFalse((self.installation.state / f"staged-{commit}.json").exists())
        attributes.unlink()
        with patch.object(manage, "remote_main", return_value=commit), \
             patch.object(manage, "build", side_effect=self.fixture_build), redirect_stdout(io.StringIO()):
            manage.stage(self.installation, source, commit, tree, self.workspace)
        self.assertEqual((release / "ui/reviewed.js").read_bytes(), (source / "ui/reviewed.js").read_bytes())

        archived = release / "ui/reviewed.js"
        archived.chmod(0o700)
        with patch.object(manage, "rehearse_staged", side_effect=AssertionError("unreviewed qualification started")):
            with self.assertRaisesRegex(ValueError, "Staged source mode differs"):
                manage.qualify_staged(self.installation, source, commit, tree, 52)
            archived.chmod(0o600)
            archived.write_bytes(b"changed after staging")
            with self.assertRaisesRegex(ValueError, "Staged source bytes differ"):
                manage.qualify_staged(self.installation, source, commit, tree, 52)
            archived.write_bytes((source / "ui/reviewed.js").read_bytes())
            (release / "build.rs").write_bytes(b"unreviewed Cargo build script")
            with self.assertRaisesRegex(ValueError, "Unexpected staged source path: build.rs"):
                manage.qualify_staged(self.installation, source, commit, tree, 52)

    def test_stage_rejects_inputs_that_differ_from_reviewed_git_before_build(self):
        source, commit, tree = self.reviewed_source()
        release = self.installation.release(commit)
        command = host.command

        def alter_archive(*args, **kwargs):
            result = command(*args, **kwargs)
            if args[0] == "tar":
                (release / changed).write_bytes(b"unreviewed input")
            return result

        for changed in ("Cargo.lock", "ui/package-lock.json", "ui/vendor/tempo-v2-core-components-0.2.9.tgz"):
            with self.subTest(input=changed), patch.object(manage, "remote_main", return_value=commit), \
                 patch.object(host, "command", side_effect=alter_archive), \
                 patch.object(manage, "build", side_effect=self.fixture_build) as build, redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ValueError, "Staged file differs"):
                    manage.stage(self.installation, source, commit, tree, self.workspace)
                build.assert_not_called()
                self.assertFalse(release.exists())
                self.assertFalse((self.installation.state / f"staged-{commit}.json").exists())

    def test_stage_uses_reviewed_commit_instead_of_local_replacement(self):
        source, commit, tree = self.reviewed_source()
        (source / "Cargo.lock").write_bytes(b"replacement Git object")
        manifest = source / "plans/usable-release/current-assembly.json"
        manifest.write_text('{"published":false}\n')

        def git(*args):
            return subprocess.check_output(["git", "-C", source, *args], text=True, timeout=10).strip()

        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "Unreviewed replacement")
        git("replace", commit, git("rev-parse", "HEAD"))
        with patch.object(manage, "remote_main", return_value=commit), \
             patch.object(manage, "build", side_effect=self.fixture_build) as build, redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "Source differs from the reviewed tree"):
                manage.stage(self.installation, source, commit, git("rev-parse", "HEAD^{tree}"), self.workspace)
            build.assert_not_called()
            manage.stage(self.installation, source, commit, tree, self.workspace)
            self.assertEqual((self.installation.release(commit) / "Cargo.lock").read_bytes(), b"reviewed Rust lock")

        git("remote", "add", "origin", manage.PLANNING_REMOTE)
        git("checkout", "--quiet", "--detach", commit)
        with patch.object(manage, "remote_main", return_value=commit), patch.object(manage, "MANIFEST", manifest):
            with self.assertRaisesRegex(ValueError, "Use a clean published Planning checkout"):
                manage.published_planning()
            git("--no-replace-objects", "reset", "--quiet", "--hard", commit)
            self.assertEqual(manage.published_planning(), (commit, b'{"published":true}\n'))

    def test_stage_rehearse_and_qualify_reject_substitute_for_first_build(self):
        source, commit, tree = self.reviewed_source()
        release = self.installation.release(commit)
        seal = self.installation.state / f"staged-{commit}.json"
        with patch.object(manage, "remote_main", return_value=commit), \
             patch.object(manage, "build", side_effect=self.fixture_build) as build, \
             patch.object(host, "rehearse", return_value={"predecessor_rows": 2}) as rehearse, \
             redirect_stdout(io.StringIO()):
            manage.stage(self.installation, source, commit, tree, self.workspace)
            manage.stage(self.installation, source, commit, tree, self.workspace)
            manage.rehearse_staged(self.installation, commit, tree, 51)
            build.assert_called_once()
            rehearse.assert_called_once()
            original_seal = seal.read_bytes()
            seal.unlink()
            with self.assertRaisesRegex(ValueError, "Missing first-build seal"):
                manage.stage(self.installation, source, commit, tree, self.workspace)
            self.assertFalse(seal.exists())
            seal.write_bytes(original_seal)

            binary = release / "bin/tempo"
            binary.write_bytes(b"self-consistent substitute")
            artifact_file = release / "artifact-hashes.json"
            artifacts = json.loads(artifact_file.read_bytes())
            artifacts["bin/tempo"] = host.sha256(binary)
            host.write_json(artifact_file, artifacts)
            for operation, args in (
                (manage.stage, (self.installation, source, commit, tree, self.workspace)),
                (manage.rehearse_staged, (self.installation, commit, tree, 51)),
                (manage.qualify_staged, (self.installation, source, commit, tree, 51)),
            ):
                with self.subTest(operation=operation.__name__), self.assertRaisesRegex(ValueError, "Staged artifact manifest differs"):
                    operation(*args)
            build.assert_called_once()
            rehearse.assert_called_once()
            self.assertEqual(seal.read_bytes(), original_seal)

    def test_pending_activation_requires_manifest_and_first_build_seal_to_agree(self):
        source, commit, tree = self.reviewed_source()
        with patch.object(manage, "remote_main", return_value=commit), \
             patch.object(manage, "build", side_effect=self.fixture_build), redirect_stdout(io.StringIO()):
            manage.stage(self.installation, source, commit, tree, self.workspace)
        seal = manage.read_stage_seal(self.installation, commit, tree)
        candidate = {**seal, "sqlite_schema": 51, "artifacts": {**seal["artifacts"], "bin/tempo": "f" * 64},
                     "private_browser_surface": host.SHARED_PRIVATE_BROWSER_SURFACE}
        manifest = {"profile": "lean", "installed": {}, "candidate": candidate}
        receipt = {**self.receipt, "service": host.SERVER, "database": str(self.installation.database)}
        with patch.object(manage, "verify_installed_identity"), \
             patch.object(manage.Release, "installed", return_value=Mock()), \
             patch.object(manage, "verify_candidate", return_value=candidate), \
             patch.object(manage, "verify_qualification") as proof:
            with self.assertRaisesRegex(ValueError, "Published candidate differs from its first-build seal"):
                manage.read_selection(self.installation, manifest, receipt)
            proof.assert_not_called()

    def test_qualification_default_runs_only_the_sealed_rehearsal(self):
        source, commit, tree = self.reviewed_source()
        with patch.object(manage, "remote_main", return_value=commit), \
             patch.object(manage, "build", side_effect=self.fixture_build), redirect_stdout(io.StringIO()):
            manage.stage(self.installation, source, commit, tree, self.workspace)
        preservation = {"predecessor_tables": 5, "predecessor_rows": 25}
        with patch.object(manage, "verify_published_candidate"), \
             patch.object(host, "rehearse", return_value=preservation) as rehearsal:
            proof = manage.qualify_staged(self.installation, source, commit, tree, 51)
        rehearsal.assert_called_once()
        self.assertEqual(proof["preservation"], preservation)
        self.assertEqual(proof["scope"], manage.QUALIFICATION_SCOPE)
        self.assertEqual(proof["identity"]["private_browser_surface"], host.SHARED_PRIVATE_BROWSER_SURFACE)

    def test_qualification_cli_rejects_retired_replay_before_locking_installation(self):
        args = ["manage_lean.py", "qualify", str(self.workspace), "a" * 40, "b" * 40, "51",
                "--historical-review", str(self.workspace / "review.json")]
        with patch.object(sys, "argv", args), patch.object(manage, "locked_installation") as lock, \
             patch.object(sys, "stderr", new_callable=io.StringIO) as error:
            with self.assertRaises(SystemExit) as stopped:
                manage.main()
        self.assertEqual(stopped.exception.code, 2)
        self.assertIn("unrecognized arguments: --historical-review", error.getvalue())
        lock.assert_not_called()

    def mocks(self, stack, **mocks):
        return {name: stack.enter_context(patch.object(host, name, **options))
                for name, options in mocks.items()}

    def test_rehearsal_requires_the_disposable_server_to_stop_cleanly(self):
        cases = [
            ("clean", None, None),
            ("error", ValueError, "exit status 7"),
            ("panic", ValueError, "panicked"),
            ("stalled", ValueError, "eight seconds"),
            ("startup_failure", RuntimeError, "retained Study failed"),
        ]
        for case, exception, message in cases:
            with self.subTest(case=case), ExitStack() as stack:
                child = self.workspace / "server"
                pidfile = self.workspace / "pid"
                child.write_text(f"""#!{sys.executable}
import os, signal, sys
from pathlib import Path

def stop(signum, frame):
    if {case!r} == "stalled":
        return
    if {case!r} == "panic":
        print("thread 'tempo-prepare-study' (123) panicked at src/main.rs:2:2:", file=sys.stderr)
    print("Tempo stopped cleanly", flush=True)
    sys.exit(7 if {case!r} in ("error", "startup_failure") else 0)

signal.signal(signal.SIGTERM, stop)
Path({str(pidfile)!r}).write_text(str(os.getpid()))
print("Tempo at http://127.0.0.1:1", flush=True)
while True:
    signal.pause()
""")
                child.chmod(0o700)
                study = ({"side_effect": RuntimeError("retained Study failed")} if case == "startup_failure"
                         else {"return_value": self.study_readback})
                self.mocks(stack, rehearsal_backup={}, sqlite_backup={}, enable_wal={}, migrate={},
                           identity={"return_value": self.identity}, compare_database={"return_value": {}},
                           get_json={"side_effect": [host.HEALTH, {"dataset": "retained"}]},
                           observed_study=study)
                if exception:
                    with self.assertRaisesRegex(exception, message):
                        host.rehearse(self.installation, child, 28, self.workspace)
                else:
                    self.assertEqual(host.rehearse(self.installation, child, 28, self.workspace), {})
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(pidfile.read_text()), 0)

    def write_registration_files(self, installation, records):
        installation.agents.mkdir(exist_ok=True)
        for label, data in records.items():
            installation.registration(label).write_bytes(data)

    def cutover_mocks(self, stack):
        if not self.installation.database.exists():
            self.installation.database.touch()
        stack.enter_context(patch.object(manage.Release, "verify"))
        stack.enter_context(patch.object(manage, "use_registrations", self.write_registration_files))
        stack.enter_context(patch.object(manage, "published_planning", return_value=self.publication))
        stack.enter_context(patch.object(manage, "verify_published_candidate"))
        return self.mocks(
            stack, rehearse={"return_value": {"predecessor_rows": 24}},
            registrations={"return_value": self.old_specs},
            registrations_match_live={"return_value": self.running},
            replacement_registrations={"return_value": self.new_specs},
            verify_registered_profile={}, verify_runtime_locks={}, identity={"return_value": self.identity},
            sqlite_backup={}, compare_database={"return_value": {"predecessor_rows": 24}},
            backup_uploads={"return_value": None}, upload_inventory={"return_value": None},
            sealed_stopped_backup={"side_effect": lambda backup: nullcontext((backup, "a" * 64))},
            migrate={}, restore={"side_effect": lambda *_, database_file, **__: database_file}, stop={}, boot={},
            readiness={"return_value": (self.running, {}, self.study_readback)},
        )

    def start_mocks(self, stack, candidate=None):
        self.write_registration_files(self.installation, self.old_specs)
        stack.enter_context(patch.object(manage.Release, "verify"))
        stack.enter_context(patch.object(manage, "published_planning", return_value=self.publication))
        stack.enter_context(patch.object(manage, "read_selection", return_value=(self.previous, candidate)))
        stack.enter_context(patch.dict(os.environ, {}, clear=True))
        self.installation.database.touch()
        return self.mocks(stack, registrations={"return_value": self.old_specs},
                          registrations_match_live={"return_value": self.running},
                          verify_registered_profile={}, identity={"return_value": self.identity},
                          stop={}, boot={}, migrate={},
                          readiness={"return_value": (self.running, {}, self.study_readback)})

    def cutover(self):
        manage.cutover(self.installation, self.receipt, self.previous, self.candidate,
                       self.old_specs, self.identity,
                       (self.installation.receipt.read_bytes(), self.running, self.publication,
                        host.registered_database_file(self.installation)))

    def test_cutover_rejects_byte_identical_receipt_redirect_after_rehearsal(self):
        with ExitStack() as stack:
            mocked = self.cutover_mocks(stack)
            receipt = self.installation.receipt
            contents = receipt.read_bytes()
            outside = self.workspace / "redirected.json"
            outside.write_bytes(contents)

            def redirect(*args):
                receipt.unlink()
                receipt.symlink_to(outside)
                return {"predecessor_rows": 24}

            mocked["rehearse"].side_effect = redirect
            with self.assertRaisesRegex(ValueError, "receipt is missing or redirected"):
                self.cutover()
            mocked["stop"].assert_not_called()
            mocked["sqlite_backup"].assert_not_called()

    def repair_mocks(self, stack, schema=38):
        self.previous = replace(self.previous, schema=schema)
        self.identity.update(schema=schema)
        self.receipt.update(schema=schema)
        host.write_json(self.installation.receipt, self.receipt)
        manifest = self.workspace / "repair.json"
        host.write_json(manifest, {"complete": False})
        mocks = self.start_mocks(stack)
        mocks.update(self.mocks(stack, command={}, verify_runtime_locks={}, sqlite_backup={},
                                compare_database={}, backup_uploads={}))
        workflow = Mock()
        for name in ("stop", "sqlite_backup", "compare_database", "backup_uploads", "command", "boot", "readiness"):
            workflow.attach_mock(mocks[name], name)
        return manifest, mocks, workflow

    def test_explicit_capture_repair_uses_verified_stopped_backup_and_observes_closed_attempt(self):
        with ExitStack() as stack:
            manifest, mocked, workflow = self.repair_mocks(stack, schema=42)
            closed = {**self.identity, "active": None}

            def command(*args, **kwargs):
                if args[-1] == "dry-run":
                    return SimpleNamespace(stdout=json.dumps({"complete": mocked["identity"].return_value == closed}))
                self.assertEqual(args[:4], (self.old / "bin/tempo", "repair-captured-puzzles",
                                            self.installation.database, "apply"))
                self.assertEqual(args[4].read_bytes(), manifest.read_bytes())
                mocked["identity"].return_value = closed
                return SimpleNamespace(returncode=0, stdout='[{"old":"source","corrected":"target"}]', stderr="")

            mocked["command"].side_effect = command
            manage.repair_captured_puzzles(self.installation, manifest)
            self.assertEqual([entry[0] for entry in workflow.mock_calls],
                             ["command", "stop", "sqlite_backup", "compare_database", "backup_uploads",
                              "command", "command", "boot", "readiness"])
            mocked["readiness"].assert_called_once_with(
                self.installation, self.old, self.old_specs, self.previous.hashes, closed,
                private_browser_surface=self.previous.private_browser_surface)
            mocked["migrate"].assert_not_called()
        backup, = (self.installation.state / "backups").iterdir()
        status = json.loads((backup / "repair-status.json").read_bytes())
        self.assertEqual((status["phase"], status["schema"]), ("verified", 42))
        self.assertEqual(json.loads((backup / "repair-reply.json").read_bytes())[0]["corrected"], "target")

    def test_managed_mate_reversal_uses_its_exact_manifest_and_stopped_backup(self):
        with ExitStack() as stack:
            manifest, mocked, workflow = self.repair_mocks(stack, schema=54)
            expected = dict(dataset=self.identity["dataset"], source_schema=50,
                            apply_schema=54, complete=False, entries=[{"incident_attempt": 1903}])
            host.write_json(manifest, expected)

            def command(*args, **kwargs):
                nonlocal applied
                if args[3] == "dry-run-mate-reversal":
                    return SimpleNamespace(stdout=json.dumps({**expected, "complete": applied}))
                self.assertEqual(args[:4], (self.old / "bin/tempo", "repair-captured-puzzles",
                                            self.installation.database, "apply"))
                self.assertEqual(json.loads(args[4].read_bytes()), expected)
                applied = True
                return SimpleNamespace(returncode=0, stdout="[]", stderr="")

            applied = False
            mocked["command"].side_effect = command
            manage.repair_captured_puzzles(self.installation, manifest, mate_reversal=True)
            self.assertEqual([entry[0] for entry in workflow.mock_calls],
                             ["command", "stop", "sqlite_backup", "compare_database", "backup_uploads",
                              "command", "command", "boot", "readiness"])
            manage.repair_captured_puzzles(self.installation, manifest, mate_reversal=True)
            mocked["stop"].assert_called_once()
            mocked["sqlite_backup"].assert_called_once()
        backup, = (self.installation.state / "backups").iterdir()
        self.assertEqual(json.loads((backup / "repair-manifest.json").read_bytes()), expected)
        self.assertEqual(json.loads((backup / "repair-status.json").read_bytes())["phase"], "verified")

    def test_managed_mate_reversal_rejects_other_schema_or_manifest_before_stop(self):
        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack, schema=52)
            with self.assertRaisesRegex(ValueError, "Activate the qualified Capture repair release"):
                manage.repair_captured_puzzles(self.installation, manifest, mate_reversal=True)
            mocked["command"].assert_not_called()
            mocked["stop"].assert_not_called()

        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack, schema=54)
            host.write_json(manifest, {"complete": False, "apply_schema": 53,
                                       "entries": [{"incident_attempt": 1903}]})
            mocked["command"].return_value = SimpleNamespace(
                stdout='{"complete":false,"apply_schema":54,"entries":[{"incident_attempt":1903}]}')
            with self.assertRaisesRegex(ValueError, "Capture repair state changed"):
                manage.repair_captured_puzzles(self.installation, manifest, mate_reversal=True)
            mocked["stop"].assert_not_called()
            mocked["sqlite_backup"].assert_not_called()

    def test_capture_repair_rejects_executable_replaced_during_stopped_backup(self):
        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack)
            binary = self.old / "bin/tempo"
            binary.parent.mkdir(parents=True)
            host.atomic_write(binary, b"reviewed executable", mode=0o700)
            hashes = {"bin/tempo": host.sha256(binary)}

            def verify(release, installation):
                manage.verify_artifact_bytes(installation.release(release.commit), hashes)

            def command(*args, **_):
                self.assertEqual(args[-1], "dry-run", "unchecked Capture apply reached the database")
                return SimpleNamespace(stdout=manifest.read_text())

            mocked["command"].side_effect = command
            mocked["backup_uploads"].side_effect = lambda *_: host.atomic_write(
                binary, b"unchecked executable", mode=0o700)

            with patch.object(manage.Release, "verify", verify):
                with self.assertRaisesRegex(ValueError, "Staged file differs: bin/tempo"):
                    manage.repair_captured_puzzles(self.installation, manifest)
            mocked["stop"].assert_called_once()
            mocked["command"].assert_called_once()
            mocked["boot"].assert_not_called()
        backup, = (self.installation.state / "backups").iterdir()
        self.assertEqual(json.loads((backup / "repair-status.json").read_bytes())["phase"], "stopping")

    def test_completed_capture_repair_rejects_database_clone_during_readiness(self):
        with ExitStack() as stack:
            manifest, mocks, _ = self.repair_mocks(stack)
            mocks["registrations_match_live"].return_value = {}
            mocks["command"].return_value = SimpleNamespace(stdout='{"complete":true}')
            receipt = self.installation.receipt.read_bytes()

            def readiness(*_, **__):
                self.replace_registered_database()
                return self.running, {}, self.study_readback

            mocks["readiness"].side_effect = readiness
            with self.assertRaisesRegex(ValueError, "Registered database file was replaced"):
                manage.repair_captured_puzzles(self.installation, manifest)
            mocks["boot"].assert_called_once()
            mocks["command"].assert_called_once()
            self.assertEqual(self.installation.receipt.read_bytes(), receipt)

    def test_completed_capture_repair_rejects_registration_replaced_during_stop(self):
        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack)
            mocked["registrations_match_live"].return_value = {}
            mocked["boot"].side_effect = AssertionError("unchecked Capture resume reached boot")
            mocked["command"].return_value = SimpleNamespace(stdout='{"complete":true}')
            mocked["stop"].side_effect = lambda *_: host.atomic_write(
                self.installation.registration("old"), b"unchecked registration")
            original_receipt = self.installation.receipt.read_bytes()

            with self.assertRaisesRegex(ValueError, "Lean registrations changed before boot"):
                manage.repair_captured_puzzles(self.installation, manifest)

            mocked["stop"].assert_called_once()
            mocked["boot"].assert_not_called()
            self.assertEqual(self.installation.receipt.read_bytes(), original_receipt)
            self.assertEqual(list((self.installation.state / "backups").iterdir()), [])

    def test_failed_capture_repair_delivery_preserves_possible_commits_and_restarts(self):
        with ExitStack() as stack:
            manifest, mocked, workflow = self.repair_mocks(stack)
            mocked["command"].side_effect = [SimpleNamespace(stdout=manifest.read_text()),
                                                SimpleNamespace(returncode=1, stderr="changed precondition")]
            with self.assertRaisesRegex(ValueError, "changed precondition"):
                manage.repair_captured_puzzles(self.installation, manifest)
            self.assertEqual([entry[0] for entry in workflow.mock_calls][-3:], ["command", "boot", "readiness"])
            mocked["migrate"].assert_not_called()
        backup, = (self.installation.state / "backups").iterdir()
        self.assertEqual(json.loads((backup / "repair-status.json").read_bytes())["phase"], "resumed_after_error")
        self.assertFalse((backup / "repair-reply.json").exists())

    def test_failed_capture_backup_verification_restarts_before_dispatch(self):
        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack)
            mocked["command"].return_value = SimpleNamespace(stdout=manifest.read_text())
            mocked["compare_database"].side_effect = ValueError("Stopped backup differs")
            with self.assertRaisesRegex(ValueError, "Stopped backup differs"):
                manage.repair_captured_puzzles(self.installation, manifest)
            mocked["command"].assert_called_once_with(self.old / "bin/tempo", "repair-captured-puzzles",
                                                       self.installation.database, "dry-run", timeout=10)
            mocked["boot"].assert_called_once_with(self.installation)
        backup, = (self.installation.state / "backups").iterdir()
        self.assertEqual(json.loads((backup / "repair-status.json").read_bytes())["phase"], "resumed_after_error")

    def test_partial_capture_shutdown_recovers_without_dispatch(self):
        with ExitStack() as stack:
            manifest, mocked, workflow = self.repair_mocks(stack)
            mocked["command"].return_value = SimpleNamespace(stdout=manifest.read_text())
            mocked["stop"].side_effect = [ValueError("Partial shutdown"), None]
            with self.assertRaisesRegex(ValueError, "Partial shutdown"):
                manage.repair_captured_puzzles(self.installation, manifest)
            self.assertEqual([entry[0] for entry in workflow.mock_calls],
                             ["command", "stop", "stop", "boot", "readiness"])

    def test_completed_capture_repair_needs_no_shutdown_or_duplicate_backup(self):
        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack)
            receipt = self.installation.receipt.read_bytes()
            mocked["command"].return_value = SimpleNamespace(stdout='{"complete":true}')
            manage.repair_captured_puzzles(self.installation, manifest)
            mocked["stop"].assert_not_called()
            mocked["boot"].assert_not_called()
            mocked["sqlite_backup"].assert_not_called()
            mocked["readiness"].assert_called_once_with(
                self.installation, self.old, self.old_specs, self.previous.hashes, self.identity,
                private_browser_surface=self.previous.private_browser_surface)
        self.assertEqual(self.installation.receipt.read_bytes(), receipt)
        self.assertEqual(list((self.installation.state / "backups").iterdir()), [])

    def test_supported_capture_repair_dry_run_rejects_stale_inputs_and_verifies_replay(self):
        for schema in (39, 40, 41, 42, 43):
            with self.subTest(schema=schema):
                self.check_repair_replay(schema)

    def check_repair_replay(self, schema):
        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack, schema=schema)
            receipt = self.installation.receipt.read_bytes()
            mocked["command"].side_effect = [
                SimpleNamespace(stdout='{"complete":false,"entries":[]}'),
                SimpleNamespace(stdout='{"complete":true}'),
            ]
            with self.assertRaisesRegex(ValueError, "Capture repair state changed"):
                manage.repair_captured_puzzles(self.installation, manifest)
            manage.repair_captured_puzzles(self.installation, manifest)
            dry_run = call(self.old / "bin/tempo", "repair-captured-puzzles",
                           self.installation.database, "dry-run", timeout=10)
            self.assertEqual(mocked["command"].call_args_list, [dry_run, dry_run])
            mocked["stop"].assert_not_called()
            mocked["sqlite_backup"].assert_not_called()
            mocked["readiness"].assert_called_once_with(
                self.installation, self.old, self.old_specs, self.previous.hashes, self.identity,
                private_browser_surface=self.previous.private_browser_surface)
        self.assertEqual(self.installation.receipt.read_bytes(), receipt)
        self.assertEqual(list((self.installation.state / "backups").iterdir()), [])

    def test_complete_capture_receipts_recover_services_stopped_before_boot(self):
        for remaining in ({}, {host.SERVER: self.running[host.SERVER]}):
            with self.subTest(remaining=remaining), ExitStack() as stack:
                manifest, mocked, workflow = self.repair_mocks(stack)
                retained = {**self.identity, "active": None}
                mocked["command"].return_value = SimpleNamespace(stdout='{"complete":true}')
                mocked["registrations_match_live"].return_value = remaining
                mocked["identity"].side_effect = [self.identity, retained]
                mocked["readiness"].return_value = (self.running, {}, {"observed_active_attempt": None})
                manage.repair_captured_puzzles(self.installation, manifest)
                self.assertEqual([entry[0] for entry in workflow.mock_calls],
                                 ["command", "stop", "boot", "readiness"])
                self.assertEqual(mocked["verify_runtime_locks"].call_args_list,
                                 [call(self.installation.database, remaining), call(self.installation.database, {})])
                mocked["readiness"].assert_called_once_with(
                    self.installation, self.old, self.old_specs, self.previous.hashes, retained,
                    private_browser_surface=self.previous.private_browser_surface)
        receipt = json.loads(self.installation.receipt.read_bytes())
        self.assertEqual((receipt["commit"], receipt["schema"]), (self.previous.commit, 38))
        self.assertEqual(receipt.get("study_readback"), {"observed_active_attempt": None})
        self.assertEqual(list((self.installation.state / "backups").iterdir()), [])

    def test_complete_capture_receipts_cannot_override_unregistered_writer(self):
        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack)
            mocked["command"].return_value = SimpleNamespace(stdout='{"complete":true}')
            mocked["registrations_match_live"].return_value = {}
            mocked["verify_runtime_locks"].side_effect = ValueError("Another process owns the writer lock")
            with self.assertRaisesRegex(ValueError, "Another process owns the writer lock"):
                manage.repair_captured_puzzles(self.installation, manifest)
            mocked["stop"].assert_not_called()
            mocked["boot"].assert_not_called()

    def test_stale_capture_manifest_stops_before_managed_shutdown(self):
        with ExitStack() as stack:
            manifest, mocked, _ = self.repair_mocks(stack)
            mocked["command"].return_value = SimpleNamespace(stdout='{"complete":false,"entries":[]}')
            with self.assertRaisesRegex(ValueError, "Capture repair state changed"):
                manage.repair_captured_puzzles(self.installation, manifest)
            mocked["stop"].assert_not_called()
            mocked["sqlite_backup"].assert_not_called()

    def lock_cases(self):
        database = self.installation.database
        for role, path in (
            ("Lean database writer", database.with_suffix(".worker.lock")),
            ("Lean tactic worker", database.with_suffix(".tq") / "worker.lock"),
            ("Lean daily queue worker", database.with_suffix(".dq") / "worker.lock"),
        ):
            path.parent.mkdir(exist_ok=True)
            yield role, path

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

    def replace_registered_database(self, *, symlink=False):
        database = self.installation.database
        archived = database.with_suffix(".original")
        replacement = database.with_suffix(".replacement")
        original = database.stat()
        replacement.write_bytes(database.read_bytes())
        os.replace(database, archived)
        if symlink:
            database.symlink_to(replacement)
        else:
            os.replace(replacement, database)
        self.assertFalse(os.path.samestat(original, database.stat()))
        self.assertEqual(database.read_bytes(), archived.read_bytes())

    def test_managed_restart_rejects_database_clone_during_readiness(self):
        with ExitStack() as stack:
            mocks = self.start_mocks(stack)
            stack.enter_context(patch.object(host, "verify_runtime_locks"))
            receipt = self.installation.receipt.read_bytes()

            def readiness(*_, **__):
                self.replace_registered_database()
                return self.running, {}, self.study_readback

            mocks["readiness"].side_effect = readiness
            with self.assertRaisesRegex(ValueError, "Registered database file was replaced"):
                manage.start(self.installation)
            mocks["boot"].assert_called_once()
            self.assertEqual(self.installation.receipt.read_bytes(), receipt)
            self.assertFalse(self.installation.journal.exists())

    def test_cutover_rejects_database_clone_during_readiness_without_restore(self):
        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)
            receipt = self.installation.receipt.read_bytes()

            def readiness(*_, **__):
                self.replace_registered_database()
                return self.running, {}, self.study_readback

            mocks["readiness"].side_effect = readiness
            with self.assertRaisesRegex(ValueError, "Registered database file was replaced"):
                self.cutover()
            mocks["boot"].assert_called_once()
            mocks["restore"].assert_not_called()
            self.assertEqual(self.installation.receipt.read_bytes(), receipt)
            self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"],
                             "retained_after_possible_acceptance")

    def test_already_running_candidate_rejects_database_clone_during_readiness(self):
        with ExitStack() as stack:
            entry, _, _ = self.recovery_fixture(stack)
            database = self.installation.database
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("UPDATE attempts SET result='accepted' WHERE id=1")
            receipt = self.installation.receipt.read_bytes()
            readiness = host.readiness

            def checked_readiness(*args, **kwargs):
                observed = readiness(*args, **kwargs)
                self.replace_registered_database()
                return observed

            with patch.object(host, "readiness", side_effect=checked_readiness):
                with self.assertRaisesRegex(ValueError, "Retained candidate database file was replaced"):
                    manage.finalize_cutover(self.installation)
            host.boot.assert_not_called()
            host.restore.assert_not_called()
            self.assertEqual(self.installation.receipt.read_bytes(), receipt)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)
            with closing(sqlite3.connect(database)) as db:
                self.assertEqual(db.execute("SELECT result FROM attempts WHERE id=1").fetchone(), ("accepted",))

    def test_predecessor_recovery_rejects_database_clone_during_readiness(self):
        with ExitStack() as stack:
            entry, _, _ = self.recovery_fixture(stack)
            entry.update(phase="stopping", predecessor_dataset="retained")
            database = self.installation.database
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("PRAGMA user_version=28")
                db.execute("UPDATE attempts SET result='accepted' WHERE id=1")
            host.write_json(self.installation.journal, entry)
            receipt = self.installation.receipt.read_bytes()

            def readiness(*_, **__):
                self.replace_registered_database()
                return self.running, {}, self.study_readback

            with (patch.object(host, "stop"),
                  patch.object(host, "boot") as boot,
                  patch.object(manage, "use_registrations", self.write_registration_files),
                  patch.object(host, "readiness", side_effect=readiness)):
                with self.assertRaisesRegex(ValueError, "Registered database file was replaced"):
                    manage.recover_pre_activation(self.installation, entry)
            boot.assert_called_once_with(self.installation)
            host.restore.assert_not_called()
            self.assertEqual(self.installation.receipt.read_bytes(), receipt)
            self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"],
                             "predecessor_may_accept_writes")

    def test_managed_restart_rejects_database_path_swap_during_stop(self):
        for symlink in (False, True):
            with self.subTest(symlink=symlink), ExitStack() as stack:
                mocks = self.start_mocks(stack)
                stack.enter_context(patch.object(host, "verify_runtime_locks"))
                mocks["stop"].side_effect = lambda *_: self.replace_registered_database(symlink=symlink)
                mocks["boot"].side_effect = AssertionError("replacement registered database reached restart boot")
                receipt = self.installation.receipt.read_bytes()
                with self.assertRaisesRegex(ValueError, "Registered database file"):
                    manage.start(self.installation)
                mocks["boot"].assert_not_called()
                self.assertEqual(self.installation.receipt.read_bytes(), receipt)
                self.assertFalse(self.installation.journal.exists())
                self.installation.database.unlink()

    def test_capture_repair_rejects_database_clone_during_stop(self):
        with ExitStack() as stack:
            manifest, mocks, _ = self.repair_mocks(stack)
            mocks["stop"].side_effect = lambda *_: self.replace_registered_database()
            mocks["command"].return_value = SimpleNamespace(stdout=manifest.read_text())
            mocks["sqlite_backup"].side_effect = AssertionError("replacement registered database reached Capture backup")
            with self.assertRaisesRegex(ValueError, "Registered database file"):
                manage.repair_captured_puzzles(self.installation, manifest)
            mocks["sqlite_backup"].assert_not_called()
            mocks["command"].assert_called_once()
            mocks["boot"].assert_not_called()

    def test_cutover_rejects_database_clone_during_stop(self):
        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)
            self.installation.database.touch()
            mocks["stop"].side_effect = lambda *_: self.replace_registered_database()
            mocks["sqlite_backup"].side_effect = AssertionError("replacement registered database reached cutover backup")
            mocks["boot"].side_effect = AssertionError("replacement registered database reached cutover boot")
            with self.assertRaisesRegex(ValueError, "Registered database file"):
                self.cutover()
            mocks["sqlite_backup"].assert_not_called()
            mocks["migrate"].assert_not_called()
            mocks["restore"].assert_not_called()
            mocks["boot"].assert_not_called()

    def test_predecessor_recovery_rejects_database_clone_during_stop(self):
        with ExitStack() as stack:
            entry, backup, _ = self.recovery_fixture(stack)
            entry.update(phase="backup_verified", backup_sha256=host.sha256(backup),
                         retained=host.identity(backup), predecessor_dataset="retained",
                         upgraded_schema=29, uploads=None)
            with closing(sqlite3.connect(self.installation.database)) as db, db:
                db.execute("PRAGMA user_version=28")
            host.write_json(self.installation.journal, entry)
            with patch.object(host, "stop", side_effect=lambda *_: self.replace_registered_database()):
                with self.assertRaisesRegex(ValueError, "Registered database file"):
                    manage.recover_pre_activation(self.installation, entry)
            host.restore.assert_not_called()
            host.boot.assert_not_called()
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)

    def test_managed_restart_rechecks_artifact_and_registration_after_stop(self):
        for change in ("artifact", "registration"):
            with self.subTest(change=change), ExitStack() as stack:
                mocks = self.start_mocks(stack)
                stack.enter_context(patch.object(host, "verify_runtime_locks"))
                mocks["boot"].side_effect = AssertionError("unchecked managed restart reached boot")
                binary = self.old / "bin/tempo"
                binary.parent.mkdir(parents=True, exist_ok=True)
                host.atomic_write(binary, b"reviewed executable", mode=0o700)
                hashes = {"bin/tempo": host.sha256(binary)}
                original_receipt = self.installation.receipt.read_bytes()

                def stop(*_):
                    if change == "artifact":
                        host.atomic_write(binary, b"unchecked executable", mode=0o700)

                def verify(release, installation):
                    manage.verify_artifact_bytes(installation.release(release.commit), hashes)
                    if change == "registration":
                        host.atomic_write(installation.registration("old"), b"unchecked registration")

                mocks["stop"].side_effect = stop
                message = ("Staged file differs: bin/tempo" if change == "artifact"
                           else "Lean registrations changed before boot")
                with patch.object(manage.Release, "verify", verify):
                    with self.assertRaisesRegex(ValueError, message):
                        manage.start(self.installation)
                mocks["stop"].assert_called_once()
                mocks["boot"].assert_not_called()
                self.assertEqual(self.installation.receipt.read_bytes(), original_receipt)

    def test_no_pending_candidate_restarts_in_place_on_each_start(self):
        with ExitStack() as stack:
            mocked = self.start_mocks(stack)
            mocked["identity"].side_effect = [self.identity, {**self.identity, "active": 13}] * 2
            verify_locks = stack.enter_context(patch.object(host, "verify_runtime_locks"))
            manage.start(self.installation)
            manage.start(self.installation)
        self.assertEqual(mocked["stop"].call_count, 2)
        self.assertEqual(mocked["boot"].call_count, 2)
        mocked["migrate"].assert_not_called()
        mocked["readiness"].assert_called_with(
            self.installation, self.old, self.old_specs, self.previous.hashes, {**self.identity, "active": 13},
            private_browser_surface=self.previous.private_browser_surface)
        self.assertEqual(verify_locks.call_count, 4)
        verify_locks.assert_called_with(self.installation.database, self.running)
        self.assertFalse(self.installation.journal.exists())

    def test_managed_restart_and_cutover_preflight_do_not_probe_stockfish(self):
        verify_profile = host.verify_registered_profile
        registrations = host.registrations
        stockfish = self.workspace / "stockfish"
        stockfish.write_text("#!/bin/sh\nexit 42\n")
        stockfish.chmod(0o700)
        origin = "https://study.example"
        self.receipt["private_web"] = {"origin": origin}
        database = str(self.installation.database)
        arguments = {
            host.SERVER: [str(self.old / "bin/tempo"), "serve", database, str(host.PORT)],
            host.TACTICS: ["/usr/bin/nice", "-n", "10", str(self.old / "bin/tempo-tactic-worker"),
                           "watch", database, str(stockfish)],
            host.QUEUE: [str(self.old / "bin/tempo"), "daily-queue-worker",
                         str(self.installation.database.with_suffix(".dq"))],
        }
        self.installation.agents.mkdir()
        self.old_specs = {}
        for label, args in arguments.items():
            spec = {"Label": label, "WorkingDirectory": str(self.old), "ProgramArguments": args,
                    "RunAtLoad": True, "KeepAlive": True}
            if label == host.SERVER:
                spec["EnvironmentVariables"] = {
                    "TEMPO_LEAN_WEB_ORIGIN": origin, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "fixture",
                }
            record = plistlib.dumps(spec)
            self.old_specs[label] = record
            self.installation.registration(label).write_bytes(record)
        launchctl = ("/bin/launchctl", "print-disabled", host.domain())

        def command(*args, **options):
            if args[0] == str(stockfish):
                raise subprocess.TimeoutExpired(args, options.get("timeout"))
            self.assertEqual(args, launchctl)
            return SimpleNamespace(stdout="")

        for candidate in (None, self.candidate):
            with self.subTest(candidate=candidate), ExitStack() as stack:
                host.write_json(self.installation.receipt, self.receipt)
                if candidate is not None:
                    self.cutover_mocks(stack)
                mocked = self.start_mocks(stack, candidate)
                stack.enter_context(patch.object(host, "verify_registered_profile", wraps=verify_profile))
                stack.enter_context(patch.object(host, "registrations", wraps=registrations))
                stack.enter_context(patch.object(host, "verify_runtime_locks"))
                checked = stack.enter_context(patch.object(host, "command", side_effect=command))
                manage.start(self.installation)
                mocked["stop"].assert_called_once()
                mocked["boot"].assert_called_once()
                self.assertEqual(checked.call_args_list, [call(*launchctl)] * (1 if candidate is None else 2))

    def test_foreign_lock_blocks_start_with_registered_process_down(self):
        self.running.clear()
        for role, path in self.lock_cases():
            with path.open("w") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                for candidate in (None, self.candidate):
                    with self.subTest(role=role, candidate=candidate), ExitStack() as stack:
                        mocked = self.start_mocks(stack, candidate)
                        with self.assertRaisesRegex(ValueError, f"Another process owns the {role} lock"):
                            manage.start(self.installation)
                        mocked["stop"].assert_not_called()
                        mocked["boot"].assert_not_called()
                        mocked["identity"].assert_not_called()
        self.assertFalse(self.installation.journal.exists())

    def test_lock_acquired_during_preflight_blocks_ordinary_restart(self):
        self.running.clear()
        for role, path in self.lock_cases():
            with self.subTest(role=role), ExitStack() as stack:
                mocked = self.start_mocks(stack)
                lock = stack.enter_context(path.open("w"))

                def active_database(_):
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    return self.identity

                mocked["identity"].side_effect = active_database
                with self.assertRaisesRegex(ValueError, f"Another process owns the {role} lock"):
                    manage.start(self.installation)
                mocked["stop"].assert_not_called()
        self.assertFalse(self.installation.journal.exists())

    def test_lock_acquired_during_rehearsal_blocks_cutover(self):
        self.running.clear()
        verify_locks = host.verify_runtime_locks
        for role, path in self.lock_cases():
            with self.subTest(role=role), ExitStack() as stack:
                mocked = self.cutover_mocks(stack)
                lock = stack.enter_context(path.open("w"))

                def rehearsal(*_):
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    return {"predecessor_rows": 24}

                mocked["rehearse"].side_effect = rehearsal
                mocked["verify_runtime_locks"].side_effect = verify_locks
                with self.assertRaisesRegex(ValueError, f"Another process owns the {role} lock"):
                    self.cutover()
                mocked["stop"].assert_not_called()
        self.assertFalse(self.installation.journal.exists())
        self.assertEqual(list((self.installation.state / "backups").iterdir()), [])

    def test_running_registered_pid_has_the_exact_locked_inode(self):
        database = self.installation.database
        path = database.with_suffix(".worker.lock")
        server = self.running[host.SERVER]
        with path.open("w") as lock:
            with self.assertRaisesRegex(ValueError, "does not own"):
                host.verify_lock_owner(path, server, "Lean database writer")
            fcntl.flock(lock, fcntl.LOCK_EX)
            inode = path.stat().st_ino
            for reported_inode in (inode, inode + 1):
                listing = f"p{server}\nf11\ni{reported_inode}\nn{path}\n"
                with patch.object(host, "command",
                                  return_value=SimpleNamespace(returncode=0, stdout=listing, stderr="")):
                    if reported_inode == inode:
                        host.verify_lock_owner(path, server, "Lean database writer")
                    else:
                        with self.assertRaisesRegex(ValueError, "does not own"):
                            host.verify_lock_owner(path, server, "Lean database writer")
        host.verify_lock_owner(path, None, "Lean database writer")

    def test_readiness_requires_the_registered_workers_to_own_their_locks(self):
        with (
            patch.object(host, "registrations_match_live", return_value=self.running),
            patch.object(host, "listener_pids", return_value={self.running[host.SERVER]}),
            patch.object(host, "get_json", return_value=host.HEALTH),
            patch.object(host, "wait_for", side_effect=lambda probe, _: probe()),
            patch.object(host, "verify_runtime_locks", side_effect=ValueError("Worker lock changed")) as locks,
        ):
            with self.assertRaisesRegex(ValueError, "Worker lock changed"):
                host.readiness(self.installation, self.old, self.old_specs, self.hashes, self.identity,
                               private_browser_surface=self.previous.private_browser_surface)
            locks.assert_called_once_with(self.installation.database, self.running)

    def test_live_readiness_checks_the_pinned_private_browser_surface(self):
        origin = "https://study.example"
        owner = "fixture-owner"
        records = {host.SERVER: plistlib.dumps({"EnvironmentVariables": {
            "TEMPO_LEAN_WEB_ORIGIN": origin, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": owner,
        }})}
        html = b"private browser entry"
        hashes = {"ui/dist/private.html": hashlib.sha256(html).hexdigest()}
        jobs, settings = "/api/games/jobs", "/api/settings/book-misses"
        backfill = "/api/openings/book-backfill"
        reads = []

        class PrivateBrowserHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                admitted = all(self.headers.get(key) == value for key, value in (
                    ("Host", "study.example"), ("X-Forwarded-Host", "study.example"),
                    ("X-Forwarded-Proto", "https"), ("Tailscale-User-Login", owner),
                ))
                reads.append((self.path, admitted))
                answer = self.server.routes.get((self.path, admitted), 404 if admitted else 403)
                status, body = answer if isinstance(answer, tuple) else (answer, b"{}")
                self.send_response(status)
                self.end_headers()
                self.wfile.write(html if self.path == "/" and status == 200 else body)

        with HTTPServer(("127.0.0.1", 0), PrivateBrowserHandler) as server, ExitStack() as stack:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
            thread.start()
            stack.callback(thread.join)
            stack.callback(server.shutdown)
            stack.enter_context(patch.object(host, "PRIVATE_PORT", server.server_port))
            stack.enter_context(patch.object(host, "wait_for", side_effect=lambda probe, _: probe()))
            self.mocks(stack, registrations_match_live={"return_value": self.running},
                       listener_pids={"return_value": {self.running[host.SERVER]}},
                       get_json={}, verify_runtime_locks={}, identity={"return_value": self.identity},
                       observed_study={"return_value": self.study_readback},
                       command={"side_effect": AssertionError("Optional tactic report was read")})
            legacy = {("/", True): 200}
            shared = {**legacy, (jobs, True): 200, (settings, True): 200}
            unavailable = (503, b'{"code":"view_unavailable","error":"read capacity exhausted"}')
            for surface, answers, error in (
                (self.candidate.private_browser_surface, shared, None),
                (self.candidate.private_browser_surface, {**shared, (jobs, True): unavailable}, None),
                (self.candidate.private_browser_surface, {**shared, (settings, True): unavailable}, None),
                (self.candidate.private_browser_surface, {**shared, (settings, False): unavailable}, "unauthenticated"),
                (self.candidate.private_browser_surface, {**shared, (jobs, True): (503, b'bad')}, "expected 200"),
                (self.candidate.private_browser_surface, {**shared, (jobs, True): 503}, "expected 200"),
                (self.previous.private_browser_surface, {**legacy, (jobs, True): unavailable}, "expected 404"),
                (self.previous.private_browser_surface, legacy, None),
                (self.candidate.private_browser_surface, legacy, "expected 200"),
                (self.previous.private_browser_surface, shared, "expected 404"),
                (self.candidate.private_browser_surface, {**shared, (settings, True): 503}, "expected 200"),
                (self.candidate.private_browser_surface, {**shared, (jobs, False): 200}, "unauthenticated"),
                (self.candidate.private_browser_surface, {**shared, (backfill, True): 200}, "Host-only"),
            ):
                with self.subTest(surface=surface, error=error):
                    reads.clear()
                    server.routes = answers
                    def required_read(route, port=host.PORT):
                        return {
                            "/api/health": host.HEALTH,
                            "/api/context": {"dataset": "retained"},
                        }[route]

                    host.get_json.side_effect = required_read
                    args = (self.installation, self.old, records, hashes, self.identity)
                    if error:
                        with self.assertRaisesRegex(ValueError, error):
                            host.readiness(*args, private_browser_surface=surface)
                    else:
                        _, private, _ = host.readiness(*args, private_browser_surface=surface)
                        self.assertEqual(private["origin"], origin)
                        self.assertEqual(reads, [
                            ("/", True), ("/", False), (backfill, True),
                            (jobs, True), (jobs, False), (settings, True), (settings, False),
                        ])

    def test_recovery_verifies_the_original_published_qualification_scripts(self):
        source, commit, tree = self.reviewed_source()
        with patch.object(manage, "remote_main", return_value=commit), \
             patch.object(manage, "build", side_effect=self.fixture_build), redirect_stdout(io.StringIO()):
            manage.stage(self.installation, source, commit, tree, self.workspace)
        seal = manage.read_stage_seal(self.installation, commit, tree)
        candidate = {**seal, "sqlite_schema": 29, "predecessor": self.previous.commit,
                     "private_browser_surface": host.SHARED_PRIVATE_BROWSER_SURFACE}
        record = {"private_browser_surface": host.SHARED_PRIVATE_BROWSER_SURFACE,
                  "commit": self.previous.commit, "sqlite_schema": 28, "binary_sha256": "predecessor",
                  "assets": {}, "board_audio_assets": {}, "artifact_hashes": {},
                  "private_web": {"listener": "fixture", "html_sha256": "fixture"},
                  "tactic_worker": {"release": self.previous.commit, "binary_sha256": "fixture"},
                  "daily_queue_worker": {"release": self.previous.commit, "binary_sha256": "fixture"}}
        host.write_json(self.installation.receipt, {**record, "schema": 28})
        scripts = source / "scripts"
        scripts.mkdir()
        proof = manage.qualification_identity(candidate)
        for name in manage.QUALIFICATION_SCRIPTS:
            data = (Path(manage.__file__).parent / name).read_bytes()
            if name != "check_lean_release.py":
                data += b"\n# Earlier published qualification source\n"
            (scripts / name).write_bytes(data)
            proof["planning_scripts"][name] = hashlib.sha256(data).hexdigest()
        preservation = {"predecessor_tables": 1, "predecessor_rows": 2}
        log = json.dumps({"commit": commit, "reviewed_tree": tree, "schema": 29,
                          "preservation": preservation}).encode() + b"\n" + manage.QUALIFICATION_MARKER + b"\n"
        candidate["qualification"] = {"identity": proof, "verification": "local", "scope": manage.QUALIFICATION_SCOPE,
                                      "preservation": preservation, "log_sha256": hashlib.sha256(log).hexdigest()}
        release = self.installation.release(commit)
        host.write_json(release / "qualification.json", candidate["qualification"])
        (release / "qualification.log").write_bytes(log)
        manifest = source / "plans/usable-release/current-assembly.json"
        host.write_json(manifest, {"profile": "lean", "installed": record, "candidate": candidate})
        git = ("git", "-C", source)
        host.command(*git, "add", ".")
        host.command(*git, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "-m", "Publish original qualification")
        original = host.command(*git, "rev-parse", "HEAD").stdout.strip()
        host.write_json(manifest, {**json.loads(manifest.read_bytes()), "unrelated": "later published note"})
        (scripts / "manage_lean.py").write_text("# Later managed script")
        host.command(*git, "add", ".")
        host.command(*git, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                     "-c", "commit.gpgsign=false", "commit", "-m", "Publish unrelated Planning metadata")
        revision = host.command(*git, "rev-parse", "HEAD").stdout.strip()
        with patch.object(manage, "MANIFEST", manifest):
            with self.assertRaisesRegex(ValueError, "current gate"):
                manage.verify_qualification(candidate, release)
            result = manage.verify_recovery_qualification((revision, manifest.read_bytes()), manage.Release.candidate(candidate),
                                                          self.installation.receipt, release)
            self.assertEqual(result, original)
            (release / "qualification.log").write_bytes(log + b"changed")
            with self.assertRaisesRegex(ValueError, "Qualification log differs"):
                manage.verify_recovery_qualification((revision, manifest.read_bytes()), manage.Release.candidate(candidate),
                                                     self.installation.receipt, release)

    def recovery_fixture(self, stack, *, verify_release_files=False, candidate_schema=29):
        database = self.study_database(schema=28, active=1)
        directory = self.installation.state / "backups/20261206T133504.384482Z-before-managed-cutover"
        directory.mkdir()
        backup = directory / database.name
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=28")
        host.sqlite_backup(database, backup)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute(f"PRAGMA user_version={candidate_schema}")
            db.execute("UPDATE study SET active=2")

        private = b"private"
        hashes = {"ui/dist/private.html": hashlib.sha256(private).hexdigest(),
                  **{name: hashlib.sha256(b"artifact").hexdigest() for name in self.hashes}}
        hashes["bin/tempo-tactic-worker"] = hashlib.sha256(b"tactic binary").hexdigest()
        predecessor = replace(self.previous, hashes=hashes)
        candidate = replace(self.candidate, hashes=hashes, schema=candidate_schema)
        origin = "https://study.example"
        predecessor_receipt = dict(
            self.receipt, service=host.SERVER, database=str(database), artifact_hashes=hashes,
            binary_sha256=hashes["bin/tempo"], assets=predecessor.entries(),
            private_web={"origin": origin, "listener": "fixture", "html_sha256": hashes["ui/dist/private.html"]},
            preservation={"predecessor_rows": 123}, tactic_worker={
                "release": predecessor.commit, "binary_sha256": hashes["bin/tempo-tactic-worker"],
                "activation_counts": {"unresolved": 123},
            }, daily_queue_worker={"release": predecessor.commit, "binary_sha256": hashes["bin/tempo"]},
        )
        host.write_json(self.installation.receipt, predecessor_receipt)
        host.write_json(directory / "installed.json", predecessor_receipt)
        entry = {"phase": "retained_after_possible_acceptance", "backup": str(backup),
                 "candidate": candidate.commit, "predecessor": predecessor.commit}
        host.write_json(self.installation.journal, entry)
        records = {label: plistlib.dumps({
            "ProgramArguments": ["fixture"] * 7,
            "EnvironmentVariables": {"TEMPO_LEAN_WEB_ORIGIN": origin, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "test"},
        }) for label in host.EXECUTABLES}
        for label, record in records.items():
            (directory / f"{label}.plist").write_bytes(record)
        current = host.replacement_registrations(records, self.new)
        self.write_registration_files(self.installation, current)
        selected = {"commit": candidate.commit, "reviewed_tree": candidate.tree, "artifacts": hashes,
                    "core_version": candidate.core, "inputs": candidate.inputs, "sqlite_schema": candidate.schema,
                    "private_browser_surface": candidate.private_browser_surface}
        installed = {**predecessor_receipt, "sqlite_schema": predecessor.schema,
                     "private_browser_surface": predecessor.private_browser_surface}
        if verify_release_files:
            files = {name: b"artifact" for name in hashes}
            files.update({"ui/dist/private.html": private, "bin/tempo-tactic-worker": b"tactic binary"})
            inputs = {
                "Cargo.lock": b"rust dependencies",
                "ui/package-lock.json": b"ui dependencies",
                f"ui/vendor/tempo-v2-core-components-{candidate.core}.tgz": b"core package",
            }
            selected["inputs"] = {name: hashlib.sha256(data).hexdigest() for name, data in inputs.items()}
            installed["inputs"] = selected["inputs"]
            predecessor = replace(predecessor, inputs=selected["inputs"])
            candidate = replace(candidate, inputs=selected["inputs"])
            for root, tree in ((self.old, predecessor.tree), (self.new, candidate.tree)):
                for name, data in (files | inputs).items():
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                    if name.startswith("bin/"):
                        path.chmod(0o700)
                (root / "staged-source-tree").write_text(tree)
                host.write_json(root / "artifact-hashes.json", hashes)

            def qualify(_publication, release, _receipt, _path):
                release.verify(self.installation)
                return "d" * 40

            stack.enter_context(patch.object(manage, "verify_recovery_qualification", side_effect=qualify))
        else:
            stack.enter_context(patch.object(manage.Release, "verify"))
            stack.enter_context(patch.object(manage, "verify_recovery_qualification", return_value="d" * 40))
        publication = ("a" * 40, json.dumps({"profile": "lean", "installed": installed, "candidate": selected}).encode())
        stack.enter_context(redirect_stdout(io.StringIO()))
        stack.enter_context(patch.object(manage, "published_planning", return_value=publication))
        stack.enter_context(patch.object(manage.Release, "installed", return_value=predecessor))
        stack.enter_context(patch.object(manage, "verify_published_candidate"))
        stack.enter_context(patch.object(manage, "read_stage_seal", return_value=manage.stage_identity(selected)))
        for name in ("stop", "boot", "rehearse", "migrate", "restore", "sqlite_backup", "compare_database", "command"):
            stack.enter_context(patch.object(host, name, side_effect=AssertionError(f"Unexpected recovery call {name}")))

        def get(route, port=host.PORT, headers=None):
            if port == host.PRIVATE_PORT:
                if headers is None:
                    return 403, b""
                return {
                    "/": (200, private), "/api/openings/book-backfill": (404, b""),
                    "/api/games/jobs": (503, b'{"code":"view_unavailable"}'),
                    "/api/settings/book-misses": (503, b'{"code":"view_unavailable"}'),
                }[route]
            if route in ("/", "/assets/app.js", "/assets/app.css"):
                return 200, b"artifact"
            payload = {"/api/health": host.HEALTH, "/api/context": {"dataset": "retained"},
                       "/api/study": {"dataset": "retained", "attempt": 2}}[route]
            return 200, json.dumps(payload).encode()

        self.mocks(stack, registrations={"return_value": current},
                   registrations_match_live={"return_value": self.running},
                   listener_pids={"return_value": {self.running[host.SERVER]}},
                   verify_runtime_locks={}, get={"side_effect": get},
                   wait_for={"side_effect": lambda probe, _: probe()})
        return entry, backup, candidate

    def test_recovery_requires_a_durable_advance_then_finalizes_without_restart(self):
        with ExitStack() as stack:
            entry, backup, candidate = self.recovery_fixture(stack)
            original = self.installation.receipt.read_bytes()
            with self.assertRaisesRegex(ValueError, "advanced it without a durable result"):
                manage.finalize_cutover(self.installation)
            self.assertEqual(self.installation.receipt.read_bytes(), original)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)
            with closing(sqlite3.connect(self.installation.database)) as db, db:
                db.execute("UPDATE attempts SET result='accepted' WHERE id=1")
            manage.finalize_cutover(self.installation)
            result = json.loads(self.installation.receipt.read_bytes())
            self.assertEqual(result["commit"], candidate.commit)
            self.assertEqual(result["previous_database_backup"], str(backup))
            self.assertEqual(result["study_readback"], {"retained_attempt": 1, "observed_active_attempt": 2})
            self.assertEqual(result["cutover_recovery"], {
                "activation_phase": entry["phase"], "qualification_revision": "d" * 40})
            self.assertNotIn("preservation", result)
            self.assertNotIn("activation_counts", result["tactic_worker"])
            candidate.verify_receipt(result)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), {**entry, "phase": "verified"})

    def test_recovery_resumes_stopped_candidate_without_replacing_accepted_writes(self):
        self.assert_resumes_candidate("retained_after_possible_acceptance", {})

    def test_recovery_resumes_when_cutover_exits_before_boot(self):
        self.assert_resumes_candidate("candidate_may_accept_writes", {})

    def test_recovery_resumes_when_cutover_exits_during_boot(self):
        self.assert_resumes_candidate("candidate_may_accept_writes", {host.SERVER: self.running[host.SERVER]})

    def test_recovery_resumes_same_schema_candidate_and_preserves_accepted_writes(self):
        self.assert_resumes_candidate("candidate_may_accept_writes", {}, candidate_schema=28)

    def assert_resumes_candidate(self, phase, running, *, candidate_schema=29):
        with ExitStack() as stack:
            entry, backup, candidate = self.recovery_fixture(stack, candidate_schema=candidate_schema)
            entry.update(phase=phase, backup_sha256=host.sha256(backup), retained=host.identity(backup))
            host.write_json(self.installation.journal, entry)
            database = self.installation.database
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("UPDATE attempts SET result='accepted' WHERE id=1")
            original_database = database.read_bytes()
            original_backup = backup.read_bytes()

            def boot(installation):
                self.assertEqual(installation, self.installation)
                self.assertEqual(database.read_bytes(), original_database)
                self.assertEqual(json.loads(installation.journal.read_bytes()), entry)
                running.update(self.running)

            def wait_for(probe, message):
                observed = probe()
                if not observed:
                    raise RuntimeError(message)
                return observed

            def clone(command, flag, source, destination, *, check):
                self.assertEqual((command, flag, source, check), ("cp", "-c", backup, False))
                self.assertEqual(destination.parent.parent, backup.parent)
                return SimpleNamespace(returncode=1)

            with (patch.object(host, "registrations_match_live", side_effect=lambda *_: dict(running)),
                  patch.object(host, "command", side_effect=clone),
                  patch.object(host, "wait_for", side_effect=wait_for),
                  patch.object(host, "stop") as stop,
                  patch.object(host, "boot", side_effect=boot) as start):
                manage.finalize_cutover(self.installation)
                stop.assert_called_once()
                self.assertEqual(stop.call_args.args[0], self.installation)
                self.assertEqual(stop.call_args.args[2], self.new)
                start.assert_called_once_with(self.installation)

            self.assertEqual(database.read_bytes(), original_database)
            self.assertEqual(backup.read_bytes(), original_backup)
            self.assertEqual(json.loads(self.installation.receipt.read_bytes())["commit"], candidate.commit)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), {**entry, "phase": "verified"})

    def test_candidate_recovery_rejects_registration_replaced_during_artifact_verification(self):
        with ExitStack() as stack:
            entry, backup, candidate = self.recovery_fixture(stack, verify_release_files=True)
            database = self.installation.database
            original = {path: path.read_bytes() for path in (
                database, backup, self.installation.receipt, self.installation.journal)}
            registration = self.installation.registration(host.SERVER)
            verify = manage.Release.verify
            calls = 0

            def replace_registration(release, installation):
                nonlocal calls
                verify(release, installation)
                if release.commit == candidate.commit:
                    calls += 1
                    if calls == 2:
                        host.atomic_write(registration, b"replacement registration")

            with (patch.object(host, "registrations_match_live", return_value={}),
                  patch.object(host, "stop") as shutdown,
                  patch.object(manage.Release, "verify", replace_registration)):
                with self.assertRaisesRegex(ValueError, "Lean registrations changed before boot"):
                    manage.finalize_cutover(self.installation)
                shutdown.assert_called_once()
                host.boot.assert_not_called()

            self.assertEqual(calls, 2)
            self.assertEqual({path: path.read_bytes() for path in original}, original)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)

    def test_predecessor_recovery_rejects_executable_replaced_during_stop(self):
        with ExitStack() as stack:
            entry, backup, _ = self.recovery_fixture(stack, verify_release_files=True)
            database = self.installation.database
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("PRAGMA user_version=28")
                db.execute("UPDATE attempts SET result='accepted' WHERE id=1")
            entry.update(phase="stopping", predecessor_dataset="retained")
            host.write_json(self.installation.journal, entry)
            original = {path: path.read_bytes() for path in (
                database, backup, self.installation.receipt, self.installation.journal)}
            binary = self.old / "bin/tempo"

            def stop(*_):
                self.assertEqual(binary.read_bytes(), b"artifact")
                replacement = binary.with_name("replacement")
                replacement.write_bytes(b"unchecked executable")
                replacement.chmod(0o700)
                replacement.replace(binary)

            with (patch.object(host, "stop", side_effect=stop) as shutdown,
                  patch.object(manage, "use_registrations", self.write_registration_files)):
                with self.assertRaisesRegex(ValueError, "Staged file differs: bin/tempo"):
                    manage.recover_pre_activation(self.installation, entry)
                shutdown.assert_called_once()
                host.boot.assert_not_called()

            self.assertEqual({path: path.read_bytes() for path in original}, original)

    def test_candidate_recovery_rejects_executable_replaced_during_stop(self):
        with ExitStack() as stack:
            entry, backup, _ = self.recovery_fixture(stack, verify_release_files=True)
            database = self.installation.database
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("UPDATE attempts SET result='accepted' WHERE id=1")
            original_database = database.read_bytes()
            original_backup = backup.read_bytes()
            original_receipt = self.installation.receipt.read_bytes()
            binary = self.new / "bin/tempo"

            def stop(*_):
                self.assertEqual(binary.read_bytes(), b"artifact")
                replacement = binary.with_name("replacement")
                replacement.write_bytes(b"unchecked executable")
                replacement.chmod(0o700)
                replacement.replace(binary)

            with (patch.object(host, "registrations_match_live", return_value={}),
                  patch.object(host, "stop", side_effect=stop) as shutdown):
                with self.assertRaisesRegex(ValueError, "Staged file differs: bin/tempo"):
                    manage.finalize_cutover(self.installation)
                shutdown.assert_called_once()
                host.boot.assert_not_called()

            self.assertEqual(database.read_bytes(), original_database)
            self.assertEqual(backup.read_bytes(), original_backup)
            self.assertEqual(self.installation.receipt.read_bytes(), original_receipt)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)

    def test_stopped_candidate_recovery_rejects_an_unexpected_database_before_boot(self):
        with ExitStack() as stack:
            entry, backup, _ = self.recovery_fixture(stack)
            database = self.installation.database
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("PRAGMA user_version=28")
            original_receipt = self.installation.receipt.read_bytes()
            original_database = database.read_bytes()
            original_backup = backup.read_bytes()
            with patch.object(host, "registrations_match_live", return_value={}):
                with self.assertRaisesRegex(ValueError, "Retained candidate database differs"):
                    manage.finalize_cutover(self.installation)
            self.assertEqual(self.installation.receipt.read_bytes(), original_receipt)
            self.assertEqual(database.read_bytes(), original_database)
            self.assertEqual(backup.read_bytes(), original_backup)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)

    def test_recovery_retries_after_receipt_lands_before_the_journal(self):
        with ExitStack() as stack:
            entry, _, candidate = self.recovery_fixture(stack)
            with closing(sqlite3.connect(self.installation.database)) as db, db:
                db.execute("UPDATE attempts SET result='accepted' WHERE id=1")
            write = host.write_json

            def interrupt(path, value):
                if path == self.installation.journal:
                    raise InterruptedError("before journal publication")
                write(path, value)

            with patch.object(host, "write_json", side_effect=interrupt):
                with self.assertRaisesRegex(InterruptedError, "before journal publication"):
                    manage.finalize_cutover(self.installation)
            pending = self.installation.receipt.read_bytes()
            self.assertEqual(json.loads(pending)["commit"], candidate.commit)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)
            manage.finalize_cutover(self.installation)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), {**entry, "phase": "verified"})
            self.assertEqual(self.installation.receipt.read_bytes(), pending)
            with patch.object(host, "write_json") as writes:
                manage.finalize_cutover(self.installation)
                writes.assert_not_called()

    def test_recovery_rechecks_retained_schema_after_stopping_before_boot(self):
        with ExitStack() as stack:
            entry, _, _ = self.recovery_fixture(stack)
            entry["phase"] = "candidate_may_accept_writes"
            host.write_json(self.installation.journal, entry)
            original_receipt = self.installation.receipt.read_bytes()

            def stop(*_):
                with closing(sqlite3.connect(self.installation.database)) as db, db:
                    db.execute("PRAGMA user_version=28")

            with (patch.object(host, "registrations_match_live", return_value={}),
                  patch.object(host, "stop", side_effect=stop)):
                with self.assertRaisesRegex(ValueError, "Retained candidate database changed while stopping"):
                    manage.finalize_cutover(self.installation)
            self.assertEqual(self.installation.receipt.read_bytes(), original_receipt)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)

    def test_recovery_rejects_replacement_database_with_matching_identity(self):
        with ExitStack() as stack:
            entry, _, _ = self.recovery_fixture(stack)
            entry["phase"] = "candidate_may_accept_writes"
            host.write_json(self.installation.journal, entry)
            receipt = self.installation.receipt.read_bytes()
            database = self.installation.database
            identity = host.identity(database)
            original = database.stat()

            def stop(*_):
                replacement = database.with_suffix(".replacement")
                replacement.write_bytes(database.read_bytes())
                os.replace(replacement, database)
                self.assertFalse(os.path.samestat(original, database.stat()))
                self.assertEqual(host.identity(database), identity)

            with (patch.object(host, "registrations_match_live", return_value={}),
                  patch.object(host, "stop", side_effect=stop)):
                with self.assertRaisesRegex(ValueError, "Retained candidate database file was replaced before boot"):
                    manage.finalize_cutover(self.installation)
            self.assertEqual(self.installation.receipt.read_bytes(), receipt)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)

    def test_recovery_refreshes_candidate_receipt_after_restart(self):
        with ExitStack() as stack:
            entry, _, candidate = self.recovery_fixture(stack)
            entry["phase"] = "candidate_may_accept_writes"
            entry["preservation"] = {"predecessor_rows": 24}
            host.write_json(self.installation.journal, entry)
            with closing(sqlite3.connect(self.installation.database)) as db, db:
                db.execute("UPDATE attempts SET result='accepted' WHERE id=1")

            write = host.write_json

            def interrupt(path, value):
                if path == self.installation.journal:
                    raise InterruptedError("before journal publication")
                write(path, value)

            with patch.object(host, "write_json", side_effect=interrupt):
                with self.assertRaisesRegex(InterruptedError, "before journal publication"):
                    manage.finalize_cutover(self.installation)
            before = json.loads(self.installation.receipt.read_bytes())
            self.assertEqual(before["commit"], candidate.commit)
            self.assertEqual(before["verified_pid"], self.running[host.SERVER])
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)

            new_pids = {label: pid + 100 for label, pid in self.running.items()}
            running = {}
            with (patch.object(host, "registrations_match_live", side_effect=lambda *_: dict(running)),
                  patch.object(host, "listener_pids", return_value={new_pids[host.SERVER]}),
                  patch.object(host, "stop"),
                  patch.object(host, "boot", side_effect=lambda _: running.update(new_pids))):
                manage.finalize_cutover(self.installation)

            current = json.loads(self.installation.receipt.read_bytes())
            self.assertEqual(current["verified_pid"], new_pids[host.SERVER])
            self.assertEqual(current["tactic_worker"]["verified_pid"], new_pids[host.TACTICS])
            self.assertEqual(current["daily_queue_worker"]["verified_pid"], new_pids[host.QUEUE])
            for key in ("commit", "previous_commit", "previous_database_backup", "preservation", "cutover_recovery"):
                self.assertEqual(current[key], before[key])
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), {**entry, "phase": "verified"})

    def test_recovery_blocks_changed_required_context(self):
        with ExitStack() as stack:
            entry, _, _ = self.recovery_fixture(stack)
            original = self.installation.receipt.read_bytes()
            with patch.object(host, "get_json", side_effect=[host.HEALTH, {"dataset": "other"}]):
                with self.assertRaisesRegex(ValueError, "application context has a different dataset"):
                    manage.finalize_cutover(self.installation)
            self.assertEqual(self.installation.receipt.read_bytes(), original)
            self.assertEqual(json.loads(self.installation.journal.read_bytes()), entry)

    def test_cutover_marker_error_keeps_forward_fence_only_if_write_landed(self):
        write_json = host.write_json
        for landed in (True, False):
            with self.subTest(landed=landed), ExitStack() as stack:
                host.write_json(self.installation.receipt, self.receipt)
                mocks = self.cutover_mocks(stack)

                def write_marker(path, payload):
                    if path == self.installation.journal and payload.get("phase") == "candidate_may_accept_writes":
                        if landed:
                            write_json(path, payload)
                        raise OSError("activation journal sync failed")
                    write_json(path, payload)

                with patch.object(host, "write_json", side_effect=write_marker):
                    with self.assertRaisesRegex(OSError, "activation journal sync failed"):
                        self.cutover()

                phase = json.loads(self.installation.journal.read_bytes())["phase"]
                if landed:
                    self.assertEqual(phase, "candidate_may_accept_writes")
                    mocks["restore"].assert_not_called()
                    mocks["boot"].assert_not_called()
                    self.assertEqual(json.loads(self.installation.receipt.read_bytes()), self.receipt)
                else:
                    self.assertEqual(phase, "restored")
                    mocks["restore"].assert_called_once()
                    mocks["boot"].assert_called_once_with(self.installation)

    def test_cutover_registration_failure_keeps_preactivation_marker_during_interrupted_restore(self):
        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)

            def redirect_registrations(installation, records):
                self.write_registration_files(installation, records)
                if records == self.new_specs:
                    host.atomic_write(installation.registration("new"), b"unchecked registration")

            stack.enter_context(patch.object(manage, "use_registrations", redirect_registrations))
            mocks["restore"].side_effect = InterruptedError("restore interrupted")
            with self.assertRaisesRegex(InterruptedError, "restore interrupted"):
                self.cutover()
            mocks["boot"].assert_not_called()
            mocks["restore"].assert_called_once()
            self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"], "backup_verified")
            self.assertEqual(json.loads(self.installation.receipt.read_bytes())["commit"], self.previous.commit)

    def test_cutover_rechecks_candidate_after_capture_expectations_before_migration(self):
        binary = self.new / "bin/tempo"
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"reviewed executable")
        binary.chmod(0o700)
        candidate_hashes = {"bin/tempo": host.sha256(binary)}

        def capture(*_):
            replacement = binary.with_name("replacement")
            replacement.write_bytes(b"unchecked executable")
            replacement.chmod(0o700)
            replacement.replace(binary)

        def verify(release, installation):
            if release.commit == self.candidate.commit:
                manage.verify_artifact_bytes(installation.release(release.commit), candidate_hashes)

        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)
            stack.enter_context(patch.object(manage.Release, "verify", verify))
            stack.enter_context(patch.object(host, "capture_expectation", side_effect=capture))
            with self.assertRaisesRegex(ValueError, "Staged file differs: bin/tempo"):
                self.cutover()
            mocks["migrate"].assert_not_called()
            mocks["restore"].assert_not_called()
            mocks["boot"].assert_called_once_with(self.installation)
            self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"], "restored")
            self.assertEqual(json.loads(self.installation.receipt.read_bytes())["commit"], self.previous.commit)

    def test_cutover_rejects_candidate_executable_replaced_during_migration(self):
        binary = self.new / "bin/tempo"
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"reviewed executable")
        binary.chmod(0o700)
        candidate_hashes = {"bin/tempo": host.sha256(binary)}

        def migrate(*_):
            replacement = binary.with_name("replacement")
            replacement.write_bytes(b"unchecked executable")
            replacement.chmod(0o700)
            replacement.replace(binary)

        def verify(release, installation):
            if release.commit == self.candidate.commit:
                manage.verify_artifact_bytes(installation.release(release.commit), candidate_hashes)

        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)
            stack.enter_context(patch.object(manage.Release, "verify", verify))
            mocks["migrate"].side_effect = migrate

            def boot(installation):
                self.assertEqual(installation.registration("old").read_bytes(), self.old_specs["old"])

            mocks["boot"].side_effect = boot
            with self.assertRaisesRegex(ValueError, "Staged file differs: bin/tempo"):
                self.cutover()
            mocks["migrate"].assert_called_once()
            mocks["restore"].assert_called_once()
            mocks["boot"].assert_called_once_with(self.installation)
            self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"], "restored")
            self.assertEqual(json.loads(self.installation.receipt.read_bytes())["commit"], self.previous.commit)

    def test_migration_failure_restores_the_stopped_predecessor(self):
        with ExitStack() as stack:
            mocked = self.cutover_mocks(stack)
            mocked["migrate"].side_effect = OSError("Migration failed")
            with self.assertRaisesRegex(OSError, "Migration failed"):
                self.cutover()
            mocked["restore"].assert_called_once()
            mocked["boot"].assert_called_once()
            mocked["readiness"].assert_called_once_with(
                self.installation, self.old, self.old_specs, self.previous.hashes, self.identity,
                                                        private_browser_surface=self.previous.private_browser_surface)
        self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"], "restored")
        self.assertEqual(json.loads(self.installation.receipt.read_bytes())["commit"], self.previous.commit)

    def test_failed_start_after_possible_acceptance_keeps_migrated_database(self):
        with ExitStack() as stack:
            mocked = self.cutover_mocks(stack)
            mocked["readiness"].side_effect = OSError("New service not ready")
            with self.assertRaisesRegex(OSError, "New service not ready"):
                self.cutover()
            mocked["restore"].assert_not_called()
            mocked["stop"].assert_called_with(self.installation, self.new_specs, self.new)
            mocked["boot"].assert_called_once()
        self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"],
                         "retained_after_possible_acceptance")
        self.assertEqual(json.loads(self.installation.receipt.read_bytes())["commit"], self.previous.commit)

    def test_failed_same_schema_start_retains_candidate_for_forward_recovery(self):
        self.candidate = replace(self.candidate, schema=self.previous.schema)
        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)
            mocks["readiness"].side_effect = OSError("Candidate not ready")
            with self.assertRaisesRegex(OSError, "Candidate not ready"):
                self.cutover()
            mocks["restore"].assert_not_called()
            mocks["stop"].assert_called_with(self.installation, self.new_specs, self.new)
            mocks["boot"].assert_called_once_with(self.installation)
        self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"],
                         "retained_after_possible_acceptance")
        self.assertEqual(json.loads(self.installation.receipt.read_bytes()), self.receipt)

    def test_registered_upgrade_records_only_the_ready_candidate(self):
        with ExitStack() as stack:
            mocked = self.cutover_mocks(stack)
            mocked["identity"].return_value = {**self.identity, "active": 13}
            self.cutover()
            mocked["migrate"].assert_called_once_with(self.new / "bin/tempo", self.installation.database)
            mocked["stop"].assert_called_once_with(self.installation, self.old_specs, self.old)
            mocked["restore"].assert_not_called()
            mocked["readiness"].assert_called_once_with(
                self.installation, self.new, self.new_specs, self.candidate.hashes,
                {**self.identity, "schema": 29, "active": 13},
                private_browser_surface=self.candidate.private_browser_surface)
        record = json.loads(self.installation.receipt.read_bytes())
        self.assertEqual((record["commit"], record["schema"]), (self.candidate.commit, 29))
        self.assertEqual(json.loads(self.installation.journal.read_bytes())["phase"], "verified")

    def test_loaded_private_configuration_must_match_the_saved_registration(self):
        args = [str(self.old / "bin/tempo"), "serve", str(self.installation.database), str(host.PORT)]
        origin = "https://study.example"
        env = {"TEMPO_LEAN_WEB_ORIGIN": origin, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "fixture"}
        state = ("\targuments = {\n\t\t" + "\n\t\t".join(args) + "\n\t}\n"
                 f"\tpath = {self.installation.registration(host.SERVER)}\n"
                 "\tproperties = keepalive | runatload | inferred program\n"
                 f"\tworking directory = {self.old}\n\tenvironment = {{\n"
                 + "".join(f"\t\t{key} => {value}\n" for key, value in env.items())
                 + "\t\tXPC_SERVICE_NAME => fixture\n\t}\n")
        with patch.object(host, "launch_state", return_value=state), patch.object(host, "listener_pids", return_value=set()):
            for saved in (env, {**env, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "different"},
                          {"TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "fixture"}):
                records = {host.SERVER: plistlib.dumps({"ProgramArguments": args, "EnvironmentVariables": saved})}
                if saved == env:
                    self.assertEqual(host.registrations_match_live(self.installation, records, self.old), {})
                else:
                    with self.assertRaisesRegex(ValueError, "Loaded Lean registration differs"):
                        host.registrations_match_live(self.installation, records, self.old)

    def test_registration_boot_properties_and_launchd_override(self):
        database = str(self.installation.database)
        stockfish = self.workspace / "stockfish"
        stockfish.touch(mode=0o700)
        args = {
            host.SERVER: [str(self.old / "bin/tempo"), "serve", database, str(host.PORT)],
            host.TACTICS: ["/usr/bin/nice", "-n", "10", str(self.old / "bin/tempo-tactic-worker"),
                           "watch", database, str(stockfish)],
            host.QUEUE: [str(self.old / "bin/tempo"), "daily-queue-worker",
                         str(self.installation.database.with_suffix(".dq"))],
        }
        self.installation.agents.mkdir()
        for label, arguments in args.items():
            spec = {"Label": label, "WorkingDirectory": str(self.old), "ProgramArguments": arguments,
                    "RunAtLoad": True, "KeepAlive": True}
            self.installation.registration(label).write_bytes(plistlib.dumps(spec))
        with patch.object(host, "command", return_value=SimpleNamespace(stdout="")) as command:
            self.assertEqual(host.registrations(self.installation, self.old).keys(), args.keys())
            stockfish.chmod(0o600)
            with self.assertRaisesRegex(ValueError, "Stockfish executable is unavailable"):
                host.registrations(self.installation, self.old)
            stockfish.chmod(0o700)
            command.return_value.stdout = f'"{host.TACTICS}" => disabled\n'
            with self.assertRaisesRegex(ValueError, "Launchd has disabled"):
                host.registrations(self.installation, self.old)
        path = self.installation.registration(host.SERVER)
        spec = plistlib.loads(path.read_bytes())
        for key, value in (("RunAtLoad", False), ("KeepAlive", False), ("Disabled", True)):
            with self.subTest(key=key):
                path.write_bytes(plistlib.dumps({**spec, key: value}))
                with self.assertRaisesRegex(ValueError, "Lean registration cannot boot"):
                    host.registrations(self.installation, self.old)

    def test_registered_private_profile_matches_receipt(self):
        origin = "https://study.example"
        receipt = {"private_web": {"origin": origin}}
        env = {"TEMPO_LEAN_WEB_ORIGIN": origin, "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "fixture"}
        for saved, error in (
            (env, None),
            ({"TEMPO_LEAN_WEB_ORIGIN": origin}, "private Lean profile"),
            ({**env, "TEMPO_LEAN_WEB_ORIGIN": "https://different.example"}, "private Lean origin"),
        ):
            with self.subTest(error=error):
                records = {host.SERVER: plistlib.dumps({"EnvironmentVariables": saved})}
                if error is None:
                    host.verify_registered_profile(records, receipt)
                else:
                    with self.assertRaisesRegex(ValueError, error):
                        host.verify_registered_profile(records, receipt)

    def test_study_readback_allows_only_a_retained_or_durably_completed_attempt(self):
        with closing(sqlite3.connect(self.installation.database)) as db, db:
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

    def opening_study_tables(self, db):
        db.executescript("""
            CREATE TABLE opening_line_run (
                id INTEGER PRIMARY KEY, day TEXT NOT NULL, segment TEXT NOT NULL CHECK(json_valid(segment)),
                practice INTEGER NOT NULL CHECK(practice IN (0,1)),
                cursor INTEGER NOT NULL DEFAULT 0 CHECK(cursor BETWEEN 0 AND 12),
                revision INTEGER NOT NULL DEFAULT 0,
                phase TEXT NOT NULL DEFAULT 'prompt'
                    CHECK(phase IN ('prompt','accepted','correction','complete','changed','closed')),
                feedback TEXT CHECK(feedback IS NULL OR json_valid(feedback)),
                assessment INTEGER REFERENCES attempts(id),
                role TEXT CHECK(role IN ('scheduled','recall','rehearsal'))
            ) STRICT;
            CREATE TABLE opening_line_current (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                run INTEGER NOT NULL UNIQUE REFERENCES opening_line_run(id)
            ) STRICT;
            CREATE TABLE opening_line_receipt (
                run INTEGER NOT NULL REFERENCES opening_line_run(id), revision INTEGER NOT NULL,
                action TEXT NOT NULL, reply TEXT NOT NULL CHECK(length(CAST(reply AS BLOB)) <= 32768),
                PRIMARY KEY(run,revision)
            ) STRICT;
            PRAGMA user_version=32;
        """)

    def study_database(self, schema=33, active=None):
        database = self.installation.database
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=31;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study (singleton INTEGER PRIMARY KEY, active INTEGER REFERENCES attempts(id));
                CREATE TABLE attempts (id INTEGER PRIMARY KEY, result TEXT);
                INSERT INTO attempts VALUES (1,NULL),(2,NULL);
            """)
            db.execute("INSERT INTO study VALUES (1,?)", (active,))
            if schema >= 32:
                self.opening_study_tables(db)
                db.executescript("""
                    INSERT INTO opening_line_run(id,day,segment,practice,revision,phase)
                        VALUES (1,'2026-11-29','null',0,15,'complete');
                    INSERT INTO opening_line_current VALUES (1,1);
                """)
                if schema == 33:
                    db.execute("PRAGMA user_version=33")
        return database

    def opening_view(self, run=1, revision=15, phase="complete"):
        return {"dataset": "retained", "kind": "opening", "activity_mode": "opening_line", "attempt": run,
                "opening": {"run": run, "revision": revision, "phase": phase}}

    def observe_study(self, expected, view):
        with patch.object(host, "get", return_value=(200, json.dumps(view).encode())) as get:
            observed = host.observed_study(self.installation.database, expected)
            get.assert_called_once_with("/api/study", host.PORT)
            return observed

    def test_completed_opening_line_is_retained_in_the_backup_and_study_readback(self):
        database = self.study_database(schema=32)
        after = self.workspace / "after.sqlite3"
        host.sqlite_backup(database, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("PRAGMA user_version=33")
        opening = {"run": 1, "revision": 15, "phase": "complete"}
        expected = {"schema": 32, "dataset": "retained", "active": None, "opening_line": opening}
        self.assertEqual(host.identity(database), expected)
        self.assertEqual(host.compare_database(database, after, 33)["retained_opening_line"], opening)

        def addressed_reader(path):
            db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, cached_statements=0)

            def authorize(action, table, column, *_):
                forbidden = {("opening_line_run", "segment"), ("opening_line_run", "feedback"),
                             ("opening_line_receipt", "reply")}
                return (sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ and (table, column) in forbidden
                        else sqlite3.SQLITE_OK)

            db.set_authorizer(authorize)
            return db

        with patch.object(host, "read_db", side_effect=addressed_reader):
            self.assertEqual(self.observe_study(expected, self.opening_view()),
                             {"retained_attempt": None, "observed_active_attempt": None,
                              "retained_opening_line": opening, "observed_opening_line": opening})

        with closing(sqlite3.connect(after)) as db, db:
            db.execute("UPDATE opening_line_run SET revision=16 WHERE id=1")
        with self.assertRaisesRegex(ValueError, "changed dataset or active Study identity"):
            host.compare_database(database, after, 33)

    def test_identity_pins_ordinary_and_opening_line_state_in_one_snapshot(self):
        database = self.study_database()
        host.enable_wal(database)
        before = host.identity(database)
        read_db = host.read_db

        def commit_after_ordinary_read(statement):
            if "FROM opening_line_current" in statement:
                with closing(sqlite3.connect(database)) as db, db:
                    db.execute("UPDATE study SET active=1")
                    db.execute("DELETE FROM opening_line_current")
                    db.execute("UPDATE opening_line_run SET revision=16,phase='closed' WHERE id=1")
                    db.execute("INSERT INTO opening_line_receipt VALUES (1,15,'{\"kind\":\"leave\"}','null')")

        def read_during_commit(path):
            db = read_db(path)
            db.set_trace_callback(commit_after_ordinary_read)
            return db

        with patch.object(host, "read_db", side_effect=read_during_commit):
            self.assertEqual(host.identity(database), before)
        self.assertEqual(host.identity(database), {"schema": 33, "dataset": "retained", "active": 1})

    def test_opening_line_namespace_and_ordinary_attempt_are_checked_independently(self):
        database = self.study_database(active=1)
        expected = host.identity(database)
        line = self.opening_view()
        ordinary = {"dataset": "retained", "kind": "tactic", "activity_mode": "single_answer", "attempt": 1}
        for wrong in (ordinary, {**line, "kind": "tactic"}, {**line, "attempt": 2},
                      self.opening_view(run=2), self.opening_view(revision=14), self.opening_view(phase="prompt"),
                      {**line, "opening": {**line["opening"], "run": True}}, None):
            with self.subTest(wrong=wrong):
                self.assertIsNone(self.observe_study(expected, wrong))
        self.assertEqual(self.observe_study(expected, line)["observed_active_attempt"], 1)

        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE study SET active=2")
        with self.assertRaisesRegex(ValueError, "attempt.*without a durable result"):
            self.observe_study(expected, line)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE attempts SET result='accepted' WHERE id=1")
        self.assertEqual(self.observe_study(expected, line)["observed_active_attempt"], 2)

    def test_opening_line_progress_requires_an_exact_receipt_and_increasing_revision(self):
        database = self.study_database()
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE opening_line_run SET phase='accepted' WHERE id=1")
        expected = host.identity(database)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE opening_line_run SET revision=16,phase='prompt' WHERE id=1")
            db.execute("INSERT INTO opening_line_run(id,day,segment,practice) VALUES (2,'2026-11-29','null',0)")
            db.executemany("INSERT INTO opening_line_receipt VALUES (?,?,'{\"kind\":\"advance\"}','null')",
                           [(1, 14), (2, 15)])
        progressed = self.opening_view(revision=16, phase="prompt")
        with self.assertRaisesRegex(ValueError, "opening line.*without a durable command"):
            self.observe_study(expected, progressed)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("INSERT INTO opening_line_receipt VALUES (1,15,'{\"kind\":\"advance\"}','null')")
        observed = self.observe_study(expected, progressed)
        self.assertEqual(observed["retained_opening_line"], expected["opening_line"])
        self.assertEqual(observed["observed_opening_line"], progressed["opening"])

        for revision in (14, 15):
            with self.subTest(revision=revision):
                with closing(sqlite3.connect(database)) as db, db:
                    db.execute("UPDATE opening_line_run SET revision=? WHERE id=1", (revision,))
                with self.assertRaisesRegex(ValueError, "opening line.*without a durable command"):
                    self.observe_study(expected, self.opening_view(revision=revision, phase="prompt"))

    def test_opening_line_close_and_next_require_the_retained_command(self):
        database = self.study_database()
        expected = host.identity(database)
        ordinary = {"dataset": "retained", "kind": "tactic", "activity_mode": "full_line", "attempt": 1}
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE opening_line_run SET revision=16,phase='closed' WHERE id=1")
            db.execute("DELETE FROM opening_line_current WHERE singleton=1")
            db.execute("UPDATE study SET active=1")
        self.assertIsNone(self.observe_study(expected, self.opening_view()))
        with self.assertRaisesRegex(ValueError, "opening line.*without a durable command"):
            self.observe_study(expected, ordinary)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("INSERT INTO opening_line_receipt VALUES (1,15,'{\"kind\":\"leave\"}','null')")
        observed = self.observe_study(expected, ordinary)
        self.assertIsNone(observed["observed_opening_line"])
        self.assertEqual(observed["observed_active_attempt"], 1)

        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE study SET active=NULL")
        self.assertIsNone(self.observe_study(expected, None)["observed_opening_line"])

        with closing(sqlite3.connect(database)) as db, db:
            db.execute("INSERT INTO opening_line_run(id,day,segment,practice) VALUES (2,'2026-11-29','null',0)")
            db.execute("INSERT INTO opening_line_current VALUES (1,2)")
        next_line = self.opening_view(run=2, revision=0, phase="prompt")
        self.assertEqual(self.observe_study(expected, next_line)["observed_opening_line"], next_line["opening"])

    def test_replacing_a_completed_opening_line_requires_the_repeat_command(self):
        database = self.study_database()
        expected = host.identity(database)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE opening_line_run SET revision=17 WHERE id=1")
            db.execute("INSERT INTO opening_line_run(id,day,segment,practice) VALUES (2,'2026-11-29','null',1)")
            db.execute("UPDATE opening_line_current SET run=2")
            db.execute("INSERT INTO opening_line_receipt VALUES (1,15,'{\"kind\":\"advance\"}','null')")
        next_line = self.opening_view(run=2, revision=0, phase="prompt")
        with self.assertRaisesRegex(ValueError, "opening line.*without a durable command"):
            self.observe_study(expected, next_line)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("INSERT INTO opening_line_receipt VALUES (1,16,'{\"kind\":\"repeat\"}','null')")
        self.assertEqual(self.observe_study(expected, next_line)["observed_opening_line"], next_line["opening"])

    def test_pre_opening_schema_migrates_and_retains_the_ordinary_readback_shape(self):
        database = self.study_database(schema=31, active=1)
        after = self.workspace / "after.sqlite3"
        host.sqlite_backup(database, after)
        with closing(sqlite3.connect(after)) as db, db:
            self.opening_study_tables(db)
        expected = {"schema": 31, "dataset": "retained", "active": 1}
        self.assertEqual(host.identity(database), expected)
        self.assertNotIn("retained_opening_line", host.compare_database(database, after, 32))
        self.assertEqual(self.observe_study(expected, {"dataset": "retained", "attempt": 1}),
                         {"retained_attempt": 1, "observed_active_attempt": 1})

    def session_database(self):
        database = self.study_database(schema=31)
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript("""
                PRAGMA user_version=37;
                CREATE TABLE opening_session_run(id INTEGER PRIMARY KEY, state TEXT NOT NULL);
                CREATE TABLE opening_session_current(singleton INTEGER PRIMARY KEY, run INTEGER NOT NULL);
                CREATE TABLE opening_session_receipt(run INTEGER, revision INTEGER, action TEXT, reply TEXT);
                INSERT INTO opening_session_run VALUES(99,'{"revision":0,"phase":"prompt"}');
                INSERT INTO opening_session_current VALUES(1,99);
            """)
        return database

    def test_schema37_identity_and_passive_changed_projection_need_no_old_tables(self):
        database = self.session_database()
        expected = host.identity(database)
        self.assertEqual(expected["opening_line"], {"run": 99, "revision": 0, "phase": "prompt"})
        view = self.opening_view(run=99, revision=0, phase="changed")
        view.update(legal=[])
        view["opening"].update(role=None, feedback=None, assessment=None)
        self.assertEqual(self.observe_study(expected, view)["observed_opening_line"], expected["opening_line"])
        view["opening"]["arrival"] = {"fen": "initial", "moves": ["e2e4"]}
        self.assertIsNone(self.observe_study(expected, view))

    def test_schema37_progress_and_leave_require_its_own_receipts(self):
        database = self.session_database()
        expected = host.identity(database)
        view = self.opening_view(run=99, revision=1, phase="accepted")
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE opening_session_run SET state=?", (json.dumps({"revision": 1, "phase": "accepted"}),))
        with self.assertRaisesRegex(ValueError, "without a durable command"):
            self.observe_study(expected, view)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("INSERT INTO opening_session_receipt VALUES(99,0,'{\"kind\":\"play\",\"movement\":\"e2e4\"}','{}')")
        self.assertEqual(self.observe_study(expected, view)["observed_opening_line"], view["opening"])
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE opening_session_run SET state=?", (json.dumps({"revision": 2, "phase": "closed"}),))
            db.execute("DELETE FROM opening_session_current")
        with self.assertRaisesRegex(ValueError, "without a durable command"):
            self.observe_study(expected, None)
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("INSERT INTO opening_session_receipt VALUES(99,1,'{\"kind\":\"leave\"}','{}')")
        self.assertIsNone(self.observe_study(expected, None)["observed_opening_line"])

    def test_cutover_readiness_uses_verified_post_migration_identity(self):
        self.previous = replace(self.previous, schema=36)
        self.candidate = replace(self.candidate, schema=37)
        self.receipt["schema"] = 36
        host.write_json(self.installation.receipt, self.receipt)
        self.identity.update(schema=36, active=12, opening_line={"run": 99, "revision": 3, "phase": "complete"})
        transformed = {"schema": 37, "dataset": "retained", "active": None}
        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)
            stack.enter_context(patch.object(host, "migration_identity", return_value=transformed))
            self.cutover()
            self.assertEqual(mocks["readiness"].call_args.args[-1], transformed)

    def test_rehearsal_keeps_the_snapshot_file_when_live_games_reclaim_it(self):
        source = self.workspace / "live.sqlite3"
        backup = self.workspace / "copy.sqlite3"
        upload_copy = self.workspace / "copy.uploads"
        staged = source.with_suffix(".uploads")
        staged.mkdir()
        name = "a" * 32
        (staged / name).write_bytes(b"retained provider work")
        with closing(sqlite3.connect(source)) as db, db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE jobs(upload_file TEXT)")
            db.execute("INSERT INTO jobs VALUES (?)", (name,))

        copy_database = host.backup_connection

        def finish_game_then_copy(connection, destination):
            with closing(sqlite3.connect(source)) as db, db:
                db.execute("UPDATE jobs SET upload_file=NULL")
            (staged / name).unlink()
            copy_database(connection, destination)

        with patch.object(host, "backup_connection", side_effect=finish_game_then_copy):
            host.rehearsal_backup(source, backup, upload_copy)
        with closing(host.read_db(backup)) as db:
            self.assertEqual(host.referenced_uploads(db), {name})
        self.assertEqual((upload_copy / name).read_bytes(), b"retained provider work")
        self.assertFalse((staged / name).exists())

    def test_rehearsal_rejects_a_missing_file_in_every_snapshot(self):
        source = self.workspace / "live.sqlite3"
        destination = self.workspace / "copy.sqlite3"
        with closing(sqlite3.connect(source)) as db, db:
            db.execute("CREATE TABLE jobs(upload_file TEXT)")
            db.execute("INSERT INTO jobs VALUES (?)", ("a" * 32,))
        with self.assertRaisesRegex(ValueError, "Could not capture all staged files"):
            host.rehearsal_backup(source, destination, destination.with_suffix(".uploads"))
        self.assertFalse(destination.exists())

    def test_cutover_accepts_only_capture_bindings_derived_from_the_backup(self):
        before = self.workspace / "before.sqlite3"
        after = self.workspace / "after.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=29;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (12);
                CREATE TABLE cards(id TEXT PRIMARY KEY, fen TEXT);
                INSERT INTO cards VALUES ('card','start');
                CREATE TABLE tactics(id TEXT PRIMARY KEY, route TEXT);
                INSERT INTO tactics VALUES ('card','{"moves":["h2h4"]}');
                CREATE TABLE tactic_capture_receipts(card_id TEXT);
                INSERT INTO tactic_capture_receipts VALUES ('card'),('card');
                CREATE TABLE lichess_versions(puzzle TEXT, version TEXT, fen TEXT, moves TEXT);
                INSERT INTO lichess_versions VALUES ('pack','1','other','[]');
                CREATE TABLE lichess_cards(puzzle TEXT, version TEXT, card TEXT);
            """)
        host.sqlite_backup(before, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("PRAGMA user_version=30")
            db.execute("INSERT INTO lichess_cards VALUES ('capture:card','1','card')")
            db.execute("INSERT INTO lichess_versions VALUES ('capture:card','1','start','[\"h2h4\"]')")
        self.assertEqual(host.compare_database(before, after, 30)["retained_study_attempt"], 12)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("UPDATE lichess_versions SET moves='[]' WHERE puzzle='capture:card'")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in lichess_versions"):
            host.compare_database(before, after, 30)

    def test_schema38_comparison_requires_no_implicit_import_or_repair(self):
        for schema in (38, 40, 41):
            with self.subTest(schema=schema), TemporaryDirectory(dir=self.workspace) as directory:
                self.check_no_implicit_capture_repair(Path(directory), schema)

    def check_no_implicit_capture_repair(self, directory, schema):
        before = directory / "before.sqlite3"
        after = directory / "after.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=37;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (12);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT);
                CREATE TABLE tactics(id TEXT PRIMARY KEY,retired INTEGER);
                INSERT INTO tactics VALUES ('captured',0),('generated',1);
            """)
        host.sqlite_backup(before, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute(f"PRAGMA user_version={schema}")
            db.executescript("""
                CREATE TABLE tactic_import_provenance(card_id TEXT,decision_id TEXT,decision TEXT);
                CREATE TABLE captured_tactic_repairs(old_card TEXT,corrected_card TEXT,receipt TEXT);
            """)
        self.assertEqual(host.compare_database(before, after, schema)["retained_study_attempt"], 12)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("INSERT INTO tactic_import_provenance VALUES ('captured','id','{}')")
        with self.assertRaisesRegex(ValueError, "unexpectedly populated tactic_import_provenance"):
            host.compare_database(before, after, schema)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("DELETE FROM tactic_import_provenance")
            db.execute("INSERT INTO captured_tactic_repairs VALUES ('captured','generated','{}')")
        with self.assertRaisesRegex(ValueError, "unexpectedly populated captured_tactic_repairs"):
            host.compare_database(before, after, schema)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("DELETE FROM captured_tactic_repairs")
            db.execute("UPDATE tactics SET retired=1 WHERE id='captured'")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in tactics"):
            host.compare_database(before, after, schema)

    def test_schema39_cutover_and_restore_preserve_each_opening_pause(self):
        for preset, delay in (("normal", 100), ("slow", 500), ("very_slow", 750)):
            with self.subTest(preset=preset), TemporaryDirectory(dir=self.workspace) as directory:
                state = Path(directory)
                installation = host.Installation(state, self.workspace / "agents")
                before = state / "before.sqlite3"
                after = installation.database
                evidence = state / "recovery"
                with closing(sqlite3.connect(before)) as db, db:
                    db.executescript("""
                        PRAGMA application_id=1414352946;
                        PRAGMA user_version=38;
                        CREATE TABLE metadata(dataset TEXT);
                        INSERT INTO metadata VALUES ('retained');
                        CREATE TABLE study(active INTEGER);
                        INSERT INTO study VALUES (12);
                        CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                        CREATE TABLE opening_session_run(id INTEGER,state TEXT);
                        CREATE TABLE opening_playback(
                            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                            speed TEXT NOT NULL CHECK(speed IN ('normal','slow','very_slow'))
                        ) STRICT;
                    """)
                    db.execute("INSERT INTO opening_playback VALUES (1,?)", (preset,))
                host.sqlite_backup(before, after)
                self.assertEqual(host.compare_database(before, after, 38)["predecessor_rows"], 3)
                with closing(sqlite3.connect(after)) as db, db:
                    db.executescript("""
                        PRAGMA user_version=39;
                        DROP TABLE opening_playback;
                        CREATE TABLE opening_playback(
                            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                            delay_ms INTEGER NOT NULL CHECK(delay_ms BETWEEN 100 AND 750 AND delay_ms % 25 = 0)
                        ) STRICT;
                    """)
                    db.execute("INSERT INTO opening_playback VALUES (1,?)", (delay,))

                # A retained installation may upgrade past the original migration.
                for schema in (40, 41):
                    with closing(sqlite3.connect(after)) as db, db:
                        db.execute(f"PRAGMA user_version={schema}")
                    self.assertEqual(host.compare_database(before, after, schema)["predecessor_rows"], 3)
                with closing(sqlite3.connect(after)) as db, db:
                    db.execute("PRAGMA user_version=39")

                report = host.compare_database(before, after, 39)
                self.assertEqual(report, {"predecessor_tables": 5, "predecessor_rows": 3,
                                          "retained_study_attempt": 12})
                self.assertEqual(host.compare_database(before, after, 39), report)
                self.assertEqual(host.compare_database(after, after, 39), report)

                with closing(sqlite3.connect(after)) as db, db:
                    db.execute("UPDATE opening_playback SET delay_ms=300")
                with self.assertRaisesRegex(ValueError, "Retained rows differ in opening_playback"):
                    host.restore(installation, before, evidence, None, 39)
                self.assertFalse(evidence.exists())
                self.assertEqual(host.identity(after)["schema"], 39)

                with closing(sqlite3.connect(after)) as db, db:
                    db.execute("UPDATE opening_playback SET delay_ms=?", (delay,))
                host.restore(installation, before, evidence, None, 39)
                self.assertEqual(host.identity(after)["schema"], 38)
                self.assertEqual(host.compare_database(before, after, 38), report)
                self.assertEqual(host.compare_database(before, evidence / after.name, 39), report)

    def test_schema41_preserves_existing_fine_grained_opening_delay_exactly(self):
        for predecessor in (39, 40):
            with self.subTest(predecessor=predecessor), TemporaryDirectory(dir=self.workspace) as directory:
                before = Path(directory) / "old.sqlite3"
                after = Path(directory) / "upgraded.sqlite3"
                with closing(sqlite3.connect(before)) as db, db:
                    db.execute(f"PRAGMA user_version={predecessor}")
                    db.executescript("""
                        PRAGMA application_id=1414352946;
                        CREATE TABLE metadata(dataset TEXT);
                        INSERT INTO metadata VALUES ('retained');
                        CREATE TABLE study(active INTEGER);
                        INSERT INTO study VALUES (12);
                        CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                        CREATE TABLE opening_session_run(id INTEGER,state TEXT);
                        CREATE TABLE opening_playback(singleton INTEGER PRIMARY KEY, delay_ms INTEGER);
                        INSERT INTO opening_playback VALUES (1,325);
                    """)
                host.sqlite_backup(before, after)
                with closing(sqlite3.connect(after)) as db, db:
                    db.execute("PRAGMA user_version=41")
                self.assertEqual(host.compare_database(before, after, 41)["predecessor_rows"], 3)
                with closing(sqlite3.connect(after)) as db, db:
                    db.execute("UPDATE opening_playback SET delay_ms=300")
                with self.assertRaisesRegex(ValueError, "Retained rows differ in opening_playback"):
                    host.compare_database(before, after, 41)

    def test_schema44_keeps_published_line_membership_and_unindexed_gap_progress(self):
        before = self.workspace / "schema43.sqlite3"
        after = self.workspace / "schema44.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=43;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(singleton INTEGER PRIMARY KEY,active INTEGER);
                INSERT INTO study VALUES (1,NULL);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT);
                CREATE TABLE openings(id TEXT PRIMARY KEY,repertoire_id TEXT,color TEXT,archived INTEGER,
                    name TEXT DEFAULT 'Line',route TEXT DEFAULT '{}',start_at INTEGER DEFAULT 0);
                INSERT INTO openings(id,repertoire_id,color,archived) VALUES
                    ('line','rep','white',0),('sibling','rep','white',0),('archived','rep','white',1);
                CREATE VIEW authored_openings AS SELECT * FROM openings WHERE archived=0;
                CREATE TABLE cards(id TEXT PRIMARY KEY,repertoire_id TEXT,color TEXT,kind TEXT);
                INSERT INTO cards VALUES ('reply','rep','white','opening'),('other','foreign','white','opening');
                CREATE TABLE gap_batch(command TEXT PRIMARY KEY,card INTEGER);
                INSERT INTO gap_batch VALUES ('partial',24);
            """)
        host.sqlite_backup(before, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.executescript("""
                PRAGMA user_version=44;
                CREATE TABLE opening_line_label(line TEXT,revision INTEGER,name TEXT);
                CREATE TABLE opening_reply_line(card TEXT,line TEXT,PRIMARY KEY(card,line));
                INSERT INTO opening_reply_line VALUES ('reply','line'),('reply','sibling');
                ALTER TABLE gap_batch ADD COLUMN indexed INTEGER NOT NULL DEFAULT 0;
            """)
        host.compare_database(before, after, 44)
        cases = [
            ("DROP VIEW authored_openings; CREATE VIEW authored_openings AS SELECT * FROM openings "
             "WHERE archived=0 AND id<>'sibling'; DELETE FROM opening_reply_line WHERE line='sibling'",
             "published line"),
            ("DELETE FROM opening_reply_line WHERE line='sibling'", "published line membership"),
            ("INSERT INTO opening_reply_line VALUES ('reply','archived')", "published line membership"),
            ("UPDATE opening_reply_line SET card='other' WHERE line='line'", "outside the saved line"),
            ("UPDATE opening_reply_line SET card='missing' WHERE line='line'", "outside the saved line"),
            ("INSERT INTO opening_line_label VALUES ('line',1,'New name')", "introduced an opening line label"),
            ("UPDATE gap_batch SET indexed=card", "already indexed"),
            ("UPDATE gap_batch SET card=0", "Retained rows differ in gap_batch"),
        ]
        for mutation, failure in cases:
            with self.subTest(mutation=mutation), TemporaryDirectory(dir=self.workspace) as directory:
                broken = Path(directory) / "broken.sqlite3"
                host.sqlite_backup(after, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.executescript(mutation)
                with self.assertRaisesRegex(ValueError, failure):
                    host.compare_database(before, broken, 44)

    def test_schema46_fills_only_missing_capture_positions(self):
        before = self.workspace / "schema45.sqlite3"
        after = self.workspace / "schema46.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=45;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(singleton INTEGER PRIMARY KEY,active INTEGER);
                INSERT INTO study VALUES (1,NULL);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT);
                CREATE TABLE missed_captures(
                    game_id TEXT, ply INTEGER, position_id TEXT, played_move TEXT,
                    captures TEXT, fen TEXT, detector_version INTEGER,
                    PRIMARY KEY(game_id,ply,detector_version));
                INSERT INTO missed_captures VALUES
                    ('game',0,'position','a2a3','["a2b3"]',NULL,1),
                    ('game',0,'position','a2a3','["a2b3"]','retained fen',2);
            """)
        def migrate(binary, database):
            with closing(sqlite3.connect(database)) as db, db:
                db.executescript("""
                    PRAGMA user_version=46;
                    UPDATE missed_captures SET fen='4k3/8/8/8/8/1p6/P7/4K3 w - - 0 1'
                    WHERE detector_version=1;
                """)

        with patch.object(host, "migrate", side_effect=migrate) as migration:
            capture_fens = host.expected_capture_fens(self.new, before, 46)
            binary, reference = migration.call_args.args
            self.assertEqual(binary, self.new)
            self.assertNotEqual(reference, before)
            self.assertFalse(reference.exists())
            self.assertEqual(host.identity(before)["schema"], 45)
        self.assertEqual(capture_fens, {("game", 0, 1): "4k3/8/8/8/8/1p6/P7/4K3 w - - 0 1"})
        host.sqlite_backup(before, after)
        migrate(self.new, after)
        self.assertEqual(host.compare_database(before, after, 46, capture_fens=capture_fens)["predecessor_rows"], 4)
        for unexpected in (None, {}, {**capture_fens, ("other", 0, 1): next(iter(capture_fens.values()))}):
            with self.assertRaisesRegex(ValueError, "Canonical capture FENs differ"):
                host.compare_database(before, after, 46, capture_fens=unexpected)
        cases = [
            ("UPDATE missed_captures SET fen=NULL WHERE detector_version=1", "Canonical capture FENs differ"),
            ("UPDATE missed_captures SET fen='invalid' WHERE detector_version=1", "Canonical capture FENs differ"),
            ("UPDATE missed_captures SET fen='4k3/8/8/8/8/8/P7/4K3 w - - 0 1' "
             "WHERE detector_version=1", "Canonical capture FENs differ"),
            ("UPDATE missed_captures SET fen='4k3/8/8/8/8/1p6/P7/4K3 w - - 8 3' "
             "WHERE detector_version=1", "Canonical capture FENs differ"),
            ("UPDATE missed_captures SET fen='changed' WHERE detector_version=2", "Retained rows differ"),
            ("UPDATE missed_captures SET played_move='a2a4' WHERE detector_version=1", "Retained rows differ"),
            ("UPDATE missed_captures SET position_id='other' WHERE detector_version=1", "Retained rows differ"),
            ("UPDATE missed_captures SET captures='[]' WHERE detector_version=1", "Retained rows differ"),
            ("UPDATE missed_captures SET detector_version=3 WHERE detector_version=1", "Retained rows differ"),
            ("DELETE FROM missed_captures WHERE detector_version=1", "Retained rows differ"),
            ("INSERT INTO missed_captures SELECT game_id,ply,position_id,played_move,captures,fen,3 "
             "FROM missed_captures WHERE detector_version=1", "Retained rows differ"),
        ]
        for mutation, failure in cases:
            with self.subTest(mutation=mutation), TemporaryDirectory(dir=self.workspace) as directory:
                broken = Path(directory) / "broken.sqlite3"
                host.sqlite_backup(after, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.executescript(mutation)
                with self.assertRaisesRegex(ValueError, failure):
                    host.compare_database(before, broken, 46, capture_fens=capture_fens)
        archived = self.workspace / "schema51.sqlite3"
        sql_archive = """
            CREATE TABLE archived_capture_positions (
                game_id TEXT,ply INTEGER,detector_version INTEGER,fen TEXT,
                PRIMARY KEY(game_id,ply,detector_version)
            );
            INSERT INTO archived_capture_positions VALUES
                ('game',0,1,'4k3/8/8/8/8/1p6/P7/4K3 w - - 0 1');
        """

        def migrate_archive(binary, database):
            with closing(sqlite3.connect(database)) as db, db:
                db.executescript("PRAGMA user_version=51;" + sql_archive)

        for source_schema in (44, 45, 46):
            with self.subTest(predecessor=source_schema), closing(sqlite3.connect(before)) as db:
                db.execute(f"PRAGMA user_version={source_schema}")
                with patch.object(host, "migrate", side_effect=migrate_archive):
                    expected = host.capture_expectation(self.new, before, source_schema, 51)
                self.assertEqual(expected, capture_fens)
        host.sqlite_backup(before, archived)
        migrate_archive(self.new, archived)
        self.assertEqual(host.compare_database(before, archived, 51, capture_fens=capture_fens)["predecessor_rows"], 4)
        for mutation, error in (
            ("DELETE FROM archived_capture_positions", "Archived capture FENs differ"),
            ("UPDATE archived_capture_positions SET fen='off by one ply'", "Archived capture FENs differ"),
            ("INSERT INTO archived_capture_positions VALUES ('game',0,2,'extra')", "Archived capture FENs differ"),
            ("UPDATE missed_captures SET fen='unexpected' WHERE detector_version=1", "Retained rows differ"),
        ):
            with self.subTest(mutation=mutation), TemporaryDirectory(dir=self.workspace) as directory:
                broken = Path(directory) / "broken.sqlite3"
                host.sqlite_backup(archived, broken)
                with closing(sqlite3.connect(broken)) as db, db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, error):
                    host.compare_database(before, broken, 51, capture_fens=capture_fens)

        predecessor50 = self.workspace / "schema50.sqlite3"
        host.sqlite_backup(archived, predecessor50)
        with closing(sqlite3.connect(predecessor50)) as db, db:
            db.execute("PRAGMA user_version=50")
        with patch.object(host, "migrate") as migration:
            self.assertIsNone(host.capture_expectation(self.new, predecessor50, 50, 51))
            migration.assert_not_called()
        self.assertEqual(host.compare_database(predecessor50, archived, 51)["predecessor_rows"], 5)
        with closing(sqlite3.connect(archived)) as db, db:
            db.execute("UPDATE archived_capture_positions SET fen='unexpected'")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in archived_capture_positions"):
            host.compare_database(predecessor50, archived, 51)
        with closing(sqlite3.connect(before)) as db, db:
            db.execute("PRAGMA user_version=46")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in missed_captures"):
            host.compare_database(before, after, 46)

    def test_schema46_cutover_carries_stopped_backup_expectation_into_rollback(self):
        self.previous = replace(self.previous, schema=45)
        self.candidate = replace(self.candidate, schema=46)
        self.identity["schema"] = 45
        capture_fens = {("game", 0, 1): "4k3/8/8/8/8/1p6/P7/4K3 w - - 0 1"}
        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)
            expectation = stack.enter_context(patch.object(host, "expected_capture_fens", return_value=capture_fens))
            verification = ValueError("Canonical capture FENs differ")
            mocks["compare_database"].side_effect = [{"predecessor_rows": 24}, verification]
            with self.assertRaisesRegex(ValueError, "Canonical capture FENs differ"):
                self.cutover()
            backup, = (self.installation.state / "backups").iterdir()
            saved = backup / "tempo.sqlite3"
            expectation.assert_called_once_with(self.new / "bin/tempo", saved, 46)
            self.assertEqual(mocks["compare_database"].call_args,
                             call(saved, self.installation.database, 46, capture_fens=capture_fens, fork_payoffs=None))
            mocks["restore"].assert_called_once_with(self.installation, saved, backup / "failed-migration",
                                                     None, 46, capture_fens=capture_fens, fork_payoffs=None,
                                                     expected_sha256="a" * 64, expected_identity=self.identity,
                                                     database_file=host.registered_database_file(self.installation))
            mocks["boot"].assert_called_once_with(self.installation)

    def test_schema57_cutover_carries_stopped_backup_expectation_into_rollback(self):
        self.previous = replace(self.previous, schema=56)
        self.candidate = replace(self.candidate, schema=57)
        self.identity["schema"] = 56
        witness = host.ForkPayoffExpectation(("fork",), (), {})
        with ExitStack() as stack:
            mocks = self.cutover_mocks(stack)
            expectation = stack.enter_context(
                patch.object(host, "fork_payoff_expectation", return_value=witness))
            verification = ValueError("Retired fork cards differ")
            mocks["compare_database"].side_effect = [{"predecessor_rows": 24}, verification]
            with self.assertRaisesRegex(ValueError, "Retired fork cards differ"):
                self.cutover()
            backup, = (self.installation.state / "backups").iterdir()
            saved = backup / "tempo.sqlite3"
            expectation.assert_called_once_with(self.new / "bin/tempo", saved, 56, 57)
            self.assertEqual(mocks["compare_database"].call_args,
                             call(saved, self.installation.database, 57,
                                  capture_fens=None, fork_payoffs=witness))
            mocks["restore"].assert_called_once_with(self.installation, saved, backup / "failed-migration",
                                                     None, 57, capture_fens=None, fork_payoffs=witness,
                                                     expected_sha256="a" * 64, expected_identity=self.identity,
                                                     database_file=host.registered_database_file(self.installation))
            mocks["boot"].assert_called_once_with(self.installation)

    def test_schema42_cutover_requires_exact_retained_answer_archive(self):
        before = self.workspace / "schema39.sqlite3"
        after = self.workspace / "schema42.sqlite3"
        with closing(sqlite3.connect(before)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=39;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(singleton INTEGER PRIMARY KEY,active INTEGER);
                INSERT INTO study VALUES (1,16);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT);
                CREATE TABLE cards(id TEXT PRIMARY KEY,kind TEXT,played_move TEXT,answers TEXT);
                INSERT INTO cards VALUES ('tactic','tactic','d2d4','["e2e4"]'),
                    ('user','tactic',NULL,'["g1f3"]'),('opening','opening','c2c4','["d2d4"]');
                CREATE TABLE lichess_plays(review INTEGER UNIQUE);
                CREATE TABLE attempts(id INTEGER PRIMARY KEY,card_id TEXT,result TEXT,
                    issued_answers TEXT,assessment_kind TEXT DEFAULT 'review');
                INSERT INTO attempts(id,card_id,result) VALUES (12,'tactic','{"v1":{}}'),
                    (13,'tactic','{"played_in_game":"g1f3"}'),(14,'user','{"v1":{}}'),
                    (15,'opening','{"v1":{}}'),(16,'tactic',NULL),(17,'tactic',NULL);
            """)
        host.sqlite_backup(before, after)
        with closing(sqlite3.connect(after)) as db, db:
            db.executescript("""
                PRAGMA user_version=42;
                CREATE TABLE study_answer_archive(attempt INTEGER PRIMARY KEY,played_in_game TEXT);
                INSERT INTO study_answer_archive VALUES (12,'d2d4');
                UPDATE attempts SET issued_answers='["e2e4"]' WHERE id=16;
            """)
        self.assertEqual(host.compare_database(before, after, 42)["retained_study_attempt"], 16)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("UPDATE attempts SET issued_answers='[1]' WHERE id=17")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in attempts"):
            host.compare_database(before, after, 42)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("UPDATE attempts SET issued_answers=NULL WHERE id=17")
            db.execute("PRAGMA user_version=43")
        self.assertEqual(host.compare_database(before, after, 43)["retained_study_attempt"], 16)
        with closing(sqlite3.connect(after)) as db, db:
            db.execute("UPDATE study_answer_archive SET played_in_game='c2c4'")
        with self.assertRaisesRegex(ValueError, "Retained rows differ in study_answer_archive"):
            host.compare_database(before, after, 43)

    def test_start_resumes_pre_activation_restore_and_preserves_predecessor_writes_after_boot(self):
        installation = self.installation
        database = installation.database
        previous = replace(self.previous, schema=81)
        directory = installation.state / "backups/20261206T092003.123456Z-before-managed-cutover"
        directory.mkdir()
        backup = directory / database.name
        evidence = directory / "failed-migration"
        predecessor = dict(self.receipt, schema=81, service=host.SERVER, database=str(database))
        host.write_json(installation.receipt, predecessor)
        host.write_json(directory / "installed.json", predecessor)
        for label in host.EXECUTABLES:
            (directory / f"{label}.plist").write_bytes(b"previous")
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript("""
                PRAGMA application_id=1414352946;
                PRAGMA user_version=81;
                CREATE TABLE metadata(dataset TEXT);
                INSERT INTO metadata VALUES ('retained');
                CREATE TABLE study(active INTEGER);
                INSERT INTO study VALUES (12);
                CREATE TABLE opening_session_current(singleton INTEGER,run INTEGER);
                CREATE TABLE opening_session_run(id INTEGER,state TEXT,exercise TEXT);
                CREATE TABLE cards(id TEXT,kind TEXT,answer_version INTEGER);
                CREATE TABLE prepared_queue(card_id TEXT,opening_due_at INTEGER);
                CREATE TABLE opening_next_study_day(card TEXT,version INTEGER,due_at INTEGER);
                CREATE TABLE jobs(upload_file TEXT);
                CREATE TABLE accepted(request TEXT);
                INSERT INTO accepted VALUES ('before-cutover');
            """)
        host.sqlite_backup(database, backup)
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript("""
                PRAGMA user_version=83;
                CREATE TABLE game_payload_migration(singleton INTEGER,ready INTEGER);
                INSERT INTO game_payload_migration VALUES (1,0);
            """)
        entry = {"phase": "backup_verified", "backup": str(backup), "backup_sha256": host.sha256(backup),
                 "candidate": self.candidate.commit, "upgraded_schema": 82, "predecessor": previous.commit,
                 "uploads": None, "retained": host.identity(backup), "predecessor_dataset": "retained"}
        host.write_json(installation.journal, entry)
        replace_file = os.replace

        def interrupt_after_archive(source, destination):
            replace_file(source, destination)
            if Path(destination) == evidence / database.name:
                raise InterruptedError("archive finished before promotion")

        def accept_before_readiness(_):
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("INSERT INTO accepted VALUES ('after-predecessor-boot')")
            raise InterruptedError("predecessor accepted a command before readiness")

        with ExitStack() as stack:
            stack.enter_context(patch.object(manage.Release, "installed", return_value=previous))
            stack.enter_context(patch.object(manage.Release, "verify_receipt"))
            stack.enter_context(patch.object(manage.Release, "verify"))
            stack.enter_context(patch.object(manage, "verify_installed_identity"))
            stack.enter_context(patch.object(manage, "use_registrations", self.write_registration_files))
            stack.enter_context(patch.object(manage, "published_planning",
                return_value=("b" * 40, b'{"profile":"lean","installed":{}}')))
            mocks = self.mocks(stack, stop={}, verify_runtime_locks={}, verify_registered_profile={},
                               boot={"side_effect": accept_before_readiness},
                               readiness={"return_value": (self.running, {}, self.study_readback)})
            bad_entry = {**entry, "backup_sha256": "0" * 64}
            host.write_json(installation.journal, bad_entry)
            with self.assertRaisesRegex(ValueError, "backup differs"):
                manage.start(installation)
            self.assertEqual(host.identity(database)["schema"], 83)
            mocks["boot"].assert_not_called()

            host.write_json(installation.journal, entry)
            with patch.object(host.os, "replace", side_effect=interrupt_after_archive):
                with self.assertRaisesRegex(InterruptedError, "archive finished"):
                    manage.start(installation)
            self.assertFalse(database.exists())
            self.assertEqual(host.identity(evidence / database.name)["schema"], 83)
            mocks["boot"].assert_not_called()

            with self.assertRaisesRegex(InterruptedError, "accepted a command"):
                manage.start(installation)
            self.assertEqual(host.identity(database)["schema"], 81)
            self.assertEqual(json.loads(installation.journal.read_bytes())["phase"], "predecessor_may_accept_writes")
            mocks["boot"].side_effect = None
            with patch.object(host, "restore", side_effect=AssertionError("rollback after predecessor boot")):
                manage.start(installation)
            with closing(sqlite3.connect(database)) as db:
                self.assertEqual(db.execute("SELECT request FROM accepted ORDER BY rowid").fetchall(),
                                 [("before-cutover",), ("after-predecessor-boot",)])
            self.assertEqual(json.loads(installation.journal.read_bytes())["phase"], "restored")
            self.assertEqual(host.identity(evidence / database.name)["schema"], 83)

    def test_restore_rejects_live_clone_after_interrupted_archive_before_first_move(self):
        database = self.study_database(schema=28, active=1)
        backup = self.installation.state / "backups/previous.sqlite3"
        evidence = self.installation.state / "backups/recovery"
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=28")
        host.sqlite_backup(database, backup)
        saved = backup.read_bytes()
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=29")
        replace = os.replace

        def interrupt(source, target):
            if Path(source) == database and Path(target) == evidence / database.name:
                raise InterruptedError("before first archive move")
            replace(source, target)

        with patch.object(host.os, "replace", side_effect=interrupt):
            with self.assertRaisesRegex(InterruptedError, "before first archive move"):
                host.restore(self.installation, backup, evidence, None, 29)
        self.assertEqual(json.loads((evidence / "restore.json").read_bytes())["phase"], "archiving")
        self.replace_registered_database()

        with self.assertRaisesRegex(ValueError, "Registered database file differs from restore archive"):
            host.restore(self.installation, backup, evidence, None, 29)
        self.assertFalse((evidence / database.name).exists())
        self.assertEqual(host.identity(database)["schema"], 29)
        self.assertEqual(backup.read_bytes(), saved)

    def test_restore_rejects_unstamped_live_clone_after_interrupted_archive(self):
        database = self.study_database(schema=28, active=1)
        backup = self.installation.state / "backups/previous.sqlite3"
        evidence = self.installation.state / "backups/recovery"
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=28")
        host.sqlite_backup(database, backup)
        saved = backup.read_bytes()
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=29")
        sqlite_backup = host.sqlite_backup

        def interrupt(source, target):
            if target.parent.name.startswith(".restore-copy-"):
                raise InterruptedError("before promotion identity")
            sqlite_backup(source, target)

        with patch.object(host, "sqlite_backup", side_effect=interrupt):
            with self.assertRaisesRegex(InterruptedError, "before promotion identity"):
                host.restore(self.installation, backup, evidence, None, 29)
        self.assertFalse(database.exists())
        state = json.loads((evidence / "restore.json").read_bytes())
        self.assertEqual(state["phase"], "promoting")
        self.assertNotIn("promoted_file", state)
        sqlite_backup(backup, database)

        with self.assertRaisesRegex(ValueError, "Registered database file differs from restore promotion"):
            host.restore(self.installation, backup, evidence, None, 29)
        self.assertEqual(host.identity(evidence / database.name)["schema"], 29)
        self.assertEqual(backup.read_bytes(), saved)
        self.assertEqual(json.loads((evidence / "restore.json").read_bytes()), state)

    def test_restore_rejects_clone_of_promoted_database_on_retry(self):
        database = self.study_database(schema=28, active=1)
        backup = self.installation.state / "backups/previous.sqlite3"
        evidence = self.installation.state / "backups/recovery"
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=28")
        host.sqlite_backup(database, backup)
        saved = backup.read_bytes()
        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=29")
        active_file = host.registered_database_file(self.installation)
        replace = os.replace

        def replace_after_promotion(source, target):
            replace(source, target)
            if Path(target) == database and Path(source).parent.name.startswith(".restore-copy-"):
                replacement = database.with_suffix(".replacement")
                replacement.write_bytes(database.read_bytes())
                replace(replacement, database)

        with patch.object(host.os, "replace", side_effect=replace_after_promotion):
            with self.assertRaisesRegex(ValueError, "Registered database file was replaced"):
                host.restore(self.installation, backup, evidence, None, 29, database_file=active_file)
        self.assertEqual(host.identity(evidence / database.name)["schema"], 29)
        self.assertEqual(host.identity(database)["schema"], 28)
        with self.assertRaisesRegex(ValueError, "Registered database file differs from restore promotion"):
            host.restore(self.installation, backup, evidence, None, 29)
        self.assertEqual(backup.read_bytes(), saved)
        self.assertEqual(json.loads((evidence / "restore.json").read_bytes())["phase"], "promoting")

    def test_restore_waits_for_writer_ownership_and_refuses_newer_accepted_data(self):
        database = self.installation.database
        backup = self.installation.state / "backups/previous.sqlite3"
        evidence = self.installation.state / "backups/recovery"
        with closing(sqlite3.connect(database)) as db, db:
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

        with closing(sqlite3.connect(database)) as db, db:
            db.execute("PRAGMA user_version=29")
            db.execute("UPDATE attempts SET result='accepted' WHERE id=12")
        with self.assertRaisesRegex(ValueError, "Retained rows differ"):
            host.restore(self.installation, backup, evidence, None, 29)
        self.assertFalse(evidence.exists())
        self.assertEqual(host.identity(database)["schema"], 29)

        with closing(sqlite3.connect(database)) as db, db:
            db.execute("UPDATE attempts SET result=NULL WHERE id=12")
        host.restore(self.installation, backup, evidence, None, 29)
        self.assertEqual(host.identity(database)["schema"], 28)
        with closing(sqlite3.connect(database)) as db:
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
