"use strict";

for (const address of document.querySelectorAll("[data-server-origin]")) {
  address.textContent = window.location.origin;
}

const tablist = document.querySelector(".example-tabs");
const tabs = [...tablist.querySelectorAll("[role=tab]")];

function selectBackend(tab, focus = false) {
  for (const candidate of tabs) {
    const active = candidate === tab;
    candidate.setAttribute("aria-selected", String(active));
    candidate.tabIndex = active ? 0 : -1;
    document.getElementById(candidate.getAttribute("aria-controls")).hidden = !active;
  }
  if (focus) tab.focus();
}

for (const tab of tabs) {
  const panel = document.getElementById(tab.getAttribute("aria-controls"));
  panel.setAttribute("role", "tabpanel");
  panel.setAttribute("aria-labelledby", tab.id);
  panel.tabIndex = 0;
  tab.addEventListener("click", () => selectBackend(tab));
}

tablist.addEventListener("keydown", (event) => {
  const index = tabs.indexOf(event.target);
  const targets = {
    ArrowLeft: (index + tabs.length - 1) % tabs.length,
    ArrowRight: (index + 1) % tabs.length,
    Home: 0,
    End: tabs.length - 1,
  };
  if (index < 0 || !Object.hasOwn(targets, event.key)) return;
  event.preventDefault();
  selectBackend(tabs[targets[event.key]], true);
});

for (const link of document.querySelectorAll("[data-backend-link]")) {
  link.addEventListener("click", () => selectBackend(document.getElementById("tab-" + link.dataset.backendLink)));
}

tablist.hidden = false;
selectBackend(tabs[0]);

for (const button of document.querySelectorAll("[data-copy]")) {
  let reset;
  window.actionIcon(button, "copy", "복사");
  button.hidden = false;
  button.addEventListener("click", async () => {
    const code = document.getElementById(button.dataset.copy);
    try {
      await navigator.clipboard.writeText(code.textContent);
      window.actionIcon(button, "check", "복사됨");
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      window.actionIcon(button, "check", "선택됨");
    }
    clearTimeout(reset);
    reset = setTimeout(() => { window.actionIcon(button, "copy", "복사"); }, 1600);
  });
}
