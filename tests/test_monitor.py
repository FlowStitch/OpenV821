from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class MonitorTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("pwsh"), "requires PowerShell 7")
    def test_offline_parser_cpu_and_marker_counter(self):
        subprocess.run(["pwsh", "-NoProfile", "-File", ROOT / "tests/monitor-fixture.ps1"],
                       cwd=ROOT, check=True, capture_output=True, timeout=30)

    def test_jpeg_validation_distinguishes_marker_pairs_from_images(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("optional Pillow dependency")
        sys.path.insert(0, str(ROOT / "scripts"))
        from validate_monitor_jpegs import validate
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            Image.new("RGB", (640, 360)).save(folder / "frame-1.jpg")
            (folder / "frame-2.jpg").write_bytes(b"\xff\xd8invalid\xff\xd9")
            Image.new("RGB", (8, 8)).save(folder / "frame-3.jpg")
            self.assertEqual(validate(folder), {"decoded": 1, "failed": ["frame-2.jpg", "frame-3.jpg"]})
