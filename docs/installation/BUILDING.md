# Build and verify

## Recreate the deployment ZIP

From the source checkout, with Python 3.10 or later, run `python3 scripts/build_release.py`. The exact filenames and bytes are taken from [the manifest](../../firmware/deployment-manifest.json), versioned sources, and checked binary data. ZIP member ordering, permissions and timestamps are fixed. The archive includes `SHA256SUMS` for all other members and a separate checksum for the full ZIP.

Use `python3 scripts/build_release.py --modules local-modules` to assemble a **private** ZIP with modules prepared from your own authorized inputs. It creates a `private-` prefixed filename in `dist/`. Wi-Fi credentials, keys and device state stay outside both archive modes.

Run `python3 -m unittest discover -s tests` from the checkout. Use `sh -n` for the startup, tools, CGI and userspace build shell files. Deploy only after checks pass and a rollback card is available.

## Build for the camera

Use Linux or WSL, CMake, make, tar, and a Linux-hosted RV32 musl cross-toolchain with a riscv32/ILP32D sysroot. The baseline used the Buildroot `riscv32-ilp32d--musl--stable-2025.08-1` SDK. Run its relocation script after unpacking it. Obtain the [libjpeg-turbo 3.1.0 source](https://github.com/libjpeg-turbo/libjpeg-turbo/tree/3.1.0), then run the following from the checkout. The argument ending in a dash is the executable prefix.

```sh
sh scripts/build_userspace.sh /path/to/sdk/bin/riscv32-buildroot-linux-musl- /path/to/libjpeg-turbo-3.1.0 build
```

This compiles the preview backend, motor helper, FPS and probe tools, and BusyBox HTTP daemon. Different toolchain versions, flags or paths may change binary digests. The deployed baseline already includes these executables. Keep experimental builds on a scratch card until tested. The included video diagnostics may take exclusive control of the device or change controls. Stop all preview clients before using them.

The SSH clients and servers use Dropbear 2026.94. Install the RV32 musl SDK in your path. From the [upstream Dropbear](https://github.com/mkj/dropbear) 2026.94 source directory, the baseline configuration was `./configure --host=riscv32-buildroot-linux-musl --enable-static --disable-zlib --disable-syslog`, followed by `make PROGRAMS='dropbear dropbearkey scp'`. See [licenses and attribution](../../third-party/README.md).

Runtime dependencies include the stock Tina Linux 5.4.220 kernel, stock `wifi` utility, BusyBox shell and networking tools, the SD startup hook at `/media`, the stock motor driver, the original video-engine module, and locally reconstructed sensor and ISP modules. Stock vendor libraries and dumps are kept outside the release.
