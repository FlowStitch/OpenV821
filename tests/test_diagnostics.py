import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_diagnostics as dc


class DiagnosticTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.stock = self.root / "stock"
        self.out = self.root / "exports"
        self.out.mkdir()
        report = self.root / "report.json"
        report.write_text(json.dumps(dict.fromkeys(dc.IDENTITY, "fixture") | {
            "wifi_password": "private-test-secret", "device_token": "private-test-token",
            "memory_kib": {"MemTotal": 41192},
        }))
        self.layout = self.root / "layout.json"
        self.layout.write_text(json.dumps([
            {"device": "mtd0", "name": "boot", "offset": 0, "size": 4},
            {"device": "mtd1", "name": "env", "offset": 8, "size": 4},
        ]))
        for source, _ in dc.SOURCES.values():
            path = self.stock / source
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"PRIVATE fixture module")
        log = self.root / "log"
        log.write_text("[ 123.0] WARNING confidential MAC and Wi-Fi passphrase\n"
                       "[ 124.0] kernel panic: secret token in raw kernel line\n")
        self.args = argparse.Namespace(
            level=1, consent=None, layout=self.layout, report=report, boot_log=log,
            kernel_log=log, stock_root=self.stock, output=self.out, mtd_fixture=None,
            linux_mtd_read=False,
        )

    def test_level_one_contains_only_sanitized_report_and_checksums(self):
        path, complete = dc.collect(self.args)
        self.assertTrue(complete)
        with ZipFile(path) as package:
            self.assertEqual(set(package.namelist()),
                             {"compatibility.json", "manifest.json", "SHA256SUMS"})
            contents = package.read("compatibility.json")
            for word in (b"private-test", b"confidential", b"secret token", b"PRIVATE fixture module"):
                self.assertNotIn(word, contents)
            evidence = json.loads(contents)
            self.assertEqual(evidence["kernel_events"]["boot"]["events"][1],
                             {"category": "kernel-panic", "seconds": "124.0"})
            metadata = json.loads(package.read("manifest.json"))
            self.assertEqual(metadata["files"][0]["sha256"], hashlib.sha256(contents).hexdigest())

    def test_binary_exports_require_consent_and_are_allowlisted(self):
        self.args.level = 2
        (self.stock / "unlisted-token").write_text("secret")
        with self.assertRaisesRegex(ValueError, "Confirm"):
            dc.collect(self.args)
        self.args.consent = "PRIVATE DEVELOPMENT EXPORT"
        path, complete = dc.collect(self.args)
        self.assertTrue(complete)
        with ZipFile(path) as archive:
            self.assertEqual({name for name in archive.namelist() if name.startswith("private/")},
                             {f"private/{name}" for name in dc.SOURCES})

    def test_mtd_fixture_preserves_gaps_and_flags_short_reads(self):
        self.args.level = 3
        self.args.consent = "PRIVATE RAW FIRMWARE"
        self.args.mtd_fixture = self.root / "mtd"
        self.args.mtd_fixture.mkdir()
        (self.args.mtd_fixture / "mtd0").write_bytes(b"boot")
        (self.args.mtd_fixture / "mtd1").write_bytes(b"x")
        path, complete = dc.collect(self.args)
        self.assertFalse(complete)
        with ZipFile(path) as package:
            report = json.loads(package.read("compatibility.json"))
            self.assertEqual(report["partition_layout"]["gaps"],
                             [[4, 8], [12, dc.FLASH_BYTES]])
            self.assertEqual(package.read("private/mtd0.bin"), b"boot")
            status = json.loads(package.read("manifest.json"))
            self.assertFalse(status["files"][-1]["complete"])

    def test_overlaps_and_invalid_device_names(self):
        rows = [{"device": "mtd0", "name": "a", "offset": 0, "size": 5},
                {"device": "mtd1", "name": "b", "offset": 3, "size": 2}]
        self.assertEqual(dc.partition_layout(rows)["overlaps"], [[3, 5]])
        rows[1]["device"] = "../mtd1"
        with self.assertRaisesRegex(ValueError, "partition"):
            dc.partition_layout(rows)

    def test_low_storage_fails_before_creating_an_artifact(self):
        with patch("collect_diagnostics.shutil.disk_usage",
                   return_value=argparse.Namespace(free=1)):
            with self.assertRaisesRegex(ValueError, "space"):
                dc.collect(self.args)
        self.assertEqual(list(self.out.iterdir()), [])
