# OpenV821 unattended development sprint

## Executive summary

Eight development and research milestones were pushed in separate branches. The combined integration branch passed offline regression on Windows and WSL. The native module preparer and the orientation encoder also passed RV32 QEMU fixtures. Camera-1 remains at its previous baseline. The original v0.1.1-alpha runtime candidate is still the next physical qualification target.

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
| Browser installer and updates | `development/on-camera-installer` | PARTIALLY IMPLEMENTED | 27aa971. Fourteen WSL tests passed. Loopback fixture enforces signed manifests, authorization, staging, journal fallback, rollback and consent for Level 1-3 diagnostic downloads. Device CGI and live adapters remain open. |
| Diagnostics | `development/diagnostics` | PARTIALLY IMPLEMENTED | 83c8578. Eight WSL tests passed. All three host export levels and issue template implemented. Authenticated downloads pass in the installer fixture. Native collection and live MTD qualification remain pending. |
| Image orientation and PTZ direction | `development/image-orientation` | IMPLEMENTED, HARDWARE QUALIFICATION PENDING | 1def001. Eleven WSL tests and a decoded RV32 JPEG fixture under QEMU passed. Private overlay checksums verified. |
| Color calibration | `development/color-calibration` | IMPLEMENTED, HARDWARE QUALIFICATION PENDING | 2ceed1b. Seven tests each on Windows and WSL. Standalone host targets, ROI captures and held-out color error tested with fixtures. No physical calibration or profile import yet. |
| Resources and monitoring | `development/monitoring` | IMPLEMENTED, HARDWARE QUALIFICATION PENDING | 4fcd21d. Five Windows tests passed with PowerShell and Pillow. WSL shell syntax passed. Reconciled stock boot and device-tree memory evidence, but no new camera session. |
| H.264 and RTSP | `research/hardware-video-encoding` | RESEARCH COMPLETE | 1116b9c. Six Windows tests passed, including offline RTP fragmentation. ABI, hardware encoding and RTSP serving remain pending. |
| Board photographs | `documentation/camera1-hardware` | BLOCKED | Selected images were reviewed locally. Automatic approval review rejected remote publication. No photos or derived board changes were pushed. |

## Physical qualification

Leave Camera-1 running its existing card. First qualify candidate `a7e94cf` under supervision on a verified spare FAT32 card. Keep the known-good card available for rollback. Verify the candidate payload and both patched module hashes against the private build and [patch map](../../firmware/patches/modules.json). During a small supervised diagonal with safe clearance, issue STOP after motion starts. Confirm that motion stops before the endpoint and that the reported position matches the hardware. Next, interrupt the test LAN and deliberately assign a new DHCP lease. Verify both pinned SSH ports, loopback dashboard access and a decoded MJPEG stream at the replacement address. Any failure requires stopping the affected test and powering off before reinserting the rollback card.

No live camera probes, deployments, actuator commands, capture sessions, SD writes, or SPI operations have been performed for this sprint. Experimental branches remain separate from `main` and the existing candidate.


## Offline regression and key files

| Scope | Main files | Verification |
| --- | --- | --- |
| Network | scripts/provision-network.sh and docs/research/WIRELESS-PROVISIONING.md | WSL shell syntax and 8 unit tests. Vendor AP command and DHCP evidence came from retained stock files. |
| Native prep and registry | src/install/v821-prepare-modules.c, firmware/patches/compatibility.json, scripts/compatibility.py, and both build scripts | 8 WSL tests. Static RV32 and hash applet cross-builds. Native Linux, RV32 QEMU and Python outputs byte-matched both retained patched modules. |
| Browser installer and update | scripts/installer_fixture.py, scripts/installer_state.py, src/install/web, and docs/installation/BROWSER-INSTALLER-FIXTURE.md | 14 WSL tests and node --check src/install/web/setup.js. Includes untrusted manifest rejection, path allowlists, low storage, locking, journal recovery, locking down changed slot content, and authenticated loopback API. |
| Diagnostics | scripts/collect_diagnostics.py, .github/ISSUE_TEMPLATE/compatibility.yml, and docs/research/DIAGNOSTIC-EXPORT.md | 8 WSL tests. Checked opt-in binary exports and offline partition short reads. |
| Orientation | src/video/v821-orientation.h, src/video/v821-mjpeg-auto2.c, web CGI/dashboard, and scripts/build_orientation_overlay.sh | 11 WSL tests. The RV32 fixture read back actual encoded JPEGs with distinct luma and chroma quadrants in all four orientations. |
| Calibration | scripts/calibration_math.py, scripts/color_calibrate.py, and docs/operation/COLOR-CALIBRATION.md | 7 tests each on Windows and WSL. Synthetic fit improved holdout color error. Host fallback benchmark median 62.33 ms for 640x360. |
| Monitoring | scripts/Monitor-OpenV821.ps1, scripts/MonitorTelemetry.ps1, scripts/MonitorJpegCounter.cs, and docs/testing/MONITORING-CANDIDATE.md | 5 Windows tests with PowerShell and Pillow. WSL shell syntax passed. No monitoring run was started. |
| Cedar/RTP | scripts/h264_rtp_fixture.py and docs/research/HARDWARE-VIDEO-ENCODING.md | 6 Windows tests. Saved stock code identifies Cedar integration in the vendor app. A callable encoder ABI has yet to be established. |
| Combined | integration/sprint-offline at 69c9028 | python -m unittest discover -s tests on Windows: 29 passed, 23 platform-dependent skips. python3 -m unittest discover -s tests under WSL: 51 passed, 1 platform-dependent skip. Both discovered 52 tests. Browser JavaScript syntax passed. |

