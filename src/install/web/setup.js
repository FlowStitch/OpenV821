"use strict";
(() => {
  const { $, all, label, installStep, installProgress } = OpenV821;
  let code = "", csrf = "", unlocked = false, working = false, snapshot;
  const steps = all("[data-step]");
  const stepNames = Object.fromEntries(steps.map(step => [step.dataset.step, step.textContent]));
  const stepStates = {};
  let lastProgress = 0;
  function renderSteps() {
    steps.forEach(step => installStep(step, stepStates[step.dataset.step] || "pending"));
  }
  function mark(values) {
    Object.assign(stepStates, values);
    renderSteps();
  }
  function progress(state, description, value = lastProgress) {
    if (typeof value === "number") lastProgress = value;
    installProgress($("progress"), state, value);
    $("operation-status").textContent = description;
  }
  function sameSlot(a, b) {
    return Boolean(a && b && a.slot === b.slot && a.version === b.version);
  }
  function preservation(before, after) {
    if (!after) return "The previous active slot could not be checked.";
    if (!before && !after.active) return "There was no active slot before the operation.";
    return sameSlot(before, after.active) ? "The previous active slot was preserved." :
      "The previous active slot could not be confirmed.";
  }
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
    const stepName = stepNames[id];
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
    snapshot = undefined;
    Object.keys(stepStates).forEach(key => delete stepStates[key]);
    mark({welcome:"active"});
    progress("pending", "No staging progress reported yet.", 0);
    choose("welcome");
    run(async () => {
      await status();
      mark({welcome:"completed", hardware:"completed", compatibility:supported(snapshot) ? "completed" : "warning"});
      note("");
      choose("hardware");
    });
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
      mark({network:"completed", security:"completed"});
      note("Settings saved to the local fixture.");
      choose("modules");
    });
  });
  const operations = [
    ["stage", "stage", {}, "installation"],
    ["healthy", "health", {healthy:true}, "health"],
    ["failed", "health", {healthy:false}, "health"],
    ["rollback", "rollback", {}, "installation"]
  ];
  for (const [id, endpoint, fields, step] of operations) {
    $(id).addEventListener("click", () => run(async () => {
      if (!await approve($(id).textContent, "This changes only the marked local fixture directory.")) {
        mark({[step]:"cancelled"});
        if (step === "installation") progress("cancelled", "Cancelled before any changes.");
        note("Cancelled before any changes.", "neutral");
        return;
      }
      const before = snapshot.state;
      const rollback = id === "rollback";
      mark({[step]:rollback ? "rollback" : "active"});
      if (step === "installation") {
        lastProgress = 0;
        progress(rollback ? "rollback" : "active",
          rollback ? "Verifying the previous fixture slot. Progress is unknown." :
            "Verifying and staging the bundle. Progress is unknown.", null);
      }
      note(rollback ? "Rollback is in progress." : "Fixture operation in progress.", rollback ? "warn" : "info");

      let result;
      try {
        result = await api(endpoint, {approve:true, ...fields});
        if (rollback && !sameSlot(before.previous, result.active)) {
          throw new Error("Rollback response did not confirm the previous slot is active.");
        }
        if (id === "stage" && !result.pending) throw new Error("Staging response did not confirm a pending runtime.");
        if (id === "healthy" && !sameSlot(before.pending, result.active)) {
          throw new Error("Health response did not confirm the pending runtime is active.");
        }
        if (id === "failed" && result.pending) throw new Error("Pending runtime was not discarded.");
      } catch (error) {
        let observed;
        try { await status(); observed = snapshot.state; } catch { /* Status may also be unreachable. */ }
        const state = rollback ? "rollback-failed" : "failed";
        const message = (rollback ? "Rollback failed. " : "Operation failed. ") + error.message +
          " " + preservation(before.active, observed);
        mark({[step]:state});
        if (step === "installation") progress(state, lastProgress ? "Stopped at the last reported progress." : "No intermediate progress was reported.");
        note(message, "error");
        return;
      }

      snapshot.state = result;
      try { await status(); } catch { /* The operation response already confirms the new fixture state. */ }
      if (rollback) {
        mark({installation:"restored"});
        progress("restored", "Rollback verified. The previous fixture slot is active.", 1);
        note("Rollback verified. The previous fixture slot is active.");
      } else if (id === "stage") {
        mark({installation:"completed", health:"pending", completion:"pending"});
        progress("completed", "Bundle verified and staged. Health verification is pending.", 1);
        note("Bundle verified and staged.");
        choose("health");
      } else if (id === "healthy") {
        mark({health:"completed", completion:"completed"});
        note("Health check completed and the staged slot is active.");
        $("completion-message").textContent = "An active slot is recorded in the local fixture.";
        choose("completion");
      } else {
        mark({health:"cancelled", completion:"pending"});
        note("Pending runtime discarded. " + preservation(before.active, result), "neutral");
      }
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
  mark({welcome:"active"});
  progress("pending", "No staging progress reported yet.", 0);
  buttons();
  choose(current);
})();
