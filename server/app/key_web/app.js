"use strict";

const el = (id) => document.getElementById(id);
const login = el("login-form");
const issue = el("issue-form");
const edit = el("edit-form");
const revoke = el("revoke-form");
const dialog = el("key-dialog");
const endpoint = "/v1/admin";
const backendNames = { codex: "Codex", antigravity: "Antigravity", claude: "Claude Code" };
const dateFormat = new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium" });
const INSTRUCTIONS_PLACEHOLDER = "일반 대화에 적용할 지침을 작성하세요.";

const markdown = typeof window.markdownit === "function"
  ? window.markdownit({ html: false, linkify: false, breaks: true })
  : null;
if (markdown) {
  markdown.validateLink = (url) => /^https?:\/\//i.test(url);
  markdown.renderer.rules.image = (tokens, index) => markdown.utils.escapeHtml(tokens[index].content);
  markdown.renderer.rules.link_open = (tokens, index, options, env, renderer) => {
    tokens[index].attrSet("target", "_blank");
    tokens[index].attrSet("rel", "noopener noreferrer");
    return renderer.renderToken(tokens, index, options);
  };
}

let editingKey = null;
let issuedKeyId = null;
let pending = false;

function message(id, text = "", error = false) {
  const target = el(id);
  target.textContent = text;
  target.classList.toggle("error", error);
  target.hidden = !text;
}

function renderMarkdownPreview(container, source, emptyText = INSTRUCTIONS_PLACEHOLDER) {
  if (!container) return;
  const text = source || "";
  if (!text.trim()) {
    container.classList.add("is-empty");
    container.replaceChildren(node("p", "muted", emptyText));
    return;
  }
  container.classList.remove("is-empty");
  if (markdown) container.innerHTML = markdown.render(text);
  else container.textContent = text;
}

function syncInstructionPreview(textarea) {
  if (!textarea) return;
  const placeholder = textarea.id === "default-instructions"
    ? "비워 두면 기본 AGENTS.md를 적용합니다. 개인 지침만 저장하며 서버 운영 규칙은 별도로 적용됩니다."
    : INSTRUCTIONS_PLACEHOLDER;
  renderMarkdownPreview(el(textarea.id + "-preview"), textarea.value, placeholder);
}

function workerWarning(result) {
  const states = result?.worker_states || {};
  const missing = Object.keys(states).filter(key => states[key] === "missing");
  if (missing.length) return missing.map(key => backendNames[key]).join(", ") + " 컨테이너가 없습니다. 서버 설치 구성을 확인하세요.";
  if (Object.values(states).some(state => ["ambiguous", "unknown", "unavailable", "restarting"].includes(state))) {
    return "백엔드 실행 상태를 확인하지 못했습니다. Runner Controller와 컨테이너 상태를 확인하세요.";
  }
  return "";
}

function selectedAccess(container, name) {
  const checked = [...container.querySelectorAll(`input[name="${name}"]:checked`)].map((input) => input.value);
  if (checked.includes("claude")) return checked;
  const hasCodex = checked.includes("codex");
  const hasAntigravity = checked.includes("antigravity");
  if (hasCodex && hasAntigravity) return "both";
  if (hasCodex) return "codex";
  if (hasAntigravity) return "antigravity";
  return null;
}

