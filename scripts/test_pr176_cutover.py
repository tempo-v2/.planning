from contextlib import nullcontext
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import pr176_cutover as cut


class StageTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve()
        self.runner = cut.Cutover(self.workspace)
        self.runner.work.mkdir(parents=True)
        self.runner.release = self.workspace / "release"
        python = self.runner.release / "tools/python/.venv/bin/python3"
        python.parent.mkdir(parents=True)
        python.touch()
        self.candidate = {"commit": cut.COMMIT, "predecessor": "old", "artifacts": {"bin/tempo": "hash"}}
        self.expected = {"schema": 36, "dataset": "retained", "active": 7}
        self.receipt = {"commit": "old", "schema": 36}
        self.old = SimpleNamespace(schema=36, commit="old", hashes={"bin/tempo": "oldhash"}, verify=Mock())
        self.runner.modules = Mock()
        self.runner.candidate = Mock(return_value=self.candidate)
        self.runner.current = Mock(return_value=(self.receipt, self.expected))
        self.runner.publication = Mock(return_value=("planning-head", {"installed": {}}))
        self.runner.save = Mock()
        self.runner.check = SimpleNamespace(verify_installed_identity=Mock())
        self.runner.installation = SimpleNamespace(database=self.workspace / "live.sqlite3",
                                                   receipt=self.workspace / "installed.json",
                                                   release=lambda commit: self.workspace / commit)
        self.events = []
        self.runner.host = SimpleNamespace(
            PRIVATE_PORT=41824, registrations=Mock(return_value={}),
            readiness=Mock(side_effect=lambda *args: self.events.append("readiness") or (1, 2, 3, 4)),
            stop=Mock(side_effect=lambda *args: self.events.append("stop")),
            boot=Mock(side_effect=lambda *args: self.events.append("boot")),
            identity=Mock(return_value=self.expected.copy()), listener_pids=Mock(return_value=set()),
            write_json=Mock(), wait_for=lambda probe, *args, **kwargs: probe(),
        )
        self.runner.manage = SimpleNamespace(
            locked_installation=lambda installation: nullcontext(),
            Release=SimpleNamespace(installed=Mock(return_value=self.old)),
            live_receipt=Mock(return_value=self.receipt), start=Mock(),
        )
        fingerprint = cut.digest(self.candidate)
        self.runner.progress = {"candidate": self.candidate, "rehearse": fingerprint,
                                "qualify": fingerprint, "publish": fingerprint}

    def test_qualification_failure_restores_old_service_without_marking_success(self):
        self.runner.progress.pop("qualify")
        failure = subprocess.CalledProcessError(1, ["node", "fixture"])
        with patch.object(cut, "run", side_effect=failure):
            with self.assertRaises(subprocess.CalledProcessError):
                self.runner.qualify()
        self.assertEqual(self.events, ["readiness", "stop", "stop", "boot", "readiness"])
        self.assertNotIn("qualify", self.runner.progress)
        self.assertEqual(self.runner.host.readiness.call_args.args[-1], self.expected)

    def test_partial_stop_failure_still_restores_previous_registration(self):
        self.runner.progress.pop("qualify")
        self.runner.host.stop.side_effect = [RuntimeError("last job failed to stop"), None]
        with patch.object(cut, "run") as run:
            with self.assertRaisesRegex(RuntimeError, "last job"):
                self.runner.qualify()
        run.assert_not_called()
        self.runner.host.boot.assert_called_once()
        self.assertNotIn("qualify", self.runner.progress)

    def test_changed_live_schema_never_boots_the_predecessor(self):
        self.runner.progress.pop("qualify")
        self.runner.host.identity.side_effect = [self.expected, {**self.expected, "schema": 37}]
        with patch.object(cut, "run"):
            with self.assertRaisesRegex(ValueError, "Live schema"):
                self.runner.qualify()
        self.runner.host.boot.assert_not_called()
        self.assertNotIn("qualify", self.runner.progress)

    def test_changed_dataset_during_stop_never_becomes_the_restoration_baseline(self):
        self.runner.progress.pop("qualify")
        self.runner.host.identity.return_value = {**self.expected, "dataset": "different"}
        with patch.object(cut, "run") as run:
            with self.assertRaisesRegex(ValueError, "Live schema or dataset"):
                self.runner.qualify()
        run.assert_not_called()
        self.runner.host.boot.assert_not_called()
        self.assertNotIn("qualify", self.runner.progress)

    def test_fixture_commands_are_owned_and_use_exact_staged_binary_and_python(self):
        with patch.dict(os.environ, {"TEMPO_LEAN_WEB_ORIGIN": "live", "TEMPO_LEAN_WEB_TAILSCALE_LOGIN": "owner"}):
            with patch.object(cut, "run") as run:
                self.runner.qualify()
        self.assertEqual(run.call_count, 5)
        for call in run.call_args_list:
            self.assertTrue(call.kwargs["owned"])
            self.assertEqual(call.kwargs["cwd"], self.runner.release)
            self.assertNotIn("TEMPO_LEAN_WEB_ORIGIN", call.kwargs["env"])
            self.assertNotIn("TEMPO_LEAN_WEB_TAILSCALE_LOGIN", call.kwargs["env"])
        self.assertEqual(run.call_args_list[0].args[-1], self.runner.release / "bin/tempo")
        self.assertEqual(run.call_args_list[-1].args[0], self.runner.release / "tools/python/.venv/bin/python3")

    def test_install_keeps_canonical_recovery_in_the_same_process(self):
        self.runner.publication.return_value = ("planning-head", {"candidate": self.candidate})
        self.runner.verify = Mock()
        with patch.object(cut, "run") as subprocess_run:
            self.runner.install()
        subprocess_run.assert_not_called()
        self.runner.manage.start.assert_called_once_with(self.runner.installation)
        self.runner.verify.assert_called_once()

    def test_install_requires_exact_qualification_and_published_pins(self):
        self.runner.progress["qualify"] = "previous-build"
        with self.assertRaisesRegex(ValueError, "Run qualify"):
            self.runner.install()
        self.runner.manage.start.assert_not_called()
        self.runner.progress["qualify"] = cut.digest(self.candidate)
        self.runner.publication.return_value = ("planning-head", {"candidate": {"commit": "other"}})
        with self.assertRaisesRegex(ValueError, "Published candidate changed"):
            self.runner.install()
        self.runner.manage.start.assert_not_called()

    def test_publish_retry_recognizes_merged_main_before_old_branch_head(self):
        self.runner.progress["publication"] = {"head": "old-pr-head", "branch": "install/old"}
        self.runner.publication.return_value = ("merged-head", {"candidate": self.candidate})
        with patch.object(cut, "clean"), patch.object(cut, "run") as run:
            with patch.object(cut, "checkout") as checkout:
                with patch.object(cut, "git", return_value=json.dumps({"candidate": self.candidate})):
                    self.runner.publish()
        checkout.assert_called_once_with(self.runner.planning, cut.PLANNING)
        self.assertFalse(any("push" in call.args or "merge" in call.args for call in run.call_args_list))
        self.assertEqual(self.runner.progress["publish"], cut.digest(self.candidate))


class FixtureProcessTest(unittest.TestCase):
    def test_timeout_kills_owned_fixture_server_descendants(self):
        with TemporaryDirectory() as directory:
            pid_path = Path(directory) / "pid"
            code = (
                "import subprocess,sys,time; from pathlib import Path; "
                "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
                "Path(sys.argv[1]).write_text(str(child.pid)); time.sleep(60)"
            )
            with self.assertRaises(subprocess.TimeoutExpired):
                cut.run(sys.executable, "-c", code, pid_path, owned=True, timeout=0.5)
            pid = int(pid_path.read_text())
            # A reparented zombie may await the platform reaper; it cannot hold
            # the listener or keep running. ps is available on macOS and Linux.
            for _ in range(30):
                result = subprocess.run(["ps", "-p", str(pid), "-o", "stat="], capture_output=True, text=True)
                if result.returncode or result.stdout.strip().startswith("Z"):
                    break
                time.sleep(0.05)
            else:
                os.kill(pid, signal.SIGKILL)
                self.fail("The fixture server survived qualification timeout")


if __name__ == "__main__":
    unittest.main()
