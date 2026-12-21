# Install the SD development preview

## Prerequisites

v0.1.1-alpha was qualified on one Q602S1A running matching stock Q302S1A_V821B Tina Linux firmware (sun300iw1, Linux 5.4.220, BusyBox 1.33.2) with the original SD startup hook. Check the [stock image or module hashes](../../firmware/patches/modules.json) before installation. [Physical qualification report](../testing/QUALIFICATION-V0.1.1-ALPHA-2026-12-21.md) Keep the original card and private firmware backup available. Use a spare microSD card, card reader, stable camera power supply, a trusted 2.4 GHz WPA2-Personal network with DHCP, and a computer with OpenSSH and Python 3. The stock kernel supports VFAT. A single primary FAT32 partition is the recommended starting point. On a 64 GB card, use a formatter that can create FAT32 at that size or create a smaller FAT32 partition. Formatting erases the selected card.

## Prepare the release

1. Download the [release ZIP](https://github.com/FlowStitch/OpenV821/releases/download/v0.1.1-alpha/allwinner-v821-sd-v0.1.1-alpha.zip) and companion [SHA-256 checksum](https://github.com/FlowStitch/OpenV821/releases/download/v0.1.1-alpha/allwinner-v821-sd-v0.1.1-alpha.zip.sha256). On Linux or WSL, run `sha256sum -c allwinner-v821-sd-v0.1.1-alpha.zip.sha256` in the download folder. On Windows, run `Get-FileHash -Algorithm SHA256 .\allwinner-v821-sd-v0.1.1-alpha.zip` and compare the full digest with the checksum file.
2. Extract the ZIP to a working directory. On Linux, verify all unpacked files from that directory with `sha256sum -c SHA256SUMS`.
3. Prepare the two kernel modules locally. The package contains the patch data and preparation tool. Use either your own matching 8 MiB SPI read with `unsquashfs` from squashfs-tools, or your matching stock files `/system/ko/sp1405_mipi.ko` and `/system/ko/vin_v4l2.ko` retrieved from an existing authorized service session. A known-good private SD card with the exact matching patched modules can also supply those files after checking both SHA-256 hashes in [modules.json](../../firmware/patches/modules.json). If you have no matching owner source, stop and keep running your existing setup.
4. Copy the contents of the extracted `sd-card/` directory to the root of the FAT32 card. Copy the two files from `local-modules/` to `FastIoT_factoryTest/` on the card. Keep the archive, documentation, and source code on your workstation.

From the extracted ZIP or repository root, run one of these commands. The output directory must be new.

```sh
python3 scripts/prepare_modules.py --stock-image /path/to/your-stock.bin --output local-modules
python3 scripts/prepare_modules.py --stock-modules /path/to/your-stock-ko --output local-modules
```

The public ZIP contains the SD runtime, source, documentation, and module reconstruction tools. Supply the matching vendor modules and local Wi-Fi and SSH configuration during installation.

The stock image command reads two files from the matching SquashFS partition. Both commands verify the inputs and patch outputs. The [baseline notes](../research/BASELINE.md) give expected digests. All current SD installation steps leave SPI intact.

## Provision the card

1. In the card's `FastIoT_factoryTest/` directory, create `wifi-ssid` and `wifi-passphrase` from the [Wi-Fi templates](../../firmware/configuration). Use one literal value per file, plain UTF-8 without BOM, and no quotes. Use an SSID up to 32 bytes and an 8–63 byte WPA2 passphrase. Retain these files only in private local storage.
2. Generate an operator key with `ssh-keygen -t ed25519 -f ~/.ssh/v821_ed25519` and set a key passphrase. In Windows PowerShell, use `ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\v821_ed25519"`. Copy the contents of the resulting `.pub` file to `authorized_keys` at the card root. The private key stays on your computer.
3. Verify that the card has this layout. The camera generates the host key and PTZ state after provisioning and calibration.

```text
SD root/
  authorized_keys
  dropbear
  dropbearkey
  scp
  v821-probe
  FastIoT_factoryTest/
    factory.sh
    wifi-ssid
    wifi-passphrase
    sp1405_mipi_30fps.ko
    vin_v4l2-wb.ko
    v821-fps-720p
    tools/
    www/
      index.html
      cgi-bin/
```

4. Eject the card, turn the camera off, insert it, then restore power. Read the address from your DHCP leases or existing local serial console. Allow time for Wi-Fi and DHCP. If it fails to start, follow [recovery](../recovery/README.md).

## Connect

Replace `CAMERA_IP` with the camera’s lease. Verify the SSH host fingerprint against the camera's serial startup output if available. On first boot the camera creates a unique host key, shared between its two SSH listeners. If a later connection reports a changed key, establish why before accepting it.

**Linux or WSL**

```sh
ssh -i ~/.ssh/v821_ed25519 -p 2222 root@CAMERA_IP
ssh -i ~/.ssh/v821_ed25519 -p 2223 -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8080:127.0.0.1:8080 root@CAMERA_IP
```

**Windows PowerShell**

```powershell
ssh -i "$env:USERPROFILE\.ssh\v821_ed25519" -p 2222 root@CAMERA_IP
ssh -i "$env:USERPROFILE\.ssh\v821_ed25519" -p 2223 -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8080:127.0.0.1:8080 root@CAMERA_IP
```

Keep the forwarding connection open and visit [the forwarded dashboard](http://127.0.0.1:8080/). If workstation port 8080 is busy, change the first port after `-L` to a free local port such as 18080. Keep its bind address on loopback. The dashboard endpoint uses HTTP inside the SSH tunnel. After a DHCP address change, find the replacement lease, verify the same camera host key at that address, and reconnect the shell and tunnel. The camera automatically rebinds both listeners.

## Transfer a file over the SSH shell

Use the authorized shell listener for file streaming. On Linux or WSL, this example reads the module status into a local file from v0.1.1-alpha:

```sh
ssh -i ~/.ssh/v821_ed25519 -p 2222 root@CAMERA_IP 'cat /tmp/v821-module-status' > module-status.txt
```

For legacy SCP compatibility, v0.1.1-alpha stages the legacy helper at `/tmp/scp`. The stock remote PATH needs an explicit helper path and the stock firmware lacks an SFTP server. Shell streaming remains the verified transfer path.