async function api(path, method = "GET", data) {
  const headers = { Accept: "application/json" };
  if (data) headers["Content-Type"] = "application/json";
  const response = await fetch(endpoint + path, {
    method, headers, body: data ? JSON.stringify(data) : undefined,
    cache: "no-store", credentials: "same-origin", redirect: "error",
  });
  if (!response.ok) {
    const details = await response.json().catch(() => ({}));
    const errors = {
      401: "관리 비밀번호를 확인하세요.",
      403: "관리 페이지에 접근할 수 없습니다.",
      404: "해당 키를 찾을 수 없습니다.",
      409: "이 키의 설정을 변경할 수 없습니다.",
      422: "사용처와 모델 접근 설정을 확인하세요.",
      429: "요청이 많습니다. 잠시 후 다시 시도하세요.",
    };
    const error = new Error(errors[response.status] || "Gateway 요청 실패 (HTTP " + response.status + ")");
    if (details.error?.code === "runner_ram_exceeds_host") error.message = "Docker에 할당된 메모리 이내에서 RAM 한도를 선택하세요.";
    if (details.error?.code === "origin_forbidden") error.message = "현재 서버 주소에서 관리 페이지를 다시 여세요.";
    if (details.error?.code === "web_password_not_configured") {
      error.message = "Mac 터미널에서 ./keygen.sh web-password를 실행해 관리 비밀번호를 설정하세요.";
    }
    if (details.error?.code === "key_original_unavailable") error.message = "이 키의 원본이 보관되어 있지 않습니다.";
    if (details.error?.code === "key_sessions_busy") error.message = "이 키의 진행 중인 대화가 끝난 뒤 다시 폐기하세요.";
    if (details.error?.code === "key_skills_changed") {
      error.message = "다른 곳에서 스킬을 수정했습니다. 변경 내용을 복사해 두고 스킬 관리를 다시 여세요.";
    }
    if (details.error?.code === "key_copy_unavailable") error.message = "키를 복사할 수 없습니다.";
    if (details.error?.code === "claude_access_required") error.message = "선택한 서비스에 Claude Code 권한이 필요합니다.";
    if (details.error?.code === "codex_access_required") error.message = "선택한 서비스에 Codex 권한이 필요합니다.";
    if (details.error?.code === "memory_version_conflict") error.message = "장기기억이 다른 곳에서 변경됐습니다. 다시 불러오세요.";
    error.status = response.status;
    throw error;
  }
  return response.json();
}

async function run(button, status, task) {
  if (pending) return;
  pending = true;
  if (button) button.disabled = true;
  el("logout").disabled = true;
  message(status);
  try {
    await task();
  } catch (error) {
    if (!el("workspace").hidden && error.status === 401) {
      showLogin();
      message("login-error", "로그인이 만료됐습니다. 비밀번호를 다시 입력하세요.", true);
    } else {
      message(status, error.status ? error.message : "서버에 연결할 수 없습니다.", true);
    }
  } finally {
    pending = false;
    if (button) button.disabled = false;
    el("logout").disabled = false;
  }
}

function node(tag, css, text) {
  const element = document.createElement(tag);
  element.className = css;
  element.textContent = text;
  return element;
}

function action(label, css, handler) {
  const button = node("button", "button quiet " + css, label);
  button.type = "button";
  button.addEventListener("click", handler);
  return window.actionIcon(button, { "도구 연결 관리":"share", 복사: "copy", 수정: "edit", 폐기: "remove", "러너 재시작": "reload" }[label], "키 " + label);
}

async function copyKey(ownerId, status) {
  const original = api("/keys/" + encodeURIComponent(ownerId) + "/copy", "POST");
  if (!navigator.clipboard && !window.isSecureContext) {
    const {token} = await original;
    window.prompt("HTTP에서는 자동 복사가 제한됩니다. 아래 키를 직접 복사하세요.", token);
    return;
  }
  try {
    if (typeof ClipboardItem === "function" && navigator.clipboard.write) {
      const text = original.then(({ token }) => new Blob([token], { type: "text/plain" }));
      await navigator.clipboard.write([new ClipboardItem({ "text/plain": text })]);
    } else {
      await navigator.clipboard.writeText((await original).token);
    }
  } catch {
    await original;
    message(status, "복사하지 못했습니다. 브라우저의 클립보드 권한을 확인하세요.", true);
    return;
  }
  message(status, "키를 클립보드에 복사했습니다.");
}

