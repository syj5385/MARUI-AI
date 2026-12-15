"use strict";

// Shared by the chat, key management and guide pages.
window.actionIcon = (() => {
  const paths = {
    add: "M12 4v16M4 12h16",
    edit: "M12 20h9M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z",
    remove: "M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
    save: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
    share: "M8 11l8-5M8 13l8 5M8 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM22 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM22 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
    close: "M6 6l12 12M18 6 6 18",
    back: "M14 5l-7 7 7 7",
    copy: "M9 9h12v12H9zM5 15H3V3h12v2",
    expand: "M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6",
    fork: "M6 3v14a3 3 0 1 0 2 0M6 14c0-6 12 0 12-8V3m-3 3 3-3 3 3",
    pause: "M8 5v14M16 5v14",
    resume: "M6 4v16l14-8Z",
    run: "M13 2 4 14h7l-1 8 10-13h-8Z",
    check: "M4 12l5 5L20 6",
    reload: "M20 10a8 8 0 1 0 0 5M20 4v6h-6"
  };
  function apply(button, name, label) {
    const ns = "http://www.w3.org/2000/svg";
    const icon = document.createElementNS(ns, "svg");
    for (const [key, value] of Object.entries({
      viewBox:"0 0 24 24", width:20, height:20, fill:"none", stroke:"currentColor",
      "stroke-width":1.8, "stroke-linecap":"round", "stroke-linejoin":"round", "aria-hidden":"true"
    })) icon.setAttribute(key, value);
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", paths[name]);
    icon.append(path);
    button.classList.add("plain-icon");
    button.classList.remove("button", "quiet", "primary");
    button.title = label;
    button.setAttribute("aria-label", label);
    button.replaceChildren(icon);
    return button;
  }
  for (const button of document.querySelectorAll("[data-action-icon]")) {
    apply(button, button.dataset.actionIcon, button.getAttribute("aria-label") || button.textContent.trim().replace(/^[+＋←]\s*/, ""));
  }
  return apply;
})();
