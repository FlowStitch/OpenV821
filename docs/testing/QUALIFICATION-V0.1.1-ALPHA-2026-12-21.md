# Camera-1 v0.1.1-alpha physical qualification

December 21, 2026 (Central Standard Time). Camera-1 booted candidate
a7e94cf323c2d289e15c564be71fd879349e37ad from the FAT32 OPENV821 spare
(volume serial 669E-1616). The operator held the original development SD
card aside for rollback. The previous baseline results are in
[Hardware qualification for v0.1.0-alpha](HARDWARE-QUALIFICATION.md).

## Initial checks

| Check | Result |
| --- | --- |
| Network discovery | Windows received an ICMP reply from 192.168.137.24 and mapped it to MAC 38:2A:8C:07:9F:3A. The pinned SSH shell reported the same address and MAC on wlan0. |
| Existing host identity | Ports 2222 and 2223 authenticated against the existing Camera-1 Ed25519 pins from its previous lease. Both pins have fingerprint SHA256:wT0D6Fo4xvEpfXmOuIesX2wrjr6gNG9/sIjv/iLvqMM. |
| SSH and dashboard listeners | Port 2222 accepted an authenticated shell. Port 2223 carried the authenticated dashboard tunnel. Both SSH listeners were bound to 192.168.137.24. The HTTP listener was bound to 127.0.0.1:8080. |
| Patched sensor and ISP | Startup reported isp=patched and video_engine=loaded. The kernel listed sp1405_mipi and vin_v4l2, probed the sensor successfully, and logged 1280×720 at 30 fps when the preview stream opened. The module file bytes read over pinned SSH matched the hashes below. |
| Uptime and memory | Uptime was 569.87 seconds. MemAvailable was 25,712 KiB out of 41,192 KiB total. The kernel boot ID was recorded for the recovery gate. |
| Dashboard | The console and token endpoints returned HTTP 200. Read-only PTZ status reported X=0 Y=0. The preset listing returned qual-diagonal. |
| Decoded MJPEG | FFmpeg independently decoded three distinct 640×360 frames through the dashboard tunnel. |
| Kernel log | The 365-line initial dmesg contained RTC clock, MMC pin-bias, audio, and camera capture clock and supply warnings. The sensor subsequently opened the preview stream successfully. No Oops, Call Trace, panic event, out-of-memory event, segfault, or I/O error matched the check. |

| Patched module | SHA-256 from mounted SD |
| --- | --- |
| sp1405_mipi_30fps.ko | 77f2c0906174e5caa9e5dde69dc618f9d064918637e623d647ff5ee5754224a2 |
| vin_v4l2-wb.ko | c930d1d1f258ae4a802d975197fc40abee1feb4585b7b6a451632e39ed808e9d |

## Gate 1 — In-flight PTZ STOP

**Pass.** With the operator observing the camera and confirming clearance,
the dashboard sent one 50-step command per direction. STOP was sent about
120 ms after receipt of each CGI target line. The operator saw each movement
start in the commanded direction and stop short, and confirmed that the
reported positions were consistent with the observed movement.

| Direction | Start (X, Y) | Commanded endpoint | Resting position | Steps traveled | STOP HTTP round trip | STOP request to CGI STOPPED read |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Right | (0, 0) | (50, 0) | (29, 0) | 29 | 76 ms | 76 ms |
| Left | (29, 0) | (-21, 0) | (4, 0) | 25 | 33 ms | 36 ms |
| Up | (4, 0) | (4, 50) | (4, 37) | 37 | 77 ms | 102 ms |
| Down | (4, 37) | (4, -13) | (4, 4) | 33 | 72 ms | 83 ms |

Each trial returned Stop requested and STOPPED. The movement response,
two subsequent status reads, and the ready position persisted to the SD
card agreed. The idle axis stayed fixed in every trial. Position agreement
with the hardware was assessed visually. The timings are client-observed
HTTP and CGI latencies, including transport and response buffering.
Physical motor-stop latency was unmeasured.

## Gate 2 — DHCP recovery

**Pass.** The first Wi-Fi reconnect returned the original 192.168.137.24
lease. During the controlled changed-lease attempt, the camera lost
connectivity, then returned at 192.168.137.224 with the same WLAN MAC and
the same pinned Ed25519 key on both SSH ports. Port 2222 authenticated
again, and port 2223 again carried the authenticated dashboard tunnel.
The dashboard page, token endpoint, PTZ status, and saved preset list
were reachable. FFmpeg decoded three distinct 640×360 MJPEG frames
through the recovered tunnel.

| Recovery observation | Elapsed since first sample with both old ports unreachable |
| --- | ---: |
| Matching camera MAC discovered at 192.168.137.224 | 14.43 s |
| Pinned SSH shell verified and both listeners observed bound to the new IP | 16.92 s |
| Pinned dashboard tunnel verified and three MJPEG frames decoded | 18.57 s |

The first failed sample was at 07:28:49.929 CST, 1.22 seconds after
the last sample when both old listeners were reachable. These are
observation times, with sampling and verification delay included.
The kernel boot ID stayed the same, and uptime increased from 812.91
to 868.42 seconds. Neither a camera reboot nor a manual SSH restart
was needed for recovery.

## Release recommendation

Recommend publishing a7e94cf323c2d289e15c564be71fd879349e37ad as
v0.1.1-alpha for the documented compatible Camera-1 stock firmware.
The release notes should describe the supervised in-flight STOP and
changed-DHCP recovery results, identify the supported hardware and the
locally prepared patched modules, and state the single-camera scope.
Long-duration qualification remains pending. The release is unpublished.
