# Install the SD development preview

## Prerequisites

Use a Q602S1A with the matching stock Q302S1A_V821B firmware and its intact SD startup hook. Keep the original card and private firmware backup available. Use a spare microSD card, card reader, stable camera power supply, a trusted 2.4 GHz WPA2-Personal network with DHCP, and a computer with OpenSSH and Python 3. The stock kernel supports VFAT. A single primary FAT32 partition is the recommended starting point. On a 64 GB card, use a formatter that can create FAT32 at that size or create a smaller FAT32 partition. Formatting erases the selected card.

Normal installation requires no camera disassembly, soldering, UART adapter,
or SPI programmer when the compatible stock SD startup hook and required
matching module files are available.

## OpenV821 Setup Wizard v0.1

Run the wizard from the OpenV821 source checkout with Python 3.10 or later,
Tkinter, and OpenSSH (`ssh`, `ssh-keygen`, and `ssh-keyscan` on PATH).
Windows Python installations normally include Tkinter. On Linux, install your
distribution's Tkinter and OpenSSH client packages if needed. Launch from a
terminal so you can answer OpenSSH passphrase prompts.

- Windows PowerShell: `py -3 scripts/setup_wizard.py`
- Linux: `python3 scripts/setup_wizard.py`

1. Select your local release ZIP and companion `.sha256` from the official
   download, or paste the published digest. The wizard verifies the ZIP and
   its internal checksums.
2. Select either an original stock SPI image file, a folder containing both
   matching stock modules, or a folder containing both matching patched
   modules. The image option needs `unsquashfs` on PATH. On Windows without
   that tool, prepare the modules with the stock-image command below in WSL and then
   choose the patched module folder in the wizard.
3. Choose the root of a mounted spare FAT32 card and enter your 2.4 GHz Wi-Fi
   settings. Generate an Ed25519 operator key under your host's `.ssh`
   directory or select an existing Ed25519 private key on the host.
   Set a passphrase when generating a key. Only its public key goes on the
   card. The Wi-Fi settings are stored as plaintext on the card.
4. Review the exact volume and confirm deployment. The wizard uses the
   existing filesystem and refuses any card with conflicting paths. Once
   verification completes, safely eject the card. Boot the intended test
   camera with that spare card and leave the stability-test camera and card
   in service. Provisioning runs from SD and preserves the stock SPI firmware.
5. Select **Discover cameras** to scan the active private IPv4 subnet. If
   the wizard picks the wrong network, enter the camera's DHCP address or
   the private subnet (at most a /24). A candidate has the same Ed25519
   host key on OpenV821's SSH ports 2222 and 2223. Select the camera by IP
   address and displayed fingerprint, then select **Open dashboard**.
   - **Standard (default)** asks you to accept the selected camera's host
     key on first use. Use the camera's DHCP lease or boot only the intended
     camera if several candidates appear. The wizard saves only the accepted
     key, by IP address, under the host's `~/.ssh/openv821-known-hosts/`.
     A changed key blocks the connection and raises a warning.
   - **Strict** requires a previously verified Ed25519 `SHA256:` fingerprint.
     Only a matching camera can connect. A changed saved key still blocks
     the connection.

Keep the wizard open to retain the SSH tunnel. The dashboard listens on a
loopback port assigned on your host.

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

The stock image command reads two files from the matching SquashFS partition. Both commands verify the inputs and patch outputs. The [baseline notes](../research/BASELINE.md) give expected digests. All current SD installation steps leave SPI intact.

## Provision the card

1. In the card's `FastIoT_factoryTest/` directory, create `wifi-ssid` and `wifi-passphrase` from the [Wi-Fi templates](../../firmware/configuration). Use one literal value per file, plain UTF-8 without BOM, and no quotes. Use an SSID up to 32 bytes and an 8â€“63 byte WPA2 passphrase. Retain these files only in private local storage.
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

4. Eject the card, turn the camera off, insert it, then restore power. Read the address from your router's DHCP leases. Allow time for Wi-Fi and DHCP. If it fails to start, follow [recovery](../recovery/README.md).

## Connect

Replace `CAMERA_IP` with the camera's DHCP lease. The camera creates a
unique Ed25519 host key on first boot and uses it for both SSH listeners.
Review the address and fingerprint when OpenSSH prompts for trust on first
use. If you already have a verified fingerprint, compare it before accepting
the key. If OpenSSH reports a changed key, stop and verify the camera's
identity before updating any saved trust record.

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

Keep the forwarding connection open and visit [the forwarded dashboard](http://127.0.0.1:8080/). If workstation port 8080 is busy, change the first port after `-L` to a free local port such as 18080. Keep its bind address on loopback. The dashboard endpoint uses HTTP inside the SSH tunnel.

## Transfer a file over the SSH shell

Use the authorized shell listener for file streaming. On Linux or WSL, this example reads the module status into a local file from a v0.1.1-alpha candidate:

```sh
ssh -i ~/.ssh/v821_ed25519 -p 2222 root@CAMERA_IP 'cat /tmp/v821-module-status' > module-status.txt
```

The candidate stages the legacy helper at `/tmp/scp`. The stock remote command PATH does not resolve that location automatically, and the stock image lacks an SFTP server. Use the shell stream for transfers instead of relying on client SCP modes.
