"use strict";

(() => {
  const endpoint = "/v1/skills";
  const keyPath = "keys/brave-key.log";
  const keyForm = el("brave-key-form");
  const keyInput = el("brave-key-input");
  const clearKey = el("brave-clear");
  const keySave = el("brave-key-save");
  const ownsKey = entry => Boolean(entry?.id && data?.brave_key?.skill_id === entry.id);
  const mainFile = "SKILL.md";
  const nameInput = el("chat-skill-name");
  const pathForm = el("skill-file-path-form");
  const pathInput = el("skill-file-path");
  const save = el("chat-skills-save");
  const listView = el("skill-list-view");
  const detailView = el("skill-detail-view");
  const listEl = el("chat-skill-list");
  const emptyEl = el("chat-skill-empty");
  const backButton = el("chat-skill-back");
  const addButton = el("chat-add-skill");
  const removeButton = el("chat-remove-skill");
  const nameControls = el("skill-name-controls");
  let data;
  let selection = "";
  let path = mainFile;
  let pathMode;
  let dirty = false;
  let busy = false;
  let conflict = false;

  const status = (text, error = false) => notice("chat-skills-status", text, error);
  const skill = () => (selection === "" ? null : data.skills[Number(selection)] || null);
  const skillName = () => skill()?.name || "새 스킬";
  const editable = () => Boolean(skill());
  const activeButton = (label, active, action) => {
    const button = node("button", "", label);
    button.type = "button";
    if (active) button.setAttribute("aria-current", "true");
    button.addEventListener("click", action);
    return button;
  };

  function markDirty() {
    dirty = true;
    save.disabled = conflict;
    if (!conflict) status("저장하지 않은 변경 사항이 있습니다.");
  }

  function selectSkill(value) {
    resetKey();
    selection = value;
    path = mainFile;
    pathForm.hidden = true;
    nameControls.open = false;
    render();
  }

  function originLabel(origin){
    return ({builtin:"기본 제공",manual:"직접 작성",import:"사용자 설치",tool:"AI 개발",unknown:"출처 미확인"})[origin]||"직접 작성";
  }

  function renderList() {
    listEl.replaceChildren();
    data.skills.forEach((entry, position) => {
      const item = document.createElement("li");
      const button = node("button", "button quiet service-list-button skill-list-button");
      button.type = "button";
      const fileCount = 1 + (entry.files?.length || 0) + Number(ownsKey(entry));
      const info=data.skill_info?.[entry.id];
      const meta=[entry.id?originLabel(info?.origin):"저장 전","실행 도구 "+(info?.tools?.length||0)+"개","파일 "+fileCount+"개"].join(" · ");
      button.append(node("span", "skill-list-name", entry.name || "새 스킬"), node("small", "muted", meta));
      button.addEventListener("click", () => selectSkill(String(position)));
      item.append(button);
      listEl.append(item);
    });
    emptyEl.hidden = data.skills.length > 0;
    addButton.disabled = false;
    el("skill-create").disabled = false;
    removeButton.disabled = !editable();
    el("chat-backup-skill").hidden = el("chat-export-skill").hidden = !skill()?.id;
  }

  function renderTitle() {
    el("current-skill-title").textContent = "스킬명 : " + skillName();
  }

  function renderVersions() {
    const panel=el("skill-versions"), sid=skill().id;
    const info=data.skill_info?.[sid];
    const tools=el("skill-tools");
    tools.replaceChildren();
    const entries=Object.values(skill().tools || {});
    const unbound=skill().files.filter(f=>f.path.startsWith("scripts/") &&
      !entries.some(d=>d.path===f.path || d.includes?.includes(f.path)));
    const warnings=info?.warnings || [];
    tools.hidden=!info?.tools?.length && !unbound.length && !warnings.length;
    for(const warning of warnings) tools.append(node("span","danger-text","SKILL.md "+warning.line+"행 · "+warning.message));
    if(!tools.hidden){
      if(unbound.length)tools.append(node("span","muted","실행 미연결 "+unbound.length+"개 · 필요한 기능은 대화에서 연결을 요청하세요."));
      if(info?.tools?.length)tools.append(node("span","muted","실행 도구"));
      for(const t of info?.tools || []){
        const button=node("button","button quiet",t.name);
        button.type="button";
        button.title=t.name+" 실행 설정과 이력";
        button.onclick=()=>window.openSkillTool(t.id);
        tools.append(button);
      }
    }
    panel.hidden=!info;
    panel.open=false;
    panel.replaceChildren();
    if(!info) return;
    const channels=info.channels.map(c=>c==="general"?"일반 대화":c==="instant"?"Instant":"서비스");
    if(info.service_linked) channels.push("서비스");
    const scope=[...new Set(channels)].join(" · ")||"연결 없음";
    panel.append(node("summary","",originLabel(info.origin)+" · "+scope+" · 변경 이력"),
      node("p","muted",info.service_linked?"서비스와 공유하는 원본입니다. 대화에서는 변경하지 않습니다.":
       ["import","builtin"].includes(info.origin)?"에이전트가 처음 수정할 때 세션마다 스킬 전체에 한 번 확인합니다.":
       "에이전트가 대화에서 변경을 알린 뒤 별도 승인 없이 수정합니다."));
    const labels={baseline:"최초 확인",edit:"직접 저장",reinstall:"재설치",ai_build:"도구 등록",restore:"복원",repair:"수정",rollback:"자동 복구"};
    if(!info.history.length) panel.append(node("p","muted","아직 변경 내역이 없습니다."));
    for(const [i,record] of info.history.entries()){
      const label="v"+record.revision+" · "+(labels[record.reason]||"저장")+" · "+new Date(record.changed*1000).toLocaleString();
      const row=node("div","skill-version");
      row.append(node("span","",label+(i?"":" · 현재")));
      if(i){
        const button=window.actionIcon(node("button"),"reload","v"+record.revision+" 스킬 전체 복원");
        button.type="button";
        button.onclick=async()=>{
          if(dirty || conflict) return status("편집 내용을 저장하거나 다시 불러온 뒤 복원하세요.",true);
          if(busy || !confirm(skillName()+" 스킬 전체를 v"+record.revision+"으로 복원할까요?\n"+scope+"에 적용됩니다. 현재 버전은 이력에 남습니다.")) return;
          busy=true;
          el("skill-workspace").inert=true;
          try{
            data=await api(endpoint,"PUT",{revision:data.revision,skills:[],restore_skill:sid,restore_revision:record.revision});
            selectSkill(String(data.skills.findIndex(s=>s.id===sid)));
            status("스킬 전체를 복원했습니다. 실행과 계정 확인은 별도입니다.");
          }catch(error){showError(error);}
          finally{busy=false;el("skill-workspace").inert=false;}
        };
        row.append(button);
      }
      panel.append(row);
    }
  }

  function renderTree() {
    const files = [{ path: mainFile }, ...skill().files];
    if (ownsKey(skill())) files.push({ path: keyPath });
    const root = el("chat-skill-tree");
    root.replaceChildren();
    const folders = new Map([["", root]]);
    for (const entry of files) {
      const parts = entry.path.split("/");
      const filename = parts.pop();
      let prefix = "";
      let parent = root;
      for (const part of parts) {
        prefix += part + "/";
        if (!folders.has(prefix)) {
          const item = document.createElement("li");
          const folder = document.createElement("details");
          folder.open = true;
          const children = document.createElement("ul");
          folder.append(node("summary", "", part), children);
          item.append(folder);
          parent.append(item);
          folders.set(prefix, children);
        }
        parent = folders.get(prefix);
      }
      const item = document.createElement("li");
      item.append(activeButton(filename, entry.path === path, () => {
        if (path === keyPath && entry.path === path && ownsKey(skill())) return;
        if (!discardKey()) return;
        path = entry.path;
        pathForm.hidden = true;
        renderFile();
        root.querySelectorAll('[aria-current="true"]').forEach((button) => button.removeAttribute("aria-current"));
        item.firstElementChild.setAttribute("aria-current", "true");
        if (keyForm.hidden) openFile(item.firstElementChild);
      }));
      parent.append(item);
    }
  }

  function currentFile() {
    return skill().files.find((entry) => entry.path === path);
  }

  const settings = el("chat-settings");
  const workspace = el("skill-workspace");
  let keyFrame;
  function fitKeyEditor() {
    if (keyForm.hidden || !settings.open) return;
    const viewport = window.visualViewport;
    const height = Math.floor(viewport?.height ?? window.innerHeight);
    const top = Math.max(0, Math.round(viewport?.offsetTop ?? 0));
    settings.style.setProperty("--key-height", height + "px");
    settings.style.setProperty("--key-top", top + "px");
    settings.toggleAttribute("data-key-compact", height < 320);
    cancelAnimationFrame(keyFrame);
    keyFrame = requestAnimationFrame(() => {
      if (document.activeElement !== keyInput || keyForm.hidden) return;
      const field = keyInput.getBoundingClientRect();
      const area = workspace.getBoundingClientRect();
      if (field.top < area.top + 8 || field.bottom > area.bottom - 8) {
        workspace.scrollTop += (field.top + field.bottom - area.top - area.bottom) / 2;
      }
    });
  }

  keyInput.addEventListener("focus", fitKeyEditor);
  const keyObserver = new ResizeObserver(fitKeyEditor);

  function resetKey() {
    cancelAnimationFrame(keyFrame);
    keyObserver.disconnect();
    window.visualViewport?.removeEventListener("resize", fitKeyEditor);
    window.visualViewport?.removeEventListener("scroll", fitKeyEditor);
    settings.removeAttribute("data-key-compact");
    settings.style.removeProperty("--key-height");
    settings.style.removeProperty("--key-top");
    keyForm.reset();
    keyInput.disabled = false;
    keySave.disabled = true;
    keySave.hidden = keyForm.hidden = true;
    keySave.textContent = "키 저장";
    keySave.classList.remove("danger-text");
  }

  function discardKey() {
    return keyForm.hidden || (!keyInput.value && !clearKey.checked) || window.confirm("저장하지 않은 키 변경을 버릴까요?");
  }

  keyForm.addEventListener("input", () => {
    keyInput.disabled = clearKey.checked;
    keySave.disabled = !clearKey.checked && !keyInput.value.trim();
    keySave.textContent = clearKey.checked ? "키 삭제" : "키 저장";
    keySave.classList.toggle("danger-text", clearKey.checked);
  });

  keyForm.addEventListener("submit", async event => {
    event.preventDefault();
    if (busy || keyForm.hidden || keySave.disabled || !ownsKey(skill())) return;
    const value = clearKey.checked ? null : keyInput.value.trim();
    if (value !== null && !/^[!-~]+$/.test(value)) {
      status("공백 없이 API 키 값만 입력하세요.", true);
      return;
    }
    busy = true;
    keySave.disabled = true;
    el("skill-workspace").inert = true;
    try {
      const result = await api(endpoint + "/brave-key", "PUT", { skill_id: skill().id, value });
      data.brave_key.configured = result.configured;
      renderFile();
      status(result.configured ? "Brave API 키를 저장했습니다." : "키를 삭제했습니다. Bing RSS를 사용합니다.");
    } catch (error) {
      keySave.disabled = false;
      status(error.status === 403 ? "공용 키 변경 권한이 없습니다." : "키를 저장하지 못했습니다. 입력값과 서버 설정을 확인하세요.", true);
    } finally {
      el("skill-workspace").inert = false;
      busy = false;
    }
  });

  el("chat-backup-skill").onclick = el("chat-export-skill").onclick = async event => {
    if (dirty) return status("변경 사항을 먼저 저장하세요.",true);
    try { await downloadSkill(skill().id,data.revision,null,event.currentTarget.id==="chat-backup-skill"); }
    catch (error) { status(describe(error),true); }
  };

  function openFile(trigger) {
    if (currentFile()?.encoding==="base64") {
      status("바이너리 원본 · SHA-256 "+currentFile().sha256);
      return;
    }
    const file = {content: path === mainFile ? skill().content : currentFile().content};
    documentView = {file, draft: true, plainText: !/\.(md|markdown)$/i.test(path)};
    showFullscreenEditor({
      title: path, text: file.content, mono: true, ...(path === mainFile ? {maxLength:12000} : {}), trigger,
      onSave: content => {
        if (path === mainFile) skill().content = content;
        else currentFile().content = content;
        file.content = content;
        markDirty();
      },
    });
    el("fullscreen-editor-done").textContent = "초안 적용";
    setDocumentEditing(false);
  }

  function renderFile() {
    resetKey();
    const secret = path === keyPath && ownsKey(skill());
    save.hidden = secret;
    el("chat-add-file").hidden = secret;
    keyForm.hidden = keySave.hidden = !secret;
    if (secret) {
      el("skill-file-actions").hidden = true;
      el("brave-key-state").textContent = "keys/brave-key.log · " + (data.brave_key.configured ? "등록됨" : "미등록");
      el("brave-clear-label").hidden = !data.brave_key.configured;
      keyObserver.observe(workspace);
      window.visualViewport?.addEventListener("resize", fitKeyEditor);
      window.visualViewport?.addEventListener("scroll", fitKeyEditor);
      fitKeyEditor();
      keyInput.focus({ preventScroll: true });
      return;
    }
    el("skill-file-actions").hidden = !editable() || path === mainFile;
  }

  function render() {
    save.hidden = false;
    save.disabled = !dirty || conflict;
    el("chat-skills-reload").hidden = !conflict;
    el("skill-workspace").hidden = false;
    renderList();
    const editing = editable();
    el("library-tabs").hidden = editing;
    listView.hidden = editing;
    detailView.hidden = !editing;
    el("skill-editor").hidden = !editing;
    if (!editing) return;
    nameControls.hidden = false;
    nameInput.value = skill().name;
    renderTitle();
    renderVersions();
    el("chat-add-file").hidden = false;
    el("chat-add-file").disabled = false;
    renderTree();
    renderFile();
  }

  function showError(error) {
    const messages = {
      key_skills_changed: "다른 곳에서 스킬을 저장했습니다. 편집 내용을 복사한 뒤 다시 불러오세요.",
      validation_error: "스킬 이름과 파일 경로, 본문 길이를 확인하세요.",
      conflicting_skill_paths: "파일 경로가 중복되었거나 같은 위치에 폴더가 있습니다.",
      skill_files_limit: "이 키의 하위 파일은 최대 102개, 본문 합계 122,000자까지 저장할 수 있습니다.",
      invalid_service_skill_files: "실행 도구 설정, 스크립트 경로와 Python 문법을 확인하세요.",
      web_password_incorrect: "관리 비밀번호를 확인하세요.",
      web_password_not_configured: "키 관리용 비밀번호를 먼저 설정하세요.",
      web_login_required: "관리 인증이 만료됐습니다. 다시 인증한 뒤 저장하세요.",
    };
    status(messages[error.code] || (error.status === 422 ? "스킬 이름과 파일 경로를 확인하세요." : describe(error)), true);
  }

  async function load() {
    busy = true;
    el("skill-workspace").inert = true;
    status("스킬을 불러오는 중…");
    try {
      data = await api(endpoint);
      dirty = false;
      conflict = false;
      selectSkill("");
      status();
    } catch (error) {
      showError(error);
      el("chat-skills-reload").hidden = false;
    } finally {
      el("skill-workspace").inert = false;
      busy = false;
    }
  }

  function discard() {
    return discardKey() && (!dirty || window.confirm("저장하지 않은 스킬 변경 사항을 버릴까요?"));
  }

  function reset() {
    resetKey();
    data = undefined;
    selection = "";
    dirty = false;
    conflict = false;
    el("skill-workspace").hidden = true;
    el("chat-skills-reload").hidden = true;
    save.hidden = true;
    nameInput.value = "";
    pathForm.reset();
    listEl.replaceChildren();
    el("chat-skill-tree").replaceChildren();
    status();
  }

  window.chatSkillsPanel = {
    previewShared(id) {
      if (!data || busy || dirty || conflict) return;
      importStep("pick");
      el("skill-import-inbox").replaceChildren();
      importDialog.showModal();
      return runPreview(()=>api("/v1/tool-library/shares?"+new URLSearchParams({id,action:"import"}),"PUT"));
    },
    load,
    reset,
    canLeave: () => !busy && discard(),
  };

  el("chat-skills-reload").addEventListener("click", () => {
    if (!busy && discard()) void load();
  });

  backButton.addEventListener("click", () => {
    if (!discardKey()) return;
    selectSkill("");
    addButton.focus();
  });
  const importDialog = el("skill-import-dialog");
  const importName = el("skill-import-name");
  const importInstall = el("skill-import-install");
  const importMessage = el("skill-import-message");
  let imported;
  let operation = 0;
  let installing = false;

  function importStep(step) {
    el("skill-add-options").hidden = step !== "add";
    el("skill-pick-options").hidden = step !== "pick";
    el("skill-import-preview").hidden = step !== "preview";
    importInstall.hidden = step !== "preview";
    el("skill-import-title").textContent = step === "add" ? "스킬 추가" : "파일에서 가져오기";
    importMessage.textContent = "";
  }
  addButton.addEventListener("click", () => {
    if (!data || busy) return;
    importStep("add");
    importDialog.showModal();
  });
  importDialog.addEventListener("cancel", event => { if (installing) event.preventDefault(); });
  importDialog.addEventListener("close", () => { operation++; imported = null; });
  el("skill-import-cancel").onclick = () => { if (!installing) importDialog.close(); };
  el("skill-import-open").onclick = () => {
    if (dirty || conflict) {
      importMessage.textContent = "편집 중인 스킬을 저장하거나 다시 불러온 뒤 가져오세요.";
      return;
    }
    importStep("pick");
    const inbox = el("skill-import-inbox");
    inbox.replaceChildren();
    const url="/v1/tool-library/shares";
    api(url).then(data=>{
      const shares=data.items.filter(row=>row.approved);
      if (shares.length) inbox.append(node("h3","","서버 공용 도구"));
      for (const row of shares) {
        const button=node("button","settings-nav-item",row.name+" · "+row.version.slice(0,12));
        button.type="button";
        button.onclick=()=>runPreview(()=>api(url+"?"+new URLSearchParams({id:row.id,action:"import"}),"PUT"));
        inbox.append(button);
      }
    }).catch(()=>{});
    if (data.imports?.length) inbox.append(node("h3", "", "서버에서 가져오기"));
    for (const name of data.imports || []) {
      const button = node("button", "settings-nav-item", name);
      button.type = "button";
      button.onclick = () => runPreview(() => ({source: "inbox", name}));
      inbox.append(button);
    }
  };
  function matchImport() {
    return data.skills.findIndex(item => item.name.toLowerCase() === importName.value.trim().toLowerCase());
  }
  function syncImport() {
    const exists = matchImport() >= 0;
    el("skill-update-option").hidden = !exists;
    importInstall.disabled = installing || !importName.value.trim() ||
      (exists ? !el("skill-import-update").checked : false);
  }
  importName.oninput = () => { el("skill-import-update").checked = false; syncImport(); };
  el("skill-import-update").onchange = syncImport;

  let installRequest;
  async function runPreview(getBody) {
    const request = ++operation;
    try {
      const body = await getBody();
      if (!body || request !== operation) return;
      importMessage.textContent = "파일 확인 중…";
      const entry = await api(endpoint, "POST", body);
      if (request !== operation) return;
      imported = entry;
      installRequest=crypto.randomUUID?.() || crypto.getRandomValues(new Uint32Array(4)).join("-");
      importStep("preview");
      importName.value = entry.name;
      const list = el("skill-import-files");
      const manifest = entry.tools;
      const tools = manifest ? Object.keys(manifest) : [];
      list.replaceChildren(...["SKILL.md", ...entry.files.map(f => f.path)].map(f => node("li", "", f)));
      const declared = manifest ? Object.values(manifest) : [];
      const other = entry.files.filter(f=>f.path.startsWith("scripts/") &&
        !declared.some(d=>d.path===f.path || d.includes?.includes(f.path)));
      const notices = [tools.length ? "설치 후 최초 실행 검증 · "+tools.join(", ") : "지침 전용"];
      if (other.length) notices.push("실행 연결 없음 · "+other.map(f=>f.path).join(", "));
      if (declared.some(d=>d.operations?.length)) notices.push("서비스 연결과 별도 권한이 필요합니다.");
      if (declared.some(d=>d.wheels?.length)) notices.push("관리자 승인 Python 패키지가 필요합니다.");
      importMessage.textContent=notices.join(" / ");
      el("skill-import-update").checked = false;
      syncImport();
    } catch (error) {
      if (request !== operation || error.name === "AbortError") return;
      importStep("pick");
      importMessage.textContent = ({
        skill_main_required: "SKILL.md를 포함한 스킬 폴더 하나를 선택하세요.",
        skill_import_limit: "패키지 크기 또는 파일 수가 허용 범위를 넘었습니다.",
        invalid_skill_package: "파일 경로, UTF-8 인코딩, 크기와 스킬 형식을 확인하세요.",
      })[error.code] || error.message || "파일을 읽지 못했습니다.";
    }
  }
  async function zipBody(file) {
    if (file.size > 600000) throw Error("ZIP 파일은 최대 600,000바이트입니다.");
    const reader = new FileReader();
    const archive = await new Promise((resolve, reject) => {
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = () => reject(Error("파일을 읽지 못했습니다."));
      reader.readAsDataURL(file);
    });
    return {source: "zip", name: file.name, archive};
  }
  async function folderBody(name, entries) {
    const files = [];
    let bytes = 0;
    for await (const [path, file] of entries) {
      bytes += file.size;
      if (files.length >= 27 || file.size > 64000 || bytes > 600000) throw Error("폴더의 파일 수 또는 크기가 너무 큽니다.");
      files.push({path,encoding:"base64",content:(await zipBody(file)).archive});
    }
    return {source: "folder", name, files};
  }
  async function* directoryFiles(handle, prefix = "") {
    for await (const child of handle.values()) {
      const path = prefix + child.name;
      if (child.kind === "directory") yield* directoryFiles(child, path + "/");
      else yield [path, await child.getFile()];
    }
  }
  const nativePicker = navigator.userAgent.includes("MaruiAndroidSkillImport");
  el("skill-pick-zip").onclick = () => {
    if (!nativePicker && window.showOpenFilePicker) {
      void runPreview(async () => {
        const [handle] = await window.showOpenFilePicker({startIn: "downloads", types: [
          {description: "스킬 ZIP", accept: {"application/zip": [".zip"]}}]});
        return zipBody(await handle.getFile());
      });
    } else el("skill-zip-input").click();
  };
  el("skill-zip-input").onchange = event => {
    const file = event.target.files[0]; event.target.value = "";
    if (file) void runPreview(() => zipBody(file));
  };
  el("skill-pick-folder").onclick = () => {
    if (nativePicker) el("skill-native-folder").click();
    else if (window.showDirectoryPicker) void runPreview(async () => {
      const dir = await window.showDirectoryPicker({startIn: "downloads"});
      return folderBody(dir.name, directoryFiles(dir));
    });
    else el("skill-folder-input").click();
  };
  el("skill-folder-input").onchange = event => {
    const files = Array.from(event.target.files); event.target.value = "";
    if (files.length) void runPreview(() => folderBody(files[0].webkitRelativePath.split("/")[0],
      files.map(f => [f.webkitRelativePath, f])));
  };
  window.addEventListener("marui-skill-folder", event => {
    if (!importDialog.open || el("skill-pick-options").hidden) return;
    void runPreview(() => { if (event.detail.error) throw Error(event.detail.error); return event.detail; });
  });
  importInstall.onclick = async () => {
    if (!imported || importInstall.disabled || installing) return;
    const entries = [...data.skills];
    const index = matchImport();
    const item = {...imported, name: importName.value.trim()};
    if (index >= 0) entries[index] = {...item, id: entries[index].id};
    else entries.push(item);
    installing = true;
    importInstall.disabled = el("skill-import-cancel").disabled = true;
    try {
      data = await api(endpoint, "PUT", {revision: data.revision, skills: entries, install_request:installRequest, imported_index:index<0 ? entries.length-1 : index});
      importDialog.close();
      selectSkill(String(index < 0 ? entries.length - 1 : index));
      status("스킬을 설치했습니다.");
    } catch (error) {
      if (error.code === "key_skills_changed") { conflict = true; render(); }
      importMessage.textContent = error.code === "key_skills_changed" ? "목록이 변경되었습니다. 다시 불러온 뒤 설치하세요." :
        "설치하지 못했습니다. 이름, 파일 크기와 실행 도구 정의를 확인하세요.";
    } finally {
      installing = false; el("skill-import-cancel").disabled = false; syncImport();
    }
  };
  el("skill-create").addEventListener("click", () => {
    importDialog.close();
    if (!data) return;
    data.skills.push({ name: "", content: "", files: [] });
    selectSkill(String(data.skills.length - 1));
    markDirty();
    nameControls.open = true;
    nameInput.focus();
  });
  removeButton.addEventListener("click", () => {
    if (!editable()) return;
    if (!window.confirm(skillName() + " 스킬을 삭제할까요? 저장하면 이 스킬과 하위 파일이 삭제됩니다.")) return;
    data.skills.splice(Number(selection), 1);
    selectSkill("");
    markDirty();
    addButton.focus();
  });
  nameInput.addEventListener("input", () => {
    if (!editable()) return;
    skill().name = nameInput.value;
    renderTitle();
    markDirty();
  });
  function showPathForm(mode) {
    pathMode = mode;
    pathInput.value = mode === "rename" ? path : "";
    el("skill-path-apply").textContent = mode === "rename" ? "경로 적용" : "파일 만들기";
    pathForm.hidden = false;
    pathInput.focus();
  }

  el("chat-add-file").addEventListener("click", () => showPathForm("add"));
  el("chat-rename-file").addEventListener("click", () => showPathForm("rename"));
  el("skill-path-cancel").addEventListener("click", () => {
    pathForm.hidden = true;
    el(pathMode === "rename" ? "chat-rename-file" : "chat-add-file").focus();
  });
  pathForm.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!editable()) return;
    const next = pathInput.value.trim();
    const relative = next.toLowerCase();
    if (relative==="scripts.json" || relative===".marui/registration.json") {
      status("실행 설정은 스킬 파일과 별도로 관리합니다. 대화에서 실행 기능의 추가나 변경을 요청하세요.",true);
      return;
    }
    if (relative === "keys" || relative === keyPath || relative.startsWith(keyPath + "/")) {
      status("Brave 키는 web-search의 keys 폴더에서만 변경할 수 있습니다.", true);
      return;
    }
    const parts = next.split("/");
    if (parts[0].toLowerCase() === "skill.md" || /[\\\x00-\x1F\x7F]/.test(next)
        || parts.some((part) => !part || part !== part.trim() || part === "." || part === "..")) {
      status("스킬 폴더 내부의 상대 경로를 입력하세요.", true);
      return;
    }
    const target = pathMode === "rename" ? currentFile() : null;
    if (skill().files.some((file) => {
      const existing = file.path.toLowerCase();
      return file !== target && (existing === relative || existing.startsWith(relative + "/") || relative.startsWith(existing + "/"));
    })) {
      status("파일 경로가 중복되었거나 같은 위치에 폴더가 있습니다.", true);
      return;
    }
    if (target) target.path = next;
    else skill().files.push({ path: next, content: "" });
    path = next;
    pathForm.hidden = true;
    render();
    markDirty();
    const selectedFile = el("chat-skill-tree").querySelector('[aria-current="true"]');
    if (selectedFile) openFile(selectedFile);
  });
  el("chat-remove-file").addEventListener("click", () => {
    if (!window.confirm("이 파일을 삭제할까요? 스킬 저장을 누르면 적용됩니다.")) return;
    skill().files.splice(skill().files.indexOf(currentFile()), 1);
    path = mainFile;
    pathForm.hidden = true;
    render();
    markDirty();
    el("chat-skill-tree").querySelector('[aria-current="true"]')?.focus();
  });
  save.addEventListener("click", async () => {
    if (busy || !dirty || conflict || !data) return;
    const entries = data.skills.map((entry) => ({
      ...entry, name: entry.name.trim(), content: entry.content,
    }));
    if (entries.some((entry) => !entry.name || !entry.content)) {
      status("모든 스킬에 이름과 SKILL.md 본문을 입력하세요.", true);
      return;
    }
    if (new Set(entries.map((entry) => entry.name.toLowerCase())).size !== entries.length) {
      status("같은 이름의 스킬이 있습니다.", true);
      return;
    }
    busy = true;
    save.disabled = true;
    el("skill-workspace").inert = true;
    try {
      data = await api(endpoint, "PUT", { revision: data.revision, skills: entries });
      dirty = false;
      pathForm.hidden = true;
      render();
      status("스킬을 저장했습니다. 같은 키의 다음 요청부터 적용됩니다.");
    } catch (error) {
      if (error.code === "key_skills_changed") conflict = true;
      showError(error);
      render();
    } finally {
      el("skill-workspace").inert = false;
      busy = false;
    }
  });
})();
