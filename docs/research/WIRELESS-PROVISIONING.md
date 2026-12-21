# Stock wireless and provisioning

Station mode is established on Camera-1. The stock device tree enables the XRadio RPBuf transport and carries a disabled sun300wi SIP Wi-Fi bypass node. The root filesystem has the V821 FMAC driver, V821B boot/MAC/SDD firmware files and the vendor Wi-Fi manager. These artifacts identify the V821B wireless subsystem. A separate external radio part number is unconfirmed.

The vendor Wi-Fi utility advertises station and secured AP modes and a SoftAP distribution workflow. Its help also says omitting a passphrase can start a default or open network. The app filesystem includes two provisioning scripts with station helper references. The root filesystem supplies BusyBox DHCP client and server applets and a DHCP server configuration. Offline inspection did not establish an installed hostapd, DNS responder for a captive portal, or a usable nl80211 AP interface. The FMAC artifact and vendor AP command are evidence of a possible AP path. They cannot establish over-the-air WPA2, supported combinations of interface modes or a working DHCP and AP-to-station transition.

## Implemented boundary

The POSIX provisioning driver takes four local credential files from its caller. Setup credentials must be individually generated for each installation and delivered privately to its owner. The driver validates bounded single-line inputs, refuses an empty or short setup passphrase, gates AP operation on isolation, and returns a fixed status after station success or recovery. Backend output is suppressed to avoid logging credentials. Callers must serialize privileged operations and keep pending Wi-Fi settings separate from active files until station readiness; the driver does not write those files. The SD Wi-Fi files remain the supported fallback.

An independently qualified backend must implement isolate, ap-start, dhcp-start, assert-isolated, dhcp-stop, ap-stop, station-start, station-wait and station-stop. Stop operations must be idempotent and limited to processes started for setup. Readiness means fresh association and a lease on the expected interface. Backend start and wait calls must be bounded. Isolation requires no forwarding, no default route on the setup interface, setup-only DHCP without an Internet gateway, a web listener bound to the setup address, and teardown of that listener before enabling station mode. A captive portal and vendor driver invocation remain deferred.

## Supervised qualification

1. Prepare a spare FAT32 card and keep the proven card as rollback. Boot the spare with an explicitly enabled test bootstrap on an isolated bench network. Keep the original camera configuration and SPI intact.
2. Record driver/kernel versions and reported interface modes if a read-only compatible tool is available. With a unique test SSID and WPA2 passphrase, verify a second device can associate, rejects a wrong key and receives a setup-only lease. Confirm a different LAN cannot reach the setup listener or receive its DHCP offers. Keep routing and Internet disabled.
3. Stop the test AP and DHCP, then attempt station association with valid settings. Confirm a fresh DHCP lease and reachability of the expected pinned SSH and dashboard services. Confirm the AP and setup HTTP listener are gone. Repeat with an invalid station passphrase. Confirm the station attempt is bounded, the AP recovers, and the prior SD settings are unchanged.
4. On any failure, halt the experiment, power off and reinstall the known-good card. Review local logs without sharing credentials.

Offline: run python3 -m unittest discover -s tests -p test_provision_network.py and sh -n scripts/provision-network.sh. The tests use an inert backend.
