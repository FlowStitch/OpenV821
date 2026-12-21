#!/bin/sh
set -eu
[ "$#" -eq 4 ] || {
    echo "Usage: sh $0 CROSS_GCC JPEG_SOURCE JPEG_CMAKE_BUILD NEW_OUTPUT_DIR" >&2
    exit 2
}
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mkdir -- "$4"
out=$(CDPATH= cd -- "$4" && pwd)
source="$root/firmware/sd-card/FastIoT_factoryTest/www"
mkdir -p "$out/FastIoT_factoryTest/www/cgi-bin"
"$1" -O2 -static -s -I"$2/src" -I"$3" "$root/src/video/v821-mjpeg-auto2.c" \
    "$3/libjpeg.a" -o "$out/FastIoT_factoryTest/www/cgi-bin/mjpeg"
cp "$source/cgi-bin/ptz" "$out/FastIoT_factoryTest/www/cgi-bin/ptz"
cp "$source/index.html" "$out/FastIoT_factoryTest/www/index.html"
(
    cd "$out"
    sha256sum FastIoT_factoryTest/www/cgi-bin/mjpeg FastIoT_factoryTest/www/cgi-bin/ptz \
        FastIoT_factoryTest/www/index.html > SHA256SUMS
)