function showKeys(keys) {
  const active = keys.filter((key) => key.enabled).length;
  el("key-count").textContent = "사용 중 " + active + "개 / 전체 " + keys.length + "개";
  el("empty").hidden = keys.length !== 0;
  el("keys").replaceChildren(...keys.map((key) => {
    const item = document.createElement("li");
    const titleLabel = key.display_name ? `${key.display_name} (${key.purpose || "사용처 미지정"})` : (key.purpose || "사용처 미지정");
    const name = node("div", "key-name", titleLabel);
    name.title = name.textContent;
    const id = node("code", "key-id", key.owner_id);

    const badges = node("div", "badges", "");
    badges.append(node("span", key.enabled ? "badge active" : "badge revoked", key.enabled ? "사용 중" : "폐기됨"));
    for (const backend of key.backends) badges.append(node("span", "badge", backendNames[backend]));
    if (key.enabled) badges.append(node("span", "badge", "Tool Runner · " + (key.tool_runner_ram_gib ?? 1) + " GiB"));
    if (key.enabled && key.runner_enabled) {
      const state = { ready: "적용됨", pending: "적용 대기", offline: "연결 대기", error: "적용 오류",
        capacity: "호스트 용량 초과", busy: "축소 대기", unmanaged: "컨트롤러 미설정" };
      badges.append(node("span", "badge", "Ubuntu runner · RAM " + key.runner_ram_gib + " GiB · " +
        (state[key.runner_status] || "확인 중")));
    }
    if (key.default_instructions) badges.append(node("span", "badge", "기본 지침"));
    if (key.protected) badges.append(node("span", "badge", "보호됨"));
    if (key.enabled && !key.can_copy) badges.append(node("span", "badge", "원본 미보관"));
    const date = node("time", "key-date", dateFormat.format(new Date(key.created_at)));
    date.dateTime = key.created_at;
    badges.append(date);

    item.append(name, id, badges);
    if (key.enabled) {
      const actions = node("div", "key-actions", "");
      if (key.can_copy) {
        actions.append(action("복사", "", (event) => {
          void run(event.currentTarget, "workspace-status", () => copyKey(key.owner_id, "workspace-status"));
        }));
      }
      if (key.runner_enabled) {
        actions.append(action("러너 재시작", "", (event) => {
          void run(event.currentTarget, "workspace-status", async () => {
            await api("/keys/" + encodeURIComponent(key.owner_id) + "/runner/restart", "POST", {});
            message("workspace-status", "러너 재시작을 요청했습니다.");
          });
        }));
      }
      actions.append(action("도구 연결 관리", "", () => showSdk(key)));
      actions.append(action("수정", "", () => showEdit(key)));
      if (!key.protected) actions.append(action("폐기", "danger-text", () => showRevoke(key)));
      item.append(actions);
    }
    return item;
  }));
}

let runnerRefresh;
async function refresh(attempts = 5) {
  clearTimeout(runnerRefresh);
  const {data} = await api("/keys");
  showKeys(data);
  if (attempts && data.some(key => ["pending", "offline", "busy"].includes(key.runner_status))) {
    runnerRefresh = setTimeout(() => {
      if (!dialog.open && !pending && !el("workspace").hidden) void refresh(attempts - 1).catch(() => {});
    }, 3000);
  }
}

function showDialog(title, section, { replace = false } = {}) {
  if ((dialog.open && !replace) || (pending && section !== el("issued"))) return false;
  el("dialog-title").textContent = title;
  for (const body of [issue, el("issued"), edit, revoke]) body.hidden = body !== section;
  message("dialog-status");
  if (!dialog.open) dialog.showModal();
  return true;
}

function showIssue() {
  if (!showDialog("새 키 발급", issue)) return;
  issue.reset();
  syncInstructionPreview(el("default-instructions"));
  el("display-name").focus();
}

function claudeLoginHint(section, owner, enabled) {
  const valid = /^owner_[0-9a-f]{32}$/.test(owner);
  el(section + "-claude-login").hidden = !enabled || !valid;
  el(section + "-claude-command").textContent = enabled && valid
    ? "docker compose exec claude marui-claude " + owner + " login" : "";
}

el("edit-access-claude").addEventListener("change", event => {
  if (editingKey) claudeLoginHint("edit", editingKey.owner_id, event.target.checked);
});

