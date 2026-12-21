#!/usr/bin/env python3
"""Build the public ZIP, or assemble a separate private ZIP with matching modules."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
SD = "firmware/sd-card/"
DEPLOYMENT = "FastIoT_factoryTest/"


def read_file(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file at {path}")
    return path.read_bytes()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def archive_entries(manifest, modules):
    entries = {}
    for row in manifest["baseline"]:
        if row["status"] != "included":
            continue
        name = row["path"]
        data = read_file(ROOT / SD / name)
        if "sha256" in row and digest(data) != row["sha256"]:
            raise ValueError(f"SHA-256 mismatch: {name}")
        entries[f"sd-card/{name}"] = (data, row["mode"])
    for row in manifest.get("sd_assets", []):
        name = row["path"]
        if f"sd-card/{name}" in entries:
            raise ValueError(f"Duplicate SD member: {name}")
        entries[f"sd-card/{name}"] = (read_file(ROOT / SD / name), row["mode"])
    for name in manifest["support_files"]:
        entries[name] = (read_file(ROOT / name), "0644")

    if modules:
        specs = json.loads((ROOT / "firmware/patches/modules.json").read_text(encoding="utf-8"))
        for spec in specs["modules"]:
            name = spec["output"]
            data = read_file(modules / name)
            if digest(data) != spec["patched_sha256"]:
                raise ValueError(f"SHA-256 mismatch: {name}")
            entries[f"sd-card/{DEPLOYMENT}{name}"] = (data, "0644")
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--modules", type=Path, help="include verified local modules in a private ZIP")
    args = parser.parse_args()
    try:
        manifest = json.loads((ROOT / "firmware/deployment-manifest.json").read_text(encoding="utf-8"))
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        entries = archive_entries(manifest, args.modules)
        checksums = "".join(f"{digest(data)}  {name}\n" for name, (data, _) in sorted(entries.items()))
        entries["SHA256SUMS"] = (checksums.encode("utf-8"), "0644")

        prefix = "private-" if args.modules else ""
        filename = f"{prefix}allwinner-v821-sd-{version}.zip"
        args.output_dir.mkdir(parents=True, exist_ok=True)
        output = args.output_dir / filename
        with ZipFile(output, "w", compression=ZIP_STORED) as archive:
            for name, (data, mode) in sorted(entries.items()):
                entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = (0o100000 | int(mode, 8)) << 16
                archive.writestr(entry, data)
        checksum = digest(output.read_bytes())
        output.with_name(filename + ".sha256").write_bytes(f"{checksum}  {filename}\n".encode("ascii"))
        print(f"{checksum}  {filename}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
