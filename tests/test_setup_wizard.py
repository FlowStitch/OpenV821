import base64
import hashlib
import json
from pathlib import Path
import struct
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

    def scan_results(self, dashboard, shell):
        def scan(arguments, **kwargs):
            port = arguments[arguments.index("-p") + 1]
            keys = dashboard if port == "2223" else shell
            lines = [f"[{host}]:{port} ssh-ed25519 {key}\n"
                     for host, key in keys.items() if host in arguments]
            return Mock(stdout="".join(lines))
        return scan

    @staticmethod
    def camera_key(byte):
        public = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32) + byte * 32
        return base64.b64encode(public).decode("ascii")

    def test_discovery_requires_matching_shell_and_dashboard_keys_without_trusting(self):
        hosts = [f"192.168.10.{index}" for index in range(1, 5)]
        first, second = self.camera_key(b"a"), self.camera_key(b"b")
        dashboard = dict.fromkeys(hosts, first)
        shell = {hosts[0]: first, hosts[1]: first, hosts[3]: second}
        with (patch.object(setup.Path, "home", return_value=self.folder),
              patch.object(setup, "local_subnet", return_value="192.168.10.0/29"),
              patch.object(setup, "openssh", return_value="ssh-keyscan"),
              patch.object(setup.subprocess, "run", side_effect=self.scan_results(dashboard, shell))):
            cameras = setup.discover("")
            self.assertEqual([(camera.host, camera.status) for camera in cameras],
                             [(hosts[0], setup.NEW_HOST), (hosts[1], setup.NEW_HOST)])
            self.assertEqual(list(self.folder.iterdir()), [])
            with self.assertRaises(ValueError):
                setup.discover("203.0.113.1")

    def test_first_use_requires_consent_and_persists_only_selected_key(self):
        host = "192.168.10.2"
        key = self.camera_key(b"a")
        camera = setup.Camera(host, key, setup.NEW_HOST)
        with patch.object(setup.Path, "home", return_value=self.folder):
            with self.assertRaisesRegex(ValueError, "Accept this camera"):
                setup.trust_camera(camera)
            self.assertFalse(setup.host_record(host).exists())
            record = setup.trust_camera(camera, confirmed=True)
            self.assertEqual(setup.host_record(host).read_text(), record)
            self.assertEqual(list(setup.host_record(host).parent.iterdir()),
                             [setup.host_record(host)])
            with (patch.object(setup, "openssh", return_value="ssh-keyscan"),
                  patch.object(setup.subprocess, "run",
                               side_effect=self.scan_results({host: key}, {host: key}))):
                trusted, = setup.discover(host)
            self.assertEqual(trusted.status, setup.TRUSTED_HOST)
            self.assertEqual(setup.trust_camera(trusted), record)

    def test_changed_key_is_flagged_and_cannot_replace_saved_key(self):
        host = "192.168.10.2"
        original = setup.Camera(host, self.camera_key(b"a"), setup.NEW_HOST)
        replacement = setup.Camera(host, self.camera_key(b"b"), setup.NEW_HOST)
        with (patch.object(setup.Path, "home", return_value=self.folder),
              patch.object(setup, "openssh", return_value="ssh-keyscan"),
              patch.object(setup.subprocess, "run", side_effect=self.scan_results(
                  {host: replacement.key}, {host: original.key}))):
            record = setup.trust_camera(original, confirmed=True)
            changed, = setup.discover(host, replacement.fingerprint)
            self.assertEqual(changed.status, setup.CHANGED_HOST)
            with self.assertRaisesRegex(ValueError, "host key.*changed"):
                setup.trust_camera(changed, replacement.fingerprint, confirmed=True)
            with self.assertRaisesRegex(ValueError, "host key.*changed"):
                setup.trust_camera(replacement, confirmed=True)
            self.assertEqual(setup.host_record(host).read_text(), record)

    def test_strict_mode_requires_exact_fingerprint(self):
        first = setup.Camera("192.168.10.2", self.camera_key(b"a"), setup.NEW_HOST)
        second = setup.Camera("192.168.10.3", self.camera_key(b"b"), setup.NEW_HOST)
        keys = {first.host: first.key, second.host: second.key}
        with (patch.object(setup.Path, "home", return_value=self.folder),
              patch.object(setup, "openssh", return_value="ssh-keyscan"),
              patch.object(setup.subprocess, "run", side_effect=self.scan_results(keys, keys))):
            self.assertEqual(setup.discover("192.168.10.0/29", first.fingerprint), [first])
            self.assertEqual(setup.discover(first.host, second.fingerprint), [])
            with self.assertRaisesRegex(ValueError, "previously verified"):
                setup.discover(first.host, "")
            with self.assertRaisesRegex(ValueError, "does not match"):
                setup.trust_camera(first, second.fingerprint, confirmed=True)
            self.assertEqual(setup.trust_camera(first, first.fingerprint, confirmed=True),
                             first.known_hosts_line)

    def test_local_subnet_stays_within_the_active_interface(self):
        route = Mock()
        route.__enter__ = Mock(return_value=route)
        route.__exit__ = Mock()
        route.getsockname.return_value = ("192.168.10.130", 43210)
        with (patch.object(setup.socket, "socket", return_value=route),
              patch.object(setup.subprocess, "check_output", return_value=(
                  "10.0.0.3/16\n192.168.10.130/26\n"))):
            self.assertEqual(setup.local_subnet(), "192.168.10.128/26")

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
