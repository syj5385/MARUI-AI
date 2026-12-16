"use strict";

const el = (id) => document.getElementById(id);
const login = el("login-form");
const issue = el("issue-form");
const edit = el("edit-form");
const revoke = el("revoke-form");
const dialog = el("key-dialog");
const endpoint = "/v1/admin";
const backendNames = { codex: "Codex", antigravity: "Antigravity" };
const dateFormat = new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium" });
const INSTRUCTIONS_PLACEHOLDER = "일반 대화와 Instant에 적용할 지침을 작성하세요.";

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
    ? "비워 두면 기본 AGENT.md를 적용합니다. 직접 작성해도 공통 도구 개발 지침이 함께 저장됩니다."
    : INSTRUCTIONS_PLACEHOLDER;
  renderMarkdownPreview(el(textarea.id + "-preview"), textarea.value, placeholder);
}

function selectedAccess(container, name) {
  const checked = [...container.querySelectorAll(`input[name="${name}"]:checked`)].map((input) => input.value);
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
    if (details.error?.code === "service_already_registered") error.message = "이 키에 이미 같은 서비스가 등록되어 있습니다.";
    if (details.error?.code === "codex_access_required") error.message = "Codex 접근 권한이 있는 키에서만 서비스를 사용할 수 있습니다.";
    if (details.error?.code === "service_channel_busy") error.message = "진행 중인 서비스 작업이 끝난 뒤 다시 시도하세요.";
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
    const name = node("div", "key-name", key.purpose || "사용처 미지정");
    name.title = name.textContent;
    const id = node("code", "key-id", key.owner_id);

    const badges = node("div", "badges", "");
    badges.append(node("span", key.enabled ? "badge active" : "badge revoked", key.enabled ? "사용 중" : "폐기됨"));
    for (const backend of key.backends) badges.append(node("span", "badge", backendNames[backend]));
    if (key.enabled && key.runner_enabled) {
      const state = { ready: "적용됨", pending: "적용 대기", offline: "연결 대기", error: "적용 오류",
        capacity: "호스트 용량 초과", busy: "축소 대기", unmanaged: "컨트롤러 미설정" };
      badges.append(node("span", "badge", "Ubuntu runner · RAM " + key.runner_ram_gib + " GiB · " +
        (state[key.runner_status] || "확인 중")));
    }
    if (key.enabled && key.general_tool_access) badges.append(node("span", "badge", "파일 수정 승인"));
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
  el("purpose").focus();
}

function showEdit(key) {
  if (!showDialog("키 설정 수정", edit)) return;
  editingKey = key;
  el("edit-key-settings").hidden = key.protected;
  el("edit-purpose").value = key.purpose || "";
  el("edit-purpose").disabled = key.protected;
  el("edit-access-codex").checked = key.backends.includes("codex");
  el("edit-access-antigravity").checked = key.backends.includes("antigravity");
  el("edit-runner-enabled").checked = key.runner_enabled;
  el("edit-file-access").checked = key.runner_file_access;
  el("edit-file-access").disabled = key.role === "operator";
  el("edit-shell-access").checked = key.shell_access;
  el("edit-shell-access").disabled = key.role === "operator";
  edit.elements.runner_ram_gib.value = String(key.runner_ram_gib);
  el("edit-runner-disk").value = key.runner_disk_gib;
  el("edit-runner-network").checked = key.runner_external_network;
  el("edit-general-tool-access").checked = key.general_tool_access;
  el("edit-general-tool-access-option").hidden = key.role === "operator";
  el("edit-default-instructions").value = key.default_instructions || "";
  el("edit-default-instructions").maxLength = Math.max(key.instruction_limit || 6000, el("edit-default-instructions").value.length);
  syncInstructionPreview(el("edit-default-instructions"));
  if (key.protected) {
    edit.querySelector('[data-expand-target="edit-default-instructions"]')?.focus();
  } else {
    el("edit-purpose").focus();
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
      purpose: values.get("purpose"),
      access,
      runner_enabled: el("issue-runner-enabled").checked,
      runner_file_access: el("issue-file-access").checked,
      shell_access: el("issue-shell-access").checked,
      runner_ram_gib: Number(issue.elements.runner_ram_gib.value),
      runner_disk_gib: el("issue-runner-disk").valueAsNumber,
      runner_external_network: el("issue-runner-network").checked,
      general_tool_access: values.has("general_tool_access"),
      default_instructions: values.get("default_instructions").trim() || null,
    });
    issue.reset();
    syncInstructionPreview(el("default-instructions"));
    showDialog("새 키를 발급했습니다", el("issued"), { replace: true });
    issuedKeyId = created.owner_id;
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
    const instructions = {
      default_instructions: el("edit-default-instructions").value.trim() || null,
      runner_enabled: el("edit-runner-enabled").checked,
      runner_file_access: el("edit-file-access").checked,
      shell_access: el("edit-shell-access").checked,
      runner_ram_gib: Number(edit.elements.runner_ram_gib.value),
      runner_disk_gib: el("edit-runner-disk").valueAsNumber,
      runner_external_network: el("edit-runner-network").checked,
    };
    if (editingKey.role !== "operator") instructions.general_tool_access = el("edit-general-tool-access").checked;
    if (editingKey.protected) await api(path + "/instructions", "PATCH", instructions);
    else await api(path, "PATCH", {
      purpose: el("edit-purpose").value,
      access,
      ...instructions,
    });
    await refresh();
    dialog.close();
    message("workspace-status", "키 설정을 저장했습니다.");
    el("refresh").focus();
  });
});

