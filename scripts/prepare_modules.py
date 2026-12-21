#!/usr/bin/env python3
"""Reconstruct the two modules for the documented owner-supplied stock firmware."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
PATCHES = ROOT / "firmware/patches/modules.json"


def verify(data, expected, label):
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected:
        raise ValueError(f"{label}: expected SHA-256 {expected}, got {digest}")


def patched_modules(specification, stock_image, stock_modules):
    if stock_image:
        image = specification["stock_image"]
        verify(stock_image.read_bytes(), image["sha256"], stock_image.name)

    result = {}
    for spec in specification["modules"]:
        name = spec["source"]
        if stock_image:
            source = subprocess.check_output([
                "unsquashfs", "-o", str(image["squashfs_offset"]),
                "-cat", str(stock_image.resolve()), f"ko/{name}",
            ])
        else:
            source = (stock_modules / name).read_bytes()
        verify(source, spec["stock_sha256"], name)

        patched = bytearray(source)
        for offset, old, new in spec["changes"]:
            if patched[offset] != old:
                raise ValueError(f"{name}: unexpected original byte at 0x{offset:x}")
            patched[offset] = new
        verify(patched, spec["patched_sha256"], spec["output"])
        result[spec["output"]] = patched
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--stock-image", type=Path, help="owner's matching 8 MiB SPI read")
    inputs.add_argument("--stock-modules", type=Path, help="directory with matching stock modules")
    parser.add_argument("--output", type=Path, required=True, help="new directory for patched modules")
    args = parser.parse_args()

    try:
        specification = json.loads(PATCHES.read_text(encoding="utf-8"))
        artifacts = patched_modules(specification, args.stock_image, args.stock_modules)
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in artifacts.items():
            (args.output / name).write_bytes(data)
            print(f"{hashlib.sha256(data).hexdigest()}  {name}")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
