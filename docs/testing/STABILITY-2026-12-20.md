# Camera-1 one-hour stability validation

**Decision — CONDITIONAL PASS.** Camera-1 completed the one-hour baseline run with continuous observed MJPEG delivery, zero sampled SSH failures, no observed reboot, and no sustained material memory loss. Application and kernel visibility was limited to the saved probes. This is sufficient to begin supervised physical qualification of the v0.1.1-alpha candidate on a verified spare card with a rollback card available. Candidate hardware qualification remains pending.

## Completion and sample accounting

- December 20, 2026, from 19:59:52.906 to 20:59:53.835 CST (UTC−06:00). The monitor ran for **1 h 00 min 00.928 s** and logged `Stopped: Duration elapsed`. The terminal CSV row reports the same reason. The run ended at its configured one-hour limit.
- `samples.csv` contains **233 data rows**. The 231 independent health probes span 59 min 50.908 s. The opening lifecycle row has no health readings. The closing row repeats the last health values and adds 67 frames from the final 8.656 s of capture.
- The regular probe delay was 15 s after the previous probe finished. Measured intervals include probe runtime and monitor scheduling. All 231 health rows contain uptime, memory, and the filtered kernel count.

## Availability, service health, and uptime

- **SSH shell, port 2222** — 231 of 231 authenticated probes succeeded. Zero connection failures or timeouts were recorded.
- **Network** — The combined ping-or-SSH indicator was true in all 231 probes. ICMP succeeded in 230 of 231 probes (99.57%). At 20:11:06.873 one ping probe failed, while SSH succeeded and 116 JPEGs were counted in that interval. The next ping succeeded 15.659 s later and another 116 JPEGs arrived. The log establishes one missed ICMP probe with no observed service interruption. The interval between probes cannot establish outage duration.
- **Dashboard tunnel, HTTP, and MJPEG** — The monitor reached `Receiving` at 19:59:55.981 and logged zero tunnel exits, HTTP/stream errors, reconnects, or `InUse` events. Preview content was observed through the port 2223 tunnel during the run. Dedicated process-restart checks and dashboard control, PTZ, and lighting tests were outside its sampling.
- **Camera uptime** — Uptime rose monotonically from 532.88 s to 4,123.83 s. Its 3,590.95 s increase matched elapsed wall time between health probes within 0.05 s. Zero camera restarts were observed.

## Frame delivery

The monitor counted **26,522 complete JPEG marker pairs**, at about **7.37 frames/s** from first receipt through shutdown. All 230 intervals between health probes yielded frames. There were zero recorded stream-level capture failures and zero capture-slot yields. The first interval included stream startup and had 97 frames. The terminal partial interval had 67. The monitor counts JPEG start/end markers without decoding images or recording frame timestamps, so corrupted or dropped source frames and exact inter-frame stalls cannot be quantified.

| Metric | n | Min | P05 | Median | Mean | P95 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Health probe spacing (s) | 230 | 15.40 | 15.45 | 15.58 | 15.61 | 15.78 | 17.79 |
| Frames per steady interval | 229 | 105 | 109 | 116 | 115.10 | 117 | 123 |
| Interval delivery rate (frames/s) | 229 | 6.52 | 6.98 | 7.44 | 7.37 | 7.55 | 7.92 |

Steady intervals exclude stream startup and the partial shutdown interval. Rates divide each interval's frame delta by its wall time. The lowest steady interval rate coincided with the longest probe interval and the missed ping. It still delivered 116 frames, with the next interval also delivering 116. The monitor services stream reads and health probes in the same loop, which limits the precision of delivery timing during a slow probe. These are MJPEG delivery rates through SSH. The sensor capture rate was outside this test.

## Memory and CPU

| Metric | Min | P05 | Median | Mean | P95 | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Total memory (KiB) | 41,192 | 41,192 | 41,192 | 41,192 | 41,192 | 41,192 |
| Free memory (KiB) | 14,444 | 14,476 | 14,532 | 14,556.71 | 14,670 | 15,532 |
| Available memory (KiB) | 25,052 | 25,086 | 25,140 | 25,162.27 | 25,274 | 26,036 |
| Slab (KiB) | 7,648 | 7,768 | 7,780 | 7,778.77 | 7,792 | 7,792 |
| Unreclaimable slab (KiB) | 5,688 | 5,708 | 5,716 | 5,717.21 | 5,724 | 5,728 |
| Memory in use by availability estimate (%) | 36.79 | 38.64 | 38.97 | 38.91 | 39.10 | 39.18 |

Statistics use the 231 independent health probes and linearly interpolated sample percentiles. Estimated utilization is `(MemTotal - MemAvailable) / MemTotal`. Available memory fell 944 KiB from the pre-stream probe to the final health sample, with 796 KiB of that drop in the first 63 s. The four successive groups of samples averaged 25,224, 25,140, 25,139, and 25,147 KiB available. Slab increased 144 KiB end to end, including a 36 KiB increase in unreclaimable slab. The post-startup memory plateau and small slab growth provide no evidence of a material leak in this hour. A slow or per-process leak remains possible.

CPU utilization, load averages, and per-process memory were unmeasured. The host monitor queried uptime and aggregate memory, and used `pidof mjpeg` to avoid competing for the capture slot.

## Kernel and measurement coverage

- All 231 probes reported **zero lines matching** the monitor's `dmesg` filter for Oops, Call Trace, out of memory, segmentation fault, kernel panic, I/O error, and `BUG:`. The artifacts provide no raw kernel log, general warning count, or separate `dmesg` return status.
- There were zero logged capture-slot yields. The utility would report `InUse` if `pidof mjpeg` or HTTP 503 indicated another viewer held the single capture slot. It would defer the attempt without treating that as a camera failure.
- The startup row omitted health fields before the first probe. The ending row reused the final health probe during orderly shutdown. No scheduled health probe was recorded as skipped or failed. Image decoding, per-process CPU and memory, load averages, PTZ and lighting, and DHCP recovery were outside this measurement.

## Qualification scope

The [hardware qualification record](HARDWARE-QUALIFICATION.md) identifies this as the clean follow-up run on the v0.1.0-alpha baseline after an earlier controlled network interruption and manual recovery. These artifacts contain no deployed firmware hashes. The earlier in-flight STOP failure and the failure to recover SSH and MJPEG after a new DHCP lease remain separate baseline failures. Candidate commit [`a7e94cf`](https://github.com/FlowStitch/OpenV821/commit/a7e94cf) has offline coverage for the repairs. Supervised in-flight STOP and controlled Wi-Fi loss with a changed DHCP lease still need to demonstrate recovery of both SSH listeners and MJPEG on candidate hardware. The 24-hour and 72-hour stages remain untested.

## Source artifacts

Local run `20261220-195952-828-123960` contains `samples.csv` and `monitor.log`. The local monitor source was reviewed to interpret the lifecycle rows, capture-slot behavior, and kernel filters. The raw artifacts remain on the host.

| Artifact | SHA-256 |
| --- | --- |
| `samples.csv` | `ea0480b1de7e049b7d9bce143ff541ac22161e69a879214a79723bd295961eae` |
| `monitor.log` | `78355bdbb1a33c0e0858cd6fb40b9473e6f5718df4a36c2270fe621f48c4ad13` |
