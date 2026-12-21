import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import setup_wizard_core as setup


def digest(data):
    return hashlib.sha256(data).hexdigest()


class SetupWizardTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_checks_both_zip_and_member_hashes(self):
        subprocess.run([sys.executable, str(ROOT / "scripts/build_release.py"),
                        "--output-dir", str(self.folder)], check=True, capture_output=True)
        release = next(self.folder.glob("*.zip"))
        checksum = release.with_name(release.name + ".sha256").read_text().split()[0]
        files = setup.release_files(release, checksum)
        self.assertIn(setup.STARTUP, files)
        self.assertIn(setup.DASHBOARD, files)
        self.assertNotIn("authorized_keys", files)
        with self.assertRaisesRegex(ValueError, "Release ZIP"):
            setup.release_files(release, "0" * 64)

        changed = self.folder / "changed.zip"
        with ZipFile(release) as original, ZipFile(changed, "w") as archive:
            for name in original.namelist():
                data = b"modified" if name == f"sd-card/{setup.STARTUP}" else original.read(name)
                archive.writestr(name, data)
        with self.assertRaisesRegex(ValueError, "factory.sh"):
            setup.release_files(changed, digest(changed.read_bytes()))

    def test_stock_and_patched_modules_use_the_repository_verification(self):
        stock, patched = b"abc", b"aBc"
        spec = {"modules": [{
            "source": "stock.ko", "output": "patched.ko", "changes": [[1, ord("b"), ord("B")]],
            "stock_sha256": digest(stock), "patched_sha256": digest(patched),
        }]}
        spec_file = self.folder / "modules.json"
        spec_file.write_text(json.dumps(spec), encoding="utf-8")
        (self.folder / "stock.ko").write_bytes(stock)
        module = self.folder / "patched.ko"
        module.write_bytes(patched)
        expected = {f"{setup.FACTORY}/patched.ko": patched}
        with patch.object(setup, "PATCHES", spec_file):
            self.assertEqual(setup.prepare_modules("Stock modules", self.folder), expected)
            self.assertEqual(setup.prepare_modules("Patched modules", self.folder), expected)
            module.write_bytes(stock)
            with self.assertRaisesRegex(ValueError, "patched.ko"):
                setup.prepare_modules("Patched modules", self.folder)

    def test_wifi_uses_literal_utf8_and_checks_byte_lengths(self):
        self.assertEqual(setup.wifi_files(" café ", 'pa$$"word'), {
            f"{setup.FACTORY}/wifi-ssid": " café \n".encode(),
            f"{setup.FACTORY}/wifi-passphrase": b'pa$$"word\n',
        })
        for ssid, password in (("é" * 17, "password"), ("ssid", "short"),
                               ("ssid", "eight\nchars"), ("ssid", "REPLACE_WITH_YOUR_WIFI_PASSPHRASE")):
            with self.subTest(ssid=ssid, password=password), self.assertRaises(ValueError):
                setup.wifi_files(ssid, password)

    def test_deploy_preserves_other_files_and_rejects_collisions(self):
        existing = self.folder / "photos.txt"
        existing.write_bytes(b"keep")
        files = {setup.STARTUP: b"startup", "authorized_keys": b"public"}
        identity = ("1234", "spare")
        with patch.object(setup, "volume_identity", return_value=identity):
            setup.deploy(self.folder, identity, files)
            for name, data in files.items():
                self.assertEqual((self.folder / name).read_bytes(), data)
            with self.assertRaisesRegex(ValueError, "already contains"):
                setup.deploy(self.folder, identity, {setup.STARTUP: b"replacement"})
        self.assertEqual((self.folder / setup.STARTUP).read_bytes(), b"startup")
        self.assertEqual(existing.read_bytes(), b"keep")

    def test_wrong_volume_and_failed_verification_leave_no_installation(self):
        files = {setup.STARTUP: b"startup", "authorized_keys": b"public"}
        identity = ("1234", "spare")
        with patch.object(setup, "volume_identity", return_value=("4321", "other")):
            with self.assertRaisesRegex(ValueError, "volume changed"):
                setup.deploy(self.folder, identity, files)
            self.assertEqual(list(self.folder.iterdir()), [])

        with (patch.object(setup, "volume_identity", return_value=identity),
              patch.object(setup, "verify", side_effect=ValueError("corrupt"))):
            with self.assertRaisesRegex(ValueError, "corrupt"):
                setup.deploy(self.folder, identity, files)
            self.assertEqual(list(self.folder.iterdir()), [])

    def test_discovery_requires_one_matching_fingerprint(self):
        key = b"camera host key bytes"
        fingerprint = "SHA256:" + base64.b64encode(hashlib.sha256(key).digest()).decode().rstrip("=")
        line = f"[192.168.10.2]:2223 ssh-ed25519 {base64.b64encode(key).decode()}\n"
        result = Mock(stdout=line + "[192.168.10.1]:2223 ssh-ed25519 YWJj\n")
        with (patch.object(setup, "openssh", return_value="ssh-keyscan"),
              patch.object(setup.subprocess, "run", return_value=result) as scan):
            self.assertEqual(setup.discover("192.168.10.0/29", fingerprint),
                             ("192.168.10.2", line))
            self.assertIn("192.168.10.2", scan.call_args.args[0])
            result.stdout += line.replace("10.2", "10.3")
            with self.assertRaisesRegex(ValueError, "Expected one camera"):
                setup.discover("192.168.10.0/29", fingerprint)
            with self.assertRaises(ValueError):
                setup.discover("203.0.113.1", fingerprint)

    def test_tunnel_pins_host_and_requires_the_deployed_dashboard(self):
        process = Mock()
        process.poll.return_value = None
        listener = Mock()
        listener.__enter__ = Mock(return_value=listener)
        listener.__exit__ = Mock()
        listener.getsockname.return_value = ("127.0.0.1", 12345)
        response = Mock(status=200)
        response.read.return_value = b"dashboard"
        connection = Mock()
        connection.getresponse.return_value = response
        host_key = "[192.168.10.2]:2223 ssh-ed25519 YWJj\n"

        def start(arguments):
            option = next(value for value in arguments if value.startswith("UserKnownHostsFile="))
            self.assertEqual(Path(option.split('"')[1]).read_text(), host_key)
            self.assertIn("StrictHostKeyChecking=yes", arguments)
            self.assertIn("127.0.0.1:12345:127.0.0.1:8080", arguments)
            self.assertEqual(arguments[-1], "root@192.168.10.2")
            return process

        with (patch.object(setup, "openssh", return_value="ssh"),
              patch.object(setup.socket, "socket", return_value=listener),
              patch.object(setup.subprocess, "Popen", side_effect=start),
              patch.object(setup.http.client, "HTTPConnection", return_value=connection)):
            result = setup.open_tunnel("192.168.10.2", host_key,
                                       self.folder / "id_ed25519", b"dashboard")
            self.assertEqual(result, (process, "http://127.0.0.1:12345/"))
            connection.request.assert_called_once_with("GET", "/index.html")


if __name__ == "__main__":
    unittest.main()
