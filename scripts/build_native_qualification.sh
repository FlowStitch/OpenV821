#!/bin/sh
set -eu
if [ "$#" -ne 2 ]; then
    echo "Usage: sh $0 RISCV32_CROSS_PREFIX NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
scratch=$(mktemp -d)
mkdir -- "$2"
output=$(CDPATH= cd -- "$2" && pwd)
mkdir -p "$output/openv821-bootstrap/bin"

python3 "$root/scripts/build_module_preparer.py" --cc "$1gcc" \
    --output "$output/openv821-bootstrap/v821-prepare-modules"
sh "$root/scripts/build_bootstrap_busybox.sh" "$1" "$scratch/busybox-build"
cp "$scratch/busybox-build/busybox" "$output/openv821-bootstrap/bin/busybox"
cp "$root/firmware/patches/compatibility.json" "$output/compatibility.json"
cp "$root/firmware/patches/modules.json" "$output/modules.json"
cp "$root/docs/installation/NATIVE-MODULE-PREPARATION.md" "$output/QUALIFICATION.md"
(
    cd "$output"
    sha256sum QUALIFICATION.md compatibility.json modules.json \
        openv821-bootstrap/bin/busybox openv821-bootstrap/v821-prepare-modules > SHA256SUMS
    sha256sum -c SHA256SUMS
)
