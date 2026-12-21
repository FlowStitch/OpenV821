# Q602S1A hardware

The December 21 v0.1.1-alpha qualification covers one Q602S1A with the documented stock `Q302S1A_V821B` firmware revision and its original SD startup hook. The [stock image fingerprint](../../firmware/patches/modules.json) identifies the tested firmware. Other Allwinner V821 boards and firmware revisions are unqualified. [Physical qualification report](../testing/QUALIFICATION-V0.1.1-ALPHA-2026-12-21.md)

| Item | Evidence and status |
| --- | --- |
| Allwinner V821, 32-bit RISC-V, sun300iw1 | Tina Linux boot identifies sun300iw1. Camera userspace binaries and modules are ELF32 RISC-V. |
| RAM | Boot reports `Memory: 34908K/63172K`, consistent with approximately 64 MB installed, with less available to Linux. |
| SPI NOR | Boot reports ID `85 20 17` and 8192 KiB. Three 8 MiB reads agreed by SHA-256. |
| Stock software | Boot identifies Linux 5.4.220 and BusyBox 1.33.2. The separately supplied dashboard daemon is built with BusyBox 1.37.0. |
| SP1405, 1280×720, MIPI CSI, BGGR10 | Sensor and driver evidence identify the SP1405 MIPI path. The owner recorded 1280×720 30 FPS sensor operation with the patched module. BGGR10 is the sensor media-bus format in the development notes. The browser preview uses a separate 640×360 NV12 capture path. |
| 2.4 GHz Wi-Fi | Owner-tested station connection. |
| Bluetooth, microphone, speaker | Hardware reported by the owner. Bluetooth enable and speaker enable appear in the board mapping. Audio and Bluetooth software features remain unqualified. |
| Pan/tilt, IR-cut, IR and white lights | Motorized pan/tilt and LED operation were exercised. The unit has a mechanical IR-cut filter. Actuator polarity and timing remain unverified. |
| microSD | The tested nominal 64 GB card is reported as 58.2 GiB in the boot log. Other card layouts and sizes have no compatibility claim. |

## GPIO map

These are Linux GPIO numbers for the tested board. The known dashboard implementation exercises GPIO 103 and 104 and uses the stock motor driver for movement. The other assignments are engineering references from the board notes.

| GPIO | Function | Status |
| --- | --- | --- |
| 79 | Speaker enable | Board mapping |
| 97 | Bluetooth enable | Board mapping |
| 98 | KEY2 | Board mapping |
| 102 | Reset/download input | Board mapping |
| 103 | IR LED | Baseline dashboard test |
| 104 | White LED | Baseline dashboard test |
| 108–111 | X-axis motor | Board mapping and motor-driver-based testing |
| 112–115 | Y-axis motor | Board mapping and motor-driver-based testing |
| 118 | IR-cut ENA | Board mapping only |
| 119 | IR-cut ENB | Board mapping only |

![Close-up of the Q602S1A PCB and annotated UART pads](../../assets/pcb-uart.jpg)