The combined branch includes the current desktop wizard and preserves its explicit first-use host trust and strict optional fingerprint checks. It resolves documentation conflicts in favor of the completed baseline evidence and the wizard's UART-free installation guide. It is an offline integration branch and is not a deployment candidate.

## Next supervised session

1. **Test the unmodified runtime candidate first.** Use qualification/v0.1.1-alpha at a7e94cf. The local package build is under build/sprint-candidate-a7e94cf. Verify the package SHA-256 and all inner SHA256SUMS before staging the spare. Recheck patched module hashes against the [patch map](../../firmware/patches/modules.json). The private archive is owner-only and contains the two verified proprietary-derived patched files. Provision the spare locally with the existing Wi-Fi and SSH procedures.
2. **Qualify baseline fixes with a rollback card.** Start on the spare with supported stock firmware. Expect the stock SD hook to start the app, explicit sensor/ISP status, key-only port 2222 and the port 2223 dashboard tunnel. Confirm SSH pins, decode preview frames, and test a small supervised in-flight diagonal STOP. Then isolate the bench LAN, interrupt Wi-Fi and assign a new DHCP lease. Verify both pinned SSH listeners, loopback dashboard and MJPEG recover at the new address. If either gate fails, power off and restore the known-good card.
3. **Qualify AP before exposing browser setup.** Use the bounded transition backend contract at cca4321. Establish WPA2, the temporary lease, absent external routing, a safe listener bind and timeout recovery. The stock AP adapter and per-installation credential handoff are pending, so there is no ready-to-boot AP package. Follow the [wireless experiment](../research/WIRELESS-PROVISIONING.md).
4. **Qualify preparation and recovery on a separate spare.** Use afde8ab and the utility/applet hashes in the [native preparation guide](../installation/NATIVE-MODULE-PREPARATION.md). Check the original module files, matching and mismatched inputs, read-back hashes, repeat invocation and interrupted staging. Then use 27aa971 for the [browser fixture](../installation/BROWSER-INSTALLER-FIXTURE.md) and power-loss test planning. Native signature verification, startup integration and actual boot-health activation are still required. Validate host diagnostics first on synthetic fixtures at 83c8578. Only attempt Level 3 with explicit consent and verified read-only interfaces. Compare declared MTD bounds independently of the raw flash.
5. **Exercise optional runtime changes separately.** On a proven spare candidate, verify and apply only the hashed orientation overlay from 1def001. Check all four preview orientations with an asymmetric target and independent short PTZ arrow movements. Use the same spare and the 50-inch display at native resolution under controlled lighting for the calibration utility at 2ceed1b. Keep adaptation and active camera settings as they are until a profile is separately reviewed. The observed qualification run and future standalone monitor at 4fcd21d are separate. Schedule longer runs only under operator supervision. [Orientation hashes](../operation/ORIENTATION-CANDIDATE.md) · [Color setup](../operation/COLOR-CALIBRATION.md) · [Monitoring procedure](MONITORING-CANDIDATE.md)
6. **Reserve H.264 for a dedicated bench experiment.** Use the evidence and RTP fixtures at 1116b9c. Establish the legal and exact Cedar ABI before writing an encoder adapter. Begin with bounded synthetic NV12 and an offline decode on a protected bench, then evaluate an authenticated external RTSP service. [Encoder procedure](../research/HARDWARE-VIDEO-ENCODING.md)

| Offline candidate build artifact | SHA-256 |
| --- | --- |
| allwinner-v821-sd-v0.1.1-alpha.zip | e8db6a7d5dd9d4415a77cc90191ef2a5c90ada1eb42318aad879663db9ee71a0 |
| private-allwinner-v821-sd-v0.1.1-alpha.zip | 84a8cfdc8a64e70eaf2e55f55fbe79e7c46c9b677ca5e5c806173b54f70a7613 |

Both files were built from a7e94cf with scripts/build_release.py and verified offline, including every archive member listed in SHA256SUMS. The private run used the existing owner-provided patched modules. No credential, operator key, camera host key or token appeared in the deployment members. Neither ZIP was published.

## Integration and security boundaries

Keep the baseline and physical qualification branches separate. Integrate compatibility and native preparation first, then a qualified network backend, then the camera bootstrap and installer with signed manifests, a pinned trust root, bounded authenticated diagnostics and actual runtime health checks. Integrate orientation separately after the candidate gates pass. Keep color profile import and activation explicitly controlled, and treat camera H.264/RTSP as a later ABI and resource project. The browser fixture's plaintext HTTP applies to loopback only. Do not move it onto a LAN without an explicit transport and authentication design. Treat Level 2 and 3 output as private.

No live SSH, camera configuration, preview capture, deployment, reboot, actuator activity, SD-card modification, SPI operation or firmware dump was performed during the sprint. No proprietary files, credentials or new releases were published. Development branches contain source, tests and documentation. Compiled bootstrap and orientation artifacts stayed private. The optional board photo originals were preserved.
