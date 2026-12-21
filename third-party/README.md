# Third-party components

| Component | Release use and obligations |
| --- | --- |
| BusyBox 1.37.0 | Statically built as `v821-httpd`. The [GPLv2 notice](busybox/LICENSE), unmodified source tarball, [build configuration](busybox/busybox.config), and [build script](../scripts/build_userspace.sh) accompany the executable. The authoritative source distribution is the [BusyBox downloads directory](https://busybox.net/downloads/). |
| Dropbear 2026.94 | Statically built as `dropbear`, `dropbearkey`, and `scp`. See the [upstream repository](https://github.com/mkj/dropbear) and the [included notices](dropbear/LICENSE) for Dropbear and its bundled code. |
| libjpeg-turbo 3.1.0 | Linked into the MJPEG backend. This software is based in part on the work of the Independent JPEG Group. See [the upstream source](https://github.com/libjpeg-turbo/libjpeg-turbo/tree/3.1.0), [license terms](libjpeg-turbo/LICENSE.md) and [IJG notices](libjpeg-turbo/README.ijg). |
| musl | The static executables include musl where applicable. See the [musl notice](musl/COPYRIGHT). |
| GCC runtime | Portions of the build may use GCC runtime support. See the [GCC Runtime Library Exception](https://www.gnu.org/licenses/gcc-exception-3.1.html). |
| Vendor firmware and modules | The ZIP needs compatible firmware already installed and two modules reconstructed locally from owner-supplied files. The public repository carries only independently developed change data and tooling for these modules. |

The owner has yet to select a license for original project materials. Third-party licenses apply to their respective components.
