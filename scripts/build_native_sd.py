#!/usr/bin/env python3
"""Prepare a minimal, credential-free physical SD qualification payload."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
FACTORY = "FastIoT_factoryTest/factory.sh"
RELEASE_SHA = "e73dd6430747de380040a4d8378dffc0984b7ad936e8a39bebf132f9cc88e001"
NATIVE_SHA = "3c412dd271f6e34570578f0b9862a61721d1e8f19aa21651611a1db55fe47854"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified_members(path, expected):
    if digest(path.read_bytes()) != expected:
        raise ValueError(f"Unapproved archive: {path.name}")
    with ZipFile(path) as archive:
        listed = [row.split("  ", 1) for row in archive.read("SHA256SUMS").decode("ascii").splitlines()]
        hashes = {name: value for value, name in listed}
        if len(listed) != len(hashes) or sorted([*hashes, "SHA256SUMS"]) != sorted(archive.namelist()):
            raise ValueError(f"Invalid archive inventory: {path.name}")
        members = {name: archive.read(name) for name in hashes}
        if any(digest(value) != hashes[name] for name, value in members.items()):
            raise ValueError(f"Internal archive verification failed: {path.name}")
    return members


def edit_factory(original):
    original_modules = '''    "$DEV/sp1405_mipi_30fps.ko" "$DEV/vin_v4l2-wb.ko"; do'''
    credentials = '''for file in "$SD/authorized_keys" "$DEV/wifi-ssid" "$DEV/wifi-passphrase" \\
''' + original_modules
    replacement = '''for file in "$SD/authorized_keys" "$DEV/wifi-ssid" "$DEV/wifi-passphrase"; do'''
    if original.count(credentials) != 1:
        raise ValueError("Unexpected qualified factory input list")
    factory = original.replace(credentials, replacement)
    marker = "ISP_MODE=unavailable\nVIDEO_MODE=unavailable\n"
    if factory.count(marker) != 1:
        raise ValueError("Unexpected qualified module startup block")
    factory = factory.replace(marker, '''BOOT="$SD/openv821-bootstrap"
LOG="$BOOT/startup.log"
PREPARED="$SD/openv821-modules"

# A previous boot is retained for reporting across the next power cycle.
log_boot() {
    printf '%s\\n' "$*" >> "$LOG" || echo "Native bootstrap log write failed" >&2
    printf '%s\\n' "$*"
}

ISP_MODE=unavailable
VIDEO_MODE=unavailable
NATIVE_READY=0
if [ -f "$LOG" ] && ! mv -f "$LOG" "$BOOT/previous-startup.log"; then
    echo "Native bootstrap cannot rotate its log" >&2
elif printf 'boot_id=%s\\nphase=compatibility\\n' "$(cat /proc/sys/kernel/random/boot_id)" > "$LOG"; then
    if sh "$BOOT/native-prepare.sh" >> "$LOG" 2>&1; then
        NATIVE_READY=1
    else
        log_boot "phase=recovery gate=rejected stock_modules=preserved ssh=recovery"
        sync
    fi
else
    echo "Native bootstrap cannot record a preparation log" >&2
fi
''')
    factory = factory.replace("if rmmod sunxi_ve &&", 'if [ "$NATIVE_READY" = 1 ] && rmmod sunxi_ve &&')
    factory = factory.replace("$DEV/sp1405_mipi_30fps.ko", "$PREPARED/sp1405_mipi_30fps.ko")
    factory = factory.replace("$DEV/vin_v4l2-wb.ko", "$PREPARED/vin_v4l2-wb.ko")
    before = '''sh "$DEV/tools/ptz-load.sh" || echo "PTZ needs calibration or inspection"
WEB_READY=0
if sh "$DEV/tools/web-load.sh"; then
    WEB_READY=1
else
    echo "Dashboard startup failed"
fi'''
    after = '''WEB_READY=0
if [ "$NATIVE_READY" = 1 ] && [ "$ISP_MODE" = patched ] && [ "$VIDEO_MODE" = loaded ]; then
    sh "$DEV/tools/ptz-load.sh" || log_boot "ptz=needs_inspection"
    if sh "$DEV/tools/web-load.sh"; then
        WEB_READY=1
    else
        log_boot "dashboard=startup_failed"
    fi
fi
log_boot "phase=runtime native_ready=$NATIVE_READY isp=$ISP_MODE video_engine=$VIDEO_MODE dashboard_ready=$WEB_READY"
sync'''
    if factory.count(before) != 1:
        raise ValueError("Unexpected qualified dashboard startup block")
    factory = factory.replace(before, after)
    return factory.encode("ascii")


def build(release_path, native_path):
    release = verified_members(release_path, RELEASE_SHA)
    native = verified_members(native_path, NATIVE_SHA)
    registry, patch_map = (json.loads(native[name]) for name in ("compatibility.json", "modules.json"))
    profile, = registry["profiles"]
    identity = profile["identity"]
    modules = {m["source"]: m for m in patch_map["modules"]}
    substitutions = {
        "ARCH": identity["architecture"], "SOC": identity["soc"], "KERNEL": identity["kernel"],
        "TARGET": identity["firmware_target"], "PROFILE": profile["id"],
        "STOCK_SENSOR": modules["sp1405_mipi.ko"]["stock_sha256"],
        "STOCK_ISP": modules["vin_v4l2.ko"]["stock_sha256"],
        "PATCHED_SENSOR": modules["sp1405_mipi.ko"]["patched_sha256"],
        "PATCHED_ISP": modules["vin_v4l2.ko"]["patched_sha256"],
    }
    if not all(re.fullmatch(r"[A-Za-z0-9./_-]+", value) for value in substitutions.values()):
        raise ValueError("Unsafe compatibility profile value")
    template = (ROOT / "src/install/physical-sd/native-prepare.sh").read_text(encoding="ascii")
    script = re.sub(r"@([A-Z_]+)@", lambda match: substitutions[match[1]], template)
    runtime = {name.removeprefix("sd-card/"): data for name, data in release.items() if name.startswith("sd-card/")}
    if len(runtime) != 17 or any(name.endswith(".ko") for name in runtime):
        raise ValueError("Unexpected qualified SD runtime inventory")
    runtime[FACTORY] = edit_factory(runtime[FACTORY].decode("ascii"))
    runtime["openv821-bootstrap/native-prepare.sh"] = script.encode("ascii")
    for name in ("compatibility.json", "modules.json"):
        runtime[f"openv821-bootstrap/{name}"] = native[name]
    for name in ("openv821-bootstrap/v821-prepare-modules", "openv821-bootstrap/bin/busybox"):
        runtime[name] = native[name]
    runtime["SHA256SUMS"] = "".join(f"{digest(data)}  {name}\n" for name, data in sorted(runtime.items())).encode("ascii")
    return runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", required=True, type=Path)
    parser.add_argument("--native", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    payload = build(args.release, args.native)
    args.output.mkdir(parents=True)
    for name, data in sorted(payload.items()):
        path = args.output / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print(f"{len(payload) - 1} verified payload files staged at {args.output}")


if __name__ == "__main__":
    main()
