#!/bin/sh
# Invoked by the compatible stock system after mounting the SD card at /media.
umask 077
SD=/media
DEV=$SD/FastIoT_factoryTest

fail() {
    echo "V821 startup stopped: $1"
    while :; do sleep 60; done
}

for file in "$SD/authorized_keys" "$DEV/wifi-ssid" "$DEV/wifi-passphrase" \
    "$DEV/sp1405_mipi_30fps.ko" "$DEV/vin_v4l2-wb.ko"; do
    [ -s "$file" ] || fail "missing ${file##*/}"
done
SSID=$(tr -d '\r' < "$DEV/wifi-ssid") || fail wifi_ssid
PASSPHRASE=$(tr -d '\r' < "$DEV/wifi-passphrase") || fail wifi_passphrase
[ -n "$SSID" ] && [ "${#SSID}" -le 32 ] &&
    [ "${#PASSPHRASE}" -ge 8 ] && [ "${#PASSPHRASE}" -le 63 ] &&
    [ "$SSID" != REPLACE_WITH_YOUR_SSID ] &&
    [ "$PASSPHRASE" != REPLACE_WITH_YOUR_WIFI_PASSPHRASE ] || fail wifi_configuration

cp "$SD/dropbear" "$SD/dropbearkey" "$SD/scp" /tmp/ || fail ssh_binaries
chmod 700 /tmp/dropbear /tmp/dropbearkey /tmp/scp || fail ssh_permissions
mount -t tmpfs -o mode=0700 tmpfs /root || fail root_mount
mkdir -p /root/.ssh /var/run /dev/pts || fail ssh_directories
chmod 700 /root/.ssh || fail ssh_permissions
cp "$SD/authorized_keys" /root/.ssh/authorized_keys || fail ssh_public_key
chmod 600 /root/.ssh/authorized_keys || fail ssh_permissions

if [ ! -s "$DEV/host_ed25519_key" ]; then
    /tmp/dropbearkey -t ed25519 -f /tmp/host_ed25519_key || fail host_key_generation
    cp /tmp/host_ed25519_key "$DEV/host_ed25519_key.new" || fail host_key_save
    mv "$DEV/host_ed25519_key.new" "$DEV/host_ed25519_key" || fail host_key_save
    sync
fi
cp "$DEV/host_ed25519_key" /tmp/ssh_host_ed25519_key || fail host_key
chmod 600 /tmp/ssh_host_ed25519_key || fail ssh_permissions

ifconfig lo up || fail loopback
wifi -o sta
wifi -a enable
wifi -c "$SSID" "$PASSPHRASE"
unset SSID PASSPHRASE

camera_ip() {
    ifconfig wlan0 2>/dev/null | sed -n 's/.*inet addr:\([^ ]*\).*/\1/p'
}

IP=
i=0
while [ "$i" -lt 40 ]; do
    IP=$(camera_ip)
    [ -n "$IP" ] && break
    i=$((i+1))
    sleep 1
done
[ -n "$IP" ] || fail wifi_connection
ip route del default 2>/dev/null
/tmp/dropbearkey -y -f /tmp/ssh_host_ed25519_key || fail host_key_fingerprint

ISP_MODE=unavailable
VIDEO_MODE=unavailable
if rmmod sunxi_ve && rmmod vin_v4l2 && rmmod sp1405_mipi &&
    insmod "$DEV/sp1405_mipi_30fps.ko"; then
    if insmod "$DEV/vin_v4l2-wb.ko"; then
        ISP_MODE=patched
    elif insmod /system/ko/vin_v4l2.ko; then
        ISP_MODE=stock-fallback
    fi
    if [ "$ISP_MODE" != unavailable ] && insmod /system/ko/sunxi-ve.ko; then
        VIDEO_MODE=loaded
    fi
fi
printf 'isp=%s
video_engine=%s
' "$ISP_MODE" "$VIDEO_MODE" > /tmp/v821-module-status ||
    echo "V821 could not record module status"
printf 'V821 ISP: %s; video engine: %s
' "$ISP_MODE" "$VIDEO_MODE"
sh "$DEV/tools/ptz-load.sh" || echo "PTZ needs calibration or inspection"
WEB_READY=0
if sh "$DEV/tools/web-load.sh"; then
    WEB_READY=1
else
    echo "Dashboard startup failed"
fi

BOUND_IP=
SHELL_PID=
WEB_PID=

stop_listeners() {
    for PID in "$SHELL_PID" "$WEB_PID"; do
        if [ -n "$PID" ]; then
            kill "$PID" 2>/dev/null || :
            wait "$PID" 2>/dev/null || :
        fi
    done
    SHELL_PID=
    WEB_PID=
}
trap stop_listeners EXIT
trap 'exit 0' INT TERM

while :; do
    IP=$(camera_ip)
    if [ "$IP" != "$BOUND_IP" ]; then
        stop_listeners
        BOUND_IP=$IP
        if [ -n "$BOUND_IP" ]; then
            ip route del default 2>/dev/null
            echo "V821 Wi-Fi address: $BOUND_IP"
        fi
    fi
    if [ -n "$BOUND_IP" ]; then
        if [ -z "$SHELL_PID" ] || ! kill -0 "$SHELL_PID" 2>/dev/null; then
            /tmp/dropbear -F -s -j -k -r /tmp/ssh_host_ed25519_key \
                -P /tmp/dropbear.pid -p "$BOUND_IP:2222" &
            SHELL_PID=$!
        fi
        if [ "$WEB_READY" = 1 ] &&
            { [ -z "$WEB_PID" ] || ! kill -0 "$WEB_PID" 2>/dev/null; }; then
            /tmp/dropbear -F -s -k -r /tmp/ssh_host_ed25519_key \
                -P /tmp/dropbear-web.pid -p "$BOUND_IP:2223" &
            WEB_PID=$!
        fi
    fi
    sleep 2
done
