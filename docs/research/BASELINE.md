# December 18, 2026 baseline

The private SD backup inventory has 40 files totaling 5,869,392 bytes, including host OS metadata. [The release inventory](../../firmware/deployment-manifest.json) classifies each entry by whether it ships, is generated on the device, requires a local owner input, or is omitted.

| Reference component | MD5 | SHA-256 |
| --- | --- | --- |
| `FastIoT_factoryTest/vin_v4l2-wb.ko` | `cdf9bef3b74da17947a4122076032f94` | `c930d1d1f258ae4a802d975197fc40abee1feb4585b7b6a451632e39ed808e9d` |
| `FastIoT_factoryTest/www/cgi-bin/mjpeg` | `1de8ece36df46ac43c264f00293c4bd3` | `6cf31118e5937bab47a7bbdf89e36969f40781eb515f789f9965ae72fa3fa94f` |

MD5 identifies the historical copies. Use SHA-256 for deployment integrity checks. The [module reconstruction map](../../firmware/patches/modules.json) also pins the pristine input modules and patched 30 FPS sensor output. The known stock app SquashFS starts at byte `5349376` in the matching 8 MiB read. The two element changesets are seven sensor-mode bytes and one ISP module byte. The tool checks the complete stock and output files.

The owner tested the independent SD startup, key-only SSH, dashboard, image controls, calibrated PTZ and LED toggles on camera. The all-day run was a bench observation. Public startup and provisioning changes, reconstruction, checksums and ZIP layout were validated offline. The common baseline files [listed in the manifest](../../firmware/deployment-manifest.json) retain their original binary bytes.
