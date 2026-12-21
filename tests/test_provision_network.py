import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "posix" and shutil.which("sh"), "POSIX shell required")
class ProvisionNetworkTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.log = self.directory / "calls"
        self.backend = self.directory / "backend"
        self.backend.write_text(
            '#!/bin/sh\nprintf "%s\\n" "$1" >> "$CALLS"\n'
            'test "$1" != "$FAIL_AT"\n', encoding="ascii",
        )
        self.backend.chmod(0o700)
        self.files = []
        for name, value in (
            ("ap", b"OpenV821-setup"), ("setup-key", b"unique-fixture-secret"),
            ("sta", b"fixture network"), ("sta-key", b"test-passphrase"),
        ):
            path = self.directory / name
            path.write_bytes(value + b"\n")
            self.files.append(path)

    def invoke(self, operation, *arguments, fail=""):
        result = subprocess.run(
            ["sh", ROOT / "scripts/provision-network.sh", self.backend, operation,
             *self.files[:2], *map(str, arguments)],
            env=os.environ | {"CALLS": str(self.log), "FAIL_AT": fail},
            capture_output=True, text=True, check=False,
        )
        return result, self.log.read_text().splitlines() if self.log.exists() else []

    def test_setup_requires_isolation_and_starts_dhcp(self):
        result, calls = self.invoke("setup")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "setup-ready"))
        self.assertEqual(calls, ["isolate", "ap-start", "dhcp-start", "assert-isolated"])

    def test_transition_terminal_status(self):
        result, calls = self.invoke("station", *self.files[2:], 15)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "station-ready"))
        self.assertEqual(calls, ["dhcp-stop", "ap-stop", "station-start", "station-wait",
                                 "assert-isolated"])

    def test_failed_station_returns_to_setup(self):
        result, calls = self.invoke("station", *self.files[2:], 15, fail="station-wait")
        self.assertEqual((result.returncode, result.stdout.strip()),
                         (3, "station-failed-recovery-ready"))
        self.assertEqual(calls[-5:], ["station-stop", "isolate", "ap-start", "dhcp-start",
                                      "assert-isolated"])
        self.assertNotIn("test-passphrase", result.stdout + result.stderr)

    def test_partial_setup_is_torn_down(self):
        result, calls = self.invoke("setup", fail="assert-isolated")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls[-2:], ["dhcp-stop", "ap-stop"])

    def test_rejects_blank_key_multiple_lines_and_invalid_timeout_before_backend(self):
        result, calls = self.invoke("station", *self.files[2:], 91)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])
        self.files[1].write_bytes(b"test-fixture-first\ntest-fixture-second\n")
        result, calls = self.invoke("setup")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])
