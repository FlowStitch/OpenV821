# Changelog

## v0.1.1-alpha

- Fix in-flight PTZ STOP by sending the request to the motor worker that owns the active descriptor. Preserve the stopped position.
- Automatically rebind both authenticated SSH listeners following a DHCP address change. Reconnect the tunnel at the new address to recover the dashboard and MJPEG.
- Report patched ISP, stock fallback, and video-engine status separately during startup and in the runtime status file.
- Stage the executable legacy SCP helper at /tmp/scp. Shell streaming remains the verified transfer path.
- Reject dashboard control requests when the per-boot token is missing, empty, unreadable, or invalid. Save presets through a temporary file and report SD write errors.
- Passed four supervised PTZ STOP trials in both directions on each axis. STOP HTTP responses took 33–77 ms. Physical motor stopping latency was unmeasured.
- After a controlled DHCP address change, both SSH listeners were verified after 16.92 seconds. The dashboard and three decoded MJPEG frames were verified after 18.57 seconds. Both times are measured from the first failed probe of the old listeners. The camera stayed on the same boot.

Qualification covers one Q602S1A with matching stock Q302S1A_V821B Tina Linux firmware (sun300iw1, Linux 5.4.220, BusyBox 1.33.2). [Physical qualification report](docs/testing/QUALIFICATION-V0.1.1-ALPHA-2026-12-21.md)

## v0.1.0-alpha

- Added the SD development preview for the Q602S1A, based on the December 18, 2026 hardware baseline.
- Included the local dashboard, 640×360 software MJPEG, image controls, PTZ, white and IR lighting tests, and root SSH on a trusted development LAN.
- Replaced embedded Wi-Fi settings with local per-camera text files, used an SSH public key provisioned by the operator, and generated a separate SSH host key on first boot. The dashboard token and CGI files are staged in RAM. PTZ presets are stored on SD.
- Added two stock-module reconstruction patches, source and notices for redistributable dependencies, a deployment manifest and SHA-256 checksums.
- Checked the release changes offline. See the baseline notes for the hardware evidence.
