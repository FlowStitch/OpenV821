#!/usr/bin/env python3
"""Create a local, bounded OpenV821 diagnostic archive from owner-selected sources."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

VERSION = "1"
FLASH_BYTES = 8 * 1024 * 1024
CHUNK = 65536
ENDPOINT = re.compile(r"mtd([0-9]{1,2})")
PUBLIC_LABEL = re.compile(r"[A-Za-z0-9_.-]{1,48}")
IDENTITY = {
    "board", "soc", "architecture", "kernel", "firmware_target", "wlan_driver",
    "sensor", "stock_firmware_version", "installer_status",
}
EVENTS = [
    ("kernel-panic", r"kernel panic"), ("oops", r"\boops\b"), ("call-trace", r"call trace"),
    ("out-of-memory", r"out of memory"), ("io-error", r"\bI/O error\b"),
    ("warning", r"\bwarning\b|warn_on"), ("other-fault", r"segmentation fault|\bBUG:"),
]
SOURCES = {
    "sp1405_mipi.ko": ("system/ko/sp1405_mipi.ko", 512 * 1024),
    "vin_v4l2.ko": ("system/ko/vin_v4l2.ko", 512 * 1024),
    "stock.dtb": ("device-tree/stock.dtb", 256 * 1024),
    "isp-rgb.bin": ("system/fw/aw_rgb_bin/isp_param_config.bin", 512 * 1024),
    "isp-ir.bin": ("system/fw/aw_ir_bin/isp_param_config.bin", 512 * 1024),
}


def open_regular(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError("Expected a regular input file.")
    return os.fdopen(fd, "rb")


def bounded_json(path):
    with open_regular(path) as source:
        data = source.read(65537)
    if len(data) > 65536:
        raise ValueError("Input JSON exceeds 64 KiB.")
    return json.loads(data)


def skim_logs(path):
    """Keep only allowlisted classifications and relative kernel timestamps."""
    events = []
    with open_regular(path) as source:
        data = source.read(512 * 1024 + 1)
    for line in data[:512 * 1024].decode("utf-8", "replace").splitlines():
        for category, expression in EVENTS:
            if re.search(expression, line, flags=re.IGNORECASE):
                timestamp = re.match(r"^\s*\[\s*(\d{1,8}(?:\.\d{1,8})?)\]", line)
                events.append({"category": category, "seconds": timestamp[1] if timestamp else None})
                break
        if len(events) == 300:
            break
    return {"events": events, "truncated": len(data) > 512 * 1024 or len(events) == 300}


def partition_layout(value):
    if not isinstance(value, list) or len(value) > 32:
        raise ValueError("Invalid partition list.")
    ids = set()
    exported = []
    for row in value:
        ident, name = row.get("device"), row.get("name")
        offset, size = row.get("offset"), row.get("size")
        if (not isinstance(ident, str) or not ENDPOINT.fullmatch(ident) or ident in ids
                or not isinstance(name, str) or not PUBLIC_LABEL.fullmatch(name)
                or type(offset) is not int or type(size) is not int
                or offset < 0 or size < 0 or offset + size > FLASH_BYTES):
            raise ValueError("Invalid or ambiguous partition entry.")
        ids.add(ident)
        exported.append({"device": ident, "name": name, "offset": offset, "size": size})
    gaps, overlaps = [], []
    end = 0
    for row in sorted(exported, key=lambda item: item["offset"]):
        offset, size = row["offset"], row["size"]
        if size == 0:
            continue
        if offset > end:
            gaps.append([end, offset])
        elif offset < end:
            overlaps.append([offset, min(end, offset + size)])
        end = max(end, offset + size)
    if end < FLASH_BYTES:
        gaps.append([end, FLASH_BYTES])
    return {"partitions": exported, "gaps": gaps, "overlaps": overlaps}


def read_mtd(root, partition, fixture):
    ident = partition["device"]
    if fixture:
        return open_regular(root / ident)
    index = int(ENDPOINT.fullmatch(ident)[1])
    sysfs = Path("/sys/class/mtd") / ident
    for key in ("size", "offset"):
        if int((sysfs / key).read_text().strip(), 0) != partition[key]:
            raise ValueError("Live MTD size or offset is inconsistent with the approved map.")
    if (sysfs / "name").read_text().strip() != partition["name"]:
        raise ValueError("Live MTD partition name is inconsistent with the approved map.")
    fd = os.open(root / (ident + "ro"), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    info = os.fstat(fd)
    if not stat.S_ISCHR(info.st_mode) or (os.major(info.st_rdev), os.minor(info.st_rdev)) != (90, 2*index+1):
        os.close(fd)
        raise ValueError("Expected the matching read-only MTD character device.")
    return os.fdopen(fd, "rb")


def stream_member(archive, path, source, limit, *, exact=False):
    digest = hashlib.sha256()
    total = 0
    with archive.open(path, "w") as output:
        while total < limit:
            block = source.read(min(CHUNK, limit - total))
            if not block:
                break
            output.write(block)
            digest.update(block)
            total += len(block)
        complete = not source.read(1) and (not exact or total == limit)
    return {"path": path, "bytes": total, "sha256": digest.hexdigest(), "complete": complete}


def sanitized_report(observed, layout, logs, stock_root, failures):
    report = {key: value for key, value in observed.items()
              if key in IDENTITY and isinstance(value, str) and
              re.fullmatch(r"[A-Za-z0-9 ./_-]{1,72}", value)}
    for key in sorted(IDENTITY.difference(report)):
        failures.append({"source": key, "error": "unavailable"})
    observed_memory = observed.get("memory_kib", {})
    memory = {key: observed_memory[key] for key in
              ("MemTotal", "MemAvailable", "CmaTotal", "CmaFree", "Slab", "SUnreclaim")
              if isinstance(observed_memory, dict) and type(observed_memory.get(key)) is int
              and 0 <= observed_memory[key] <= 1024 * 1024}
    hashes = {}
    for name in ("sp1405_mipi.ko", "vin_v4l2.ko"):
        relative, limit = SOURCES[name]
        try:
            if stock_root is None:
                raise ValueError
            with open_regular(stock_root / relative) as source:
                data = source.read(limit + 1)
            if not 0 < len(data) <= limit:
                raise ValueError
            hashes[name] = hashlib.sha256(data).hexdigest()
        except (OSError, ValueError):
            failures.append({"source": name, "error": "module hash unavailable"})
    kernels = {}
    for label, path in logs.items():
        try:
            kernels[label] = skim_logs(path)
        except OSError:
            failures.append({"source": label, "error": "log unavailable"})
    return report | {"memory_kib": memory, "module_sha256": hashes,
                     "kernel_events": kernels, "partition_layout": layout}


def collect(args):
    if args.level == 2 and args.consent != "PRIVATE DEVELOPMENT EXPORT":
        raise ValueError("Confirm with --consent 'PRIVATE DEVELOPMENT EXPORT'.")
    if args.level == 3 and args.consent != "PRIVATE RAW FIRMWARE":
        raise ValueError("Firmware can contain credentials, identifiers, tokens, keys, and proprietary code."
                         " Confirm with --consent 'PRIVATE RAW FIRMWARE'.")
    if args.level == 3 and not args.layout:
        raise ValueError("Supply the independently checked MTD partition layout.")
    if args.level == 3 and not args.mtd_fixture and not args.linux_mtd_read:
        raise ValueError("Select offline partition fixtures or explicitly request read-only Linux MTD.")
    info = bounded_json(args.report)
    if not isinstance(info, dict):
        raise ValueError("Expected an identification object.")
    layout = partition_layout(bounded_json(args.layout)) if args.layout else None
    needed = max(256 * 1024, {1: 0, 2: sum(limit for _, limit in SOURCES.values()),
                             3: sum(row["size"] for row in layout["partitions"])
                             if layout else 0}[args.level] + 256 * 1024)
    if shutil.disk_usage(args.output).free < needed:
        raise ValueError("Insufficient free destination space.")
    logs = {label: path for label, path in (("boot", args.boot_log), ("kernel", args.kernel_log)) if path}
    failures = []
    files = []
    if layout is None:
        failures.append({"source": "partition_layout", "error": "unavailable"})
    for label in {"boot", "kernel"} - logs.keys():
        failures.append({"source": label, "error": "log unavailable"})
    report = sanitized_report(info, layout, logs, args.stock_root, failures)
    artifact = None
    try:
        with tempfile.NamedTemporaryFile(prefix=f"openv821-level{args.level}-", suffix=".zip",
                                         dir=args.output, delete=False) as destination:
            artifact = Path(destination.name)
            with ZipFile(destination, "w", compression=ZIP_DEFLATED) as archive:
                data = json.dumps(report, sort_keys=True).encode()
                archive.writestr("compatibility.json", data)
                files.append({"path": "compatibility.json", "bytes": len(data),
                              "sha256": hashlib.sha256(data).hexdigest(), "complete": True})
                if args.level == 2:
                    collect_extended(archive, args.stock_root, files, failures)
                elif args.level == 3:
                    collect_partitions(archive, args.mtd_fixture, layout, files, failures)
                manifest = {"tool_version": VERSION, "level": args.level, "complete": not failures,
                            "files": files, "collection_failures": failures}
                manifest_bytes = json.dumps(manifest, indent=2, sort_keys=True).encode()
                archive.writestr("manifest.json", manifest_bytes)
                checksums = [f'{row["sha256"]}  {row["path"]}' for row in files]
                checksums.append(f'{hashlib.sha256(manifest_bytes).hexdigest()}  manifest.json')
                archive.writestr("SHA256SUMS", "\n".join(checksums) + "\n")
            destination.flush()
            os.fsync(destination.fileno())
    except (OSError, ValueError):
        if artifact:
            artifact.unlink(missing_ok=True)
        raise
    return artifact, manifest["complete"]


def collect_extended(archive, root, files, failures):
    for name, (relative, limit) in SOURCES.items():
        try:
            if root is None or not (root / relative).resolve().is_relative_to(root.resolve()):
                raise ValueError
            with open_regular(root / relative) as source:
                item = stream_member(archive, f"private/{name}", source, limit)
            files.append(item | {"source": relative})
            if not item["complete"]:
                raise ValueError
        except (OSError, ValueError):
            failures.append({"source": relative, "error": "unavailable or exceeded size limit"})


def collect_partitions(archive, fixture, layout, files, failures):
    for partition in layout["partitions"]:
        if partition["size"] == 0:
            continue
        ident = partition["device"]
        try:
            with read_mtd(fixture or Path("/dev"), partition, fixture is not None) as source:
                item = stream_member(archive, f"private/{ident}.bin", source, partition["size"],
                                     exact=True)
            files.append(item | {"source": ident, "offset": partition["offset"],
                                 "declared_size": partition["size"]})
            if not item["complete"]:
                raise ValueError
        except (OSError, ValueError):
            failures.append({"source": ident, "error": "unavailable or partition size mismatch"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--level", choices=(1, 2, 3), type=int, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--layout", type=Path)
    parser.add_argument("--boot-log", type=Path)
    parser.add_argument("--kernel-log", type=Path)
    parser.add_argument("--stock-root", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--mtd-fixture", type=Path)
    modes.add_argument("--linux-mtd-read", action="store_true")
    parser.add_argument("--consent")
    try:
        path, complete = collect(parser.parse_args())
    except (OSError, ValueError, AttributeError) as error:
        parser.exit(2, f"Collection failed: {error}\n")
    print(json.dumps({"filename": path.name, "complete": complete}))
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