revoke.addEventListener("submit", (event) => {
  event.preventDefault();
  void run(event.submitter, "dialog-status", async () => {
    await api("/keys/" + encodeURIComponent(editingKey.owner_id), "DELETE");
    await refresh();
    dialog.close();
    message("workspace-status", "키와 연결된 Gateway 기록을 삭제했습니다.");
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
  const box=el("sdk-dialog"), owner=encodeURIComponent(key.owner_id), path="/keys/"+owner+"/secure-targets";
  const form=el("sdk-form"), requests=el("sdk-requests"),targets=el("sdk-connections");
  const token=Symbol();
  box.generation=token;
  const active=()=>box.open && box.generation===token;
  const report=e=>{if(active())message("sdk-status",e.status===422?"연결 ID와 HTTPS 주소를 확인하세요.":e.message,true);};
  el("sdk-heading").textContent="도구 연결 관리 · "+key.purpose;
  el("sdk-close").onclick=()=>box.close();
  message("sdk-status");
  form.reset();
  el("sdk-admin").replaceChildren();
  requests.replaceChildren();
  targets.replaceChildren();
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
    const [a,b]=await Promise.all([api(path),api("/tool-requests?owner_id="+owner)]);
    if(!active())return;
    requests.replaceChildren();
    targets.replaceChildren();
    const management=el("sdk-admin");
    management.replaceChildren();
    try{
      const [versions,pending]=await Promise.all([api("/sdk"),api("/packages")]);
      if(!active())return;
      management.append(node("p","muted","전체 키에 적용됩니다. 사용 중인 버전은 교체하거나 중지할 수 없습니다."));
      for(const item of versions.items){
        const enable=item.state==="inactive",label=enable?"이 버전 복원":"버전 중지";
        const row=node("p","",item.name+" · "+(enable?"보관":"사용 중")+" · "+item.digest);
        row.append(control(label,enable?"resume":"pause",async()=>{
          if(confirm(item.name+" · "+item.digest.slice(0,12)+" · "+label+"을 진행할까요?"))
            await api("/sdk/"+item.digest+"?enabled="+enable,"POST");
        }));
        management.append(row);
      }
      management.append(node("strong","","패키지 승인 대기 · "+pending.items.length+"개"));
      for(const pkg of pending.items){
        const row=node("p","",[pkg.name+" "+pkg.version,pkg.digest,pkg.source,pkg.reason,pkg.tests].join("\n"));
        row.append(control("패키지 승인","check",async()=>{
          if(confirm(pkg.name+" "+pkg.version+" 패키지를 서버 공통으로 승인할까요?"))await api("/packages","POST",pkg);
        }));
        management.append(row);
      }
    }catch(e){management.textContent="공통 SDK 또는 패키지를 조회할 수 없습니다.";}
    for(const r of b.requests){
      const state={pending:"검토 대기",reviewed:"검토 완료",verified:"검증 완료",rejected:"반려"}[r.status];
      const row=node("p","",r.tool_name+" · "+r.capability+" · "+(r.stage_label||state)+"\n"+r.reason);
      if(r.status==="pending" && !r.stage) for(const [v,label,icon] of [["reviewed","검토 완료","check"],["rejected","반려","close"]]){
        row.append(control(label,icon,()=>api("/tool-requests/"+encodeURIComponent(r.id)+"/"+v,"POST")));
      }
      requests.append(row);
    }
    for(const c of a.connections){
      const row=node("p","",c.connection+" · "+c.scheme+" · "+c.url+(c.media?" · "+c.media:""));
      if(c.api_url)row.append(node("span",""," · "+c.method+" "+c.api_url+(c.auth?" · 인증 필요":" · 인증 없음")));
      row.append(control("연결 삭제","remove",async()=>{
        if(confirm("이 연결을 삭제하면 기존 인증 카드는 사용할 수 없습니다. 삭제할까요?"))
          await api(path+"/"+encodeURIComponent(c.connection),"DELETE");
      }));
      targets.append(row);
    }
    if(!a.connections.length)targets.textContent="등록된 인증 연결이 없습니다.";
    if(!b.requests.length)requests.textContent="접수된 요청이 없습니다.";
    form.onsubmit=async event=>{
      event.preventDefault();
      const target={connection:el("sdk-name").value,url:el("sdk-url").value,scheme:new FormData(form).get("scheme")};
      if(el("sdk-path").value)Object.assign(target,{api_path:el("sdk-path").value.trim(),method:new FormData(form).get("method"),
        fields:el("sdk-fields").value.split(",").map(k=>k.trim()).filter(Boolean),authenticated:!el("sdk-public").checked});
      const media=new FormData(form).get("media");
      if(media)target.media=media;
      if(a.connections.some(c=>c.connection===target.connection) && !confirm("같은 ID를 변경하면 이전 카드가 만료됩니다. 변경할까요?"))return;
      try{
        form.inert=true;
        await api(path,"PUT",target);
        if(active()){form.reset();message("sdk-status","인증 연결을 등록했습니다.");await load();}
      }catch(e){report(e);}
      finally{form.inert=false;}
    };
  }
  form.onsubmit=e=>e.preventDefault();
  try{await load();}catch(e){report(e);}
}
