# OpenV821 design system

OpenV821 uses graphite surfaces, quiet borders and a teal accent to distinguish
interactive controls from camera video. A hexagonal aperture mark identifies
the application, while red is reserved for STOP and errors. The console is
designed to manage an individual camera.

The visual reference review covered dashboard-example.webp and
thingino-example.png. The first informed the preview hierarchy and sidebar.
The second informed compact, grouped camera settings. Their layouts, imagery,
branding and example device settings are outside the OpenV821 app.

## Review locally

From the worktree:

    python scripts/preview_console.py --port 8765

Open http://127.0.0.1:8765/ for the console and
http://127.0.0.1:8765/showcase for the component gallery. The scene, telemetry,
device controls, installer demonstrations and diagnostic output are synthetic.
The preview server only listens on loopback. It never calls a camera.

The Workshop fixture image is an original generated scene and is only served
by the workstation fixture. The asset is excluded from SD runtime packages.
The built-in image generation prompt was:

> Photorealistic static high-wall security camera view into an empty modern
> industrial workshop at dusk: wide-angle slightly downward, a large dark
> graphite framed warehouse roller door centered, organized workbench and tool
> wall to the left, industrial shelving and a glazed side door to the right.
> Cool blue natural light from upper windows and a subtle warm work light on
> one side; readable midtones and authentic muted security camera color.
> Wide 16:9 horizontal composition. No people, no written text, no timestamps,
> no logos, no user interface, no watermarks. An original fictional place.

## Components and integration

- theme.css defines shared tokens, forms, buttons, panels, alerts, dialogs,
  switches, focus indicators, status chips and data rows. The style serves
  the camera console, the component gallery and the loopback installer.
- icons.svg contains original vector marks and UI icons. components.js renders
  these marks and manages dark, light and system preferences. The browser
  persists only console appearance and sidebar geometry.
- console.css defines the camera shell, sidebar, responsive navigation,
  viewfinder, device metrics and PTZ panel. The sidebar switches to a
  keyboard-dismissable drawer below 52 rem, and operation panels stack below
  41 rem. All views share one video element.
- api.js reads and normalizes the capability profile, owns session data, checks
  command inputs, interprets camera responses and assembles the preview URL.
  console.js owns browser state and projects it onto the interface.
- capabilities.json is a schema-1 deployment profile. Enable a feature only
  when its backend and device behavior are verified. The default profile
  describes only the development SD stack. Orientation has a separate
  qualification overlay. Rate metrics remain unavailable until an appropriate
  measurement source exists.
- The authenticated telemetry CGI returns bounded, read-only uptime, memory,
  IP, SD capacity (where the applet supplies it) and module status. None of
  these values come from historical benchmarks. Hardware-dependent work
  remains in existing camera implementations and separate qualification branches.

Controls render only for supported capabilities. STOP goes directly to the
existing qualified CGI command even when a motion request is outstanding.
Entering a non-video page detaches the current stream. Applying stream
settings releases the previous connection before starting a replacement.
The console does not poll status in the background or silently retry
configuration writes. Restore the SSH tunnel, then use Refresh status and
Start preview after a network interruption.

The initial shell is 59,686 bytes (58.3 KiB) uncompressed, including
HTML, CSS, JavaScript, profile JSON and SVG. The fixture image is separate.

## Regression checks

Use Python 3 and Chrome on the workstation. Install Playwright for host tests
only and put its node_modules directory on NODE_PATH.

    npm install --prefix build/browser --no-audit --no-fund playwright@1.66.1
    $env:NODE_PATH = (Resolve-Path build/browser/node_modules).Path
    $env:OPENV821_SCREENSHOTS = Join-Path (Get-Location) build/screenshots
    node --test tests/console.browser.cjs

Run the complete Python regression suite under Linux or WSL.

    python3 -m unittest discover -s tests -v

The browser tests check one stream across navigation, keyboard focus, theme
persistence, concurrent STOP, capability and connection failures, safe text
rendering, input validation, and five viewport sizes. The screenshot pass
covers 3840Ãƒâ€”2160, 1920Ãƒâ€”1080, 1366Ãƒâ€”768, 768Ãƒâ€”1024 and 390Ãƒâ€”844.

## Hardware qualification gates

1. Verify a development package on a separate spare using release rollback
   media and the authorized SSH tunnel. Confirm static MIME types, no browser
   dependency on the Internet, and no new wildcard listener.
2. Check live stream decoding, preview restart, capture-slot contention, and
   browser disconnect cleanup. Compare memory and task behavior against the
   published release using a bounded bench measurement.
3. With the operator present and clear movement space, test short pan and tilt
   movements, in-flight STOP, preset save and recall, independent position
   feedback, and signed-off centering. Test the two existing momentary LED
   controls only. Verify read-only CGI status and that unauthorized requests
   return no telemetry.
4. Interrupt the tunnel and exercise DHCP rebinding, then confirm the camera
   and the new UI recover. Confirm status and controls on desktop and mobile.
5. Exercise the orientation overlay and native preparation package separately,
   following their own checklists. Keep radio provisioning, device diagnostics
   export, production installer activation and calibration control gated until
   their backends and failure paths are reviewed and exercised on hardware.

## Operator refinement checks

The old drawer logo used #overview, which also matched the Device health DOM
section. In narrow Chrome the native anchor navigation jumped to that section.
Ordinary focus restoration could also scroll to bring the menu trigger into
view. Route names are now independent of element IDs, drawer dismissal restores
focus without moving the viewport, and opening the drawer locks the document
while allowing the drawer to scroll. Selecting a different page starts that
page at the top.

The failure examples on the component showcase use declared synthetic progress.
The loopback installer uses only the last confirmed progress, and leaves
operations indeterminate when the service supplies no intermediate values.
The failure track remains visible in red at zero without drawing progress
that was never reported.

Chrome tests exercise desktop sizes of 3840 by 2160, 1920 by 1080, and 1366 by
768, and touch-emulated sizes of 320 by 568, 360 by 800, 390 by 844, 412 by 915,
and 768 by 1024. Physical phone testing remains open.
