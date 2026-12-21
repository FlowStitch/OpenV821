# V821 hardware video encoding and RTSP

## Stock evidence

The retained `sun300iw1p1` device tree enables `allwinner,sunxi-cedar-ve`. The matching app SquashFS supplies `sunxi-ve.ko`. The module contains Cedar device, encoder locking and DMA buffer symbols. The stock `ipcam` executable contains `/dev/cedar_dev`, `VencCreate`, `VencInit`, input/output queue functions, frame-rate adjustment and H.264 profile mapping strings. These observations establish a stock Cedar encoder integration path. They do not establish a redistributable or independently callable API. No standalone Cedar/VENC encoder library was identified in the inspected root and app file inventories.

An independent encoder needs the exact V821B RV32 musl ILP32D interface and a verified device initialization and buffer ownership sequence. The module alone is insufficient to establish those details. Unknowns include whether the existing padded NV12 frames are accepted, whether the required allocator is accessible, input and output stride and alignment, supported profiles/frame rates/bit rates, DMA memory and initialization constraints when the stock process is inactive. Keep vendor binaries local. Confirm redistribution and linked dependency rights separately for any future SDK-based utility.

## Offline transport boundary

`scripts/h264_rtp_fixture.py` consumes one producer-delimited Annex B access unit and emits bounded RTP single-NAL or FU-A packets with a 90 kHz clock. It does not encode, open sockets, or implement RTSP. Tests check SPS/PPS passthrough, FU-A reassembly, invalid inputs, marker placement and counter wrap. The video adapter should publish parameter sets and an IDR for a new client, use a single producer, assign a bounded queue to each authenticated client, and recover a slow queue by waiting for a new keyframe rather than letting it block capture. [RFC 6184](https://www.rfc-editor.org/rfc/rfc6184.html)

For a first NVR interoperability test, run the RTSP service on a trusted host so the camera owns only one stream and no fan-out. MediaMTX provides an external-host option with configurable authentication. A device-native RTSP library would require a separate RV32 size, memory, licensing and interoperability evaluation. Keep device-side transport on a protected link, use authenticated read access, and define connection, client-count and queue limits. A future secure deployment needs authenticated encrypted transport and cannot infer encryption from plain RTSP. [RTSP protocol](https://www.rfc-editor.org/rfc/rfc7826.html) · [MediaMTX authentication](https://mediamtx.org/docs/features/authentication)

## Smallest supervised experiment

1. Finish normal candidate qualification. Power off, insert a verified spare card with a separate encoder test program, and boot on an isolated bench. Leave the known-good card available. Ensure the baseline capture and the stock encoder are idle. Verify the expected device node and software identities with read-only checks.
2. After establishing the matching SDK ABI and licensing, submit a fixed 640x360 synthetic NV12 pattern with the documented alignment through the validated allocator. Encode one short bounded clip to private SD storage. Collect resulting format, SPS/PPS, keyframes, wall time, memory counters, and read-only kernel error evidence. Decode the clip on a trusted workstation. Require successful cleanup and reproduction on the spare before replacing synthetic input with actual captured frames.
3. If the allocator, format or API cannot be verified, stop. Do not write registers, replace the kernel or load experimental modules on the working camera. If the experimental runtime affects boot, power off and restore the known-good card.

Offline command: `python -m unittest discover -s tests`. No live encoder, camera, RTSP listener or network stream was used.
