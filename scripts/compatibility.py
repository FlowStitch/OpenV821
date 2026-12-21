#!/usr/bin/env python3
"""Match reported hardware and exact original module hashes without guessing."""

import argparse
import json
from pathlib import Path

from prepare_modules import PATCHES

REGISTRY = PATCHES.with_name("compatibility.json")
IDENTITY = ("board", "soc", "architecture", "kernel", "firmware_target")
HARDWARE = IDENTITY[:3]


def identify(observed):
    try:
        if not isinstance(observed, dict):
            raise ValueError("Expected an object.")
        if observed.get("error"):
            return {"state": "detection-failure"}
        missing = [name for name in IDENTITY if not observed.get(name)]
        if missing:
            return {"state": "incomplete-identification", "missing": missing}
        if any(not isinstance(observed[name], str) for name in IDENTITY):
            raise ValueError("Identity fields must be strings.")
        registry = json.loads(REGISTRY.read_bytes())
        if registry["schema_version"] != 1:
            raise ValueError("Unsupported registry schema.")
        hardware = [profile for profile in registry["profiles"]
                    if all(observed[field] == profile["identity"][field] for field in HARDWARE)]
        if not hardware:
            return {"state": "unsupported-hardware"}
        matches = []
        missing_hashes = set()
        for profile in hardware:
            if any(observed[field] != profile["identity"][field] for field in IDENTITY):
                continue
            patch_map = profile["patch_map"]
            if Path(patch_map).name != patch_map:
                raise ValueError("Invalid patch map filename.")
            spec = json.loads(REGISTRY.with_name(patch_map).read_bytes())
            hashes = observed.get("module_sha256", {})
            if not isinstance(hashes, dict):
                raise ValueError("Module hashes must be an object.")
            required = {module["source"]: module["stock_sha256"] for module in spec["modules"]}
            if any(name in hashes and hashes[name] != digest for name, digest in required.items()):
                continue
            missing = required.keys() - hashes.keys()
            if missing:
                missing_hashes.update(missing)
            else:
                matches.append(profile)
        if len(matches) == 1:
            return {"state": matches[0]["qualification"], "profile": matches[0]["id"]}
        if len(matches) > 1:
            return {"state": "detection-failure", "error": "Ambiguous profile match."}
        if missing_hashes:
            return {"state": "incomplete-identification", "missing": sorted(missing_hashes)}
        return {"state": "unknown-firmware"}
    except (OSError, KeyError, TypeError, ValueError) as error:
        return {"state": "detection-failure", "error": str(error)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        with args.report.open("rb") as source:
            raw = source.read(65537)
        if len(raw) > 65536:
            raise ValueError("Compatibility report exceeds 64 KiB.")
        report = identify(json.loads(raw))
    except (OSError, ValueError) as error:
        report = {"state": "detection-failure", "error": str(error)}
    print(json.dumps(report))
    return 0 if report["state"] in {"qualified", "known-unqualified"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
