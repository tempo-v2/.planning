import os
from contextlib import ExitStack
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import lean_installation as host


class RehearsalShutdownTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        self.identity = {"schema": 28, "dataset": "retained", "active": 12}
        self.installation = host.Installation(self.workspace / "state", self.workspace / "agents")
        self.study_readback = {"retained_attempt": 12, "observed_active_attempt": 12}

    def test_rehearsal_requires_the_disposable_server_to_stop_cleanly(self):
        cases = [
            ("ordinary_stderr", None, None),
            ("no_ack", ValueError, "without acknowledging a clean stop"),
            ("no_readiness", RuntimeError, "did not verify health and retained Study"),
            ("no_retained_study", RuntimeError, "did not verify health and retained Study"),
            ("early_exit", RuntimeError, "exited before readiness .*exit status 0"),
        ]
        for case, exception, message in cases:
            with self.subTest(case=case), ExitStack() as stack:
                child = self.workspace / "server"
                pidfile = self.workspace / "pid"
                child.write_text(f"""#!{sys.executable}
import os, signal, sys
from pathlib import Path

def stop(signum, frame):
    if {case!r} == "ordinary_stderr":
        print("a rejected input contained panicked at", file=sys.stderr)
    if {case!r} != "no_ack":
        print("Tempo stopped cleanly", flush=True)
    sys.exit(0)

signal.signal(signal.SIGTERM, stop)
Path({str(pidfile)!r}).write_text(str(os.getpid()))
if {case!r} == "early_exit":
    sys.exit(0)
print("Tempo at http://127.0.0.1:1", flush=True)
while True:
    signal.pause()
""")
                child.chmod(0o700)
                def api(route, _):
                    if route == "/api/health":
                        return None if case == "no_readiness" else host.HEALTH
                    self.assertEqual(route, "/api/study/counts")
                    return {"preparing": False}

                study = None if case == "no_retained_study" else self.study_readback
                wait_for = host.wait_for
                mocks = dict(rehearsal_backup={}, sqlite_backup={}, enable_wal={}, migrate={},
                           identity={"return_value": self.identity}, compare_database={"return_value": {}},
                           wait_for={"side_effect": lambda probe, message, seconds: wait_for(probe, message, .8)},
                           get_json={"side_effect": api}, observed_study={"return_value": study})
                for name, options in mocks.items():
                    stack.enter_context(patch.object(host, name, **options))
                if exception:
                    with self.assertRaisesRegex(exception, message):
                        host.rehearse(self.installation, child, 28, self.workspace)
                else:
                    self.assertEqual(host.rehearse(self.installation, child, 28, self.workspace), {})
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(pidfile.read_text()), 0)

