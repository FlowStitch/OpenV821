#!/usr/bin/env python3
"""Serve synthetic, workstation-only console and component review fixtures."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path, PurePosixPath
import re
import secrets
from threading import Lock
import time
from urllib.parse import urlsplit
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "firmware/sd-card/FastIoT_factoryTest/www"
FIXTURE = ROOT / "assets/console-fixture"
SCENARIOS = {"online", "offline", "busy", "unsupported", "auth", "write"}
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".svg": "image/svg+xml", ".json": "application/json", ".jpg": "image/jpeg"}
NAME = re.compile(r"[a-zA-Z0-9_-]{1,32}")
ORIENTATION = re.compile(r"(normal|horizontal|vertical|rotate180),[01],[01]")


class Bench:
    def __init__(self):
        self.lock = Lock()
        self.mode = "online"
        self.token = str(UUID(bytes=secrets.token_bytes(16), version=4))
        self.position = (0, 0)
        self.presets = {"Doorway": (50, 0), "Workbench": (-50, 0)}
        self.orientation = "normal,0,0"
        self.motion = None

    def profile(self):
        result = json.loads((WEB / "ui/capabilities.json").read_text(encoding="utf-8"))
        result.update(name="Workshop camera", version="Fixture runtime", fixture=True,
                      supported=self.mode != "unsupported")
        result["features"]["orientation"] = True
        return result

    def command(self, endpoint, action):
        with self.lock:
            if self.mode == "unsupported":
                return 409, "Unsupported firmware"
            if endpoint == "device" and action == "status":
                return 200, "memory_kib=25487\ntotal_kib=41192\nuptime_s=9279\nstorage_free_kib=28917760\naddress=192.0.2.42\nisp=patched\nsensor=loaded\nvideo_engine=loaded\n"
            if endpoint == "gpio" and action in ("status", "white-test", "ir-test"):
                return 200, "Synthetic illumination test completed"
            if endpoint != "ptz":
                return 400, "Invalid command"
            if action == "stop":
                if self.motion:
                    self.motion["stop"] = True
                return 200, "Stop requested"
            if action == "orientation:get":
                return 200, self.orientation
            if action.startswith("orientation:set:"):
                value = action.removeprefix("orientation:set:")
                if not ORIENTATION.fullmatch(value):
                    return 400, "Invalid orientation"
                if self.mode == "write":
                    return 200, "Cannot save orientation"
                self.orientation = value
                return 200, value
            if action == "status":
                return 200, f"Position: X={self.position[0]} Y={self.position[1]}"
            if action == "presets":
                return 200, "\n".join(sorted(self.presets))
            if action == "center":
                self.position = (0, 0)
                return 200, "Position: X=0 Y=0"
            if action.startswith("save:") and NAME.fullmatch(name := action[5:]):
                if self.mode == "write":
                    return 200, "Preset could not be saved"
                self.presets[name] = self.position
                return 200, f"Preset saved: {name}"
            if self.motion:
                return 200, "Controller busy"
            offsets = {"left": (-50, 0), "right": (50, 0), "up": (0, 50), "down": (0, -50)}
            if action in offsets:
                horizontal, vertical = offsets[action]
                _, invert_pan, invert_tilt = self.orientation.split(",")
                x, y = self.position
                target = (x + (-horizontal if invert_pan == "1" else horizontal),
                          y + (-vertical if invert_tilt == "1" else vertical))
            elif action == "home":
                target = (0, 0)
            elif action.startswith("recall:") and (name := action[7:]) in self.presets:
                target = self.presets[name]
            else:
                return 400, "Invalid command"
            origin = self.position
            self.motion = {"stop": False}

        for step in range(1, 11):
            time.sleep(0.04)
            with self.lock:
                self.position = tuple(round(a + (b - a) * step / 10) for a, b in zip(origin, target))
                if self.motion["stop"]:
                    break
        with self.lock:
            stopped = self.motion["stop"]
            self.motion = None
            x, y = self.position
        return 200, f"{'STOPPED' if stopped else 'TARGET REACHED'}\nPosition: X={x} Y={y}"


class Handler(BaseHTTPRequestHandler):
    def write_response(self, status, data, content_type="text/plain"):
        if isinstance(data, str):
            data = data.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",
                                            f"localhost:{self.server.server_port}"}

    def serve_file(self, path):
        if not path.is_file():
            self.write_response(404, "Not found")
            return
        self.write_response(200, path.read_bytes(), MIME[path.suffix])

    def do_GET(self):
        if not self.valid_host():
            self.write_response(403, "Loopback host required")
            return
        path = urlsplit(self.path).path
        bench = self.server.bench
        if path == "/":
            self.serve_file(WEB / "index.html")
        elif path == "/showcase":
            self.serve_file(FIXTURE / "showcase.html")
        elif path in ("/showcase.css", "/showcase.js"):
            self.serve_file(FIXTURE / path[1:])
        elif path == "/ui/capabilities.json":
            self.write_response(200, json.dumps(bench.profile()), MIME[".json"])
        elif path == "/token.txt":
            if bench.mode == "offline":
                self.write_response(503, "Fixture offline")
            else:
                self.write_response(200, "invalid-fixture-token" if bench.mode == "auth" else bench.token)
        elif path == "/cgi-bin/mjpeg":
            if bench.mode != "online" and bench.mode != "write":
                self.write_response(503, "Fixture preview unavailable")
            else:
                self.serve_file(FIXTURE / "workshop.jpg")
        elif re.fullmatch(r"/ui/[a-z.-]+", path) and PurePosixPath(path).suffix in MIME:
            self.serve_file(WEB / path[1:])
        else:
            self.write_response(404, "Not found")

    def do_POST(self):
        if not self.valid_host() or self.headers.get("Origin") != "http://" + self.headers.get("Host", ""):
            self.write_response(403, "Same-origin loopback required")
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 256:
                raise ValueError
            body = self.rfile.read(size).decode("utf-8")
        except ValueError:
            self.write_response(400, "Invalid request")
            return
        bench = self.server.bench
        if self.path == "/fixture" and body in SCENARIOS:
            with bench.lock:
                bench.mode = body
            self.write_response(200, "Fixture scenario selected")
            return
        parts = body.splitlines()
        if len(parts) != 2 or not secrets.compare_digest(parts[0], bench.token):
            self.write_response(403, "Unauthorized request")
            return
        if bench.mode == "offline":
            self.write_response(503, "Fixture offline")
            return
        if not re.fullmatch(r"/cgi-bin/(ptz|gpio|device)", self.path):
            self.write_response(404, "Not found")
            return
        self.write_response(*bench.command(self.path.rsplit("/", 1)[1], parts[1]))


class PreviewServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=0):
        self.bench = Bench()
        super().__init__(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    with PreviewServer(parser.parse_args().port) as server:
        print(f"Console http://127.0.0.1:{server.server_port}/", flush=True)
        print(f"Showcase http://127.0.0.1:{server.server_port}/showcase", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
