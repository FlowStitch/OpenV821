# Browser installer and signed update fixture

This branch implements a loopback-only Linux/WSL fixture. It exercises the browser and API against a marked local directory, never a camera or a card mount. Python 3.11 or newer and an OpenSSH version with SSH signature support are required on the fixture host. The intended device integration uses the existing BusyBox HTTP server and staged native utilities. On-device CGI, live hardware detection, privileged network and module adapters, health-based boot selection, and sustained FAT32 power-loss behavior remain open.

## Exercise the fixture

Run `python3 -m unittest discover -s tests`. Tests generate temporary signing identities and signed test ZIPs, start a loopback server, and exercise staging and recovery. For a browser session use `python3 scripts/installer_fixture.py --fixture-sd DIR --report REPORT --bundle ZIP --allowed-signers FILE`. Create `.openv821-fixture` in an empty directory outside the checkout. Use a redacted report matching the profile schema and a separately trusted signer file. Open the loopback URL and enter the short-lived process setup code displayed in the terminal.

A fixture bundle contains `manifest.json`, its detached OpenSSH signature as `manifest.sig`, and one entry under `payload/` for each allowlisted runtime file. Manifest schema 1 binds the exact profile, version and SHA-256 of every runtime file. Sign the manifest in the `openv821-update` namespace. Configure the allowed-signers file outside the bundle with the principal `openv821-release`. Temporary test keys are suitable only inside local tests. The fixture does not embed a production signing key or a universal credential.

The service binds only to loopback over plaintext HTTP. It checks the Host, per-process authorization code, write Origin and CSRF token. Privileged state changes require explicit approval. The fixture accepts bounded JSON and a single allowlisted public operator key. Network settings saved in the fixture remain private local staging data. The service accepts no browser archive uploads. A local bundle is read with a compressed and expanded size limit, an exact entry allowlist and per-file read-back verification. A lock serializes writes, and two checksummed generation records provide fallback when the newest journal record is torn. The previous runtime stays on disk. The fixture revalidates the signature and payloads before activation or rollback. File and directory synchronization reduce the crash window, with physical FAT32 durability still pending. Factory boot files, stock firmware and SSH host identity are outside the runtime-slot paths.

Before camera integration, qualify the AP provisioning backend and module preparer, implement device-side verification with a pinned bootstrap trust root, preserve access to recovery independently of either runtime slot, and require health evidence from the actual trial runtime before activation. Run power interruption tests on a disposable spare card at each write boundary.

Optional --diagnostics DIR makes explicitly staged archives from all three diagnostic levels available to the authorized fixture operator. Downloads require the same authorization, Origin and CSRF checks as installation actions and explicit approval. The fixture only lists recognized, bounded local archives. Keep the directory outside the checkout, and never place private archives in a public web root.

## Interface review

The loopback wizard shares the console theme and icons. It shows nine separate
steps, disables staging for an unmatched profile, and requires confirmation
before activation, rollback or a diagnostic download. Its progress bar is
indeterminate while the signed staging operation is running. For browser
regression, install Playwright on the workstation and run
node --test tests/installer.browser.cjs. The harness uses ephemeral signing
keys and loopback only, including the Chrome-to-WSL test bridge on Windows.

## Installer status semantics

The console showcase and loopback installer use the same step and progress
components. A step viewed in the wizard is not necessarily complete. Completion
requires a relevant fixture response. The standalone module preparation step
remains pending because the loopback fixture has no module adapter. The stage
operation is indeterminate while in progress because the API provides no
intermediate measurements. Failures stop the indicator at its last known value.
Rollback is amber while running and is labeled verified only after the fixture
confirms that the previous slot became active.
