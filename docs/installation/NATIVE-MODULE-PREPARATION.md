# Native module preparation candidate

The verified source paths are `/system/ko/sp1405_mipi.ko` and `/system/ko/vin_v4l2.ko`. The stock `/lib/modules/5.4.220` aliases point to these paths. Those aliases are not searched as separate candidates. The owner-held app SquashFS bytes match both pristine digests in the public patch map. The production preparer uses only the canonical directory. It takes no path arguments and refuses a destination other than the mounted FAT filesystem at `/media`.

The [profile registry](../../firmware/patches/compatibility.json) records the hardware and firmware match criteria, ABI requirements and qualification evidence and references the existing revision-specific [patch map](../../firmware/patches/modules.json). The matcher reports qualified, known-unqualified, unknown firmware, unsupported hardware, incomplete identification or detection failure. Only the current profile is registered and it remains known-unqualified for this bootstrap. The native tool independently checks exact module sizes, original digest and bytes, final digest, and the reread staged digest. No stock filename is written. It serializes publishers, checks SD free space, syncs staged files, and publishes the verified pair in `/media/openv821-modules` without replacing an existing directory. A subsequent run revalidates that pair. An interrupted run can leave an unreferenced `.openv821-modules.*` staging directory, which is ignored on retry. Filesystem or power-loss behavior still requires a supervised FAT32 test.

## Build and test

1. Build the RV32 static utility with `python3 scripts/build_module_preparer.py --cc CROSS_GCC --output NEW_PATH`. Use the repository's RV32 musl ILP32D toolchain.
2. Build the static BusyBox SHA-256 applet with `sh scripts/build_bootstrap_busybox.sh CROSS_PREFIX NEW_BUILD_DIRECTORY`, then stage its `busybox` at `/media/openv821-bootstrap/bin/busybox` for a future verified bootstrap. The candidate uses the established BusyBox hash implementation.
3. Run `python3 -m unittest discover -s tests` on Linux or WSL. The explicit `--offline-fixture` build accepts test directories and uses the host's `/usr/bin/sha256sum` so it can be exercised in QEMU user mode. Ship only the production build.

Offline verification succeeded on WSL. The Linux fixture and RV32 fixture under QEMU each produced both outputs byte-for-byte identical to the Python preparer and the retained known-good private modules. The production ELF is static RV32 with the double-float ABI. The separately cross-built BusyBox applet returned the expected SHA-256 for abc under QEMU. The SHA-256 values of the private build outputs were:

| File | SHA-256 |
| --- | --- |
| v821-prepare-modules | ff54f3e23d6dcb5ebdbba81e87a035fb335da47105764bab486b8a0c95ac4049 |
| busybox | 963129e79902a9bb1463ce4be06cf27ecc13629ee0722da3387b805b3b029054 |

On a supervised spare card, verify the utility and BusyBox hashes, confirm the expected board and firmware, run the production utility and compare both files against the patch map and the output of the host preparation script. Re-run to verify idempotency. Interrupt one test during staging, restart the bootstrap, and verify no partial directory is treated as a committed pair. Test a deliberately wrong fixture on a separate spare installation. Remove the test card with power off and reinsert the known-good card if anything fails. This utility prepares data only. Module loading and staging into the runtime are separate qualification steps.

## Package for supervised qualification

Build a directory with the production tool, its static hash applet, the
compatibility profile, the patch map and this checklist.

    sh scripts/build_native_qualification.sh /path/to/riscv32-buildroot-linux-musl- build/native-qualification

Only the two tools under openv821-bootstrap/ are staged on the isolated spare.
The package contains no stock flash image, patched vendor modules, Wi-Fi data
or device keys. Use the camera's existing supervised SSH access or local
serial shell to run the tool. This package has no boot hook and does not change
which runtime boots.

1. Verify the package with sha256sum -c SHA256SUMS on the workstation. Use a
   disposable FAT32 spare running the published v0.1.1-alpha baseline and keep
   the known-good rollback card aside. Power off for any card swap.
2. Confirm the camera identifies as the registered compatible model and that
   both exact stock paths exist. Check the original module hashes using the
   staged hash applet and compare against modules.json.
3. Confirm /media is the intended FAT32 spare and that openv821-modules does
   not already exist. Run /media/openv821-bootstrap/v821-prepare-modules.
   Read the JSON result. The applet and tool can be staged in /tmp if the
   stock SD mount does not allow executable files, but the hash applet must
   still be accessible at the production tool's configured path.
4. Rehash the published SD pair and compare against the two patched digests.
   Recheck the original module hashes. Run again to test idempotency.
5. Use the disposable spare for the interruption test. Interrupt a staging
   run, restore power, and verify the tool accepts only a complete,
   hash-verified published pair or prepares a new verified pair.
   A stale staging directory is not a successful publication.
6. Perform mismatched-input checks with the offline fixture. Keep the stock
   firmware paths intact during the hardware test. Record unexpected errors
   and restore the original card with the camera powered off.

Several later gates are separate: FAT32 power-loss behavior, production
signature verification on the camera, startup integration, health-based
activation, and radio isolation. The loopback installer remains a fixture
until all of those dependencies are qualified.
