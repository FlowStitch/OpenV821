#!/usr/bin/env python3
"""Generate the native patch table from the repository's verified patch map."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

from prepare_modules import PATCHES, ROOT


def patch_header():
    modules = json.loads(PATCHES.read_bytes())["modules"]
    manifest = json.loads((ROOT / "firmware/deployment-manifest.json").read_bytes())
    sizes = {Path(row["path"]).name: row["baseline_bytes"] for row in manifest["baseline"]
             if row["status"] == "externally required"}
    result = []
    for module in modules:
        source, output = module["source"], module["output"]
        stock, patched = module["stock_sha256"], module["patched_sha256"]
        if not all(re.fullmatch(r"[A-Za-z0-9_-]+\.ko", name) for name in (source, output)):
            raise ValueError("Invalid module filename.")
        if not all(re.fullmatch(r"[0-9a-f]{64}", digest) for digest in (stock, patched)):
            raise ValueError("Invalid module digest.")
        size = sizes[output]
        if not 0 < size <= 512 * 1024:
            raise ValueError("Module exceeds the native buffer limits.")
        offsets = set()
        changes = []
        for offset, old, new in module["changes"]:
            if (offset in offsets or not 0 <= offset < size
                    or not 0 <= old <= 255 or not 0 <= new <= 255):
                raise ValueError("Invalid patch entry.")
            offsets.add(offset)
            changes.append(f"{{{offset}, {old}, {new}}}")
        result.append(f'    {{"{source}", "{output}", {size}, "{stock}", "{patched}", '
                      f"{len(changes)}, (const struct patch[]){{{', '.join(changes)}}}}},")
    return "\n".join(result) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--offline-fixture", action="store_true",
                        help="allow fixture paths and the host sha256sum")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("The output file already exists.")
    with tempfile.TemporaryDirectory(prefix="openv821-patches-") as folder:
        (Path(folder) / "module_patches.inc").write_text(patch_header(), encoding="ascii")
        flags = ["-DV821_OFFLINE_FIXTURE"] if args.offline_fixture else ["-s"]
        subprocess.run([args.cc, "-static", "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        *flags, "-I", folder, str(ROOT / "src/install/v821-prepare-modules.c"),
                        "-o", str(args.output)], check=True)


if __name__ == "__main__":
    main()
