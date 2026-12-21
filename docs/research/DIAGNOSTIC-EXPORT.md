# Diagnostic collection and private export

`scripts/collect_diagnostics.py` implements the host-side export contract and offline fixtures. A future on-camera bootstrap needs a native or stock-userspace adapter to collect the inputs and serve authenticated downloads. No live MTD read was attempted during the sprint.

1. **Level 1** writes reviewed hardware properties, memory counters, original module SHA-256 hashes, partition layout, and timestamped boot/kernel error categories. It drops raw log text and unrecognized input fields. Review retained model, status and firmware values before publishing. Use the compatibility issue template for Level 1 results only.
2. **Level 2** requires `--consent 'PRIVATE DEVELOPMENT EXPORT'`. It includes an explicit allowlist of the two stock camera modules, a staged device tree, and the two ISP configurations. Use it only with owner-selected stock paths, check redistribution rights, and keep the output private.
3. **Level 3** requires `--consent 'PRIVATE RAW FIRMWARE'` plus an operator-verified layout. A supervised Linux path uses the read-only MTD character node, confirms each name, offset and size through sysfs, and reads each partition separately. Missing offsets or a mismatch prevent that partition read. The test path reads regular fixture files instead. Raw firmware can contain Wi-Fi credentials, device and account identifiers, cloud tokens, keys, and proprietary binaries.

Set `--output` to a supervised spare SD directory, or use a private local fixture directory. The tool checks storage, streams bounded binary inputs into compressed ZIP members, and records byte counts, SHA-256, failures and package completeness. Partial reads are marked. It never uploads any output. Before adding browser downloads, expose only artifacts registered by bootstrap to an authenticated, authorized administrator. Keep Level 2 and 3 off unauthenticated AP endpoints. A future private submission process should arrange a private, access-controlled transfer directly with a maintainer after agreeing on the minimum necessary files and retention. No standing intake service is assumed.

## Camera-1 MTD evidence

The retained stock cold-boot log lists these `spif` windows. Offsets are hexadecimal and ends are exclusive.

| Window | Start | End |
| --- | --- | --- |
| uboot | 000000 | 050000 |
| env | 050000 | 051000 |
| boot | 051000 | 29a000 |
| riscv0 | 29a000 | 32a000 |
| rootfs | 32a000 | 51a000 |
| app | 51a000 | 7ae000 |
| userdata | 7ae000 | 7be000 |
| factory | 7be000 | 7c0000 |
| resource | 7c0000 | 800000 |
| UDISK | 800000 | 800000 |

The nine non-empty declared windows cover the 8 MiB range without gaps or overlaps. The zero-length UDISK entry contributes no data. This describes the reported partition layout. It does not establish a full raw SPI device, executable access through every MTD node, or equivalence to a hardware-programmer dump. Compare named partition captures to independently known offsets on a supervised spare setup before claiming raw-image equivalence. Never use erase or write commands.

Offline checks: `python3 -m unittest discover -s tests`. The tests cover sanitization, consent, explicit allowlists, checksums, gaps, overlaps, short reads and insufficient storage.
