#!/bin/sh
# Production module gate. The qualification package inserts the exact profile
# and original/patched hashes from its verified compatibility registry.
set -eu
umask 077
BOOT=/media/openv821-bootstrap
HASH="$BOOT/bin/busybox"
PAIR=/media/openv821-modules
STOCK=/system/ko

fail() {
    printf 'gate=rejected reason=%s\n' "$1" >&2
    exit 1
}

[ "$(uname -m)" = '@ARCH@' ] || fail architecture
[ "$(uname -r)" = '@KERNEL@' ] || fail kernel
[ "$(tr -d '\000' < /proc/device-tree/model)" = '@SOC@' ] || fail device_tree_model
tr '\000' '\n' < /proc/device-tree/compatible | grep -qx 'allwinner,v821' || fail device_tree_vendor
tr '\000' '\n' < /proc/device-tree/compatible | grep -qx 'riscv,@SOC@' || fail device_tree_soc
TARGET=$(sed -n "s/^DISTRIB_TARGET='\(.*\)'$/\1/p" /etc/openwrt_release)
case "$TARGET" in
    '@TARGET@'|'@TARGET@ Generic') ;;
    *) fail firmware_target ;;
esac
[ -x "$HASH" ] && [ -x "$BOOT/v821-prepare-modules" ] || fail executable_bootstrap_missing

check_hash() {
    [ -f "$1" ] && [ ! -L "$1" ] || fail "expected_regular_file $1"
    LINE=$("$HASH" sha256sum < "$1") || fail "hash_unavailable $1"
    [ "$LINE" = "$2  -" ] || fail "hash_mismatch $1"
    printf 'verified=%s sha256=%s\n' "$1" "$2"
}

check_hash "$STOCK/sp1405_mipi.ko" '@STOCK_SENSOR@'
check_hash "$STOCK/vin_v4l2.ko" '@STOCK_ISP@'
printf 'profile=@PROFILE@ phase=prepare\n'
sync || fail pre_prepare_sync
"$BOOT/v821-prepare-modules" || fail native_preparer
[ -d "$PAIR" ] && [ ! -L "$PAIR" ] || fail output_directory
check_hash "$PAIR/sp1405_mipi_30fps.ko" '@PATCHED_SENSOR@'
check_hash "$PAIR/vin_v4l2-wb.ko" '@PATCHED_ISP@'
sync || fail post_prepare_sync
printf 'gate=verified phase=allow_module_load\n'