function showEdit(key) {
  if (!showDialog("키 설정 수정", edit)) return;
  editingKey = key;
  el("edit-display-name").value = key.display_name || "";
  el("edit-key-settings").hidden = key.protected;
  el("edit-purpose").value = key.purpose || "";
  el("edit-purpose").disabled = key.protected;
  el("edit-access-codex").checked = key.backends.includes("codex");
  el("edit-access-claude").checked = key.backends.includes("claude");
  claudeLoginHint("edit", key.owner_id, el("edit-access-claude").checked);
  el("edit-access-antigravity").checked = key.backends.includes("antigravity");
  el("edit-runner-enabled").checked = key.runner_enabled;
  el("edit-file-access").checked = key.runner_file_access;
  el("edit-file-access").disabled = key.role === "operator";
  edit.elements.runner_ram_gib.value = String(key.runner_ram_gib);
  edit.elements.tool_runner_ram_gib.value = String(key.tool_runner_ram_gib ?? 1);
  el("edit-runner-disk").value = key.runner_disk_gib;
  el("edit-tool-root").checked = key.tool_runner_root;
  el("edit-runner-network").checked = key.runner_external_network;
  el("edit-default-instructions").value = key.default_instructions || "";
  syncInstructionPreview(el("edit-default-instructions"));
  if (key.protected) {
    el("edit-display-name").focus();
  } else {
    el("edit-display-name").focus();
  }
}

function showRevoke(key) {
  if (!showDialog("키 폐기", revoke)) return;
  editingKey = key;
  el("revoke-description").textContent = (key.purpose || "사용처 미지정") + " 키를 폐기할까요?";
  el("close-dialog").focus();
}

function showLogin() {
  clearTimeout(runnerRefresh);
  editingKey = null;
  issuedKeyId = null;
  if (dialog.open) dialog.close();
  login.reset();
  issue.reset();
  syncInstructionPreview(el("default-instructions"));
  showKeys([]);
  message("login-error");
  message("workspace-status");
  el("workspace").hidden = true;
  el("logout").hidden = true;
  el("signin").hidden = false;
  el("admin-password").focus();
}

function showWorkspace() {
  login.reset();
  el("signin").hidden = true;
  el("workspace").hidden = false;
  el("logout").hidden = false;
}

login.addEventListener("submit", (event) => {
  event.preventDefault();
  void run(event.submitter, "login-error", async () => {
    await api("/login", "POST", { password: el("admin-password").value });
    login.reset();
    await refresh();
    showWorkspace();
  });
});

async function prepareInstructions(value, revision) {
  const text = value.trim();
  const encoder = new TextEncoder();
  if (encoder.encode(JSON.stringify(text)).length < 110000) return text || null;
  const bytes = encoder.encode(text);
  const hash = async data => Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", data)),
    n => n.toString(16).padStart(2, "0")).join("");
  const ref = {upload: crypto.randomUUID(), sha256: await hash(bytes),
    expected_revision: revision || await hash(new Uint8Array())};
  for (let offset = 0; offset < bytes.length; offset += 48000) {
    const part = bytes.subarray(offset, offset + 48000);
    await api("/instruction-uploads", "PUT", {...ref, offset, chunk: btoa(String.fromCharCode(...part)),
      final: offset + part.length === bytes.length});
  }
  return ref;
}

issue.addEventListener("submit", (event) => {
  event.preventDefault();
  const access = selectedAccess(issue, "access_backend");
  if (!access) {
    message("dialog-status", "모델 접근 권한을 하나 이상 선택하세요.", true);
    return;
  }
  const values = new FormData(issue);
  void run(event.submitter, "dialog-status", async () => {
    const created = await api("/keys", "POST", {
      display_name: values.get("display_name"),
      purpose: values.get("purpose"),
      access,
      runner_enabled: el("issue-runner-enabled").checked,
      runner_file_access: el("issue-file-access").checked,
      runner_ram_gib: Number(issue.elements.runner_ram_gib.value),
      tool_runner_ram_gib: Number(issue.elements.tool_runner_ram_gib.value),
      runner_disk_gib: el("issue-runner-disk").valueAsNumber,
      tool_runner_root: el("issue-tool-root").checked,
      runner_external_network: el("issue-runner-network").checked,
      default_instructions: await prepareInstructions(values.get("default_instructions")),
    });
    issue.reset();
    syncInstructionPreview(el("default-instructions"));
    showDialog("새 키를 발급했습니다", el("issued"), { replace: true });
    const warning = workerWarning(created);
    if (warning) message("dialog-status", warning, true);
    issuedKeyId = created.owner_id;
    claudeLoginHint("issued", created.owner_id, created.backends.includes("claude"));
    el("copy-token").focus();
    await refresh();
  });
});

