"use strict";
window.OpenV821 = (() => {
  const $ = (id) => document.getElementById(id);
  const all = (selector, parent = document) => [...parent.querySelectorAll(selector)];
  const media = matchMedia("(prefers-color-scheme: light)");
  const storage = {
    get(key) { try { return localStorage.getItem("openv821:" + key); } catch { return null; } },
    set(key, value) { try { localStorage.setItem("openv821:" + key, value); } catch { /* optional */ } }
  };
  const icons = (parent = document) => {
    all("[data-icon]", parent).forEach((element) => {
      if (element.firstChild || !/^[a-z]+$/.test(element.dataset.icon)) return;
      const namespace = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(namespace, "svg");
      const use = document.createElementNS(namespace, "use");
      svg.setAttribute("class", "icon");
      svg.setAttribute("aria-hidden", "true");
      svg.setAttribute("fill", "none");
      svg.setAttribute("stroke", "currentColor");
      svg.setAttribute("stroke-width", "1.65");
      svg.setAttribute("stroke-linecap", "round");
      svg.setAttribute("stroke-linejoin", "round");
      svg.setAttribute("viewBox", "0 0 24 24");
      if (element.dataset.icon === "logo") svg.setAttribute("viewBox", "0 0 32 32");
      use.setAttribute("href", "/ui/icons.svg#" + element.dataset.icon);
      svg.append(use);
      element.append(svg);
    });
  };
  const themes = ["dark", "light", "system"];
  let preference = storage.get("theme");
  if (!themes.includes(preference)) preference = "dark";
  function applyTheme() {
    document.documentElement.dataset.theme = preference === "system" ? (media.matches ? "light" : "dark") : preference;
    all("[data-theme-select]").forEach(select => { select.value = preference; });
  }
  function label(element, content, tone) {
    element.textContent = content;
    if (tone) element.dataset.tone = tone;
  }
  media.addEventListener("change", applyTheme);
  document.addEventListener("change", event => {
    if (!event.target.matches("[data-theme-select]") || !themes.includes(event.target.value)) return;
    preference = event.target.value;
    storage.set("theme", preference);
    applyTheme();
  });
  document.addEventListener("click", event => {
    const close = event.target.closest("[data-close]");
    if (close) close.closest("dialog").close();
  });
  icons();
  applyTheme();
  return { $, all, icons, label, storage };
})();
