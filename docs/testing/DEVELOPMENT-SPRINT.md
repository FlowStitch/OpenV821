# OpenV821 unattended development sprint

## Starting point

| Branch | Starting commit | Role |
| --- | --- | --- |
| `main` | `a04bcc6` | v0.1.0-alpha baseline evidence |
| `qualification/v0.1.1-alpha` | `a7e94cf` | Candidate runtime awaiting supervised physical qualification |
| `development/setup-wizard` | `acad161` | Desktop deployment and authenticated dashboard connection |

The local checkout was clean and all three branch heads matched their upstream references. The [one-hour report](STABILITY-2026-12-20.md) records a **CONDITIONAL PASS** with 231 successful SSH probes, 26,522 JPEG marker pairs, 7.37 frames/s on average, no observed reboot or stream interruption, and about 25 MiB available memory. The [hardware record](HARDWARE-QUALIFICATION.md) covers verified stock SD startup, preview and image controls, PTZ and lighting, and the baseline in-flight STOP and DHCP recovery failures.

## Work ledger

| Scope | Branch | Status | Current evidence or gate |
| --- | --- | --- | --- |
| Baseline protection and tracking | `development/sprint-tracking` | RESEARCH COMPLETE | Starting refs and camera restrictions recorded. |
| AP provisioning | `development/network-provisioning` | PARTIALLY IMPLEMENTED | cca4321. Five transition tests plus three release regressions passed under WSL. Vendor AP and DHCP are present in stock artifacts. Backend radio, isolation, and browser provisioning await supervision. |
| Native preparation and compatibility registry | `development/native-module-preparation` | IMPLEMENTED, HARDWARE QUALIFICATION PENDING | afde8ab. Eight WSL tests passed. Host and RV32 QEMU fixture produced the exact private reference pair. Production static RV32 utility and BusyBox applet cross-built. |
| Browser installer and updates | `development/on-camera-installer` | PARTIALLY IMPLEMENTED | 3db294e. Fourteen WSL tests passed. Loopback fixture enforces signed manifests, browser authorization, safe staging, interrupted journal fallback, and rollback. Device CGI and live adapters remain open. |
| Diagnostics | `development/diagnostics` | NOT STARTED | Need explicit export scope, consent, and private handling. |
| Image orientation and PTZ direction | `development/image-orientation` | IMPLEMENTED, HARDWARE QUALIFICATION PENDING | 1def001. Eleven WSL tests and a decoded RV32 JPEG fixture under QEMU passed. Private overlay checksums verified. |
| Color calibration | `development/color-calibration` | NOT STARTED | Algorithm testing can use synthetic fixtures. |
| Resources and monitoring | `development/monitoring` | NOT STARTED | Use saved inputs and offline fixtures. |
| H.264 and RTSP | `research/hardware-video-encoding` | NOT STARTED | Review existing ABI and library evidence. |
| Board photographs | `documentation/camera1-hardware` | NOT STARTED | Optional after implementation priorities. |

## Physical qualification

Leave Camera-1 running its existing card. First qualify candidate `a7e94cf` under supervision on a verified spare FAT32 card. Keep the known-good card available for rollback. Verify the candidate payload and both patched module hashes against the private build and [patch map](../../firmware/patches/modules.json). During a small supervised diagonal with safe clearance, issue STOP after motion starts. Confirm that motion stops before the endpoint and that the reported position matches the hardware. Next, interrupt the test LAN and deliberately assign a new DHCP lease. Verify both pinned SSH ports, loopback dashboard access and a decoded MJPEG stream at the replacement address. Any failure requires stopping the affected test and powering off before reinserting the rollback card.

No live camera probes, deployments, actuator commands, capture sessions, SD writes, or SPI operations have been performed for this sprint. Experimental branches remain separate from `main` and the existing candidate.
