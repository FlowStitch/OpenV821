#!/usr/bin/env python3
"""Run the browser installer against an explicitly marked local test directory."""

import argparse
import base64
import binascii
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import tempfile
import zipfile

from compatibility import identify
from installer_state import Installer, json_bytes, sync_directory
from prepare_modules import ROOT

WEB = ROOT / "src/install/web"
LIMIT = 4096
EXPORT_LIMIT = 16 * 1024 * 1024
EXPORT_NAME = re.compile(r"openv821-level([123])-[A-Za-z0-9_-]{8}\.zip")


def settings(payload):
    if not isinstance(payload, dict) or payload.keys() != {"ssid", "passphrase", "public_key"}:
        raise ValueError("Supply the Wi-Fi settings and one Ed25519 public key.")
    for field, lower, upper in (("ssid", 1, 32), ("passphrase", 8, 63)):
        value = payload[field]
        if (not isinstance(value, str) or not lower <= len(value.encode("utf-8")) <= upper
                or any(ord(char) < 32 or ord(char) == 127 for char in value)):
            raise ValueError("Invalid Wi-Fi setting.")
    public = payload["public_key"]
    if not isinstance(public, str) or "\n" in public or "\r" in public:
        raise ValueError("Expected one Ed25519 public key.")
    fields = public.split()
    try:
        key = base64.b64decode(fields[1], validate=True)
        if fields[0] != "ssh-ed25519" or len(key) != 51 or not key.startswith(
            b"\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20"
        ):
            raise ValueError
    except (IndexError, ValueError, binascii.Error):
        raise ValueError("Expected one Ed25519 public key.") from None
    return payload | {"public_key": f"ssh-ed25519 {fields[1]}"}


def save_settings(installer, payload):
    data = settings(payload)
    with installer.locked():
        with tempfile.NamedTemporaryFile(dir=installer.sd, prefix=".settings-", delete=False) as stream:
            name = Path(stream.name)
            stream.write(json_bytes(data))
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.replace(name, installer.sd / ".fixture-pending-settings.json")
            sync_directory(installer.sd)
        finally:
            name.unlink(missing_ok=True)


def safe_exports(directory):
    if directory is None:
        return []
    return sorted(path.name for path in directory.iterdir() if EXPORT_NAME.fullmatch(path.name)
                  and not path.is_symlink() and path.is_file())[:100]


def export_stream(directory, name):
    match = EXPORT_NAME.fullmatch(name) if isinstance(name, str) else None
    if not match or directory is None:
        raise ValueError("Unknown diagnostic archive.")
    fd = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    source = os.fdopen(fd, "rb")
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= EXPORT_LIMIT:
            raise ValueError("Invalid diagnostic archive size or type.")
        with zipfile.ZipFile(source) as archive:
            info_manifest = archive.getinfo("manifest.json")
            if info_manifest.file_size > 128 * 1024:
                raise ValueError("Diagnostic manifest is oversized.")
            manifest = json.loads(archive.read(info_manifest))
            if not isinstance(manifest, dict) or manifest.get("level") != int(match[1]):
                raise ValueError("Diagnostic manifest level mismatch.")
        source.seek(0)
        return source, info.st_size
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        source.close()
        raise ValueError("Diagnostic archive could not be verified.") from None


