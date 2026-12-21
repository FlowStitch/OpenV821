import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import compatibility

FIXTURE = b"synthetic stock module\n"
PATCHED = b"S" + FIXTURE[1:]
digest = lambda data: hashlib.sha256(data).hexdigest()


class CompatibilityTest(unittest.TestCase):
    def test_matching_requires_hardware_firmware_and_original_hashes(self):
        registry = json.loads(compatibility.REGISTRY.read_bytes())
        profile, = registry["profiles"]
        patch_map = json.loads(compatibility.REGISTRY.with_name(profile["patch_map"]).read_bytes())
        hashes = {m["source"]: m["stock_sha256"] for m in patch_map["modules"]}
        report = profile["identity"] | {"module_sha256": hashes}
        self.assertEqual(compatibility.identify(report)["state"], "known-unqualified")
        self.assertEqual(compatibility.identify(report | {"board": "V821-q302s1b"})["state"],
                         "unsupported-hardware")
        self.assertEqual(compatibility.identify(report | {"kernel": "5.4.221"})["state"],
                         "unknown-firmware")
        self.assertEqual(compatibility.identify(report | {"module_sha256": {}})["state"],
                         "incomplete-identification")
        # The same version and board labels do not authorize a different binary.
        self.assertEqual(compatibility.identify(report | {
            "module_sha256": {"sp1405_mipi.ko": "0" * 64}})["state"], "unknown-firmware")
        self.assertEqual(compatibility.identify(report | {"module_sha256": []})["state"],
                         "detection-failure")


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("cc")
                     and Path("/usr/bin/sha256sum").is_file(), "Linux C fixtures required")
class ModulePreparerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        build = Path(scratch.name)
        cls.exe = build / "fixture"
        table = "".join(
            f'{{"{source}", "{target}", {len(FIXTURE)}, "{digest(FIXTURE)}", "{digest(PATCHED)}",'
            ' 1, (const struct patch[]){{0, 115, 83}}},\n'
            for source, target in (("a.ko", "a-patched.ko"), ("b.ko", "b-patched.ko"))
        )
        (build / "module_patches.inc").write_text(table)
        subprocess.run(["cc", "-DV821_OFFLINE_FIXTURE", "-Wall", "-Wextra", "-Werror",
                        "-I", str(build), str(ROOT / "src/install/v821-prepare-modules.c"),
                        "-o", str(cls.exe)], check=True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "stock"
        self.sd = self.root / "sd"
        self.output = self.sd / "openv821-modules"
        self.source.mkdir()
        self.sd.mkdir()
        for name in ("a.ko", "b.ko"):
            (self.source / name).write_bytes(FIXTURE)

    def invoke(self, **options):
        result = subprocess.run([self.exe, self.source, self.sd], capture_output=True, **options)
        return result.returncode, json.loads(result.stdout) if result.stdout else None

    def test_correct_pair_is_staged_and_idempotent(self):
        self.assertEqual(self.invoke(), (0, {"state": "prepared"}))
        for path in self.output.iterdir():
            self.assertEqual(path.read_bytes(), PATCHED)
        self.assertEqual(self.invoke(), (0, {"state": "already-prepared"}))
        self.assertEqual((self.source / "a.ko").read_bytes(), FIXTURE)

    def test_missing_truncated_or_wrong_second_module_publishes_nothing(self):
        module = self.source / "b.ko"
        for contents in (None, b"truncated", b"x" * len(FIXTURE)):
            with self.subTest(contents=contents):
                if contents is None:
                    module.unlink()
                else:
                    module.write_bytes(contents)
                code, status = self.invoke()
                self.assertNotEqual(code, 0)
                self.assertEqual(status["state"], "failed")
                self.assertEqual(list(self.sd.iterdir()), [])

    def test_existing_invalid_output_is_preserved(self):
        self.output.mkdir()
        damaged = self.output / "a-patched.ko"
        damaged.write_bytes(b"keep")
        self.assertEqual(self.invoke()[1]["state"], "failed")
        self.assertEqual(damaged.read_bytes(), b"keep")

    def test_interrupted_stage_can_be_retried(self):
        import resource

        def limit_file():
            resource.setrlimit(resource.RLIMIT_FSIZE, (8, 8))

        code, _ = self.invoke(preexec_fn=limit_file)
        self.assertNotEqual(code, 0)
        self.assertFalse(self.output.exists())
        self.assertEqual(self.invoke()[1]["state"], "prepared")
