# Camera-1 physical SD native installation qualification

December 21, 2026. **CONDITIONAL PASS.** Camera-1 prepared both matching
kernel modules from its original stock files on a physical FAT32 SD during
first boot, then verified and reused the pair on second boot. Controlled
power-loss recovery remains untested.

## Media and package

The operator confirmed the new disposable WYZE card, FAT volume serial
725E-4079. The USB device reported 62,534,975,488 bytes and one MBR FAT32
partition at byte offset 16,777,216. The mounted filesystem reported
62,501,421,056 bytes. The initial inventory contained only Windows filesystem
metadata. The existing FAT32 layout was used without formatting.

The [bootstrap integration](https://github.com/FlowStitch/OpenV821/commit/2f1c214303e67a6d5f46398224ca6903ab4afa2e)
used the published v0.1.1-alpha runtime at 1db62ae and the exact RV32
preparer and hash applet from the [previous qualification](NATIVE-MODULE-QUALIFICATION-2026-12-21.md).
The released ZIP was verified at SHA-256
e73dd6430747de380040a4d8378dffc0984b7ad936e8a39bebf132f9cc88e001.
The native kit was verified at SHA-256
3c412dd271f6e34570578f0b9862a61721d1e8f19aa21651611a1db55fe47854.
The 22 runtime files, package checksum index, and five private provisioning
and PTZ state files were read back from the card before insertion.
The checksum index SHA-256 was
c6dc0f9b4e76201243eb415af30ad5c96245a6c119681cb8c8acca18aa069910.
No kernel modules were present before insertion. The existing Wi-Fi settings
and SSH identity were matched to the private verified backup and reused
for Camera-1. Local private provisioning inputs stayed outside Git.

The bootstrap checks the stock identity and original module hashes, then
runs the native preparer and independently checks both output hashes before
the qualified runtime's module loading block. If this gate rejects, the
startup skips module changes and preserves a key-only SSH recovery path
when the configured Wi-Fi connects. Negative gates were verified under
workstation tests. The full WSL regression suite passed all 23 tests.

## Supervised boots

| Check | First boot | Second boot |
| --- | --- | --- |
| Unique boot ID and FAT32 mounted from the physical SD | Verified | Verified |
| Native preparer | prepared | already-prepared |
| Both original and generated module hashes | Exact match | Exact match |
| Persistent startup log | Compatibility, generation and runtime verified | Reuse verified and first-boot log retained |
| Sensor, ISP and video engine | Sensor and video-engine modules live, ISP patched | Sensor and video-engine modules live, ISP patched |
| Pinned SSH ports 2222 and 2223 | Authenticated | Authenticated |
| Dashboard, preview and read-only PTZ | HTTP 200, three 640×360 MJPEG frames decoded, X=4 Y=4 | HTTP 200, three 640×360 MJPEG frames decoded, X=4 Y=4 |
| Kernel fatal signature scan | No Oops, panic or OOM event observed | No Oops, panic or OOM event observed |
| Available memory at verification | 25,688 KiB | 25,688 KiB |

| Generated physical SD module | SHA-256 on both boots |
| --- | --- |
| sp1405_mipi_30fps.ko | 77f2c0906174e5caa9e5dde69dc618f9d064918637e623d647ff5ee5754224a2 |
| vin_v4l2-wb.ko | c930d1d1f258ae4a802d975197fc40abee1feb4585b7b6a451632e39ed808e9d |

Original stock hashes were
e6ae5fbf5cd24c6f61f295b5154d341cb60ef86b075bbc04e7cf3055f542f16d
for the sensor and
759335c304cc001ee12a9da6218851e28daaf413fd080595952fdd440aa1f67c
for the ISP. Raw workstation evidence is in the ignored
build/physical-sd-evidence directory. Camera-1 remained on the disposable
qualification card after the second boot.

## Remaining gate

The [physical power-loss procedure](NATIVE-SD-POWER-LOSS-PROCEDURE.md)
defines separate staging and publication interruption checkpoints and
recovery criteria. Both completed boots were normal supervised power
cycles. No write was deliberately interrupted. This run qualifies native
startup preparation and reuse on the one tested matching camera and
physical SD card. It does not establish physical power-loss durability.
Both working SD cards and SPI flash were preserved.
