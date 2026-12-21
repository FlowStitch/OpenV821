#!/usr/bin/env python3
"""Host display targets and synchronized private OpenV821 calibration measurements."""

import argparse
import http.client
import io
import json
from pathlib import Path
import queue
from threading import Event, Thread
import time
import tkinter as tk

import numpy as np
from PIL import Image

from calibration_math import fit_profile, measure_patch

MAX_FRAME = 512 * 1024


def default_sequence():
    gray = [(v, v, v) for v in (40, 65, 95, 125, 160, 195, 220)]
    fit = [(218,46,46), (46,216,48), (48,47,216), (212,207,52), (44,199,211),
           (211,53,205), (204,137,109), (150,96,72), (112,154,102), (124,178,210),
           (175,148,109), (163,98,152), (198,115,87), (118,150,190)]
    validation = [(170,113,84), (99,131,78), (80,156,175), (190,85,132),
                  (183,177,94), (148,148,148), (105,80,156)]
    return [{"group": group, "reference": list(color)}
            for group, colors in (("gray", gray), ("fit", fit), ("validation", validation))
            for color in colors]


def read_sequence(path):
    if path is None:
        return default_sequence()
    with path.open("rb") as source:
        data = source.read(32769)
    if len(data) > 32768:
        raise ValueError("Reference sequence exceeds 32 KiB.")
    items = json.loads(data)
    if not isinstance(items, list) or not 1 <= len(items) <= 120:
        raise ValueError("Supply 1–120 target patches.")
    used = set()
    for row in items:
        rgb = row.get("reference") if isinstance(row, dict) else None
        if (not isinstance(rgb, list) or len(rgb) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in rgb)
                or row.get("group") not in {"gray", "fit", "validation"}
                or (row["group"] == "gray" and len(set(rgb)) != 1)):
            raise ValueError("Each target needs a valid group and encoded RGB triplet.")
        color = tuple(rgb)
        if color in used:
            raise ValueError("Fit and validation patches must be distinct.")
        used.add(color)
    return items


def read_part(stream, boundary):
    start = stream.readline(128)
    if start == b"\r\n":
        start = stream.readline(128)
    if start.rstrip(b"\r\n") != boundary:
        raise ValueError("Unexpected multipart boundary.")
    fields = {}
    for _ in range(12):
        line = stream.readline(256)
        if line == b"\r\n":
            break
        key, sep, value = line.partition(b":")
        if not sep or not line.endswith(b"\r\n") or key.lower() in fields:
            raise ValueError("Malformed MJPEG headers.")
        fields[key.lower()] = value.strip()
    else:
        raise ValueError("Too many MJPEG headers.")
    length = fields.get(b"content-length", b"")
    if (fields.get(b"content-type") != b"image/jpeg" or not length.isdigit()
            or len(length) > 6 or not 0 < int(length) <= MAX_FRAME):
        raise ValueError("Unexpected JPEG media type or size.")
    payload = stream.read(int(length))
    if len(payload) != int(length):
        raise ValueError("Incomplete JPEG.")
    return payload


class Capture:
    def __init__(self, port, roi, fixed):
        self.port = port
        self.roi = roi
        self.fixed = fixed
        self.frames = queue.Queue(maxsize=1)
        self.done = Event()
        self.error = None

    def read(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=6)
        try:
            query = "range=expand&cr=0&cb=0" + ("&ae=off&awb=off" if self.fixed else "")
            connection.request("GET", "/cgi-bin/mjpeg?" + query)
            response = connection.getresponse()
            if response.status != 200 or response.headers.get_content_type() != "multipart/x-mixed-replace":
                raise ValueError(f"Preview unavailable (HTTP {response.status}). Use the existing SSH tunnel "
                                 "and close other preview clients.")
            boundary = response.headers.get_param("boundary")
            if not boundary or not boundary.isascii() or not 1 <= len(boundary) <= 64:
                raise ValueError("Invalid MJPEG boundary.")
            boundary = b"--" + boundary.encode()
            while not self.done.is_set():
                payload = read_part(response, boundary)
                with Image.open(io.BytesIO(payload), formats=("JPEG",)) as image:
                    if image.size != (640, 360):
                        raise ValueError("Unexpected preview size.")
                    box = tuple(round(fraction * extent) for fraction, extent in
                                zip(self.roi, (640, 360, 640, 360)))
                    rgb = np.asarray(image.convert("RGB").crop(box))
                try:
                    self.frames.get_nowait()
                except queue.Empty:
                    pass
                self.frames.put_nowait((time.monotonic(), rgb))
        except (OSError, ValueError, http.client.HTTPException) as error:
            self.error = str(error)
        finally:
            connection.close()


