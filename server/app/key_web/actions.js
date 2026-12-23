"use strict";

// Shared by the chat, key management and guide pages.
window.actionIcon = (() => {
  const paths = {
    alarm: "M20 13a8 8 0 1 1-16 0 8 8 0 1 1 16 0ZM12 9v4l3 2M2 6l4-4M18 2l4 4M7 19l-2 3m12-3 2 3",
    calendar: "M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM8 3v4m8-4v4M3 10h18M8 14h.1M12 14h.1M16 14h.1M8 17.5h.1M12 17.5h.1",
    add: "M12 4v16M4 12h16",
    folderAdd: "M2 7V5a1 1 0 0 1 1-1h6l2 3h10a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V7Zm10 3v7m-3.5-3.5h7",
    upload: "M12 15V3M7 8l5-5 5 5M4 16v5h16v-5",
    move: "M3 8V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H3v-3M2 13h13m-4-4 4 4-4 4",
    archive: "M5 2h10l4 4v16H5zM10 2v2h2v2h-2v2h2v2h-2v2h2v2M10 14h4v4h-4z",
    unpack: "M4 9h16v12H4zM3 5h18v4H3zM12 17V2m-4 4 4-4 4 4",
    chat: "M21 13a5 5 0 0 1-5 5H9l-6 4V8a5 5 0 0 1 5-5h8a5 5 0 0 1 5 5zM8 10.5h.1m3.9 0h.1m3.9 0h.1",
    more: "M5 12a1 1 0 1 1-2 0 1 1 0 1 1 2 0Zm8 0a1 1 0 1 1-2 0 1 1 0 1 1 2 0Zm8 0a1 1 0 1 1-2 0 1 1 0 1 1 2 0Z",
    restore: "M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v5l3 2",
    info: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v6m0-10v.1",
    bin: "M3 7h18M9 4h6M5 7l1 13h6M19 7l-.3 3M21.5 16.5a4.5 4.5 0 1 1-9 0 4.5 4.5 0 1 1 9 0ZM17 14v2.5l1.5 1",
    up: "M12 20V4m-7 7 7-7 7 7",
    sort: "M3 6h18M3 12h13M3 18h8",
    rename: "M9 4h6M12 4v16m-3 0h6M8 8H2v8h6m8 0h6V8h-6",
    edit: "M12 20h9M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z",
    remove: "M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
    save: "M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
    share: "M8 11l8-5M8 13l8 5M8 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM22 5a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM22 19a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
    split: "M3 4h18v16H3zM12 4v16",
    swap: "M2 12h20M7 7l-5 5 5 5M17 7l5 5-5 5",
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
