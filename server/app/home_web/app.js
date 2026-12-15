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

const installOptions = document.getElementById("install-options");
const installPart = name => document.getElementById("install-" + name);
const httpsHealth = installPart("health").textContent;
const httpsSecurity = installPart("security").textContent;
const runnerHint = installPart("runner-note").textContent;
const fullStart = installPart("start").textContent;

function updateInstallGuide() {
  const http = installOptions.querySelector('[value="http"]').checked;
  const runner = installPart("runner").checked;
  const port = http ? "8000" : "5447";
  const origin = http ? "http://127.0.0.1:8000" : "https://localhost:5447";
  installPart("setup").textContent = "./setup.sh" + (http ? " --http" : "") + (runner ? "" : " --gateway-only");
  installPart("security").textContent = http
    ? "HTTP는 비밀번호와 키, 대화 내용을 암호화하지 않습니다. 기본값은 로컬 접속 전용입니다. 인터넷에 직접 공개하지 마세요."
    : httpsSecurity;
  installPart("lan").hidden = !http;
  installPart("runner-note").textContent = runner ? runnerHint : "러너를 제외하면 서버에서 셸 명령을 실행하는 기능은 사용할 수 없습니다.";
  const services = runner ? "" : http ? " gateway" : " gateway caddy";
  installPart("start").textContent = fullStart.replace("--wait\n", "--wait" + services + "\n");
  installPart("health").textContent = http ? "curl -fsS " + origin + "/health" : httpsHealth;
  installPart("keys").textContent = origin + "/keys";
  installPart("chat").textContent = origin + "/marui";
  installPart("ssh").textContent = "ssh -N -L " + port + ":127.0.0.1:" + port + " ubuntu@192.0.2.10";
}
installOptions.addEventListener("change", updateInstallGuide);
window.addEventListener("pageshow", updateInstallGuide);
updateInstallGuide();

// API examples target the current server, independently of the proposed installation.
if (location.protocol === "http:") {
  for (const code of document.querySelectorAll("#api pre code")) {
    if (code.textContent.includes("GATEWAY_CA")) {
      code.textContent = code.textContent.replace(/^GATEWAY_CA=.*\n/m, "").replaceAll(' --cacert "$GATEWAY_CA"', "");
    }
  }
}