class Calibration:
    def __init__(self, root, args, sequence, device):
        self.root, self.args, self.sequence, self.device = root, args, sequence, device
        self.capture = Capture(args.port, args.roi, args.fixed)
        self.rows = []
        self.crops = []
        self.position = -1
        self.started = False
        root.title("OpenV821 color calibration")
        root.attributes("-fullscreen", True)
        root.bind("<Escape>", lambda event: self.close())
        root.bind("<Return>", lambda event: self.start())
        self.label = tk.Label(root, text="OpenV821 color calibration\nPress Enter to begin. Escape stops.\n"
                                        "Use the display's native resolution and close other camera previews.",
                              font=("TkDefaultFont", 18), justify="center", fg="white", bg="#161d2b")
        self.label.pack(expand=True, fill="both")
        root.protocol("WM_DELETE_WINDOW", self.close)

    def start(self):
        if self.started:
            return
        self.started = True
        Thread(target=self.capture.read, daemon=True).start()
        self.show_next()

    def show_next(self):
        self.position += 1
        if self.position == len(self.sequence):
            self.capture.done.set()
            profile = None
            try:
                profile = fit_profile(self.rows, self.device)
            except ValueError as error:
                message = str(error)
            else:
                message = "Calibration complete. Review the exported validation results."
            with self.args.report.open("x", encoding="utf-8") as output:
                json.dump({"device": self.device, "measurements": self.rows,
                           "profile_validation": profile["validation"] if profile else None}, output, indent=2)
            if profile:
                with self.args.profile.open("x", encoding="utf-8") as output:
                    json.dump(profile, output, indent=2)
            self.label.configure(text=message + "\nPress Escape to close.", bg="#161d2b")
            return
        rgb = self.sequence[self.position]["reference"]
        self.label.configure(text="", bg="#%02x%02x%02x" % tuple(rgb))
        self.root.update_idletasks()
        self.ready = time.monotonic() + self.args.settle
        self.deadline = self.ready + 15
        self.crops = []
        self.root.after(40, self.check_frames)

    def check_frames(self):
        if self.capture.error or time.monotonic() >= self.deadline:
            self.capture.done.set()
            reason = self.capture.error or "Too few usable frames arrived."
            self.label.configure(text=reason + "\nPress Escape to close.", bg="#161d2b")
            return
        try:
            received, crop = self.capture.frames.get_nowait()
            if received >= self.ready:
                self.crops.append(crop)
        except queue.Empty:
            pass
        if len(self.crops) == self.args.frames:
            self.rows.append(self.sequence[self.position] | measure_patch(self.crops))
            self.show_next()
        else:
            self.root.after(40, self.check_frames)

    def close(self):
        self.capture.done.set()
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--roi", type=float, nargs=4, default=(.35, .35, .65, .65),
                        metavar=("LEFT", "TOP", "RIGHT", "BOTTOM"))
    parser.add_argument("--settle", type=float, default=2)
    parser.add_argument("--frames", type=int, default=7)
    parser.add_argument("--sequence", type=Path)
    parser.add_argument("--device", type=Path, required=True, help="local JSON metadata and reference conditions")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--fixed", action="store_true", help="request existing preview ae=off and awb=off options")
    args = parser.parse_args()
    a, b, c, d = args.roi
    if (not 0 <= a < c <= 1 or not 0 <= b < d <= 1 or c-a < .02 or d-b < .02
            or not 1 <= args.port <= 65535 or not 0.5 <= args.settle <= 15 or not 3 <= args.frames <= 15):
        parser.error("Invalid port, ROI, settle time, or frames per target.")
    if args.report.resolve() == args.profile.resolve() or args.report.exists() or args.profile.exists():
        parser.error("Select distinct new output paths.")
    with args.device.open("rb") as source:
        raw = source.read(16385)
    if len(raw) > 16384:
        parser.error("Device metadata exceeds 16 KiB.")
    device = json.loads(raw)
    keys = {"hardware", "sensor", "firmware", "module_sha256", "reference_conditions"}
    if not isinstance(device, dict) or not keys <= device.keys():
        parser.error("Record hardware, sensor, firmware, module_sha256, and reference_conditions.")
    device = {key: device[key] for key in keys} | {"existing_control_override": args.fixed}
    root = tk.Tk()
    Calibration(root, args, read_sequence(args.sequence), device)
    root.mainloop()


if __name__ == "__main__":
    main()