class SetupServer(http.server.ThreadingHTTPServer):
    def __init__(self, port, installer, compatibility, diagnostics=None):
        super().__init__(("127.0.0.1", port), Handler)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.authority}"
        self.invite = secrets.token_urlsafe(24)
        self.csrf = secrets.token_urlsafe(24)
        self.installer = installer
        self.compatibility = compatibility
        self.diagnostics = diagnostics


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "OpenV821Fixture"
    sys_version = ""

    def log_message(self, *_):
        pass

    def reply(self, status, data, content_type="application/json"):
        body = json_bytes(data) if content_type == "application/json" else data
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    @staticmethod
    def same(given, expected):
        return secrets.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))

    def allowed(self, *, write=False):
        if self.headers.get("Host") != self.server.authority:
            self.reply(403, {"error": "Unexpected host."})
            return False
        if not self.same(self.headers.get("Authorization", ""), "Bearer " + self.server.invite):
            self.reply(401, {"error": "Enter the local fixture setup code."})
            return False
        if write and (self.headers.get("Origin") != self.server.origin or not self.same(
                self.headers.get("X-OpenV821-CSRF", ""), self.server.csrf)):
            self.reply(403, {"error": "Request origin or CSRF token rejected."})
            return False
        return True

    def do_GET(self):
        static = {"/": ("index.html", "text/html; charset=utf-8"),
                  "/setup.js": ("setup.js", "text/javascript; charset=utf-8"),
                  "/setup.css": ("setup.css", "text/css; charset=utf-8")}
        if self.headers.get("Host") != self.server.authority:
            self.reply(403, {"error": "Unexpected host."})
        elif self.path in static:
            name, kind = static[self.path]
            self.reply(200, (WEB / name).read_bytes(), kind)
        elif self.path in ("/ui/theme.css", "/ui/components.js", "/ui/icons.svg"):
            name = self.path.rsplit("/", 1)[1]
            mime = {"theme.css": "text/css", "components.js": "text/javascript", "icons.svg": "image/svg+xml"}
            shared = WEB.parents[2] / "firmware/sd-card/FastIoT_factoryTest/www/ui"
            self.reply(200, (shared / name).read_bytes(), mime[name])
        elif self.allowed():
            if self.path in ("/api/status", "/api/diagnostics"):
                try:
                    public = {"compatibility": self.server.compatibility,
                              "state": self.server.installer.read(), "fixture": True}
                    if self.path == "/api/status":
                        public["csrf"] = self.server.csrf
                        public["exports"] = safe_exports(self.server.diagnostics)
                    self.reply(200, public)
                except (OSError, ValueError):
                    self.reply(409, {"error": "Installation state is unreadable."})
            else:
                self.reply(404, {"error": "Unknown endpoint."})

    def download(self, body):
        if not isinstance(body, dict) or body.get("approve") is not True:
            raise ValueError("Explicit consent is required for diagnostic downloads.")
        name = body.get("filename")
        source, size = export_stream(self.server.diagnostics, name)
        with source:
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(size))
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            shutil.copyfileobj(source, self.wfile, length=65536)

    def do_POST(self):
        if not self.allowed(write=True):
            return
        length = self.headers.get("Content-Length", "")
        if (self.headers.get("Transfer-Encoding") is not None
                or self.headers.get_content_type() != "application/json"
                or not length.isascii() or not length.isdecimal() or len(length) > 4
                or not 0 < int(length) <= LIMIT):
            self.reply(413, {"error": "Expected bounded JSON. Uploads are disabled."})
            return
        self.connection.settimeout(5)
        try:
            body = json.loads(self.rfile.read(int(length)))
            installer = self.server.installer
            if self.path == "/api/download":
                self.download(body)
                return
            if self.path == "/api/settings":
                save_settings(installer, body)
                result = {"state": "fixture-settings-saved"}
            elif self.path in ("/api/stage", "/api/health", "/api/rollback"):
                if not isinstance(body, dict) or body.get("approve") is not True:
                    raise ValueError("Explicit approval is required.")
                if self.path == "/api/stage":
                    result = installer.stage()
                elif self.path == "/api/health":
                    healthy = body.get("healthy")
                    if not isinstance(healthy, bool):
                        raise ValueError("Choose a fixture health outcome.")
                    result = installer.resolve_pending(healthy, lambda path: path.is_dir())
                else:
                    result = installer.rollback()
            else:
                self.reply(404, {"error": "Unknown endpoint."})
                return
            self.reply(200, result)
        except (ValueError, zipfile.BadZipFile) as error:
            detail = str(error) if type(error) is ValueError else "Malformed request or bundle."
            self.reply(400, {"error": detail})
        except (OSError, RuntimeError, subprocess.SubprocessError):
            self.reply(409, {"error": "Fixture operation unavailable. Check the local inputs and lock."})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-sd", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--allowed-signers", type=Path, required=True)
    parser.add_argument("--diagnostics", type=Path, help="private directory of reviewed diagnostic archives")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    sd = args.fixture_sd.resolve(strict=True)
    if sd.is_relative_to(ROOT) or sd.is_mount() or not (sd / ".openv821-fixture").is_file():
        parser.error("Use a marked local fixture directory outside the repository and away from any mount root.")
    with args.report.open("rb") as source:
        data = source.read(65537)
    if len(data) > 65536:
        parser.error("Compatibility input exceeds 64 KiB.")
    compatibility = identify(json.loads(data))
    profile = compatibility.get("profile")
    diagnostics = args.diagnostics.resolve(strict=True) if args.diagnostics else None
    if diagnostics is not None and (not diagnostics.is_dir() or diagnostics.is_relative_to(ROOT)):
        parser.error("Keep the private diagnostic directory outside the repository.")
    with SetupServer(args.port, Installer(sd, profile, args.bundle.resolve(),
                                         args.allowed_signers.resolve()), compatibility, diagnostics) as server:
        print(f"Fixture URL {server.origin}/\nFixture setup code {server.invite}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