edit.addEventListener("submit", (event) => {
  event.preventDefault();
  const access = editingKey.protected ? null : selectedAccess(edit, "edit_access_backend");
  if (!editingKey.protected && !access) {
    message("dialog-status", "모델 접근 권한을 하나 이상 선택하세요.", true);
    return;
  }
  void run(event.submitter, "dialog-status", async () => {
    const path = "/keys/" + encodeURIComponent(editingKey.owner_id);
    const displayName = el("edit-display-name").value.trim() || null;
    const instructions = {
      display_name: displayName,
      default_instructions: await prepareInstructions(el("edit-default-instructions").value, editingKey.instruction_revision),
      runner_enabled: el("edit-runner-enabled").checked,
      runner_file_access: el("edit-file-access").checked,
      runner_ram_gib: Number(edit.elements.runner_ram_gib.value),
      tool_runner_ram_gib: Number(edit.elements.tool_runner_ram_gib.value),
      runner_disk_gib: el("edit-runner-disk").valueAsNumber,
      tool_runner_root: el("edit-tool-root").checked,
      runner_external_network: el("edit-runner-network").checked,
    };
    const result = editingKey.protected ? await api(path + "/instructions", "PATCH", instructions)
      : await api(path, "PATCH", {
      purpose: el("edit-purpose").value,
      access,
      ...instructions,
    });
    await refresh();
    dialog.close();
    const warning = workerWarning(result);
    message("workspace-status", ("키 설정을 저장했습니다. " + warning).trim(), !!warning);
    el("refresh").focus();
  });
});

revoke.addEventListener("submit", (event) => {
  event.preventDefault();
  void run(event.submitter, "dialog-status", async () => {
    const result = await api("/keys/" + encodeURIComponent(editingKey.owner_id), "DELETE");
    await refresh();
    dialog.close();
    const warning = workerWarning(result);
    message("workspace-status", ("키와 연결된 Gateway 기록을 삭제했습니다. " + warning).trim(), !!warning);
    el("refresh").focus();
  });
});

el("open-issue").addEventListener("click", () => showIssue());
el("copy-token").addEventListener("click", (event) => {
  if (issuedKeyId) void run(event.currentTarget, "dialog-status", () => copyKey(issuedKeyId, "dialog-status"));
});
el("logout").addEventListener("click", (event) => {
  void run(event.currentTarget, "workspace-status", async () => {
    await api("/logout", "POST");
    showLogin();
  });
});
el("refresh").addEventListener("click", (event) => void run(event.currentTarget, "workspace-status", refresh));
el("close-dialog").addEventListener("click", () => {
  if (!pending || !el("issued").hidden) dialog.close();
});
dialog.addEventListener("cancel", (event) => {
  if (pending && el("issued").hidden) event.preventDefault();
});
dialog.addEventListener("close", () => {
  issuedKeyId = null;
  editingKey = null;
  message("dialog-status");
});

let fullscreenTarget = null;
let fullscreenTrigger = null;

function openFullscreenEditor(button) {
  const target = el(button.dataset.expandTarget);
  if (!target || target.disabled) return;
  const fsDialog = el("fullscreen-editor");
  if (fsDialog.open) return;
  fullscreenTarget = target;
  fullscreenTrigger = button;
  const labelEl = document.querySelector(`label[for="${target.id}"]`);
  el("fullscreen-editor-title").textContent = (labelEl?.textContent.trim()) || "편집";
  const editor = el("fullscreen-editor-text");
  editor.value = target.value;
  editor.readOnly = target.readOnly;
  if (target.maxLength > 0) editor.maxLength = target.maxLength;
  else editor.removeAttribute("maxlength");
  el("fullscreen-editor-done").hidden = target.readOnly;
  el("fullscreen-editor-cancel").textContent = target.readOnly ? "닫기" : "취소";
  fsDialog.showModal();
  editor.focus();
}

