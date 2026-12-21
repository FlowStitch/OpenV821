#!/usr/bin/env python3
"""Decode optional private monitor samples without accessing a camera."""

import argparse
import json
from pathlib import Path

from PIL import Image


def validate(directory):
    good = 0
    failed = []
    for path in sorted(directory.glob("frame-*.jpg")):
        try:
            if (path.is_symlink() or not path.is_file() or path.stat().st_size > 512 * 1024):
                raise ValueError("Unexpected sample type or size.")
            with Image.open(path, formats=("JPEG",)) as image:
                if image.size != (640, 360):
                    raise ValueError("Unexpected frame dimensions.")
                image.load()
            good += 1
        except (OSError, ValueError, Image.DecompressionBombError):
            failed.append(path.name)
    return {"decoded": good, "failed": failed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("samples", type=Path)
    args = parser.parse_args()
    if not args.samples.is_dir():
        parser.error("Expected a private JPEG sample directory.")
    result = validate(args.samples)
    print(json.dumps(result))
    return 1 if result["failed"] or not result["decoded"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
