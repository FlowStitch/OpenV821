"use strict";
(() => {
  const { $, all, label, storage } = OpenV821;
  const api = CameraApi;
  const routes = {
    overview: ["Overview", "Camera overview", "Live video, movement, and device health."],
    live: ["Live view", "Live view", "Monitor the feed and operate the camera."],
    imaging: ["Imaging", "Imaging", "Adjust the video preview and supported imaging features."],
    diagnostics: ["Diagnostics", "Diagnostics", "Inspect a snapshot of the available device information."],
    system: ["System", "System", "Manage this browser\u2019s console preferences."]
  };
  const state = {route: "", profile: null, session: false, polling: false, working: false, stopping: false, video: "paused"};
  const shell = document.querySelector(".shell");
  const narrowBreakpoint = getComputedStyle(document.documentElement).getPropertyValue("--mobile-navigation").trim();
  const narrow = matchMedia("(max-width: " + narrowBreakpoint + ")");
  const preview = $("preview");
  const drawer = $("sidebar");
  const menu = $("menu");
  const workspace = document.querySelector(".workspace");
  const skip = document.querySelector(".skip");
  const backdrop = $("nav-backdrop");
  let drawerOpen = false;
  let streamTimer, connectionTimer, streamGeneration = 0;

  function notify(message, tone = "neutral") {
    label($("notice"), message, tone);
    $("notice").hidden = !message;
  }
  function connected(stateText, tone) {
    label($("connection"), stateText, tone);
  }
  function updateButtons() {
    all("[data-command],#recall,#preset-open,#calibrate,#orientation-form button").forEach(button => {
      button.disabled = !state.session || (button.dataset.command === "stop" ? state.stopping : state.working || state.polling);
    });
    all("#orientation-form input").forEach(input => { input.disabled = !state.session || state.polling || state.working; });
    $("play").disabled = !state.session || !state.profile?.features.stream || state.video === "connecting" || state.video === "live";
    $("pause").disabled = state.video === "paused";
    $("refresh").disabled = state.polling || state.working;
  }
  function showCapabilities() {
    const features = state.profile?.features || {};
    all("[data-cap]").forEach(element => { element.hidden = !features[element.dataset.cap]; });
    $("showcase-link").hidden = !state.profile?.fixture;
    $("fixture-toolbar").hidden = !state.profile?.fixture;
    $("fixture-badge").hidden = !state.profile?.fixture;
    $("device-name").textContent = state.profile?.name || "Local camera";
    $("device-version").textContent = state.profile?.version || "Unavailable";
    const dimensions = state.profile?.dimensions;
    $("viewfinder").style.setProperty("--preview-ratio", dimensions ? dimensions[0] / dimensions[1] : 16 / 9);
    $("video-spec").textContent = dimensions ? dimensions.join(" \u00d7 ") + " \u00b7 MJPEG" : "Preview format unavailable";
  }
  function viewing(route) { return route === "overview" || route === "live"; }
  function setRoute(route) {
    if (!Object.hasOwn(routes, route) || (route === "imaging" && !state.profile?.features.imaging)) route = "overview";
    if (viewing(state.route) && !viewing(route)) stopVideo();
    const open = viewing(route);
    $("watch").hidden = !open;
    $("page-overview").hidden = route !== "overview";
    $("lighting").hidden = route !== "live" || !state.profile?.features.illumination;
    ["imaging", "diagnostics", "system"].forEach(id => { $("page-" + id).hidden = route !== id; });
    const [title, heading, description] = routes[route];
    $("crumb").textContent = title;
    $("page-title").textContent = heading;
    $("page-description").textContent = description;
    all("#navigation [data-route]").forEach(link => {
      if (link.dataset.route === route) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    state.route = route;
  }
  function setMenu(open, focusTarget = menu) {
    if (drawerOpen === open) return;
    drawerOpen = open;
    shell.classList.toggle("menu-open", open);
    document.documentElement.classList.toggle("navigation-open", open);
    menu.setAttribute("aria-expanded", String(open));
    backdrop.hidden = !open;
    workspace.inert = open;
    skip.inert = open;
    if (open) {
      drawer.setAttribute("role", "dialog");
      drawer.setAttribute("aria-modal", "true");
      drawer.setAttribute("aria-label", "Camera navigation");
      $("menu-close").focus({preventScroll:true});
    } else {
      drawer.removeAttribute("role");
      drawer.removeAttribute("aria-modal");
      drawer.removeAttribute("aria-label");
      focusTarget.focus({preventScroll:true});
    }
  }
  function restoreRoute() { setRoute(location.hash.slice(1)); }
  function navigate(route) {
    const changesPage = route !== state.route;
    if (changesPage) {
      history.pushState(null, "", "#" + route);
      setRoute(route);
    }
    setMenu(false, changesPage ? $("content") : menu);
    if (changesPage) window.scrollTo(0, 0);
  }
  addEventListener("hashchange", () => {
    if (location.hash === "#content") return;
    restoreRoute();
    setMenu(false, $("content"));
  });
  menu.addEventListener("click", () => setMenu(true));
  $("menu-close").addEventListener("click", () => setMenu(false));
  backdrop.addEventListener("click", () => setMenu(false));
  drawer.addEventListener("click", event => {
    const link = event.target.closest("a[data-route]");
    if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey ||
        event.ctrlKey || event.altKey || event.shiftKey) return;
    event.preventDefault();
    navigate(link.dataset.route);
  });
  document.addEventListener("keydown", event => {
    if (!drawerOpen) return;
    if (event.key === "Escape") {
      event.preventDefault();
      setMenu(false);
    } else if (event.key === "Tab") {
      const focusable = all("a[href], button:not(:disabled)", drawer).filter(item => item.getClientRects().length);
      const edge = event.shiftKey ? focusable[0] : focusable.at(-1);
      if (document.activeElement === edge) {
        event.preventDefault();
        (event.shiftKey ? focusable.at(-1) : focusable[0]).focus();
      }
    }
  });
  narrow.addEventListener("change", event => {
    if (!event.matches) setMenu(false, document.querySelector("#navigation a[aria-current]") || $("content"));
  });
  function collapse(value) {
    shell.classList.toggle("is-collapsed", value);
    $("collapse").setAttribute("aria-label", value ? "Expand sidebar" : "Collapse sidebar");
    $("collapse").setAttribute("aria-expanded", String(!value));
    storage.set("sidebar", String(value));
  }
  collapse(storage.get("sidebar") === "true");
  $("collapse").addEventListener("click", () => collapse(!shell.classList.contains("is-collapsed")));
  function streamStatus(value, description, tone) {
    state.video = value;
    label($("stream-status"), {paused: "Paused", connecting: "Connecting", live: state.profile?.fixture ? "Fixture" : "Preview active", error: "Interrupted"}[value], tone);
    $("stream-message").textContent = description;
    $("stream-empty").hidden = value === "live";
    $("video-label").hidden = value !== "live" || !state.profile?.fixture;
    preview.hidden = value !== "live";
    updateButtons();
  }
  function stopVideo() {
    streamGeneration++;
    clearTimeout(streamTimer);
    clearTimeout(connectionTimer);
    preview.onload = null;
    preview.onerror = null;
    preview.removeAttribute("src");
    streamStatus("paused", "Preview paused", "neutral");
  }
  function startVideo(reconnect = false) {
    if (!state.session || !state.profile?.features.stream || !viewing(state.route)) return;
    stopVideo();
    const generation = streamGeneration;
    const failed = () => {
      if (generation !== streamGeneration) return;
      stopVideo();
      const busy = state.profile?.fixture && $("fixture-scenario").value === "busy";
      streamStatus("error", busy ? "Capture slot busy. Close the other viewer and try again." :
        "Preview unavailable. Check the tunnel or close other viewers, then retry.", "warn");
    };
    streamStatus("connecting", reconnect ? "Reconnecting preview\u2026" : "Opening preview\u2026", "info");
    streamTimer = setTimeout(() => {
      if (generation !== streamGeneration) return;
      preview.onload = () => {
        if (generation !== streamGeneration) return;
        clearTimeout(connectionTimer);
        if (state.video !== "live") streamStatus("live", "", "ok");
      };
      preview.onerror = failed;
      preview.src = api.previewUrl({red: $("red").value, blue: $("blue").value, expand: $("range").checked});
      connectionTimer = setTimeout(failed, 12000);
    }, 750);
  }
  $("play").addEventListener("click", () => startVideo(state.video === "error"));
  $("pause").addEventListener("click", stopVideo);
  addEventListener("pagehide", stopVideo);
  $("fullscreen").addEventListener("click", async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await $("video-surface").requestFullscreen();
    } catch { notify("Fullscreen is unavailable in this browser.", "warn"); }
  });
  $("fullscreen").hidden = !document.fullscreenEnabled;

  function showPosition(reply) {
    const match = [...reply.matchAll(/^Position:\s*X=(-?\d+)\s+Y=(-?\d+)/gm)].at(-1);
    if (match) { $("pan").textContent = match[1]; $("tilt").textContent = match[2]; }
  }
  function showPresets(reply) {
    const menu = $("presets");
    const selected = menu.value;
    const options = reply.split("\n").map(value => value.trim()).filter(value => api.presetName.test(value)).slice(0, 64);
    menu.replaceChildren(new Option("Select a preset", ""), ...options.map(value => new Option(value, value)));
    if (options.includes(selected)) menu.value = selected;
  }
  function showOrientation(reply) {
    if (!api.orientation.test(reply)) throw new Error("Camera returned invalid orientation settings.");
    const [orientation, pan, tilt] = reply.split(",");
    const fields = $("orientation-form").elements;
    fields.horizontal.checked = ["horizontal", "rotate180"].includes(orientation);
    fields.vertical.checked = ["vertical", "rotate180"].includes(orientation);
    fields.pan.checked = pan === "1";
    fields.tilt.checked = tilt === "1";
  }
  const unavailable = "Unavailable";
  const mebibytes = value => value == null ? unavailable : (value / 1024).toFixed(1) + " MiB";
  function duration(value) {
    if (value == null) return unavailable;
    const hours = Math.floor(value / 3600), minutes = Math.floor(value / 60) % 60;
    return (hours ? hours + "h " : "") + minutes + "m";
  }
  function showHealth(data = {}) {
    $("memory").textContent = mebibytes(data.memory);
    $("memory-detail").textContent = data.total == null ? "Linux-visible RAM" : "of " + mebibytes(data.total) + " Linux-visible";
    $("uptime").textContent = duration(data.uptime);
    $("network").textContent = data.address || unavailable;
    $("isp").textContent = data.isp || unavailable;
    $("isp-detail").textContent = data.sensor === "Loaded" ? "Sensor loaded" : "Sensor and video engine";
    const fields = {
      Runtime: state.profile?.version || unavailable, "Wi-Fi address": data.address || unavailable,
      "Available memory": mebibytes(data.memory), Uptime: duration(data.uptime),
      "SD free space": mebibytes(data.freeStorage), Sensor: data.sensor || unavailable,
      "Image processor": data.isp || unavailable, "Video engine": data.engine || unavailable,
      "Sensor / encoded / delivered fps": "Unavailable"
    };
    $("diagnostic-data").replaceChildren(...Object.entries(fields).flatMap(([name, value]) => {
      const key = document.createElement("dt"), text = document.createElement("dd");
      key.textContent = name;
      text.textContent = value;
      return [key, text];
    }));
  }
  async function refresh(autoplay = false) {
    if (state.polling || state.working) return;
    state.polling = true;
    connected("Connecting", "info");
    updateButtons();
    try {
      state.profile = await api.profile();
      showCapabilities();
      restoreRoute();
      if (!state.profile.supported) {
        state.session = false;
        stopVideo();
        showHealth();
        connected("Unsupported firmware", "warn");
        notify("Controls are unavailable for this firmware profile.", "warn");
        return;
      }
      await api.authenticate();
      state.session = true;
      connected("Connected", "ok");
      notify("");
      const features = state.profile.features;
      if (autoplay) startVideo();
      const actions = [];
      if (features.telemetry) actions.push(api.command("device", "status").then(result => showHealth(api.snapshot(result))));
      else showHealth();
      if (features.ptz) actions.push(api.command("ptz", "status").then(showPosition));
      if (features.presets) actions.push(api.command("ptz", "presets").then(showPresets));
      if (features.orientation) actions.push(api.command("ptz", "orientation:get").then(showOrientation));
      const results = await Promise.allSettled(actions);
      if (results.some(result => result.status === "rejected")) notify("Some camera status is unavailable. Refresh to try again.", "warn");
    } catch (error) {
      state.session = false;
      stopVideo();
      showHealth();
      connected(/Session/.test(error.message) ? "Session unavailable" : "Disconnected", "error");
      notify(error.message, "error");
    } finally {
      state.polling = false;
      updateButtons();
    }
  }

  async function operate(endpoint, action) {
    const stopping = action === "stop";
    if (!state.session || (stopping ? state.stopping : state.working)) return false;
    if (stopping) state.stopping = true; else state.working = true;
    updateButtons();
    const feedback = endpoint === "ptz" && viewing(state.route) ? $("ptz-feedback") : null;
    const report = (message, tone) => {
      if (feedback) {
        label(feedback, message, tone);
        feedback.hidden = false;
      } else notify(message, tone);
    };
    try {
      const reply = await api.command(endpoint, action);
      $("raw-output").textContent = reply || "No response body";
      if (endpoint === "ptz") showPosition(reply);
      report(reply.split("\n").at(-1) || "Request completed.", "ok");
      return true;
    } catch (error) {
      $("raw-output").textContent = error.message;
      report(error.message, "error");
      return false;
    } finally {
      if (stopping) state.stopping = false; else state.working = false;
      updateButtons();
    }
  }
  all("[data-command]").forEach(button => button.addEventListener("click", () => operate(button.dataset.endpoint || "ptz", button.dataset.command)));
  $("refresh").addEventListener("click", () => refresh(false));
  $("recall").addEventListener("click", () => {
    if (api.presetName.test($("presets").value)) operate("ptz", "recall:" + $("presets").value);
    else { notify("Select a preset before recalling a position.", "warn"); $("presets").focus(); }
  });
  $("preset-open").addEventListener("click", () => $("presets-dialog").showModal());
  $("calibrate").addEventListener("click", () => $("calibration-dialog").showModal());
  $("confirm-calibration").addEventListener("click", () => {
    $("calibration-dialog").close();
    operate("ptz", "center");
  });
  $("preset-form").addEventListener("submit", async event => {
    event.preventDefault();
    const name = $("preset-name").value.trim();
    if (!api.presetName.test(name)) return;
    if (await operate("ptz", "save:" + name)) {
      $("presets-dialog").close();
      try { showPresets(await api.command("ptz", "presets")); $("presets").value = name; }
      catch (error) { notify(error.message, "warn"); }
    }
  });
  ["red", "blue"].forEach(id => $(id).addEventListener("input", () => { $(id + "-value").value = $(id).value; }));
  $("image-form").addEventListener("reset", () => {
    $("red-value").value = "0";
    $("blue-value").value = "0";
  });
  $("image-form").addEventListener("submit", event => {
    event.preventDefault();
    navigate("live");
    startVideo(true);
  });
  async function saveOrientation(reset) {
    const fields = $("orientation-form").elements;
    const mode = reset ? "normal" : fields.horizontal.checked ?
      (fields.vertical.checked ? "rotate180" : "horizontal") : (fields.vertical.checked ? "vertical" : "normal");
    const value = mode + "," + Number(fields.pan.checked) + "," + Number(fields.tilt.checked);
    if (await operate("ptz", "orientation:set:" + value)) {
      showOrientation(value);
      notify("Orientation saved. Reopen the preview to see the encoded output.", "ok");
    }
  }
  $("orientation-form").addEventListener("submit", event => { event.preventDefault(); saveOrientation(false); });
  $("reset-orientation").addEventListener("click", () => saveOrientation(true));
  $("fixture-scenario").addEventListener("change", async () => {
    try {
      await api.request("/fixture", {method: "POST", body: $("fixture-scenario").value});
      stopVideo();
      await refresh(true);
    } catch (error) { notify(error.message, "error"); }
  });
  showCapabilities();
  restoreRoute();
  refresh(true);
})();
