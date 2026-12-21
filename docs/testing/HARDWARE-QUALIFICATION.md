# Hardware qualification for OpenV821 v0.1.0-alpha

The **offline audit failed** the ISP fallback reporting, SCP packaging, dashboard fail-closed and SD preset-write checks. **Physical qualification failed the in-flight STOP test. The one-hour baseline stability run earned a [conditional pass](STABILITY-2026-12-20.md).** The published v0.1.0-alpha remains the historical release. The original 40-file Camera-1 backup retained its original hashes. After operator approval, a separate 31.9 GB removable card was quick-formatted FAT32 and provisioned for Camera-1. The original working SD card and SPI flash remained untouched.

## Reference and method

- Published v0.1.0-alpha tag: `35c4a9fa6d9dfaea949641afa37019b6645b5d98`.
- The [published release](https://github.com/FlowStitch/OpenV821/releases/tag/v0.1.0-alpha) ZIP downloaded anonymously. Its published and calculated SHA-256 are both `e1ae6394e82812110967044c0c50ef114b8bed957ff2cc636f0f74596f90b011`. Every member listed in its `SHA256SUMS` matched.
- The reference was the Camera-1 known-good December 18, 2026 SD backup, including host filesystem metadata (40 files, 5,869,392 bytes).
- Both patched modules were reconstructed with the downloaded release tool from Camera-1's matching owner-held stock image and compared against the backup with `cmp`.
- The private test tree was assembled from the downloaded ZIP, and every shipped SD file was compared again after staging. The only additions are the two checked modules and locally provisioned Wi-Fi files, operator public-key list, and Camera-1 host key. The existing host key parsed under the shipped Dropbearkey in RV32 QEMU. The stored calibration and presets were retained separately pending a check of physical alignment. A different camera needs its own host key and calibration. All 23 files copied to the FAT32 spare matched the staged files by size and SHA-256.

## Offline findings

| Check | Result | Evidence and consequence |
| --- | --- | --- |
| SD deployment and original backup | Passed | All 40 reference files were reconciled. Eleven byte-for-byte matches, six intentional modifications, four regenerated or locally provisioned files, two external modules, and seventeen intentional exclusions. |
| Reconstructed sensor module | Passed | Exact byte match, SHA-256 `77f2c0906174e5caa9e5dde69dc618f9d064918637e623d647ff5ee5754224a2`. |
| Reconstructed ISP module | Passed | Exact byte match, SHA-256 `c930d1d1f258ae4a802d975197fc40abee1feb4585b7b6a451632e39ed808e9d`. This verifies the file, with running-module provenance tracked separately. |
| Patched ISP fallback reporting | Failed | The stock fallback satisfies the compound condition. The generic success message can follow a successful stock load. Both modules use the same kernel module name, so `lsmod` alone cannot qualify the patched ISP. |
| BusyBox applet availability | Passed | The extracted stock BusyBox 1.33.2 filesystem contains links for `sh cat chmod cp grep ifconfig insmod ip kill ln ls mkdir mount mv rm rmdir rmmod sed sleep sync tr`. Factory and web use POSIX shell builtins for conditions, loops, redirection, arithmetic, string lengths, `umask` and `unset`. The main new applet is `tr` for removing CR from the Wi-Fi files. The web loader also adds uses of existing `mkdir`, `cp` and `chmod`. The stock Wi-Fi client is a separate executable. |
| Actual stock BusyBox execution in QEMU | Not tested | The original RV32 ELF and target dynamic loader require an Andes vendor ISA extension. QEMU 8.2 stopped on that extension. Applet inventory and portable shell checks establish offline compatibility evidence. Camera-1 booted successfully with the release scripts. Camera-1 resolved every required applet, including candidate `mktemp`. CR stripping and temporary-file replacement passed in RAM. The stock shell lacks the `command` builtin and does not provide a working `busybox --list` invocation. Neither is used in these deployments. |
| Wi-Fi and SSH provisioning | Passed | The private tree contains the owner values and original operator key list. The startup reads one literal line per value, removes CR, checks lengths and placeholders, avoids sourcing Wi-Fi files, and copies the public keys and host key to RAM. The shipped Dropbear advertises the flags used for key-only access and port forwarding. Hardware association and network behavior remain open. |
| SCP and SFTP | Failed | The SCP binary in the public SD root is byte-identical, but startup no longer copies it to executable storage. The reference copied it to `/tmp/scp`. The stock login profile and Dropbear root command path omit `/tmp`, so even the reference copy does not establish standard `scp -O` lookup. The extracted stock root and app filesystems have no SCP or SFTP-server helper. Default OpenSSH SCP uses SFTP and the shipped Dropbear expects an external `/usr/libexec/sftp-server`. Use the approved SSH shell for file streaming until a transfer protocol is verified on hardware. |
| Dashboard RAM staging | Passed | The web loader copies the three supported CGI files and HTML to a root-owned RAM tree, sets permissions, then generates the per-boot token. BusyBox HTTP remains bound to camera loopback. Port 2223 permits local forwarding after SSH authentication. It also grants the associated operator a root SSH shell. The dashboard token is readable through the authenticated tunnel and is not a separate login credential. |
| Dashboard CGI token failure | Failed | Both handlers compare against the output of reading the RAM token without first requiring a successful read and a nonempty value. If the token is lost or becomes unreadable, control requests can reach the command path without a valid token. Candidate coverage must confirm the handlers fail closed. |
| PTZ loader, calibration and bounds | Passed | The loader, motor helper, calibration helper and persistence wrapper are byte-identical. The wrapper restores the saved driver coordinate only with valid ready state, checks position consistency, and marks state uncertain before movement. The core enforces X Ã¢Ë†â€™800 through +800 and Y Ã¢Ë†â€™450 through +150, and arrows request 50 steps. Driver counts require physical validation after missed steps, obstruction, stale state or power loss. |
| PTZ preset writes | Failed | Moving the preset directory from RAM to FAT32 enables reboot persistence, but the script ignores directory creation and file-write errors and can announce a successful save even when storage fails. FAT32 also makes names case-insensitive. |
| PTZ and GPIO handlers | Passed | The only published handler edits move the token lookup to RAM. Command dispatch, PTZ lock and stop handling, GPIO status and two-second lighting pulses retain the baseline behavior. The token error path is tracked above. |
| Dashboard presentation | Passed | Only the preview label and sensor specification changed. The JavaScript and backend are byte-identical. 640Ãƒ—360 is the MJPEG preview size. 1280Ãƒ—720 at 30 FPS refers to the sensor and remains a hardware qualification step. |

## v0.1.1-alpha verification

Repairs are on the [separate qualification branch](https://github.com/FlowStitch/OpenV821/tree/qualification/v0.1.1-alpha). Ten tests passed under WSL, including three archive and reconstruction tests and seven runtime tests using isolated shell and native C fixtures.

| Candidate check | Result | Offline coverage |
| --- | --- | --- |
| ISP provenance | Passed | The fixtures separately exercised patched, stock fallback, both ISP loads failing, sensor load failure, and video-engine load failure. The startup records ISP and video-engine outcomes separately in `/tmp/v821-module-status`. |
| Legacy SCP helper | Passed | The fixture confirmed the helper is copied with executable permissions. Standard SCP and SFTP transfers on the stock camera remain unqualified. |
| RAM staging and authentication | Passed | Two fixture starts generated different tokens. The web daemon requested a loopback bind and the forwarding listener requested port 2223. Both control handlers rejected missing, empty and mismatched tokens, and dispatched valid fixture requests. |
| PTZ bounds and safe preset writes | Passed | An out-of-range fixture request caused no motor-helper action. A valid preset saved successfully. A directory collision and a simulated replacement failure returned errors, preserved the prior preset, and left no temporary file. |
| Stock applets for candidate changes | Passed | The stock filesystem also supplies `mktemp`. The tested shell uses POSIX constructs and standard BusyBox options. The supervised candidate test exercised startup, PTZ, and WLAN address recovery on the documented stock firmware. |
| In-flight STOP regression | Passed offline | The native C fixture verified that the owner issued STOP on the same motor descriptor. The shell fixture verified operation-scoped cancellation and preservation of a checked intermediate position. The repaired RV32 helper was rebuilt. The [supervised PTZ STOP trials](QUALIFICATION-V0.1.1-ALPHA-2026-12-21.md#gate-1--in-flight-ptz-stop) confirmed the repair on Camera-1. |
| SSH address-change recovery | Passed offline | The fixture removed the initial WLAN address, supplied a different DHCP address, and verified both SSH listeners rebound to the replacement address. The HTTP daemon remains local. The [supervised DHCP recovery test](QUALIFICATION-V0.1.1-ALPHA-2026-12-21.md#gate-2--dhcp-recovery) confirmed the repair on Camera-1. |
| v0.1.1-alpha physical checks | Passed on Camera-1 | Four in-flight PTZ STOP trials and a changed DHCP lease passed on the qualified runtime. See the [v0.1.1-alpha report](QUALIFICATION-V0.1.1-ALPHA-2026-12-21.md). The v0.1.0-alpha checks appear below. |

## Physical test matrix

The bench record for the old development setup is reference evidence. Entries below refer to the published release privately staged from its actual ZIP.

| # | Check | Status |
| --- | --- | --- |
| 1 | SD startup and Wi-Fi association | Passed |
| 2 | Key-only shell SSH on port 2222 | Passed |
| 3 | Dashboard tunnel through port 2223 and loopback-only HTTP | Passed |
| 4 | Patched sensor and ISP actually load with positive provenance | Not tested |
| 5 | Measure 1280x720 sensor operation at 30 FPS | Passed |
| 6 | Decode live 640x360 MJPEG frames | Passed |
| 7 | Automatic exposure and gain under changing light | Passed |
| 8 | Automatic white balance on a neutral target | Passed |
| 9 | Manual red and blue offsets and luminance range | Passed |
| 10 | Preview stop, restart and reconnect | Passed |
| 11 | Small PTZ steps in all four directions | Passed |
| 12 | Simultaneous pan and tilt | Passed |
| 13 | Verify all four software limits without hitting mechanical stops | Passed |
| 14 | Verify STOP during a controlled move | Failed |
| 15 | Set a verified straight and level physical center | Passed |
| 16 | Save and recall a test preset | Passed |
| 17 | White LED pulse followed by restoration | Passed |
| 18 | IR LED pulse followed by restoration | Passed |
| 19 | Verify position and preset persistence across reboot | Passed |
| 20 | Verify dashboard token regeneration across reboot | Passed |
| 21 | Verify the same SSH host key across reboot | Passed |
| 22 | Controlled Wi-Fi interruption, restoration and stream recovery | Failed |
| 23 | SSH process, memory, kernel log and frame-delivery stability | Conditional pass for observed one-hour baseline behavior |

Use a verified spare FAT32 card with the known-good card held aside for rollback. Confirm safe clearance for small motor movements, and use an internally consistent center and level before testing limits. Use one preview client while measuring; stop all clients before a sensor FPS check. Use the known capture path and the FPS helper. Do not probe broad controls on `/dev/video0` or issue IR-cut actuator commands. The original working card and SPI flash are outside the test.

### Camera-1 results so far

- Camera-1 booted the verified spare and associated with development Wi-Fi. Windows OpenSSH authenticated with the expected pinned host key on port 2222. A separate authenticated port 2223 tunnel reached the RAM dashboard token endpoint. The camera confirmed HTTP was bound to loopback.
- All 17 shipped SD files and five active RAM dashboard files matched SHA-256 hashes calculated directly from the downloaded alpha. Both patched module files on the card matched. The expected sensor, ISP and video engine module names were loaded. The generic alpha startup message and shared module name leave the identity of the running ISP unproven. The runtime `/tmp/scp` helper was absent.
- The known FPS helper used only `/dev/video4`. It negotiated 1280x720 at a 1/30-second driver interval and measured **30.034 FPS** over 300 frame intervals in 9.989 seconds with zero buffer errors.
- After the operator stopped the browser preview, the independent tunnel decoded three 640x360 JPEGs, closed the preview connection, then decoded another three after reconnecting. No images were retained.
- The operator confirmed the camera was physically straight and level before saving 0:0. The dashboard then completed eight 50-step moves encompassing both directions on both axes. A diagonal request reached 50:50. The PTZ controller saved and recalled that preset and returned to 0:0. The position and preset files on the test card matched expected values. The operator confirmed each direction and the simultaneous movement.
- The PTZ core rejected four requests one step outside their respective limits, and the production wrapper rejected an out-of-range request. Position stayed at 0:0. The wrapper marked the state uncertain after the rejected command, so the confirmed 0:0 center was saved again.
- White and IR control activated GPIO 104 and 103 respectively. Each started at 0, read 1 during its test pulse, and returned to 0. The operator confirmed both pulses.
- The initial memory sample showed 41,192 kB total and 25,736 kB available. The kernel log had zero matches for the sampled Oops, call-trace, out-of-memory, segmentation-fault and panic patterns. The sample covers startup only.

### Image controls, STOP and reboot

- On the operator's neutral target, a +30 red setting shifted mean Cr by +29.78 and a +30 blue setting shifted mean Cb by +29.83. Expanded range increased mean luma by 6.30 in the measured central region. Enabling software white balance moved both average chroma channels nearer neutral in that scene.
- In a paired test using the same two-second white LED pulse, luma without automatic exposure and gain remained clipped at 235 through the late pulse samples. With the controller enabled, luma fell from 235 early to 116.54 during the same pulse, then recovered near its pre-pulse level. This verifies response of the combined controller. Individual exposure and gain register changes were not measured.
- **STOP failed on Camera-1.** During an active, supervised 50-step diagonal, the exclusive motor device was busy. The dashboard handler reported `Stop requested` despite the motor helper returning `Resource busy`. The move reached 50:50. The camera was returned to the confirmed 0:0 center. A STOP request sent before movement began could cancel that pending move, so it did not demonstrate an in-flight stop.
- Camera-1 re-associated with development Wi-Fi after one controlled reboot of the spare deployment. Uptime reset. SSH accepted the original pinned host key, PTZ restored 0:0, the preset remained 50:50, and the dashboard token changed. The authenticated tunnel decoded two sets of three 640x360 JPEGs across a reconnect after reboot. In a separate controlled hotspot interruption, the camera reassociated and obtained a different DHCP lease. The new address responded to ICMP while both alpha SSH ports refused connections. No frames resumed until the operator power-cycled Camera-1. SSH then verified the same host key with a reset uptime and a fresh dashboard stream. The fixed-address bind is present in the known-good baseline too.

## Stability stages

| Stage | Status | Evidence required |
| --- | --- | --- |
| 15 minutes | Passed | 8,008 preview frames delivered, 27 sampled JPEGs decoded, zero stream errors, 16 successful SSH and PTZ status samples. Available memory 25,640 to 25,736 kB. No new sampled kernel error signatures. |
| 1 hour | Conditional pass | [Completed one-hour baseline run](STABILITY-2026-12-20.md). All 231 SSH probes succeeded, 26,522 JPEGs were counted, and no restart or stream interruption was observed. This was a v0.1.0-alpha baseline run. |
| 24 hours | Not tested | The operator made Camera-1 available for the one-hour stage. |
| 72 hours, if practical | Not tested | The operator made Camera-1 available for the one-hour stage. |

## Per-file comparison

| Backup-relative path | Classification | Notes |
| --- | --- | --- |
| `FastIoT_factoryTest/factory.sh` | Intentionally modified | Per-camera Wi-Fi and public key provisioning; required module preflight. |
| `FastIoT_factoryTest/factory.sh.before-wb` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/factory.sh.ptz-backup` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/factory.sh.web-backup` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/host_ed25519_key` | Regenerated | Unique private SSH host key generated on camera. |
| `FastIoT_factoryTest/isp-oops.log` | Intentionally excluded | Private debug log. |
| `FastIoT_factoryTest/sp1405_mipi_30fps.ko` | Externally required | Reconstruct with owner-supplied stock files and prepare_modules.py. |
| `FastIoT_factoryTest/tools/index.html.pre-calibration` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/tools/mjpeg-before-awb2` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/tools/mjpeg-original` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/tools/ptz-cgi.pre-calibration` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/tools/ptz-load.sh` | Byte-for-byte identical | Baseline file. |
| `FastIoT_factoryTest/tools/ptz-position` | Regenerated | Per-camera state written after alignment. |
| `FastIoT_factoryTest/tools/ptz-presets/test` | Intentionally excluded | Device-specific preset. |
| `FastIoT_factoryTest/tools/v821-calibrate` | Byte-for-byte identical | Baseline file. |
| `FastIoT_factoryTest/tools/v821-httpd` | Byte-for-byte identical | Baseline file. |
| `FastIoT_factoryTest/tools/v821-ptz` | Byte-for-byte identical | Baseline file. |
| `FastIoT_factoryTest/tools/v821-ptzctl` | Byte-for-byte identical | Baseline file. |
| `FastIoT_factoryTest/tools/v821-ptzctl-core` | Intentionally modified | Presets use a persistent SD directory. |
| `FastIoT_factoryTest/tools/web-load.sh` | Intentionally modified | CGI files and a per-boot dashboard token are staged in RAM. |
| `FastIoT_factoryTest/v821-fps-720p` | Byte-for-byte identical | Baseline file. |
| `FastIoT_factoryTest/vin_v4l2-wb.ko` | Externally required | Reconstruct with owner-supplied stock files and prepare_modules.py. |
| `FastIoT_factoryTest/www/cgi-bin/gpio` | Intentionally modified | Uses the regenerated dashboard token in RAM. |
| `FastIoT_factoryTest/www/cgi-bin/mjpeg` | Byte-for-byte identical | Baseline file. |
| `FastIoT_factoryTest/www/cgi-bin/mjpeg-aegc` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/www/cgi-bin/mjpeg-auto` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/www/cgi-bin/mjpeg-auto2` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/www/cgi-bin/mjpeg-wb` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/www/cgi-bin/ptz` | Intentionally modified | Uses the regenerated dashboard token in RAM. |
| `FastIoT_factoryTest/www/index.html` | Intentionally modified | Preview resolution and sensor mode are labeled separately. |
| `FastIoT_factoryTest/www/index.html.before-awb-defaults` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/www/index.html.video-backup` | Intentionally excluded | Superseded development artifact or unused experimental helper. |
| `FastIoT_factoryTest/www/token.txt` | Regenerated | A per-boot dashboard token is generated under the RAM web root. |
| `System Volume Information/IndexerVolumeGuid` | Intentionally excluded | Host filesystem metadata. |
| `System Volume Information/WPSettings.dat` | Intentionally excluded | Host filesystem metadata. |
| `authorized_keys` | Regenerated | Provision the operator's public key locally. |
| `dropbear` | Byte-for-byte identical | Baseline file. |
| `dropbearkey` | Byte-for-byte identical | Baseline file. |
| `scp` | Byte-for-byte identical | Baseline file. |
| `v821-probe` | Byte-for-byte identical | Baseline file. |

The two Wi-Fi text files are new local provisioning inputs. They replace embedded Wi-Fi settings and are supplied privately.

## Detailed public release diffs

The reference Wi-Fi values in the first diff are redacted. No executable binaries differ from their packaged baseline equivalents.

### `FastIoT_factoryTest/factory.sh`

```diff
--- baseline/FastIoT_factoryTest/factory.sh
+++ released/FastIoT_factoryTest/factory.sh
@@ -1,63 +1,74 @@
 #!/bin/sh
-
-echo "V821 DEVELOPMENT STARTUP"
-
+# Invoked by the compatible stock system after mounting the SD card at /media.
+umask 077
 SD=/media
 DEV=$SD/FastIoT_factoryTest
 
 fail() {
-    echo "V821 DEVELOPMENT STARTUP FAILED: $1"
+    echo "V821 startup stopped: $1"
     while :; do sleep 60; done
 }
 
-cp "$SD/dropbear" "$SD/dropbearkey" "$SD/scp" /tmp/ || fail binaries
-chmod +x /tmp/dropbear /tmp/dropbearkey /tmp/scp
+for file in "$SD/authorized_keys" "$DEV/wifi-ssid" "$DEV/wifi-passphrase" \
+    "$DEV/sp1405_mipi_30fps.ko" "$DEV/vin_v4l2-wb.ko"; do
+    [ -s "$file" ] || fail "missing ${file##*/}"
+done
+SSID=$(tr -d '\r' < "$DEV/wifi-ssid") || fail wifi_ssid
+PASSPHRASE=$(tr -d '\r' < "$DEV/wifi-passphrase") || fail wifi_passphrase
+[ -n "$SSID" ] && [ "${#SSID}" -le 32 ] &&
+    [ "${#PASSPHRASE}" -ge 8 ] && [ "${#PASSPHRASE}" -le 63 ] &&
+    [ "$SSID" != REPLACE_WITH_YOUR_SSID ] &&
+    [ "$PASSPHRASE" != REPLACE_WITH_YOUR_WIFI_PASSPHRASE ] || fail wifi_configuration
 
+cp "$SD/dropbear" "$SD/dropbearkey" /tmp/ || fail ssh_binaries
+chmod 700 /tmp/dropbear /tmp/dropbearkey || fail ssh_permissions
 mount -t tmpfs -o mode=0700 tmpfs /root || fail root_mount
-mkdir -p /root/.ssh /var/run /dev/pts
-chmod 700 /root/.ssh
-
-cp "$SD/authorized_keys" /root/.ssh/authorized_keys || fail authorized_keys
-chmod 600 /root/.ssh/authorized_keys
+mkdir -p /root/.ssh /var/run /dev/pts || fail ssh_directories
+chmod 700 /root/.ssh || fail ssh_permissions
+cp "$SD/authorized_keys" /root/.ssh/authorized_keys || fail ssh_public_key
+chmod 600 /root/.ssh/authorized_keys || fail ssh_permissions
 
 if [ ! -s "$DEV/host_ed25519_key" ]; then
-    /tmp/dropbearkey -t ed25519 -f /tmp/host_ed25519_key || fail key_generation
-    cp /tmp/host_ed25519_key "$DEV/host_ed25519_key.new" || fail key_save
-    mv "$DEV/host_ed25519_key.new" "$DEV/host_ed25519_key" || fail key_save
+    /tmp/dropbearkey -t ed25519 -f /tmp/host_ed25519_key || fail host_key_generation
+    cp /tmp/host_ed25519_key "$DEV/host_ed25519_key.new" || fail host_key_save
+    mv "$DEV/host_ed25519_key.new" "$DEV/host_ed25519_key" || fail host_key_save
     sync
 fi
+cp "$DEV/host_ed25519_key" /tmp/ssh_host_ed25519_key || fail host_key
+chmod 600 /tmp/ssh_host_ed25519_key || fail ssh_permissions
 
-cp "$DEV/host_ed25519_key" /tmp/ssh_host_ed25519_key || fail host_key
-chmod 600 /tmp/ssh_host_ed25519_key
-
-ifconfig lo up
-
+ifconfig lo up || fail loopback
 wifi -o sta
 wifi -a enable
-wifi -c "<redacted SSID>" "<redacted passphrase>"
+wifi -c "$SSID" "$PASSPHRASE"
+unset SSID PASSPHRASE
 
-IP=""
-i=0; while [ "$i" -lt 40 ]; do i=$((i+1));
+IP=
+i=0
+while [ "$i" -lt 40 ]; do
     IP=$(ifconfig wlan0 | sed -n 's/.*inet addr:\([^ ]*\).*/\1/p')
     [ -n "$IP" ] && break
+    i=$((i+1))
     sleep 1
 done
+[ -n "$IP" ] || fail wifi_connection
+ip route del default 2>/dev/null
+echo "V821 SSH: $IP:2222 and dashboard tunnel: $IP:2223"
+/tmp/dropbearkey -y -f /tmp/ssh_host_ed25519_key || fail host_key_fingerprint
 
-[ -n "$IP" ] || fail wifi_connection
-
-ip route del default 2>/dev/null
-
-rmmod sunxi_ve && rmmod vin_v4l2 && rmmod sp1405_mipi && insmod /media/FastIoT_factoryTest/sp1405_mipi_30fps.ko && { insmod "$DEV/vin_v4l2-wb.ko" || insmod /system/ko/vin_v4l2.ko; } && insmod /system/ko/sunxi-ve.ko || echo "30 FPS driver load failed"
-sh "$DEV/tools/ptz-load.sh" || echo "PTZ loader failed"
-sh "$DEV/tools/web-load.sh" "$IP" || echo "Web loader failed"
-echo "V821 DEVELOPMENT SSH: $IP:2222"
-
-/tmp/dropbearkey -y -f /tmp/ssh_host_ed25519_key
+if rmmod sunxi_ve && rmmod vin_v4l2 && rmmod sp1405_mipi &&
+    insmod "$DEV/sp1405_mipi_30fps.ko" &&
+    { insmod "$DEV/vin_v4l2-wb.ko" || insmod /system/ko/vin_v4l2.ko; } &&
+    insmod /system/ko/sunxi-ve.ko; then
+    echo "V821 camera modules loaded"
+else
+    echo "V821 camera module load failed. SSH remains available."
+fi
+sh "$DEV/tools/ptz-load.sh" || echo "PTZ needs calibration or inspection"
+sh "$DEV/tools/web-load.sh" "$IP" || echo "Dashboard startup failed"
 
 while :; do
-    /tmp/dropbear -F -s -j -k \
-        -r /tmp/ssh_host_ed25519_key \
-        -P /tmp/dropbear.pid \
-        -p "$IP:2222"
+    /tmp/dropbear -F -s -j -k -r /tmp/ssh_host_ed25519_key \
+        -P /tmp/dropbear.pid -p "$IP:2222"
     sleep 2
 done
```

### `FastIoT_factoryTest/tools/v821-ptzctl-core`

```diff
--- baseline/FastIoT_factoryTest/tools/v821-ptzctl-core
+++ released/FastIoT_factoryTest/tools/v821-ptzctl-core
@@ -2,7 +2,7 @@
 
 PTZ=/tmp/v821-ptz
 ORIGIN=/tmp/v821-calibrate-origin
-PRESETS=/tmp/v821-presets
+PRESETS=/media/FastIoT_factoryTest/tools/ptz-presets
 
 XMIN=-800
 XMAX=800
```

### `FastIoT_factoryTest/tools/web-load.sh`

```diff
--- baseline/FastIoT_factoryTest/tools/web-load.sh
+++ released/FastIoT_factoryTest/tools/web-load.sh
@@ -1,19 +1,23 @@
 #!/bin/sh
-
+umask 077
 DEV=/media/FastIoT_factoryTest
+WEB=/tmp/v821-www
 IP=$1
+[ -n "$IP" ] || exit 1
 
 cp "$DEV/tools/v821-httpd" /tmp/v821-httpd || exit 1
-chmod +x /tmp/v821-httpd
-ln -sf /tmp/v821-httpd /tmp/httpd
+chmod 700 /tmp/v821-httpd || exit 1
+ln -sf /tmp/v821-httpd /tmp/httpd || exit 1
 
-cat /proc/sys/kernel/random/uuid > "$DEV/www/token.txt" || exit 1
+mkdir -p "$WEB/cgi-bin" || exit 1
+cp "$DEV/www/index.html" "$WEB/index.html" || exit 1
+for name in gpio ptz mjpeg; do
+    cp "$DEV/www/cgi-bin/$name" "$WEB/cgi-bin/$name" || exit 1
+    chmod 700 "$WEB/cgi-bin/$name" || exit 1
+done
+cat /proc/sys/kernel/random/uuid > "$WEB/token.txt" || exit 1
 
-/tmp/httpd -p 127.0.0.1:8080 -h "$DEV/www" || exit 1
-
-/tmp/dropbear -s -k \
-    -r /tmp/ssh_host_ed25519_key \
-    -P /tmp/dropbear-web.pid \
-    -p "$IP:2223" || exit 1
-
-echo "V821 Web Console Ready"
+/tmp/httpd -p 127.0.0.1:8080 -h "$WEB" || exit 1
+/tmp/dropbear -s -k -r /tmp/ssh_host_ed25519_key \
+    -P /tmp/dropbear-web.pid -p "$IP:2223" || exit 1
+echo "V821 web console ready"
```

### `FastIoT_factoryTest/www/cgi-bin/gpio`

```diff
--- baseline/FastIoT_factoryTest/www/cgi-bin/gpio
+++ released/FastIoT_factoryTest/www/cgi-bin/gpio
@@ -8,7 +8,7 @@
 read -r TOKEN
 read -r CMD
 
-[ "$TOKEN" = "$(cat /media/FastIoT_factoryTest/www/token.txt)" ] || exit 1
+[ "$TOKEN" = "$(cat /tmp/v821-www/token.txt)" ] || exit 1
 
 case "$CMD" in
     status)
```

### `FastIoT_factoryTest/www/cgi-bin/ptz`

```diff
--- baseline/FastIoT_factoryTest/www/cgi-bin/ptz
+++ released/FastIoT_factoryTest/www/cgi-bin/ptz
@@ -10,7 +10,7 @@
 
 read -r TOKEN
 read -r CMD
-[ "$TOKEN" = "$(cat /media/FastIoT_factoryTest/www/token.txt)" ] || {
+[ "$TOKEN" = "$(cat /tmp/v821-www/token.txt)" ] || {
     echo "Unauthorized request"
     exit 1
 }
```

### `FastIoT_factoryTest/www/index.html`

```diff
--- baseline/FastIoT_factoryTest/www/index.html
+++ released/FastIoT_factoryTest/www/index.html
@@ -49,6 +49,7 @@
 <main>
 <section class="panel">
 <h2>Camera Preview</h2>
+<p>640 Ãƒ— 360 software MJPEG</p>
 <div class="video" style="display:block;overflow:hidden">
 <img id="preview" alt="Camera preview" style="width:100%;height:100%;object-fit:contain">
 </div>
@@ -75,7 +76,7 @@
 
 <div class="specs">
 <div><small>Processor</small>Allwinner V821</div>
-<div><small>Capture benchmark</small>720p / 30 FPS</div>
+<div><small>Sensor mode</small>720p / 30 FPS</div>
 <div><small>Pan limits</small>-800 / +800</div>
 <div><small>Tilt limits</small>-450 / +150</div>
 </div>
```
