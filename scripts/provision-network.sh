#!/bin/sh
# Run only with a site-qualified backend from a dedicated setup bootstrap.
set -eu
export LC_ALL=C

die() {
    printf '%s\n' "$1" >&2
    exit 1
}

if [ "$#" -lt 4 ]; then
    die "Usage: provision-network.sh BACKEND setup AP_SSID_FILE AP_KEY_FILE"
fi
backend=$1
operation=$2
ap_ssid=$3
ap_key=$4
shift 4
case "$backend" in /*) ;; *) die "Backend must be an absolute executable path" ;; esac
[ -f "$backend" ] && [ -x "$backend" ] || die "Backend unavailable"
umask 077

valid_line() {
    [ -f "$1" ] && [ ! -L "$1" ] &&
        [ "$(wc -c < "$1")" -le "$(($3 + 1))" ] &&
        awk -v lo="$2" -v hi="$3" '
            NR != 1 || length < lo || length > hi || /[[:cntrl:]]/ { bad = 1 }
            END { exit (NR != 1 || bad) }
        ' "$1"
}

run() {
    "$backend" "$@" >/dev/null 2>&1
}

start_setup() {
    run isolate &&
        run ap-start "$ap_ssid" "$ap_key" &&
        run dhcp-start &&
        run assert-isolated && return 0
    # Both operations are idempotent and scoped to the setup services.
    run dhcp-stop || :
    run ap-stop || :
    return 1
}

valid_line "$ap_ssid" 1 32 || die "Invalid setup network name"
valid_line "$ap_key" 16 63 || die "Invalid per-installation setup passphrase"

case "$operation" in
    setup)
        [ "$#" -eq 0 ] || die "Unexpected setup argument"
        start_setup || die "Setup AP startup failed"
        printf '%s\n' setup-ready
        ;;
    station)
        [ "$#" -eq 3 ] || die "Station requires SSID file, passphrase file and timeout"
        valid_line "$1" 1 32 || die "Invalid station network name"
        valid_line "$2" 8 63 || die "Invalid station passphrase"
        case "$3" in
            [1-9]|[1-8][0-9]|90) ;;
            *) die "Timeout must be between 1 and 90 seconds" ;;
        esac
        run dhcp-stop && run ap-stop || die "Setup teardown failed"
        if run station-start "$1" "$2" && run station-wait "$3" && run assert-isolated; then
            printf '%s\n' station-ready
            exit 0
        fi
        run station-stop || die "Station teardown failed. Use the SD fallback."
        start_setup || die "Recovery AP failed. Use the SD fallback."
        printf '%s\n' station-failed-recovery-ready
        exit 3
        ;;
    *) die "Unknown provisioning operation" ;;
esac
