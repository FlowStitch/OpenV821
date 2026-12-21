# Camera-1 native module preparation qualification

December 21, 2026 (Central Standard Time). **CONDITIONAL PASS.** The production
RV32 preparer from the fbe3c16 qualification package generated and verified
both modules on Camera-1 from its stock module files. The native preparation
result applies to the tested Q602S1A / Q302S1A_V821B stock profile. Production
SD installation and physical power-loss recovery remain separate gates.

## Package and isolation

- The qualification ZIP SHA-256 was
  3c412dd271f6e34570578f0b9862a61721d1e8f19aa21651611a1db55fe47854.
  Every inner SHA-256 matched. The compatibility and module maps matched
  fbe3c16 byte for byte.
- The exact packaged preparer SHA-256 was
  ff54f3e23d6dcb5ebdbba81e87a035fb335da47105764bab486b8a0c95ac4049.
  The packaged BusyBox hash applet SHA-256 was
  3485dd3dab68168523889b820d5a13ace56e34ddc47a775b76712212cccdcfc3.
- The production program takes no path arguments. Launching it from a
  temporary working directory would still write to the active SD at /media.
  Instead, a test-only RV32 runner established a private mount namespace
  with private propagation and a chroot on the camera's /tmp tmpfs. The
  chroot's /media was a distinct FAT32 loop filesystem backed by a sparse
  blank image in tmpfs. The runner verified the FAT magic and separate
  device before execution. The camera's real /media stayed outside the
  chroot. Four uploaded inputs were reread and verified before execution.
- The runner hashed the live original module files with the packaged applet
  and copied them into the chroot's private /system/ko. The test modified
  only one byte of the copied ISP input for the rejection trial. The live
  /system was a read-only SquashFS mount.

## On-device digests

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| /system/ko/sp1405_mipi.ko | 22,508 | e6ae5fbf5cd24c6f61f295b5154d341cb60ef86b075bbc04e7cf3055f542f16d |
| /system/ko/vin_v4l2.ko | 398,532 | 759335c304cc001ee12a9da6218851e28daaf413fd080595952fdd440aa1f67c |
| Generated sp1405_mipi_30fps.ko | 22,508 | 77f2c0906174e5caa9e5dde69dc618f9d064918637e623d647ff5ee5754224a2 |
| Generated vin_v4l2-wb.ko | 398,532 | c930d1d1f258ae4a802d975197fc40abee1feb4585b7b6a451632e39ed808e9d |

Both generated output hashes matched the known-good references. The original
inputs also matched independent read-back hashing through pinned SSH.

## Native execution and storage

| Trial | Wall time | Peak RSS reported by wait4 | Exit | Evidence |
| --- | ---: | ---: | ---: | --- |
| Wrong ISP input of the correct size | 56.497 ms | 468 KiB | 1 | Stock module validation failed. Nothing was published and the fixture's FAT usage returned to its initial value. |
| Abrupt interruption during staging | 98.863 ms | 468 KiB | 153 | The test harness set a 64 KiB per-file limit. The production worker died with SIGXFSZ while writing the ISP output. The unopened published path remained absent. One staging directory contained the full 22,508-byte sensor file and a partial 65,536-byte ISP file. |
| Recovery with the correct inputs | 163.837 ms | 468 KiB | 0 | The worker ignored the stale stage, published a fresh pair, and both files matched the reference digests. |
| Idempotent rerun | 50.045 ms | 468 KiB | 0 | The worker returned already-prepared after verifying both outputs again. |

Time is monotonic on-device fork-to-reap wall time, excluding SSH and fixture
setup. RSS is the high-water value returned by wait4 for the worker, rather
than a device-wide or simultaneous multi-process memory measurement.

The utility checks for 486,576 free bytes, consisting of 421,040 bytes of
payload and 65,536 bytes of headroom. The successful pair increased FAT
allocation by 421,888 bytes. The interrupted stage used another 88,576 bytes.
Observed FAT usage, including the already-staged hash applet and the orphan,
peaked at 693,760 bytes. The blank image's logical size was 40 MiB, with
16 KiB allocated initially on tmpfs. Uploaded inputs totaled 502,292 bytes.
The peak aggregate tmpfs allocation across the entire sandbox was unmeasured.
The interruption test exercises process termination and restart. It does not
exercise loss of power or durability on physical SD media.

## Camera continuity and conclusion

Camera-1 was running the published v0.1.1-alpha release on the tested riscv32
Linux 5.4.220 profile. Pinned host-key authentication on 2222 and the separate
dashboard-forwarding SSH connection on 2223 succeeded before and after.
Initial uptime was 7,642.13 s and MemAvailable was 25,620 KiB. Final uptime
was 7,884.07 s and MemAvailable was 25,600 KiB. The boot ID remained equal,
and the real /media mount kept the same device and mount identity.
The ISP reported patched and the video engine reported loaded throughout.
The dashboard returned HTTP 200 before and after. FFmpeg decoded three
640×360 MJPEG frames in each check, and read-only PTZ position was X=4, Y=4.
The two active SD module files retained the reference hashes.

The private FAT was unmounted and the temporary loop backing association
cleared. The camera's scratch directory was removed after evidence collection.
The production kernel modules remained loaded throughout.

**Yes, the tested compatible camera can prepare its own exact patched modules
directly from the stock files it already has. An SPI flash dump is unnecessary
for native module generation on this verified profile.** This establishes
native preparation and process-interruption recovery on Camera-1. A supported
end-user installer still needs supervised validation on disposable physical
FAT32 media, including power-loss behavior and the production bootstrap
integration. Other hardware or stock module revisions remain unqualified.