for (const button of document.querySelectorAll("[data-expand-target]")) {
  button.addEventListener("click", () => openFullscreenEditor(button));
}
el("fullscreen-editor-cancel").addEventListener("click", () => el("fullscreen-editor").close());
el("fullscreen-editor-done").addEventListener("click", () => {
  if (fullscreenTarget && !fullscreenTarget.readOnly && !fullscreenTarget.disabled) {
    fullscreenTarget.value = el("fullscreen-editor-text").value;
    syncInstructionPreview(fullscreenTarget);
    fullscreenTarget.dispatchEvent(new Event("input", { bubbles: true }));
  }
  el("fullscreen-editor").close();
});
el("fullscreen-editor").addEventListener("close", () => {
  const trigger = fullscreenTrigger;
  fullscreenTarget = null;
  fullscreenTrigger = null;
  if (trigger && !trigger.disabled) trigger.focus();
});

syncInstructionPreview(el("default-instructions"));
syncInstructionPreview(el("edit-default-instructions"));

const loginButton = login.querySelector("button[type=submit]");
void run(loginButton, "login-error", async () => {
  try {
    await refresh();
    showWorkspace();
  } catch (error) {
    if (error.status !== 401) throw error;
  }
});

async function showSdk(key) {
  const box=el("sdk-dialog"), owner=encodeURIComponent(key.owner_id);
  const form=el("sdk-form"), requests=el("sdk-requests");
  const token=Symbol();
  box.generation=token;
  const active=()=>box.open && box.generation===token;
  const report=e=>{if(active())message("sdk-status",e.message,true);};
  el("sdk-heading").textContent="도구 연결 관리 · "+key.purpose;
  el("sdk-close").onclick=el("sdk-done").onclick=()=>box.close();
  form.onsubmit=event=>event.preventDefault();
  message("sdk-status");
  form.reset();
  el("sdk-admin").replaceChildren();
  requests.replaceChildren();

  box.showModal();
  function control(label,icon,fn){
    const button=node("button","plain-icon",label);
    button.type="button";
    window.actionIcon(button,icon,label);
    button.onclick=async()=>{
      button.disabled=true;
      try{await fn();if(active())await load();}
      catch(e){report(e);}
      finally{button.disabled=false;}
    };
    return button;
  }
  async function load(){
    if(!active())return;
    requests.replaceChildren();

    const url="/keys/"+owner+"/memory-grants";
    try {
      const {tools, grants, revision, skills=[]}=await api(url);
      if(!active())return;
      const labels={list:"목록", read:"읽기", create:"생성", append:"추가", update:"수정", mkdir:"폴더 생성", delete:"문서 삭제"};
      requests.append(node("strong","","기억문서 권한"),
        node("p","","신뢰한 스킬은 모든 일반 기억 폴더에서 목록 조회, 읽기, 폴더·파일 생성, 내용 추가를 할 수 있습니다. 외부 전송이 가능한 스킬에 주의하세요. 수정과 삭제는 대화에서 따로 승인하며 스킬 변경 후 다시 확인합니다."));
      if(!tools.length)requests.append(node("p","","기억문서 SDK를 선언한 도구가 없습니다."));
      const valid=grants.filter(g=>tools.some(t=>t.tool_id===g.tool_id && t.version===g.version));
      async function save(next){
        try {await api(url,"PUT",{revision,grants:next});}
        catch(e){
          throw new Error("권한을 저장하지 못했습니다. 중복 경로와 폴더(/) 또는 파일(.md) 형식을 확인하고, 버전이 변경됐다면 다시 열어 주세요.");
        }
        if(active()) message("sdk-status","기억문서 권한을 저장했습니다.");
      }
      if(valid.length!==grants.length){
        const stale=node("div","","이전 버전의 비활성 권한 "+(grants.length-valid.length)+"개");
        stale.append(control("이전 권한 지우기","remove",()=>save(valid)));
        requests.append(stale);
      }
      for(const skill of skills){
        const group=node("details","memory-tool","");
        group.append(node("summary","",skill.name+" · "+skill.stamp.slice(0,10)));
        const row=node("div","memory-path","");
        function option(title,checked) {
          const label=node("label","",""), input=node("input","","");
          input.type="checkbox";
          input.checked=checked;
          label.append(input,title);
          row.append(label);
          return input;
        }
        const trust=option("스킬 신뢰",skill.trusted);
        const update=option("문서 수정 항상 승인",skill.update);
        update.disabled=!skill.trusted;
        const deletion=skill.delete ? option("문서 삭제 항상 승인 유지",true) : null;
        trust.onchange=()=>{
          update.disabled=!trust.checked;
          update.checked=false;
          if(deletion){deletion.disabled=true;deletion.checked=false;}
        };
        if(skill.review)group.append(node("p","","스킬 변경으로 신뢰 해제됨 · 다음 실행에서 다시 확인합니다."));
        if(!skill.trusted && (skill.update || skill.delete))
          group.append(node("p","","경로별 항상 승인 사용 중 · 신뢰를 끈 상태로 저장하면 초기화됩니다."));
        row.append(control("스킬 신뢰 설정 저장","check",async()=>{
          await api(url,"PUT",{revision,grants:valid,policy:{skill_id:skill.skill_id,stamp:skill.stamp,
            trusted:trust.checked,update:trust.checked && update.checked,
            delete:trust.checked && Boolean(deletion?.checked)}});
          if(active())message("sdk-status","스킬 신뢰 설정을 저장했습니다.");
        }));
        group.append(row);
        requests.append(group);
      }
      if(tools.length)requests.append(node("strong","","도구별 경로 권한"),
        node("p","","신뢰를 끈 도구는 지정한 경로만 사용합니다. 예시로 meetings/ 또는 meetings/회의록.md를 입력하세요. 폴더는 하위 경로도 포함합니다."));
      for(const tool of tools){
        const group=node("details","memory-tool","");
        group.append(node("summary","",tool.name+" · "+tool.version.slice(0,10)));
        function add(grant){
          const row=node("div","memory-path","");
          const path=node("input","","");
          path.placeholder="meetings/ 또는 meetings/회의록.md";
          path.setAttribute("aria-label","기억문서 경로");
          path.maxLength=240;
          path.value=grant?.path||"";
          row.append(path);
          const fields=tool.operations.map(op=>{
            const label=node("label","","");
            const box=node("input","","");
            box.type="checkbox";box.value=op;
            box.checked=grant?.operations.includes(op)||false;
            label.append(box,labels[op.split(".").pop()]);
            row.append(label);
            return box;
          });
          const rest=valid.filter(g=>g!==grant);
          row.append(control("기억문서 권한 저장","check",async()=>{
            const operations=fields.filter(b=>b.checked).map(b=>b.value);
            if(!operations.length||!path.value.trim())throw new Error("경로를 입력하고 작업을 선택하세요.");
            if(operations.includes("gateway.memory.mkdir")&&!path.value.trim().endsWith("/"))
              throw new Error("폴더 생성 권한은 /로 끝나는 폴더 경로를 입력하세요.");
            await save([...rest,{tool_id:tool.tool_id,version:tool.version,path:path.value.trim(),operations}]);
          }));
          if(grant)row.append(control("기억문서 권한 해제","remove",()=>save(rest)));
          group.append(row);
        }
        for(const grant of valid.filter(g=>g.tool_id===tool.tool_id))add(grant);
        add(null);
        requests.append(group);
      }
    }catch(e){report(e);}
    if(!active())return;
    const management=el("sdk-admin");
    management.replaceChildren();
    try{
      const pending=await api("/packages");
      if(!active())return;
      management.append(node("strong","","패키지 승인 대기 · "+pending.items.length+"개"));
      for(const pkg of pending.items){
        const row=node("p","",[pkg.name+" "+pkg.version,pkg.digest,pkg.source,pkg.reason,pkg.tests].join("\n"));
        row.append(control("패키지 승인","check",async()=>{
          if(confirm(pkg.name+" "+pkg.version+" 패키지를 서버 공통으로 승인할까요?"))await api("/packages","POST",pkg);
        }));
        management.append(row);
      }
    }catch(e){management.textContent="패키지를 조회할 수 없습니다.";}
  }
  form.onsubmit=e=>e.preventDefault();
  try{await load();}catch(e){report(e);}
}

