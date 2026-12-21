#!/bin/sh
umask 077
DEV=/media/FastIoT_factoryTest
WEB=/tmp/v821-www

cp "$DEV/tools/v821-httpd" /tmp/v821-httpd || exit 1
chmod 700 /tmp/v821-httpd || exit 1
ln -sf /tmp/v821-httpd /tmp/httpd || exit 1

mkdir -p "$WEB/cgi-bin" "$WEB/ui" || exit 1
cp "$DEV/www/index.html" "$WEB/index.html" || exit 1
for name in gpio ptz mjpeg device; do
    cp "$DEV/www/cgi-bin/$name" "$WEB/cgi-bin/$name" || exit 1
    chmod 700 "$WEB/cgi-bin/$name" || exit 1
done
for name in api.js capabilities.json components.js console.css console.js icons.svg theme.css; do
    cp "$DEV/www/ui/$name" "$WEB/ui/$name" || exit 1
done
cat /proc/sys/kernel/random/uuid > "$WEB/token.txt" || exit 1

printf '.json:application/json\n' > /tmp/v821-httpd.conf || exit 1
/tmp/httpd -p 127.0.0.1:8080 -h "$WEB" -c /tmp/v821-httpd.conf || exit 1
echo "V821 web console ready"
