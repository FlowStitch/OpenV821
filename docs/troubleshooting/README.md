# Troubleshooting

| Symptom | Check |
| --- | --- |
| No DHCP lease or SSH | Check card layout, FAT32 format, local Wi-Fi files, 2.4 GHz coverage, DHCP, and the stock hook's startup output. Check that `authorized_keys` is at the card root. |
| SSH key rejected | Use the matching workstation private key and camera port. Confirm that the public key file contains a complete OpenSSH line. |
| SSH fingerprint changed | Verify the camera's real current fingerprint and provisioning history before updating the relevant known-host entry. An absent host key on a new card causes a fresh one to be generated. |
| Dashboard unavailable | Keep SSH forwarding running on port 2223, use the forwarded local address, and check port conflicts. Confirm the loopback HTTP daemon started from the camera log. |
| Preview blank or stalled | Stop other preview clients, then restart the stream. Verify the two module SHA-256 hashes, read `/tmp/v821-module-status` on the v0.1.1-alpha candidate, and check `lsmod`, `ls -l /dev/video4` and redacted `dmesg` output through the shell. |
| PTZ says calibration required | Establish physical center and level. Check that the position file is writable on SD. |
| PTZ stops at limits or loses alignment | Stop movement, check for an obstruction with the camera powered down, and recalibrate. The driver reports steps. |
| LEDs inactive | Confirm the compatible board and verify the GPIO status. Leave the IR-cut pins alone pending actuator characterization. |

Record the camera model, release version, reproducible steps, and redacted output before filing an issue. Use the [rollback steps](../recovery/README.md) if the old card is still working.
