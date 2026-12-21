import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]


class ReleaseTest(unittest.TestCase):
    def build(self, output, *arguments, expect_success=True):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/build_release.py"),
             "--output-dir", str(output), *arguments],
            capture_output=True, text=True, check=False,
        )
        if expect_success:
            self.assertEqual(result.returncode, 0, result.stderr)
            return next(output.glob("*.zip"))
        self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def test_public_archive_is_reproducible_and_allowlisted(self):
        manifest = json.loads((ROOT / "firmware/deployment-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["baseline"]), 40)
        self.assertEqual(sum(item["baseline_bytes"] for item in manifest["baseline"]), 5869392)
        sd_members = {
            f"sd-card/{item['path']}" for item in manifest["baseline"]
            if item["status"] == "included"
        }

        sd_members.update(f"sd-card/{item['path']}" for item in manifest.get("sd_assets", []))

        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            first = self.build(folder / "one")
            second = self.build(folder / "two")
            self.assertEqual(first.read_bytes(), second.read_bytes())
            external_hash = first.with_name(first.name + ".sha256").read_text().split()[0]
            self.assertEqual(hashlib.sha256(first.read_bytes()).hexdigest(), external_hash)

            with ZipFile(first) as archive:
                self.assertIsNone(archive.testzip())
                names = set(archive.namelist())
                self.assertEqual(
                    names,
                    sd_members | set(manifest["support_files"]) | {"SHA256SUMS"},
                )
                for line in archive.read("SHA256SUMS").decode().splitlines():
                    expected, name = line.split("  ", 1)
                    self.assertEqual(hashlib.sha256(archive.read(name)).hexdigest(), expected)
                self.assertIn("sd-card/FastIoT_factoryTest/factory.sh", names)
                self.assertNotIn("sd-card/authorized_keys", names)
                self.assertNotIn("sd-card/FastIoT_factoryTest/www/token.txt", names)
                self.assertFalse(any(name.endswith(".ko") for name in names))

    def test_private_archive_rejects_mismatched_modules(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            modules = folder / "modules"
            modules.mkdir()
            (modules / "sp1405_mipi_30fps.ko").write_bytes(b"wrong module")
            result = self.build(folder / "zip", "--modules", str(modules), expect_success=False)
            self.assertIn("SHA-256 mismatch", result.stderr)
            self.assertFalse((folder / "zip").exists())

    def test_prepare_modules_rejects_mismatched_image(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            image = folder / "wrong.bin"
            image.write_bytes(b"wrong firmware")
            output = folder / "modules"
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/prepare_modules.py"),
                 "--stock-image", str(image), "--output", str(output)],
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("expected SHA-256", result.stderr)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
