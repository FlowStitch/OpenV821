import hashlib
import http.client
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
if sys.platform.startswith("linux"):
    sys.path.insert(0, str(ROOT / "scripts"))
    from installer_fixture import SetupServer
    from installer_state import Installer, json_bytes, runtime_paths

PROFILE = "q602s1a-q302s1a-v821b-stock1"


@unittest.skipUnless(sys.platform.startswith("linux") and shutil.which("ssh-keygen"),
                     "Linux and OpenSSH signing fixture required")
class InstallerFixtureTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.sd = self.root / "sd"
        self.sd.mkdir()
        self.key = self.root / "test-only"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", self.key], check=True)
        self.signers = self.root / "allowed_signers"
        public = self.key.with_suffix(".pub").read_text()
        self.signers.write_text("openv821-release " + public, encoding="ascii")
        self.bundle = self.root / "test.zip"
        self.installer = Installer(self.sd, PROFILE, self.bundle, self.signers)

    def build(self, version="v0.2.0-alpha", *, corrupt=False, unexpected=False, profile=PROFILE):
        payload = {name: name.encode() for name in runtime_paths()}
        source = self.root / "manifest.json"
        signature = source.with_suffix(".json.sig")
        signature.unlink(missing_ok=True)
        source.write_bytes(json_bytes({
            "schema_version": 1, "version": version, "profile": profile,
            "files": {name: hashlib.sha256(data).hexdigest() for name, data in payload.items()},
        }))
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", self.key, "-n", "openv821-update", source],
                       check=True, capture_output=True)
        with ZipFile(self.bundle, "w") as archive:
            archive.write(source, "manifest.json")
            archive.write(signature, "manifest.sig")
            for name, data in payload.items():
                archive.writestr(f"payload/{name}", b"corrupt" if corrupt else data)
            if unexpected:
                archive.writestr("payload/../escape", b"bad")

    def test_health_rollback_and_older_version_rejection(self):
        self.build()
        first = self.installer.stage()["pending"]
        self.assertEqual(self.installer.resolve_pending(True, lambda p: p.is_dir())["active"], first)
        with self.assertRaisesRegex(ValueError, "not newer"):
            self.installer.stage()
        self.build("v0.2.1-alpha")
        later = self.installer.stage()["pending"]
        with self.assertRaisesRegex(ValueError, "failed its health"):
            self.installer.resolve_pending(True, lambda _: False)
        self.assertEqual(self.installer.read()["active"], first)
        self.assertEqual(self.installer.resolve_pending(True, lambda _: True)["active"], later)
        self.assertEqual(self.installer.rollback()["active"], first)

    def test_interrupted_journal_uses_previous_saved_generation(self):
        self.build()
        staged = self.installer.stage()
        self.installer.resolve_pending(False, lambda _: False)
        (self.sd / "install-state-0.json").write_text("{")
        self.assertEqual(self.installer.read(), staged)
        (self.sd / "install-state-1.json").write_text("{")
        with self.assertRaisesRegex(ValueError, "corrupt"):
            self.installer.read()

    def test_signature_profile_hash_and_traversal_are_required(self):
        for arguments, message in (({"corrupt": True}, "digest mismatch"),
                                   ({"unexpected": True}, "unexpected"),
                                   ({"profile": "unsupported"}, "profile mismatch")):
            with self.subTest(arguments=arguments):
                self.build(**arguments)
                with self.assertRaisesRegex(ValueError, message):
                    self.installer.stage()
                self.assertEqual(list(self.sd.glob("runtime-*")), [])
        self.build()
        self.signers.write_text("", encoding="ascii")
        with self.assertRaisesRegex(ValueError, "signature"):
            self.installer.stage()

    def test_changed_staged_file_cannot_activate(self):
        self.build()
        pending = self.installer.stage()["pending"]
        name = next(iter(runtime_paths()))
        (self.sd / pending["slot"] / name).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "payload failed verification"):
            self.installer.resolve_pending(True, lambda _: True)
        self.assertIsNone(self.installer.read()["active"])

    def test_low_space_and_concurrent_installation_fail_closed(self):
        self.build()
        with patch("installer_state.shutil.disk_usage", return_value=shutil._ntuple_diskusage(100, 100, 0)):
            with self.assertRaisesRegex(ValueError, "Insufficient space"):
                self.installer.stage()
        with self.installer.locked():
            with self.assertRaises(BlockingIOError):
                self.installer.stage()
        self.assertEqual(list(self.sd.glob("runtime-*")), [])

    def test_http_requires_host_auth_origin_csrf_and_approval(self):
        diagnostics = self.root / "diagnostics"
        diagnostics.mkdir()
        names = [f"openv821-level{level}-fixture1.zip" for level in (1, 2, 3)]
        for level, name in enumerate(names, 1):
            with ZipFile(diagnostics / name, "w") as archive:
                archive.writestr("manifest.json", json.dumps({"level": level}))
        server = SetupServer(0, self.installer, {"state": "known-unqualified", "profile": PROFILE},
                             diagnostics)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        def call(method, target, body=None, **headers):
            client = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            try:
                client.request(method, target, body=body, headers=headers)
                result = client.getresponse()
                return result.status, result.read()
            finally:
                client.close()

        self.assertEqual(call("GET", "/")[0], 200)
        self.assertEqual(call("GET", "/api/status")[0], 401)
        auth = {"Authorization": "Bearer " + server.invite}
        self.assertEqual(call("GET", "/api/status", **auth, Host="invalid.test")[0], 403)
        status, body = call("GET", "/api/status", **auth)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["csrf"], server.csrf)
        self.assertEqual(json.loads(body)["exports"], names)
        action = auth | {"Content-Type": "application/json", "Origin": server.origin}
        self.assertEqual(call("POST", "/api/stage", b'{"approve":true}', **action)[0], 403)
        action["X-OpenV821-CSRF"] = server.csrf
        self.assertEqual(call("POST", "/api/stage", b"{}", **action)[0], 400)
        for name in names:
            body = json_bytes({"filename": name, "approve": True})
            self.assertEqual(call("POST", "/api/download", body, **action),
                             (200, (diagnostics / name).read_bytes()))
        self.assertEqual(call("POST", "/api/download", json_bytes({
            "filename": names[0], "approve": False}), **action)[0], 400)
        self.assertEqual(call("POST", "/api/download", json_bytes({
            "filename": "../" + names[0], "approve": True}), **action)[0], 400)
        self.assertEqual(call("POST", "/api/stage", b"x" * 4097, **action)[0], 413)
        self.assertEqual(list(self.sd.glob("runtime-*")), [])
        self.build()
        self.assertEqual(call("POST", "/api/stage", b'{"approve":true}', **action)[0], 200)
