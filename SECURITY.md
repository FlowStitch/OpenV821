# Security

Run the alpha on a trusted, isolated network. SSH authenticates the operator and provides the dashboard transport. The HTTP daemon binds to camera loopback. Keep both SSH ports off the public Internet and keep tunnel listeners on workstation loopback. Anyone with authorized root SSH access can control the camera and read its SD data. Protect the SD card physically because it stores the per-camera Wi-Fi passphrase and host private key.

Use [GitHub security advisories](https://github.com/FlowStitch/Allwinner-V821-Firmware/security/advisories/new) if private reporting is enabled. Otherwise request a private contact channel through the repository without posting vulnerability details or credentials.

Share only sanitized diagnostics. Treat private device backups, stock dumps, Wi-Fi files, host keys, authorized key files, dashboard tokens, and raw capture files as private. If a credential is exposed, rotate it and remove it from affected devices before sharing further logs.
