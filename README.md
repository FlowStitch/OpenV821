# OpenV821

An independent, experimental, cloud-free camera platform. This microSD preview was qualified on one **Q602S1A** Allwinner V821 camera with the matching stock Tina Linux firmware in SPI flash. This project has no affiliation with the camera manufacturer.

## Get the SD development preview

The **v0.1.1-alpha prerelease** fixes in-flight PTZ STOP and restores access to SSH, the dashboard, and MJPEG after a DHCP address change. Both supervised gates passed on Camera-1. [Physical qualification report](docs/testing/QUALIFICATION-V0.1.1-ALPHA-2026-12-21.md)

Download the [SD deployment ZIP](https://github.com/FlowStitch/OpenV821/releases/download/v0.1.1-alpha/allwinner-v821-sd-v0.1.1-alpha.zip) and [SHA-256 checksum](https://github.com/FlowStitch/OpenV821/releases/download/v0.1.1-alpha/allwinner-v821-sd-v0.1.1-alpha.zip.sha256). The [installation guide](docs/installation/README.md) covers verification, preparation of two kernel modules from your own matching camera firmware, Wi-Fi provisioning, SSH keys, and first boot. The ZIP depends on that stock firmware and the stock SD startup hook.

## Development status

| Area | December 18, 2026 camera baseline |
| --- | --- |
| Startup | Independent application startup from SD with the original SPI flash preserved. Key-only SSH and a local dashboard through SSH forwarding. |
| Capture | SP1405 sensor running at 1280Ã—720 at 30 FPS with a patched sensor driver. The preview captures 640Ã—360 NV12 from `/dev/video4` and encodes software MJPEG. Browser playback rate has no 30 FPS guarantee. |
| Image controls | Independent automatic exposure and gain, improved exposure response, experimental software automatic white balance, and manual red/blue balance. Defaults are expanded luminance, red/blue offsets of zero, and automatic exposure, gain, and white balance on. |
| PTZ | Independent motor control with simultaneous pan and tilt, 50-step dashboard moves, calibrated limits, center and level calibration, saved position, and presets. |
| Lighting | White and IR LED tests. Mechanical IR-cut switching and automatic day/night are on the roadmap. |
| Baseline | The patched ISP module loaded at startup. An all-day bench run retained a responsive preview and PTZ. The 40-file SD backup is the reference for this release. Long-term and multi-camera qualification remain open. |

The release uses the runtime physically qualified at a7e94cf, including the rebuilt PTZ helper and the startup, dashboard, and preset fixes. [Changelog](CHANGELOG.md) See the [hardware evidence](docs/hardware/README.md), [baseline and hashes](docs/research/BASELINE.md), and [file inventory](firmware/deployment-manifest.json).

## Tested camera

The qualified Q602S1A reports internal identifier `Q302S1A_V821B` and platform `sun300iw1`. Its RISC-V V821 runs Linux 5.4.220 and BusyBox 1.33.2, with approximately 64 MB RAM, 8 MiB SPI NOR, an SP1405 MIPI CSI sensor, 2.4 GHz Wi-Fi, and a microSD slot tested with a nominal 64 GB card. The [hardware notes](docs/hardware/README.md) cover GPIO, the PCB and the evidence for each specification.

https://www.aliexpress.us/item/3256810205420239.html

| PCB UART detail | Early image sample |
| --- | --- |
| ![Annotated close-up of camera PCB](assets/pcb-uart.jpg) | ![Early camera capture showing a dim, featureless scene](assets/early-capture.jpg) |

The early capture illustrates the development pipeline. Its settings and cadence were unrecorded.

![Current V821 dashboard rendered offline with live video stopped](assets/dashboard.png)

## Development console preview

Run python scripts/preview_console.py on a workstation. The loopback console and
component showcase use synthetic fixtures. [Design system and verification](docs/operation/DESIGN-SYSTEM.md)

## Operation and recovery

- [Use the dashboard, video, PTZ and lights](docs/operation/README.md)
- [Update, back up or recover the SD installation](docs/recovery/README.md)
- [Diagnose startup, Wi-Fi, video and control issues](docs/troubleshooting/README.md)
- [Build userspace components and the SD ZIP](docs/installation/BUILDING.md)
- [Roadmap](ROADMAP.md) Â· [Changelog](CHANGELOG.md) Â· [Contributing](CONTRIBUTING.md) Â· [Security](SECURITY.md) Â· [Third-party notices](third-party/README.md)

Keep the camera on a trusted, isolated Wi-Fi network. Qualification covers one camera and the matching stock firmware image identified by the [module reconstruction map](firmware/patches/modules.json). Other V821 boards and firmware revisions remain unqualified. The current release has no native H.264 or RTSP/RTSPS stream, ONVIF support, audio, motion detection, or recording. It is intended for development use.
