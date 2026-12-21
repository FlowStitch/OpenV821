#!/bin/sh
DIR=/media/FastIoT_factoryTest/tools
cp "$DIR/v821-ptz" "$DIR/v821-ptzctl" "$DIR/v821-ptzctl-core" "$DIR/v821-calibrate" /tmp/ || exit 1
chmod +x /tmp/v821-ptz /tmp/v821-ptzctl /tmp/v821-ptzctl-core /tmp/v821-calibrate
/tmp/v821-ptzctl restore