(() => {
  const modal=el("log-storage"), panel=el("log-data"), status=el("log-note");
  const make=(tag,value="")=>{const n=document.createElement(tag);n.textContent=value;return n;};
  const fmt=bytes=>bytes==null?"연결 확인 필요":bytes>=1048576?(bytes/1048576).toFixed(2)+" MiB":Math.ceil(bytes/1024)+" KiB";
  let revision=0, preview=null;
  const names={events:"응답",codex:"Codex",calls:"호출",metrics:"성능",diagnostics:"검사"};
  async function load(days=7,initialize=false) {
    const n=++revision;
    preview=null;status.textContent="집계 중…";
    try {
      const result=await api("/log-storage?days="+days);
      if(n!==revision||!modal.open)return;
      if(initialize&&result.policy&&result.policy.days!==days)return load(result.policy.days,true);
      preview=result;
      const policy=result.policy?.categories||[];
      el("log-days").replaceChildren(...[1,7,30,90].map(d=>{
        const b=make("button",d+"일 이전");b.type="button";
        b.className="plain-button";b.setAttribute("aria-pressed",String(days===d));b.onclick=()=>load(d);return b;
      }));
      const max=Math.max(1,...result.data.map(r=>r.bytes||0));
      panel.replaceChildren();
      for(const row of result.data){
        const box=make("label"), tick=make("input"), bar=make("progress");
        tick.type="checkbox";tick.value=row.key;tick.checked=policy.includes(row.key);
        tick.disabled=row.bytes==null&&!tick.checked;
        bar.max=max;bar.value=row.bytes||0;bar.setAttribute("aria-label",row.name);
        box.append(tick,make("strong",row.name),make("span",fmt(row.bytes)),bar,
          make("small","정리 가능 "+fmt(row.eligible)));
        panel.append(box);
      }
      el("log-auto").checked=!!policy.length;
      el("log-policy").textContent=policy.length?"현재 정책 · "+result.policy.days+"일 이전 · "+policy.map(k=>names[k]).join(", "):"현재 자동 정리 꺼짐";
      el("log-history").replaceChildren(...result.history.map(h=>make("p",new Date(h.created*1000).toLocaleString("ko-KR")+" · "+(h.automatic?"자동":"수동")+" · "+h.days+"일 이전 · "+Object.entries(JSON.parse(h.removed)).map(([k,v])=>names[k]+" "+(v==null?"미확인":v+"건")).join(", "))));
      status.textContent="";
    }catch(e){status.textContent=e.message;}
  }
  async function save(action){
    if(!preview)return;
    const auto=action==="policy", data=preview;
    const categories=auto&&!el("log-auto").checked?[]:[...panel.querySelectorAll("input:checked")].map(i=>i.value);
    if(!categories.length&&(!auto||el("log-auto").checked)){status.textContent="항목을 선택하세요.";return;}
    const size=data.data.filter(r=>categories.includes(r.key)).reduce((s,r)=>s+r.eligible,0);
    const summary=categories.map(k=>names[k]).join(", ");
    const prompt=auto?(categories.length?summary+" · "+data.days+"일 이전 로그를 매일 정리할까요?":"자동 정리를 끌까요?"):
        "모든 키의 "+summary+" 로그 중 "+data.days+"일 이전 약 "+fmt(size)+"를 영구 삭제할까요? 복구할 수 없습니다.";
    if(!confirm(prompt))return;
    preview=null;status.textContent="처리 중…";
    try {
      const result=await api("/log-storage","POST",{action,categories,days:data.days,ticket:data.ticket,confirm:true});
      await load(data.days);
      status.textContent=auto?"정책을 저장했습니다.":Object.entries(result.removed).map(([k,n])=>names[k]+" "+(n==null?"결과 미확인":n+"건 삭제")).join(" · ");
    }catch(e){status.textContent=e.message+" 다시 열어 상태를 확인하세요.";}
  }
  el("log-all").onclick=()=>{
    if(!preview)return;
    for (const tick of panel.querySelectorAll("input"))
      tick.checked=preview.data.some(r=>r.key===tick.value&&r.eligible>0);
  };
  el("log-manager").onclick=()=>{modal.showModal();load(7,true);};
  el("log-close").onclick=()=>modal.close();
  el("log-save").onclick=()=>save("policy");
  el("log-remove").onclick=()=>save("clean");
  modal.onclose=()=>{revision++;preview=null;panel.replaceChildren();};
})();
