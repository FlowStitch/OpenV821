"use strict";
(() => {
  const { $, all, label } = OpenV821;
  let code = "", csrf = "", unlocked = false, working = false, snapshot;
  const steps = all("[data-step]");
  const supported = data => Boolean(data?.compatibility?.profile);
  let current = "welcome";
  const small = matchMedia("(max-width: 43rem)");
  const sizeSteps = () => { $("step-picker").open = !small.matches; };
  small.addEventListener("change", sizeSteps);
  sizeSteps();
  function note(text, tone = "ok") {
    $("message").hidden = !text;
    label($("message"), text, tone);
  }
  function choose(id) {
    if (!unlocked && id !== "welcome") return;
    if (!supported(snapshot) && !["welcome", "hardware", "compatibility"].includes(id)) return;
    current = id;
    const stepName = steps.find(step => step.dataset.step === id).textContent;
    $("step-current").textContent = small.matches ? "Step: " + stepName : "Setup steps";
    if (small.matches) $("step-picker").open = false;
    all(".step").forEach(section => { section.hidden = section.id !== id; });
    steps.forEach(step => {
      if (step.dataset.step === id) step.setAttribute("aria-current", "step");
      else step.removeAttribute("aria-current");
    });
  }
  async function api(path, value) {
    const headers = {Authorization: "Bearer " + code};
    const options = {headers, cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(12000)};
    if (value !== undefined) {
      Object.assign(headers, {"Content-Type":"application/json","X-OpenV821-CSRF":csrf});
      Object.assign(options, {method:"POST", body:JSON.stringify(value)});
    }
    const response = await fetch("/api/" + path, options);
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.error === "string" ? data.error : "Fixture request failed.");
    return data;
  }
  function buttons() {
    steps.forEach(step => {
      step.disabled = working || (step.dataset.step !== "welcome" && (!unlocked ||
        (!supported(snapshot) && !["hardware", "compatibility"].includes(step.dataset.step))));
    });
    $("network-next").disabled = working || !supported(snapshot);
    $("stage").disabled = working || !supported(snapshot) || !!snapshot?.state?.pending;
    $("healthy").disabled = $("failed").disabled = working || !snapshot?.state?.pending;
    $("rollback").disabled = working || !!snapshot?.state?.pending || !snapshot?.state?.previous;
    all("button.next:not(#network-next),#settings button[type=submit]").forEach(button => { button.disabled = working; });
  }
  async function status() {
    const data = await api("status");
    csrf = data.csrf;
    delete data.csrf;
    $("package").replaceChildren(...data.exports.map(name => new Option(name, name)));
    $("packages").hidden = data.exports.length === 0;
    delete data.exports;
    unlocked = true;
    snapshot = data;
    $("actions").hidden = false;
    $("status-panel").hidden = false;
    $("status").textContent = JSON.stringify(data, null, 2);
    $("detected-profile").textContent = data.compatibility.profile || "No matching profile";
    $("detected-status").textContent = data.compatibility.state || data.compatibility.status || "Unavailable";
    label($("compatibility-state"), supported(data) ? "Known fixture profile" : "Unsupported firmware", supported(data) ? "ok" : "warn");
    $("compatibility-message").textContent = supported(data) ? "This report can exercise local fixture staging. Camera deployment requires separate hardware qualification." :
      "No verified profile matched. Installation is unavailable; collect a sanitized report for compatibility review.";
    $("completion-message").textContent = data.state.active ? "An active slot is recorded in the local fixture." : "No active slot in the local fixture.";
    buttons();
  }
  async function run(task) {
    if (working) return;
    working = true;
    buttons();
    try { await task(); } catch (error) { note(error.message, "error"); }
    finally { working = false; buttons(); }
  }
  function approve(title, content) {
    const dialog = $("approval");
    $("approval-title").textContent = title;
    $("approval-message").textContent = content;
    dialog.returnValue = "";
    dialog.showModal();
    return new Promise(resolve => dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), {once:true}));
  }
  steps.forEach(step => step.addEventListener("click", () => choose(step.dataset.step)));
  all("[data-next]").forEach(button => button.addEventListener("click", () => {
    if (current === "network" && (!$("ssid").reportValidity() || !$("passphrase").reportValidity())) return;
    choose(button.dataset.next);
  }));
  $("unlock").addEventListener("submit", event => {
    event.preventDefault();
    code = $("code").value;
    $("code").value = "";
    unlocked = false;
    $("actions").hidden = true;
    $("status-panel").hidden = true;
    choose("welcome");
    run(async () => { await status(); note(""); choose("hardware"); });
  });
  // Validate the network fields explicitly, since they are in a hidden wizard step.
  $("settings").noValidate = true;
  $("settings").addEventListener("submit", event => {
    event.preventDefault();
    if (!$("ssid").validity.valid || !$("passphrase").validity.valid) {
      choose("network");
      if ($("ssid").reportValidity()) $("passphrase").reportValidity();
      return;
    }
    if (!$("public-key").reportValidity()) return;
    run(async () => {
      await api("settings", {ssid:$("ssid").value, passphrase:$("passphrase").value, public_key:$("public-key").value});
      $("passphrase").value = "";
      note("Settings saved to the local fixture.");
      choose("modules");
    });
  });
  for (const [id, endpoint, fields, next] of [
    ["stage","stage",{},"health"], ["healthy","health",{healthy:true},"completion"],
    ["failed","health",{healthy:false},"installation"], ["rollback","rollback",{},"completion"]
  ]) {
    $(id).addEventListener("click", () => run(async () => {
      if (!await approve($(id).textContent, "This changes only the marked local fixture directory.")) return;
      $("progress").removeAttribute("value");
      try {
        await api(endpoint, {approve:true, ...fields});
        await status();
        $("progress").value = 1;
        note("Fixture operation completed.");
        choose(next);
      } catch (error) { $("progress").value = 0; throw error; }
    }));
  }
  function download(blob, name) {
    const url = URL.createObjectURL(blob), link = document.createElement("a");
    link.href = url;
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }
  $("diagnostics").addEventListener("click", () => run(async () => {
    const data = await api("diagnostics");
    download(new Blob([JSON.stringify(data, null, 2)], {type:"application/json"}), "openv821-fixture-status.json");
  }));
  $("download").addEventListener("click", () => run(async () => {
    const name = $("package").value;
    if (!name || !await approve("Download diagnostic archive?", "Extended and full-backup archives may contain private data. Review this file locally.")) return;
    const response = await fetch("/api/download", {
      method:"POST", cache:"no-store", signal: AbortSignal.timeout(12000),
      headers:{Authorization:"Bearer "+code,"Content-Type":"application/json","X-OpenV821-CSRF":csrf},
      body:JSON.stringify({filename:name,approve:true})
    });
    if (!response.ok) throw new Error((await response.json()).error);
    download(await response.blob(), name);
  }));
  buttons();
  choose(current);
})();
