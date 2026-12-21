"use strict";
window.CameraApi = (() => {
  const capabilities = ["stream", "imaging", "ptz", "presets", "calibration", "illumination", "telemetry", "orientation"];
  const presetName = /^[a-zA-Z0-9_-]{1,32}$/;
  const orientation = /^(normal|horizontal|vertical|rotate180),[01],[01]$/;
  const validToken = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  const ptzCommand = /^(left|right|up|down|home|center|stop|status|presets)$/;
  const gpioCommand = /^(status|ir-test|white-test)$/;
  let token = null;

  async function request(url, options = {}, timeout = 8000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    try {
      const response = await fetch(url, {cache: "no-store", credentials: "same-origin", signal: controller.signal, ...options});
      if (!response.ok) throw new Error("Request failed (HTTP " + response.status + ").");
      return await response.text();
    } catch (error) {
      if (error.name === "AbortError") throw new Error("Camera request timed out.");
      if (error instanceof TypeError) throw new Error("Camera connection interrupted. Check the SSH tunnel.");
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }
  async function profile() {
    const raw = JSON.parse(await request("/ui/capabilities.json"));
    if (raw.schema !== 1 || !raw.features) throw new Error("Camera capability profile is unavailable.");
    const dimensions = Number.isInteger(raw.width) && Number.isInteger(raw.height) &&
      raw.width > 0 && raw.width <= 8192 && raw.height > 0 && raw.height <= 8192;
    return {
      name: typeof raw.name === "string" ? raw.name.slice(0, 48) : "Local camera",
      version: typeof raw.version === "string" ? raw.version.slice(0, 48) : "Unavailable",
      supported: raw.supported === true,
      fixture: raw.fixture === true,
      dimensions: dimensions ? [raw.width, raw.height] : null,
      features: Object.fromEntries(capabilities.map(name => [name, raw.supported === true && raw.features[name] === true]))
    };
  }
  async function authenticate() {
    token = null;
    const value = (await request("/token.txt")).trim().toLowerCase();
    if (!validToken.test(value)) throw new Error("Session unavailable. Reconnect through the SSH tunnel.");
    token = value;
  }
  async function command(endpoint, action) {
    const arg = action.split(":");
    const allowed = endpoint === "ptz" ?
      ptzCommand.test(action) || (arg.length === 2 && /^(save|recall)$/.test(arg[0]) && presetName.test(arg[1])) ||
      action === "orientation:get" || (arg.length === 3 && arg[0] === "orientation" && arg[1] === "set" && orientation.test(arg[2])) :
      (endpoint === "gpio" && gpioCommand.test(action)) || (endpoint === "device" && action === "status");
    if (!allowed) throw new Error("Unsupported camera command.");
    if (token === null) throw new Error("Session unavailable. Refresh status to reconnect.");
    // Homing and recalling distant presets can take many 100-step motor operations.
    const longMovement = endpoint === "ptz" && (action === "home" || arg[0] === "recall");
    const result = await request("/cgi-bin/" + endpoint, {method: "POST", body: token + "\n" + action + "\n"},
      longMovement ? 95000 : 8000);
    const reply = result.trim().slice(0, 4096);
    // BusyBox may return HTTP 200 when a CGI reports failure in its text body.
    if (!reply && action !== "presets") throw new Error("The camera did not accept the request. Refresh status to reconnect.");
    if (/^(?:unauthorized|invalid command|invalid orientation|stop failed|controller busy|ptz busy|gpio controller busy|cannot |preset could not |rejected|ptz calibration required|calibration required|position mismatch)/im.test(reply) && action !== "presets") {
      throw new Error(reply.split("\n").slice(-1)[0].slice(0, 160));
    }
    return reply;
  }
  function snapshot(text) {
    const items = Object.fromEntries(text.split("\n").map(line => line.split("=", 2)).filter(pair => pair.length === 2));
    const uint = key => /^\d{1,12}$/.test(items[key] || "") ? Number(items[key]) : null;
    return {
      memory: uint("memory_kib"), total: uint("total_kib"), uptime: uint("uptime_s"),
      freeStorage: uint("storage_free_kib"),
      address: /^(?:\d{1,3}\.){3}\d{1,3}$/.test(items.address || "") ? items.address : null,
      isp: ({patched: "Patched", "stock-fallback": "Stock fallback", unavailable: "Unavailable"})[items.isp] || "Unavailable",
      engine: items.video_engine === "loaded" ? "Loaded" : "Unavailable",
      sensor: items.sensor === "loaded" ? "Loaded" : "Unavailable"
    };
  }
  function previewUrl(values) {
    const value = raw => Number.isInteger(Number(raw)) ? Math.max(-40, Math.min(40, Number(raw))) : 0;
    const params = new URLSearchParams({range: values.expand ? "expand" : "normal", cr: value(values.red), cb: value(values.blue), t: Date.now()});
    return "/cgi-bin/mjpeg?" + params;
  }
  return {profile, authenticate, command, snapshot, previewUrl, orientation, presetName, request};
})();
