# Changelog

## v0.1.1-alpha candidate

- Report patched ISP, stock fallback, and video-engine status separately at startup and in a RAM status file.
- Restore the executable legacy SCP helper in RAM. Standard SCP and SFTP remain outside the supported transfer path.
- Reject dashboard control requests when the RAM token is missing, empty, or unreadable.
- Save PTZ presets through a temporary file and report SD write failures.
- Route an in-flight STOP to the worker already holding the exclusive motor descriptor. Packaged RV32 helper rebuilt.
- Rebind both authenticated SSH listeners after a DHCP reassignment without opening wildcard listeners.
- Physical testing is pending. See the [qualification report](docs/testing/HARDWARE-QUALIFICATION.md).

## v0.1.0-alpha

- Added the SD development preview for the Q602S1A, based on the December 18, 2026 hardware baseline.
- Included the local dashboard, 640×360 software MJPEG, image controls, PTZ, white and IR lighting tests, and root SSH on a trusted development LAN.
- Replaced embedded Wi-Fi settings with local per-camera text files, used an SSH public key provisioned by the operator, and generated a separate SSH host key on first boot. The dashboard token and CGI files are staged in RAM. PTZ presets are stored on SD.
- Added two stock-module reconstruction patches, source and notices for redistributable dependencies, a deployment manifest and SHA-256 checksums.
- Checked the release changes offline. See the baseline notes for the hardware evidence.
