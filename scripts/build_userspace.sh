#!/bin/sh
# Rebuild the project's C executables and the baseline BusyBox HTTP server.
set -eu

if [ "$#" -ne 3 ]; then
    echo "Usage: sh scripts/build_userspace.sh CROSS_PREFIX LIBJPEG_TURBO_SOURCE NEW_OUTPUT_DIR" >&2
    exit 2
fi
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
CROSS=$1
JPEG_SOURCE=$(CDPATH= cd -- "$2" && pwd)
mkdir -- "$3"
OUT=$(CDPATH= cd -- "$3" && pwd)
CC=${CROSS}gcc
JOBS=${JOBS:-2}

cmake -S "$JPEG_SOURCE" -B "$OUT/jpeg" -DCMAKE_SYSTEM_NAME=Linux \
    -DCMAKE_SYSTEM_PROCESSOR=riscv32 -DCMAKE_C_COMPILER="$CC" \
    -DCMAKE_BUILD_TYPE=Release -DENABLE_SHARED=OFF -DENABLE_STATIC=ON \
    -DWITH_SIMD=OFF -DWITH_TURBOJPEG=OFF
cmake --build "$OUT/jpeg" --target jpeg-static --parallel "$JOBS"

"$CC" -O2 -static -I"$JPEG_SOURCE/src" -I"$OUT/jpeg" \
    "$ROOT/src/video/v821-mjpeg-auto2.c" "$OUT/jpeg/libjpeg.a" -o "$OUT/mjpeg"
"$CC" -O2 -static -s "$ROOT/src/ptz/v821-ptz.c" -o "$OUT/v821-ptz"
"$CC" -O2 -static -s "$ROOT/src/diagnostics/v821-fps-720p.c" -o "$OUT/v821-fps-720p"
"$CC" -O2 -static -nostdlib -ffreestanding -fno-stack-protector "$ROOT/src/diagnostics/v821-probe.c" -o "$OUT/v821-probe"

BUSYBOX="$ROOT/third-party/busybox"
tar -xjf "$BUSYBOX/busybox-1.37.0.tar.bz2" -C "$OUT"
BB="$OUT/busybox-1.37.0"
cp "$BUSYBOX/busybox.config" "$BB/.config"
make -C "$BB" CROSS_COMPILE="$CROSS" oldconfig </dev/null
make -C "$BB" CROSS_COMPILE="$CROSS" -j "$JOBS"
cp "$BB/busybox" "$OUT/v821-httpd"
