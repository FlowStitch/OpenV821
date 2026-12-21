#!/bin/sh
# Build the staged hash applet from the same audited BusyBox source as v821-httpd.
set -eu
[ "$#" -eq 2 ] || { echo "Usage: sh $0 CROSS_PREFIX NEW_BUILD_DIRECTORY" >&2; exit 2; }
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mkdir -- "$2"
out=$(CDPATH= cd -- "$2" && pwd)
tar -xjf "$root/third-party/busybox/busybox-1.37.0.tar.bz2" -C "$out"
source="$out/busybox-1.37.0"
cd "$source"
make CROSS_COMPILE="$1" allnoconfig
sed -i 's/^# CONFIG_STATIC is not set$/CONFIG_STATIC=y/; s/^# CONFIG_LFS is not set$/CONFIG_LFS=y/; s/^# CONFIG_SHA256SUM is not set$/CONFIG_SHA256SUM=y/' .config
make CROSS_COMPILE="$1" oldconfig </dev/null
make CROSS_COMPILE="$1" -j "${JOBS:-2}"
cp busybox "$out/busybox"
