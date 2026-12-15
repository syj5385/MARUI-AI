"use strict";

const backButton = document.getElementById("updates-back");
const statusEl = document.getElementById("updates-status");
const contentEl = document.getElementById("updates-content");

if (backButton) {
  backButton.addEventListener("click", () => {
    if (window.history.length > 1) {
      window.history.back();
    } else {
      window.location.href = "/conversions";
    }
  });
}

function showStatus(text, isError = false) {
  if (!statusEl) return;
  statusEl.textContent = text || "";
  statusEl.hidden = !text;
  statusEl.classList.toggle("error", Boolean(isError));
}

function renderMarkdown(source) {
  if (typeof window.markdownit === "function") {
    const md = window.markdownit({ html: false, linkify: true, breaks: true });
    const defaultLinkOpen = md.renderer.rules.link_open
      || ((tokens, idx, options, env, self) => self.renderToken(tokens, idx, options));
    md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
      const href = tokens[idx].attrGet("href") || "";
      if (/^https?:\/\//i.test(href)) {
        tokens[idx].attrSet("target", "_blank");
        tokens[idx].attrSet("rel", "noopener noreferrer");
      }
      return defaultLinkOpen(tokens, idx, options, env, self);
    };
    contentEl.innerHTML = md.render(source);
  } else {
    const pre = document.createElement("pre");
    pre.textContent = source;
    contentEl.replaceChildren(pre);
  }
  contentEl.hidden = false;
}

async function loadUpdates() {
  try {
    const response = await fetch("/conversions/update.md", {
      cache: "no-store",
      credentials: "same-origin",
      headers: { "X-Chat-Client": "web" },
    });
    if (response.status === 401 || response.status === 403) {
      window.location.replace("/conversions");
      return;
    }
    if (!response.ok) throw new Error("업데이트 내역을 불러오지 못했습니다.");
    const text = await response.text();
    if (!text.trim()) {
      showStatus("등록된 업데이트 내역이 없습니다.");
      return;
    }
    showStatus("");
    renderMarkdown(text);
  } catch (error) {
    showStatus(error?.message || "업데이트 내역을 불러오지 못했습니다.", true);
  }
}

void loadUpdates();
