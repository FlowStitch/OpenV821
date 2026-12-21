import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "src/install/physical-sd/native-prepare.sh"


@unittest.skipUnless(shutil.which("sh") and shutil.which("sha256sum"), "POSIX bootstrap fixture")
class NativeStartupTest(unittest.TestCase):
    def run_gate(self, *, target="v821-q302s1am/generic Generic", wrong_stock=False, wrong_output=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            boot = root / "media/openv821-bootstrap"
            pair = root / "media/openv821-modules"
            stock = root / "system/ko"
            tree = root / "proc/device-tree"
            commands = root / "bin"
            for path in (boot / "bin", pair, stock, tree, root / "etc", commands):
                path.mkdir(parents=True)
            (tree / "model").write_bytes(b"sun300iw1p1\0")
            (tree / "compatible").write_bytes(b"allwinner,v821\0riscv,sun300iw1p1\0")
            (root / "etc/openwrt_release").write_text(f"DISTRIB_TARGET='{target}'\n")
            (stock / "sp1405_mipi.ko").write_bytes(b"wrong" if wrong_stock else b"sensor input")
            (stock / "vin_v4l2.ko").write_bytes(b"isp input")
            (pair / "sp1405_mipi_30fps.ko").write_bytes(b"wrong" if wrong_output else b"sensor output")
            (pair / "vin_v4l2-wb.ko").write_bytes(b"isp output")
            for path, body in {
                commands / "uname": 'case "$1" in -m) echo riscv32;; -r) echo 5.4.220;; esac',
                commands / "sync": "exit 0",
                boot / "bin/busybox": 'exec "$@"',
                boot / "v821-prepare-modules": 'echo \'{"state":"prepared"}\'',
            }.items():
                path.write_text("#!/bin/sh\n" + body + "\n")
                path.chmod(0o755)
            script = TEMPLATE.read_text()
            for path in ("/media", "/system", "/proc", "/etc"):
                script = script.replace(path, str(root) + path)
            literals = {"ARCH":"riscv32", "KERNEL":"5.4.220", "SOC":"sun300iw1p1",
                        "TARGET":"v821-q302s1am/generic", "PROFILE":"fixture"}
            for key, value in {"STOCK_SENSOR":b"sensor input", "STOCK_ISP":b"isp input",
                               "PATCHED_SENSOR":b"sensor output", "PATCHED_ISP":b"isp output"}.items():
                literals[key] = hashlib.sha256(value).hexdigest()
            for key, value in literals.items():
                script = script.replace(f"@{key}@", value)
            return subprocess.run(["sh", "-s"], input=script, text=True, capture_output=True, timeout=5,
                                  env=os.environ | {"PATH": str(commands) + ":" + os.environ["PATH"]})

    def test_native_gate_checks_stock_and_outputs(self):
        success = self.run_gate()
        self.assertEqual(success.returncode, 0, success.stderr)
        self.assertIn("gate=verified phase=allow_module_load", success.stdout)
        wrong_output = self.run_gate(wrong_output=True)
        self.assertNotEqual(wrong_output.returncode, 0)
        self.assertIn('"state":"prepared"', wrong_output.stdout)
        self.assertNotIn("gate=verified", wrong_output.stdout)

    def test_native_gate_refuses_other_firmware_or_stock_before_invocation(self):
        for options, reason in (({"target":"other"}, "firmware_target"),
                                ({"wrong_stock":True}, "hash_mismatch")):
            result = self.run_gate(**options)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reason, result.stderr)
            self.assertNotIn('"state":"prepared"', result.stdout)
