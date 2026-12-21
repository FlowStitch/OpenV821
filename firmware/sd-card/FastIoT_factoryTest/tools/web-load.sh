#!/bin/sh
umask 077
DEV=/media/FastIoT_factoryTest
WEB=/tmp/v821-www
IP=$1
[ -n "$IP" ] || exit 1

cp "$DEV/tools/v821-httpd" /tmp/v821-httpd || exit 1
chmod 700 /tmp/v821-httpd || exit 1
ln -sf /tmp/v821-httpd /tmp/httpd || exit 1

mkdir -p "$WEB/cgi-bin" || exit 1
cp "$DEV/www/index.html" "$WEB/index.html" || exit 1
for name in gpio ptz mjpeg; do
    cp "$DEV/www/cgi-bin/$name" "$WEB/cgi-bin/$name" || exit 1
    chmod 700 "$WEB/cgi-bin/$name" || exit 1
done
cat /proc/sys/kernel/random/uuid > "$WEB/token.txt" || exit 1

/tmp/httpd -p 127.0.0.1:8080 -h "$WEB" || exit 1
/tmp/dropbear -s -k -r /tmp/ssh_host_ed25519_key \
    -P /tmp/dropbear-web.pid -p "$IP:2223" || exit 1
echo "V821 web console ready"
