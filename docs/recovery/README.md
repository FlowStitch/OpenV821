# Update, back up and recover

Keep the known-good card intact. Power down before removing or inserting a card. For an update, prepare a spare card using the [installation guide](../installation/README.md), verify the ZIP and the owner-supplied modules, then copy only the per-camera Wi-Fi files, authorized public key list, and the same camera's private host key and PTZ state from a trusted private backup. Keep the same host key only on that same camera. Preserve presets only if the physical calibration is still valid. Test SSH, the dashboard, video, small movements and lighting before retiring your rollback card.

## Export a private backup

Cleanly stop the camera and mount its card on a trusted workstation. Copy the entire card to private storage or make an archive from its root. Keep keys, tokens and network settings there. For example, in Linux, from the mounted card root:

```sh
tar -cf /path/to/private/v821-card.tar .
sha256sum /path/to/private/v821-card.tar > /path/to/private/v821-card.tar.sha256
sha256sum -c /path/to/private/v821-card.tar.sha256
tar -tf /path/to/private/v821-card.tar
```

Compare the archived file list with the mounted card, then test extraction to a new directory or spare card. A private backup should retain the root files and the complete `FastIoT_factoryTest/` tree. A public ZIP follows the sanitized allowlist instead.

## Restore service

If deployment fails, turn the camera off, remove the test card, and restore the previous working SD card. Restore a private archive onto a spare FAT32 card if the original card has failed. Keep the previous stock flash contents intact. If the camera also fails without any card, check the power supply and use the device manufacturer's authorized recovery or support procedures. This release provides an SD-only recovery path.
