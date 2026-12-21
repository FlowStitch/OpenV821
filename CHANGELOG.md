# Changelog

## v0.1.0-alpha

- Added the SD development preview for the Q602S1A, based on the December 18, 2026 hardware baseline.
- Included the local dashboard, 640×360 software MJPEG, image controls, PTZ, white and IR lighting tests, and root SSH on a trusted development LAN.
- Replaced embedded Wi-Fi settings with local per-camera text files, used an SSH public key provisioned by the operator, and generated a separate SSH host key on first boot. The dashboard token and CGI files are staged in RAM. PTZ presets are stored on SD.
- Added two stock-module reconstruction patches, source and notices for redistributable dependencies, a deployment manifest and SHA-256 checksums.
- Checked the release changes offline. See the baseline notes for the hardware evidence.
