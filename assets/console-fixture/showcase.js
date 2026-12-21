"use strict";
(() => {
  const { $, all } = OpenV821;
  const notice = message => { $("show-message").textContent = message; $("show-message").hidden = false; };
  all("[data-tab]").forEach(tab => tab.addEventListener("click", () => {
    all("[data-tab]").forEach(item => {
      const active = item === tab;
      item.setAttribute("aria-pressed", String(active));
      $(item.dataset.tab).hidden = !active;
    });
    $("show-message").hidden = true;
  }));
  $("balance").addEventListener("input", () => { $("balance-value").value = $("balance").value; });
  $("sample-form").addEventListener("submit", event => { event.preventDefault(); notice("Fixture form is valid."); });
  $("confirm-button").addEventListener("click", () => $("sample-dialog").showModal());
  $("sample-dialog").addEventListener("close", () => {
    if ($("sample-dialog").returnValue === "confirm") notice("Fixture confirmation completed.");
  });
  const setup = {
    detect: [1, 20, "Checking the synthetic device profile.", "info"],
    unsupported: [2, 25, "No verified profile matches. Installation cannot continue.", "warn"],
    writing: [6, 65, "Writing and verifying the synthetic install slot.", "info"],
    failed: [6, 65, "Verification failed. The fixture kept the previous slot.", "error"],
    complete: [8, 100, "Synthetic health check passed.", "ok"]
  };
  function setupState() {
    const [step, percent, message, tone] = setup[$("setup-state").value];
    all("#sample-steps li").forEach((item, index) => index === step ?
      item.setAttribute("aria-current", "step") : item.removeAttribute("aria-current"));
    $("setup-progress").value = percent;
    OpenV821.label($("setup-message"), message, tone);
  }
  $("setup-state").addEventListener("change", setupState);
  setupState();
  const exportInfo = {
    "1": "Redacted compatibility metadata. Suitable for a compatibility submission.",
    "2": "Extended host-side collection can contain device and network details. Review privately.",
    "3": "Full firmware backup can contain credentials and private device data. Keep it local."
  };
  $("export-level").addEventListener("change", () => {
    $("export-info").textContent = exportInfo[$("export-level").value];
    $("export-consent").checked = false;
    $("export-button").disabled = true;
    $("export-output").textContent = "No files have been collected.";
  });
  $("export-consent").addEventListener("change", () => { $("export-button").disabled = !$("export-consent").checked; });
  $("export-button").addEventListener("click", () => {
    $("export-output").textContent = "Level " + $("export-level").value + " fixture completed. No files or firmware were collected.";
    $("export-consent").checked = false;
    $("export-button").disabled = true;
  });
  $("profiles").addEventListener("change", () => { $("profile-current").textContent = $("profiles").value; });
})();
