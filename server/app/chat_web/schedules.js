"use strict";
(() => {
  const base = sessionsAPI + "/automation";
  const body = el("schedule-body");
  let dropdownScope;

  function clearScheduleBody(...children) {
    dropdownScope?.abort();
    dropdownScope = null;
    body.replaceChildren(...children);
  }

  function bindScheduleDropdowns() {
    dropdownScope = new AbortController();
    for (const select of body.querySelectorAll("select")) {
      bindDropdown(select, dropdownScope.signal);
    }
  }
  const dialog = el("chat-settings");
  const tabs = el("schedule-tabs");
  const submit = el("schedule-save");
  const form = el("schedule-form");
  const editor = el("schedule-editor");
  const fields = form.elements;
  const clock = new Intl.DateTimeFormat("ko-KR", {dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Seoul"});
  const local = date => new Date(+new Date(date) + 32400000).toISOString().slice(0,16);
  const labels = {tool:"도구 직접 실행",waiting:"실행 준비",approved:"승인 완료",ready:"실행 대기",queued:"대기열 등록",
    checking:"파일 확인 중",expired:"만료",rejected:"거절",message:"단순 메시지",ai:"AI 작업",service:"서비스 실행",proactive:"자율 발화",
    completed:"완료",failed:"실패",retry:"재시도 예정",skipped:"건너뜀",unknown:"결과 미확인",
    cancelled:"취소",timed_out:"시간 초과",awaiting_confirmation:"추가 정보 필요"};
  let tab = "list", data, editing, filter = "", sequence = 0, category = "all", stateFilter = "";
  const path = sid => sessionPath(sid) + "/schedules";
  const name = s => s.instant ? "Instant" : s.name || s.service_id || s.session_id.slice(-10);
  const sessionName = sid => name(data.sessions.find(s => s.session_id === sid) || {session_id:sid});
  const explain = e => e.detail && /[가-힣]/.test(e.detail) ? e.detail : "처리하지 못했습니다. 시간과 설정을 확인해 주세요.";
  function button(label, handler) {
    const b = node("button","button quiet",label);
    b.type = "button";
    b.onclick = async () => {
      b.disabled = true;
      try { await handler(); } catch (e) { window.alert(explain(e)); }
      finally { b.disabled = false; }
    };
    return b;
  }

  async function changed(sid) {
    window.calendarUI?.refresh();
    if (el("chat-settings").open && currentSettingsPanel === "schedule") await load();
    if (selected?.session_id !== sid) return;
    if (!el("session-schedules").hidden) await showSchedules();
    await refreshCards(sid);
  }

  const manualRequests=new Map();
  function actions(parent,item) {
    const line = node("div","schedule-actions");
    async function perform(verb) {
      if (verb === "delete" && !confirm("이 예약을 삭제할까요?")) return;
      const manual=verb==="run" && item.kind==="tool";
      if(manual && !manualRequests.has(item.schedule_id)) manualRequests.set(item.schedule_id,newRequestId());
      await api(path(item.session_id) + "/" + item.schedule_id + "/" + verb,"POST",undefined,
        manual ? {"Idempotency-Key":manualRequests.get(item.schedule_id)} : undefined);
      if(manual) manualRequests.delete(item.schedule_id);
      await changed(item.session_id);
      if (verb === "run") el("schedule-feedback").textContent = "실행 요청을 접수했습니다.";
    }
    function action(icon, label, handler) {
      return window.actionIcon(button(label, handler), icon, label);
    }
    const remove = action("remove", "삭제", () => perform("delete"));
    remove.classList.add("danger-text");
    const toggle = item.status === "paused" ?
      action("resume", "재개", () => perform("resume")) : action("pause", "일시정지", () => perform("pause"));
    const editButton = action("edit", "수정", () => edit(item));
    const run = action("run", "지금 실행", () => perform("run"));
    if (parent.classList.contains("compact-schedule")) {
      for (const b of [toggle,editButton,remove,run]) {
        b.className = "schedule-pill";
        if (b !== run) b.append(b.title);
      }
      remove.classList.add("remove");
      run.classList.add("run");
      line.append(toggle,editButton,remove,run);
    } else line.append(editButton,toggle,run,remove);
    parent.append(line);
  }

  const koreaDay = new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Seoul"});
  const koreaTime = new Intl.DateTimeFormat("ko-KR",{timeZone:"Asia/Seoul",timeStyle:"short"});
  function remaining(ms) {
    if (ms <= 0) return "대기 중";
    const minutes = Math.ceil(ms / 60000);
    const days = Math.floor(minutes / 1440), hours = Math.floor(minutes / 60) % 24;
    const parts = [days && days+"일", hours && hours+"시간", minutes%60 && minutes%60+"분"];
    return parts.filter(Boolean).slice(0,2).join(" ")+" 뒤 · 대기 중";
  }

  function updateTime(box, now) {
    const {status, due, summary} = box.dataset;
    const at = Number(due);
    let when = "시각 미정";
    if (at) {
      const day = koreaDay.format(at);
      const date = day === koreaDay.format(now) ? "오늘" : day === koreaDay.format(now+86400000) ? "내일" : day.slice(5).replace("-", "/");
      when = date+" "+koreaTime.format(at);
    }
    const badge = box.querySelector(".schedule-countdown");
    const label = status === "paused" ? "일시정지됨" : remaining(at-now);
    if (badge.textContent !== label) badge.textContent = label;
    const meta = box.querySelector(".schedule-summary");
    const text = when+" · "+summary;
    if (meta.textContent !== text) meta.textContent = text;
    return status === "active" && at > 0 && at <= now;
  }

  // Refresh due schedules together. The server owns recurrence, limits and quiet hours.
  let refreshing = false, refreshAfter = 0;
  async function tickCards() {
    if (document.hidden || el("app").hidden) return;
    const now = Date.now(), sessions = new Set();
    for (const box of document.querySelectorAll(".compact-schedule")) {
      if (updateTime(box, now)) sessions.add(box.dataset.sid);
    }
    if (refreshing || !sessions.size || now < refreshAfter) return;
    refreshing = true;
    refreshAfter = now+15000;
    try {
      for (const sid of sessions) await refreshCards(sid);
    } catch { /* Retry on the next tick without issuing an execution request. */ }
    finally { refreshing = false; }
  }
  setInterval(tickCards, 5000);
  document.addEventListener("visibilitychange", tickCards);

  async function refreshCards(sid) {
    const cards = [...document.querySelectorAll(".compact-schedule")].filter(box=>box.dataset.sid===sid);
    if (!cards.length) return;
    const list = (await api(path(sid))).data;
    if (cards.some(box=>box.isConnected && box.dataset.full==="true")) {
      const updated = new Map(list.map(item=>[item.schedule_id,item]));
      data.data = data.data.map(item=>item.session_id === sid ? updated.get(item.schedule_id) : item).filter(Boolean);
    }
    for (const old of cards) {
      if (!old.isConnected) continue;
      const item = list.find(x => x.schedule_id === old.dataset.schedule);
      if (!item || (old.dataset.full==="true" && stateFilter && item.status!==stateFilter)) {
        const parent = old.parentElement;
        old.remove();
        if (parent.classList.contains("schedule-list") && !parent.childElementCount)
          parent.append(node("p","muted","등록된 예약이 없습니다."));
        continue;
      }
      const fragment = document.createDocumentFragment();
      card(fragment,item,old.dataset.full==="true");
      fragment.querySelector("details").open = old.querySelector("details").open;
      old.replaceWith(fragment);
    }
  }

  function card(parent,item,full=false) {
    const box = node("div","schedule-card compact-schedule");
    const paused = item.status === "paused";
    const repeat = item.repeat && item.repeat !== "once";
    const toolName = item.tool_name || item.tool?.tool_id;
    const source = toolName === "smartthings_home" ? "스마트싱스" : toolName || labels[item.kind] || "예약";
    const due = Date.parse(item.next_run_at || item.at) || 0;
    Object.assign(box.dataset,{schedule:item.schedule_id, sid:item.session_id, full, due,
      status:item.status, summary:source+" · "+(repeat ? item.repeat_label+" 반복" : "1회 실행")});
    box.classList.toggle("recurring", !!repeat);
    const head = node("div","schedule-head");
    const title = node("strong","",item.title);
    title.title = item.title;
    const badge = node("span","schedule-countdown");
    badge.title = due ? clock.format(due)+" (한국 시간)" : "실행 시각 미정";
    head.append(node("span","",paused ? "⏸" : repeat ? "🔁" : "⏰"),title,badge);
    const details = node("details");
    const summary = node("summary","schedule-summary");
    const info = node("div","schedule-info");
    const id = item.schedule_id;
    const chip = button([toolName,id.slice(-8)].filter(Boolean).join(" · "),async()=>{
      await navigator.clipboard.writeText(id);
      chip.textContent = "ID 복사됨";
      setTimeout(()=>chip.textContent=chip.dataset.label,1500);
    });
    chip.dataset.label = chip.textContent;
    chip.title = "예약 ID 복사 · "+id;
    chip.className = "schedule-chip";
    const kind = node("div","schedule-field");
    kind.append(node("span","",labels[item.kind]),chip);
    info.append(node("strong","",item.title),node("div","",badge.title),kind);
    if (item.content) info.append(node("p","",item.content));
    if (typeof item.notify==="boolean") {
      const row = node("div","schedule-field");
      const change = button(item.notify?"🔔 켜짐":"🔕 꺼짐",async()=>{
        await api(path(item.session_id)+"/"+id+"/notification","PUT",{notify:!item.notify});
        await refreshCards(item.session_id);
      });
      change.className = "schedule-notify";
      change.setAttribute("aria-label","실행 결과 알림");
      change.setAttribute("aria-pressed",String(item.notify));
      row.append(node("span","","실행 결과 알림"),change);
      info.append(row);
    }
    if (item.tool?.review) info.append(node("div","", "모델 검토 · 추가 실행 최대 "+item.tool.review.max_steps+"회"));
    if (full && data.sessions.find(s=>s.session_id===item.session_id)?.detached)
      info.append(node("small","muted","독립 예약"));
    else if (full) info.append(button(sessionName(item.session_id),async()=>{
      el("chat-settings").close();
      await openSession(item.session_id);
    }));
    details.append(summary,info);
    box.append(head,details);
    updateTime(box,Date.now());
    actions(box,item);
    parent.append(box);
  }

  function showList(){
    const line = node("div","schedule-actions");
    const select = node("select");
    select.id = "schedule-session-filter";
    select.setAttribute("aria-label","세션 필터");
    select.add(new Option("모든 세션",""));
    for (const s of data.sessions) select.add(new Option(name(s),s.session_id));
    select.value = filter;
    filter = select.value;
    const state = node("select");
    state.id = "schedule-status-filter";
    state.setAttribute("aria-label","예약 상태");
    state.add(new Option("모든 상태",""));
    state.add(new Option("활성","active"));
    state.add(new Option("일시정지","paused"));
    state.value = stateFilter;
    state.onchange = () => { stateFilter=state.value; select.onchange(); };
    const list = node("div","schedule-list");
    select.onchange = () => {
      filter = select.value;
      list.replaceChildren();
      for (const item of data.data) if ((!filter || item.session_id === filter) && (!stateFilter || stateFilter===item.status)) card(list,item,true);
      if (!list.childElementCount) list.append(node("p","muted","등록된 예약이 없습니다."));
    };
    const add = button("", () => edit(null, filter || selected?.session_id));
    window.actionIcon(add, "add", "예약 추가");
    add.setAttribute("aria-haspopup", "dialog");
    add.setAttribute("aria-controls", "schedule-editor");
    line.append(select, state, add);
    body.append(line,list);
    bindScheduleDropdowns();
    select.onchange();
  }

  let tools=[], tool, args={}, file, toolSession, toolRequest=0;
  const pretty = value=>JSON.stringify(value,null,2);
  let goal="", steps=[];
  function renderSteps() {
    el("review-text").textContent=goal || "예시 · 결과를 확인하고 조건을 만족할 때만 다음 도구를 실행하세요.";
    const list=el("review-list");
    list.replaceChildren();
    steps.forEach((step,i)=>{
      const match=tools.find(t=>t.tool_id===step.tool_id && t.version===step.version);
      const row=node("div","editor-label-row");
      row.append(node("strong","",(i+1)+". "+(match?.name || "연결 또는 버전 확인 필요")));
      const remove=button("",()=>{steps.splice(i,1);renderSteps();});
      row.append(window.actionIcon(remove,"remove","후속 도구 "+(i+1)+" 삭제"));
      list.append(row,node("pre","",pretty(step.arguments)));
    });
    el("review-add").disabled=steps.length>=5 || !tools.length;
  }
  el("review-edit").onclick=event=>showFullscreenEditor({
    title:"검토 목표와 조건", text:goal, trigger:event.currentTarget, maxLength:1600,
    onSave:async text=>{goal=text.trim();renderSteps();}
  });
  el("review-add").onclick=event=>{
    const t=tools[el("review-choice").selectedIndex];
    if (!t || steps.length>=5) return;
    showFullscreenEditor({title:t.name+" · 후속 도구 입력값 (JSON 객체)",text:"{}",mono:true,maxLength:32000,
      trigger:event.currentTarget,onSave:async text=>{
        let value;
        try { value=JSON.parse(text); } catch {}
        if(!value || typeof value!=="object" || Array.isArray(value)) throw new Error("JSON 객체를 입력하세요.");
        steps.push({tool_id:t.tool_id,version:t.version,arguments:value});
        renderSteps();
      }});
  };
  function renderChoices() {
    const root=el("direct-choices"), term=el("direct-search").value.trim().toLowerCase();
    root.replaceChildren();
    const groups=new Map();
    for(const t of tools) {
      if(!(t.category+" "+t.name).toLowerCase().includes(term)) continue;
      if(!groups.has(t.category)) {
        const group=node("details","settings-group");
        group.append(node("summary","",t.category));
        group.open=!!term || tools.length<6 || t.category===tool?.category;
        root.append(group);
        groups.set(t.category,group);
      }
      const pick=button(t.name,()=>{
        if(tool!==t) { tool=t; args={}; file=null; fields.allow_updates.checked=false; }
        renderChoices();
        showTool();
      });
      pick.className="settings-nav-item";
      pick.setAttribute("aria-pressed",String(tool===t));
      groups.get(t.category).append(pick);
    }
    if(!groups.size) root.textContent=term?"검색 결과가 없습니다.":"스킬 라이브러리에서 실행 도구를 이 채널에 연결하고 활성화·검증 상태를 확인하세요. 지침만 있는 스킬은 AI 작업을 이용하세요.";
  }
  function showTool() {
    el("direct-name").textContent=tool ? tool.name+" · "+tool.version.slice(0,12) : "도구 한 개를 선택하세요.";
    el("direct-contract").hidden=!tool;
    if(tool) el("direct-contract").querySelector("pre").textContent=[
      ...(tool.operations?.length?["사용 기능 · "+tool.operations.join(", ")]:[]),
      tool.channel,tool.check==="verified"?"검증 완료":"첫 실행 시 검증",pretty(tool.schema),
      tool.packages.length?"패키지 "+pretty(tool.packages):"추가 패키지 없음"].join("\n");
    el("direct-args").textContent=pretty(args);
    el("direct-path").textContent=file ? file.path+" → "+file.field+" ("+file.encoding+")" : "";
    el("direct-edit").disabled=!tool;
    el("direct-file").hidden=!tool || tool.channel.startsWith("service:");
    el("direct-clear").hidden=!file;
    const review=fields.review.checked && fields.kind.value==="tool";
    el("direct-clock").hidden=!fields.clock.checked;
    el("direct-review").hidden=!review;
    el("direct-plain").hidden=review;
    fields.max_steps.disabled=!review;
    fields.max_steps.required=review;
    fields.allow_search.parentElement.hidden=!!tool?.channel.startsWith("service:") || !Number(fields.max_steps.value);
    el("direct-updates").hidden=!file;
    el("review-tools").hidden=!Number(fields.max_steps.value);
  }
  async function loadTools(s) {
    const token=++toolRequest;
    toolSession=s.session_id;
    tool=null; file=null; args={}; tools=[];
    el("direct-search").value="";
    el("direct-choices").textContent="도구를 불러오는 중…";
    const saved=editing?.tool;
    fields.clock.checked=!!saved?.clock;
    fields.review.checked=!!saved?.review;
    fields.max_steps.value=saved?.review?.max_steps ?? 2;
    fields.allow_search.checked=!!saved?.review?.allow_search && !s.service_id;
    goal=saved?.review?.goal || "";
    steps=[...(saved?.review?.steps || [])];
    renderSteps();
    fields.allow_updates.checked=!!saved?.file?.allow_updates;
    try {
      const result=await api(base+"/tools/"+encodeURIComponent(toolSession));
      if(token!==toolRequest) return;
      tools=result.data;
      const choice=el("review-choice");
      choice.replaceChildren(...tools.map(t=>new Option(t.category+" · "+t.name,t.tool_id)));
      dropdowns.get(choice)?.();
      renderSteps();
      tool=tools.find(t=>t.tool_id===saved?.tool_id && t.version===saved.version);
      if(tool) {args=saved.arguments; file=saved.file;}
      else if(saved) el("schedule-editor-error").textContent="기존 버전을 선택할 수 없습니다. 도구와 입력을 다시 확인하세요.";
      renderChoices();
      showTool();
    } catch(e) { if(token===toolRequest) el("direct-choices").textContent=explain(e); }
  }
  el("direct-search").oninput=renderChoices;
  el("direct-edit").onclick=event=>showFullscreenEditor({
    title:"도구 입력값 (JSON 객체)",text:pretty(args),mono:true,maxLength:32000,trigger:event.currentTarget,
    onSave:async text=>{
      let value;
      try { value=JSON.parse(text); } catch { /* Validate before replacing the saved draft. */ }
      if(!value || typeof value!=="object" || Array.isArray(value)) throw new Error("JSON 객체를 입력하세요.");
      args=value;
      showTool();
    }
  });
  el("direct-file").onclick=()=>window.runnerFiles.open(tool.channel,({item,field,encoding})=>{
    file={path:item.path,token:item.token,field,encoding};
    fields.allow_updates.checked=false;
    showTool();
  });
  el("direct-clear").onclick=()=>{ file=null; showTool(); };
  function occurrence(parent,item) {
    const box=node("div","schedule-card direct-run");
    box.dataset.occurrence=item.id;
    box.dataset.runState=item.state;
    box.dataset.runDelivery=item.delivery;
    const status=labels[item.state]||item.state;
    box.append(node("strong","",item.title+" · "+status),node("p","",item.name+" · "+item.version.slice(0,12)+
      (item.upgraded?" · 호환 버전으로 갱신":"")+(item.manual?" · 수동 실행":"")));
    if(item.delivery==="review") box.append(node("small","","모델이 결과를 검토하고 있습니다."));
    if(item.path) box.append(node("small","",item.path+" → "+item.field));
    const note=node("p","muted",item.detail);
    note.setAttribute("role","status");
    box.append(note);
    const line=node("div","schedule-actions");
    async function act(verb,query="") {
      for(const b of line.querySelectorAll("button")) b.disabled=true;
      try {
        const result=await api(base+"/occurrences/"+item.id+"/"+verb+query,"POST");
        if(box.isConnected) {occurrence(parent,result.occurrence);box.remove();}
        if(dialog.open && currentSettingsPanel==="schedule") await load();
      } catch(e) {
        note.textContent=explain(e);
        for(const b of line.querySelectorAll("button")) b.disabled=false;
      }
    }
    if(item.delivery==="failed" && parent.tagName==="DETAILS") {
      line.append(button("예약 실행 내역에 결과만 다시 전달",()=>act("deliver")));
    }
    if(item.delivery==="failed") note.textContent+=" · 전달 실패. 실행 기록에서 결과만 다시 전달할 수 있습니다.";
    if(item.delivery==="pending") note.textContent+=" · 예약 실행 내역에 전달 대기 중";
    if(line.childElementCount) box.append(line);
    parent.append(box);
  }

  function refreshFields() {
    const s = data.sessions.find(x=>x.session_id===fields.session_id.value);
    const managed = !!(s?.service_id || s?.service_connection_id);
    fields.kind.querySelector('[value="ai"]').disabled = managed;
    if (managed && fields.kind.value==="ai") fields.kind.value="message";
    fields.model.parentElement.hidden = fields.kind.value!=="ai" || !["codex","claude"].includes(s?.backend);
    fields.kind.querySelector('[value="tool"]').disabled=!!s?.service_connection_id;
    if(s?.service_connection_id && fields.kind.value==="tool") fields.kind.value="message";
    const direct=fields.kind.value==="tool";
    el("direct-fields").hidden=!direct;
    const interval=fields.repeat.value==="interval";
    el("schedule-interval").hidden=!interval;
    fields.interval_minutes.disabled=!interval;
    fields.interval_minutes.required=interval;
    fields.content.closest("section").hidden=direct;
    if(direct && s && toolSession!==s.session_id) void loadTools(s);
    showTool();
    const service = fields.kind.value==="service";
    fields.service_id.parentElement.hidden = !service;
    fields.service_id.required = service;
    for (const op of fields.service_id.options) op.disabled = !!s?.service_id && op.value !== s.service_id;
    if (s?.service_id) fields.service_id.value = s.service_id;
    for (const select of form.querySelectorAll("select")) dropdowns.get(select)?.();
    const once = fields.repeat.value==="once";
    el("schedule-days").hidden = fields.repeat.value!=="custom";
    fields.until.parentElement.hidden = fields.limit.parentElement.hidden = once;
  }
  form.onchange = refreshFields;
  async function edit(item,sid,calendarAt) {
    data = await api(base+"/overview");
    editing = item;
    toolSession=null;
    toolRequest++;
    form.reset();
    fields.notify.parentElement.hidden=typeof data.settings?.notify_requested!=="boolean";
    const legacyAlert = item && item.notify == null;
    fields.notify.replaceChildren(new Option("받기","yes"), new Option("받지 않기","no"));
    if (legacyAlert) fields.notify.prepend(new Option("기존 종류별 설정 유지",""));
    fields.notify.value = legacyAlert ? "" : item?.notify === false ? "no" : "yes";
    el("schedule-heading").textContent = item ? "예약 수정" : "예약 추가";
    el("schedule-editor-error").textContent = "";
    fields.session_id.replaceChildren(...data.sessions.filter(s=>s.status!=="closed").map(s=>new Option(name(s),s.session_id)));
    fields.session_id.disabled = !!item || el("details").open;
    if (item || sid) fields.session_id.value = item?.session_id || sid;
    if (calendarAt && !data.sessions.some(x=>x.session_id===fields.session_id.value && !x.service_connection_id)) {
      fields.session_id.value=data.sessions.find(x=>x.status!=="closed"&&!x.service_connection_id)?.session_id||"";
      if (!fields.session_id.value) throw new Error("도구 예약을 지원하는 대화가 없습니다.");
    }
    const s = data.sessions.find(x=>x.session_id===fields.session_id.value);
    fields.model.replaceChildren(new Option("세션 기본 모델",""), ...models.filter(m=>m.backend===s?.backend).map(m=>new Option(m.id,m.id)));
    fields.model.value = item?.model || "";
    fields.service_id.replaceChildren(...data.services.map(s=>new Option(s.display_name || s.service_id,s.service_id)));
    for (const k of ["title","content","kind","service_id","repeat"]) if (item?.[k]) fields[k].value = item[k];
    if(item?.tool) fields.content.value="";
    if(calendarAt) fields.kind.value="tool";
    fields.at.value = calendarAt || local(item?.at || Date.now()+3600000);
    fields.limit.value = item?.remaining ?? "";
    fields.until.value = item?.until ? local(item.until) : "";
    fields.interval_minutes.value=item?.interval_minutes ?? 60;
    const days = el("schedule-days");
    days.replaceChildren();
    [..."월화수목금토일"].forEach((day,i)=>{
      const label = node("label");
      const check = node("input");
      check.type = "checkbox";
      check.value = i;
      check.checked = item?.days?.includes(i) || false;
      label.append(check,day);
      days.append(label);
    });
    renderContentDraft();
    refreshFields();
    if (calendarAt && el("calendar").inert) return;
    editor.showModal();
    if (!el("calendar").inert) {
      pushModalHistory("cal-tool-editor");
      editor.addEventListener("close",()=>{
        popModalHistoryFor(["cal-tool-editor"]);
        window.calendarUI.refresh();
      },{once:true});
    }
  }
  function renderContentDraft() {
    renderMarkdownPreview(el("schedule-content-preview"), fields.content.value, "연필을 눌러 내용을 작성하세요.");
  }
  fields.content.addEventListener("input", renderContentDraft);
  form.onsubmit = async event => {
    event.preventDefault();
    const sid = fields.session_id.value;
    if (fields.kind.value!=="tool" && !fields.content.value.trim()) {
      el("schedule-editor-error").textContent = "보낼 메시지 또는 실행할 작업을 작성하세요.";
      el("schedule-content-edit").focus();
      return;
    }
    const spec = {};
    if (!fields.notify.parentElement.hidden && fields.notify.value)
      spec.notify = fields.notify.value === "yes";
    for (const k of ["title","content","kind","repeat","at"]) spec[k] = fields[k].value;
    if (!fields.model.parentElement.hidden && fields.model.value) spec.model=fields.model.value;
    if (spec.kind==="service") spec.service_id=fields.service_id.value;
    if (spec.kind==="tool") {
      const fail=text=>{el("schedule-editor-error").textContent=text;};
      if(!tool || toolSession!==sid) return fail("실행할 도구를 선택하세요.");
      if(file && Object.hasOwn(args,file.field)) return fail("입력값에서 파일에 사용할 필드를 빼 주세요.");
      spec.content="";
      spec.tool={tool_id:tool.tool_id,version:tool.version,arguments:args};
      if(fields.clock.checked) spec.tool.clock=true;
      if(fields.review.checked) {
        if(!goal) {el("review-edit").focus();return fail("검토 목표와 실행 조건을 작성하세요.");}
        const count=Number(fields.max_steps.value);
        spec.tool.review={goal,max_steps:count,allow_search:count>0 && !tool.channel.startsWith("service:") && fields.allow_search.checked,
                          steps:count>0 ? steps : []};
        const delay=editing?.tool?.review?.follow_after_seconds;
        if (delay && count===1 && steps.length===1 &&
            JSON.stringify(steps)===JSON.stringify(editing.tool.review.steps))
          spec.tool.review.follow_after_seconds=delay;
      }
      if(file) spec.tool.file={...file,allow_updates:fields.allow_updates.checked};
    }
    if (spec.repeat!=="once") {
      spec.limit = Number(fields.limit.value) || null;
      spec.until = fields.until.value || null;
    }
    if(spec.repeat==="interval") spec.interval_minutes=Number(fields.interval_minutes.value);
    if (spec.repeat==="custom") spec.days = [...el("schedule-days").querySelectorAll(":checked")].map(c=>+c.value);
    const submit = form.querySelector('[type="submit"]');
    submit.disabled=true;
    try {
      await api(path(sid)+(editing?"/"+editing.schedule_id:""),editing?"PUT":"POST",spec);
      editor.close();
      await changed(sid);
    } catch(e) { el("schedule-editor-error").textContent=explain(e); }
    finally { submit.disabled=false; }
  };
  el("close-schedule").onclick=()=>editor.close();
  el("new-schedule").onclick=()=>edit(null,selected.session_id).catch(e=>window.alert(explain(e)));
  el("schedule-channel").onchange=async e=>{
    const control=e.target;
    control.disabled=true;
    try {
      await api(path(selected.session_id),"PUT",{enabled:el("channel-enabled").checked,push:el("channel-push").checked});
    } catch(error){control.checked=!control.checked;window.alert(explain(error));}
    finally {control.disabled=false;}
  };
  el("schedule-command").onsubmit=async event=>{
    event.preventDefault();
    const f=event.target, sid=selected.session_id;
    const status=el("schedule-answer");
    status.textContent="예약 요청을 확인하고 있습니다…";
    f.querySelector("button").disabled=true;
    try {
      const answer=await api(path(sid)+"/command","POST",{text:f.querySelector("input").value});
      if (selected?.session_id===sid && !el("session-schedules").hidden) {
        status.textContent=answer.message;
        f.reset();
        await changed(sid);
      }
    } catch(e) {status.textContent=explain(e);}
    finally { f.querySelector("button").disabled=false; }
  };

  const aiFields = {proactive:"Instant에서 AI 자율 발화 허용",start:"허용 시작",end:"허용 종료",maximum:"하루 최대 횟수",
    gap:"최소 간격 (분)",interval:"판단 주기 (분)",recent:"최근 대화 활용",memory:"장기기억 활용",
    wait_reply:"미응답 시 추가 발화 중지",guidance:"자율 발화 지침"};
  const executionFields = {enabled:"예약 메시지 사용",chat:"대화에서 예약 관리 허용",
    missed:"놓친 예약 처리",retries:"실행 전 오류 재시도 횟수",retention:"실행 기록 보관 기간 (일)"};
  const limits={maximum:[1,24],gap:[10,1440],interval:[10,1440],retries:[0,5],retention:[1,365]};
  async function enablePush() {
    if (/iPhone|iPad|iPod/.test(navigator.userAgent) && !navigator.standalone && !matchMedia("(display-mode: standalone)").matches)
      throw new Error("홈 화면에 마루이를 추가한 뒤 홈 화면 아이콘으로 열어 알림을 켜세요.");
    if (!("PushManager" in window) || !("serviceWorker" in navigator) || !("Notification" in window)
        || await Notification.requestPermission()!=="granted")
      throw new Error("푸시를 지원하는 브라우저에서 알림 권한을 허용하세요.");
    const registration=await navigator.serviceWorker.ready;
    const {key}=await api(base+"/push");
    const subscription=await registration.pushManager.getSubscription() ||
      await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
    await api(base+"/push","PUT",subscription.toJSON());
  }
  const nativeAlerts = /\bMaruiAndroidNotifications\b/.test(navigator.userAgent);
  const helpText = {
    enabled:"등록된 예약 메시지의 실행을 허용합니다.",
    chat:"켜면 대화로 예약을 추가·변경·취소할 수 있어요. 예약 요청인지 판단하기 위해 모델 호출이 추가될 수 있어요. 꺼도 기존 예약은 유지돼요.",
    quiet:"한국 시간 기준으로 지정한 시간 동안 예약 실행과 알림을 제한합니다.", quiet_start:"방해 금지를 시작하는 한국 시각입니다.", quiet_end:"방해 금지가 끝나는 한국 시각입니다.",
    exception:"직접 예약한 작업과 알림에만 방해 금지 예외를 적용합니다. 읽음 처리된 메시지의 알림 생략은 별도입니다.",
    missed:"서버 중단 등으로 실행 시각을 놓쳤을 때 다시 실행할 범위를 선택합니다.",
    retries:"실행을 시작하기 전에 오류가 발생했을 때 다시 시도할 횟수입니다.",
    retention:"예약 실행 기록을 보관할 일수입니다.", push:"이 브라우저에서 웹 푸시 알림을 받습니다. 기기의 알림 권한이 필요합니다.",
    sound:"알림을 받을 때 소리를 사용할지 정합니다.", preview:"알림에 메시지 본문을 함께 표시합니다.",
    notify_schedule:"같은 키의 앱 알림을 켠 휴대폰에서 일정과 예약 메시지를 받습니다.",
    notify_tool:"직접 예약한 도구의 결과를 Android 앱에서 받습니다.",
    notify_direct:"대화에서 바로 실행한 도구의 종료 상태를 받습니다. 실행 결과는 대화에서 확인하세요.",
    notify_approval:"대화에서 처리가 필요한 승인 요청을 받습니다. 알림만으로 승인되지 않습니다.",
    notify_requested:"AI에게 요청한 즉시 알림과 예약별로 받기로 한 최종 결과를 받습니다. 자동 실행 결과 설정과 별도로 적용됩니다.",
    notify_shared:"친구가 공유 대화에 새 메시지를 보냈을 때 알림을 받습니다. Android 앱과 웹 푸시에 모두 적용됩니다.",
    notify_ai:"Instant의 AI 자율 발화 알림을 받습니다.",
    skip_open:"열린 대화에 표시된 예약 결과와 자동 메시지의 알림을 생략합니다. 방해 금지 예외와 별도로 적용됩니다.", failure:"예약이나 도구 실행 실패도 알림으로 받습니다.",
    proactive:"Instant에서 모델이 먼저 말을 걸지 판단하도록 허용합니다. 판단할 때 모델 사용량이 발생합니다.",
    start:"자율 발화를 허용하기 시작하는 한국 시각입니다.", end:"자율 발화 허용이 끝나는 한국 시각입니다.",
    maximum:"하루 동안 AI가 먼저 보낼 수 있는 메시지 수의 상한입니다.", gap:"자율 발화 메시지 사이에 확보할 최소 시간입니다.",
    interval:"AI가 새 메시지를 보낼지 검토하는 간격입니다. 매번 메시지를 보내지는 않습니다.",
    recent:"자율 발화가 필요한지 판단할 때 최근 대화를 참고합니다.", memory:"자율 발화를 판단할 때 사용자 프로필과 기억 주제 미리보기를 참고합니다.",
    wait_reply:"이전 자율 발화에 답하지 않으면 다음 자율 발화를 보류합니다.", guidance:"AI가 언제 어떤 내용으로 먼저 말을 걸지 안내합니다. 연필을 눌러 원문을 편집하세요."
  };
  function notificationOptions(form, current, add) {
    form.classList.add("notification-form");
    const receiving=node("div","notification-column");
    const delivery=node("div","notification-column");
    form.append(receiving, delivery);

    function group(column, title) {
      const wrap=node("div","settings-block");
      wrap.append(node("h3","section-label",title));
      const block=node("section","notification-group card-list");
      wrap.append(block);
      column.append(wrap);
      return block;
    }
    function note(block, text, key) {
      const hint=node("small","notification-note",text);
      if (key) {
        hint.id="notification-hint-"+key;
        block.querySelector('[name="'+key+'"]').setAttribute("aria-describedby",hint.id);
      }
      block.append(hint);
    }

    const device=group(receiving,"알림 수신");
    add(device,"push","웹 푸시 사용");
    if (!maruiAndroid) note(device,"알림을 받을 브라우저마다 권한을 허용하고 저장하세요.");

    const types=[
      ["notify_requested","AI 직접 알림"],
      ["notify_shared","친구 공유 대화"],
      ["notify_schedule","일정 및 예약 메시지"], ["notify_tool","예약 도구 실행 결과"],
      ["notify_direct","즉시 실행 도구 결과"], ["notify_approval","승인 요청"], ["notify_ai","AI 자율 발화"]
    ].filter(([key])=>typeof current[key]==="boolean");
    if (types.length) {
      const kinds=group(receiving,"Android 알림 종류");
      note(kinds,"같은 Gateway 키로 연결한 Android 기기에 적용됩니다.");
      for (const [key,label] of types) {
        const input = add(kinds,key,label);
        if (key==="notify_ai" && current.proactive===false && input) {
          const row = input.closest(".schedule-option-row");
          const deep = node("button", "proactive-deeplink", "꺼짐 · 켜러 가기 ›");
          deep.type = "button";
          deep.onclick = () => {
            if (typeof window.showChatSettingsPanel === "function") {
              void window.showChatSettingsPanel("schedule").then(() => {
                const tabBtn = document.querySelector('#schedule-tabs [data-tab="ai"]');
                if (tabBtn) tabBtn.click();
              });
            }
          };
          if (row) row.append(deep);
        }
      }
      if (current.proactive===false && typeof current.notify_ai==="boolean")
        note(kinds,"AI 자율 발화는 현재 꺼져 있습니다.","notify_ai");
    }

    const display=group(receiving,"소리와 미리보기");
    add(display,"sound","알림 소리");
    add(display,"preview","내용 미리보기");

    const rules=group(delivery,"알림 조건");
    add(rules,"failure","실패 알림 포함");
    add(rules,"skip_open","확인한 메시지 알림 생략");
    note(rules,"켜면 열어 둔 대화에 표시된 예약 결과와 자동 메시지는 읽음으로 처리돼 알림이 생략될 수 있습니다.","skip_open");

    const quiet=group(delivery,"방해 금지");
    const toggle=add(quiet,"quiet","방해 금지 사용");
    const details=node("div","quiet-details");
    details.id="notification-quiet-details";
    toggle.setAttribute("aria-controls",details.id);
    quiet.append(details);
    note(details,"한국 시간 기준으로 예약 실행과 알림을 제한합니다.");
    add(details,"quiet_start","시작 시간");
    add(details,"quiet_end","종료 시간");
    add(details,"exception","직접 예약한 작업과 알림 허용");
    note(details,"켜면 이 시간에도 직접 예약한 작업을 실행합니다. ‘확인한 메시지 알림 생략’은 그대로 적용됩니다.","exception");
    const update=()=>{details.hidden=!toggle.checked;};
    toggle.addEventListener("change",update);
    update();
  }

  function options(section) {
    const current=data.settings;
    const controls=node("form","session-settings-form");
    const notifications=section==="notifications";
    if (notifications) notificationOptions(controls,current,addField);
    else {
      const ai=section==="ai";
      controls.append(node("small","",ai
        ? "Instant에서만 동작합니다. 판단 시 모델 사용량이 발생할 수 있습니다. 시간은 한국 기준입니다."
        : "예약 메시지의 실행과 기록 보관 방식을 설정합니다."));
      for (const [key,label] of Object.entries(ai ? aiFields : executionFields))
        addField(controls,key,label);
    }

    function addField(parent,key,label) {
      if (key === "push" && maruiAndroid) {
        if (nativeAlerts) {
          const link = node("a", "native-alert-settings", "이 기기에서 앱 알림 설정");
          link.href = "/conversions/notification-settings";
          parent.append(link);
        } else parent.append(node("small", "", "앱 알림은 MaruiAndroid 2.6 이상에서 지원합니다."));
        return;
      }
      if (key === "guidance") {
        const section = node("section", "schedule-guidance");
        const heading = node("div", "editor-label-row");
        const preview = node("div", "markdown-preview");
        const edit = window.actionIcon(node("button"), "edit", label + " 편집");
        edit.type = "button";
        const render = () => renderMarkdownPreview(preview, current.guidance, "작성된 자율 발화 지침이 없습니다.");
        edit.onclick = () => showFullscreenEditor({
          title: label, text: current.guidance, maxLength: 2000, trigger: edit,
          onSave: async guidance => {
            const saved = await api(base + "/settings/guidance", "PUT", {guidance});
            current.guidance = saved.guidance;
            render();
          },
        });
        const title = node("h3", "section-label", label);
        title.append(settingHelpButton(label, helpText[key]));
        heading.append(title, edit);
        section.append(heading, preview);
        parent.append(section);
        render();
        return;
      }
      const value=current[key], line=node("div","schedule-option-row");
      const input=node(key==="missed"?"select":"input");
      if(key==="missed") {
        input.id = "schedule-missed";
        for(const [k,v] of Object.entries({hour:"1시간 이내 한 번 실행",latest:"복구 시 한 번 실행",skip:"건너뛰기"})) input.add(new Option(v,k));
      } else if (typeof value==="boolean") {
        input.type="checkbox";
        input.checked=value;
        input.className="toggle-switch";
        input.setAttribute("role","switch");
        line.classList.add("setting-toggle-row");
      }
      else if (limits[key]) {input.type="number";[input.min,input.max]=limits[key];input.required=true;}
      else {input.type="time";input.required=true;}
      input.name=key;
      input.value=value;
      input.id ||= "schedule-option-" + key;
      const caption = node("span", "setting-caption");
      const name = node("label", "", label);
      name.htmlFor = input.id;
      caption.append(name, settingHelpButton(label, helpText[key]));
      line.append(caption, input);
      parent.append(line);
      return input;
    }
    controls.id="schedule-options";
    submit.hidden=notifications;
    let savingNotifications = false;
    async function persistOptions() {
      if (savingNotifications) return;
      savingNotifications = true;
      submit.disabled=true;
      const next={...current};
      for(const input of controls.elements) if(input.name) next[input.name]=input.type==="checkbox"?input.checked:input.type==="number"?+input.value:input.value;
      try {
        const preservePush = maruiAndroid || !notifications;
        if (!preservePush && next.push) await enablePush();
        Object.assign(current,await api(base+"/settings"+(preservePush?"?keep_web_push=true":""),"PUT",next));
        if (controls.isConnected) el("schedule-feedback").textContent=notifications ? "즉시 저장했습니다." : "저장했습니다.";
      } catch(e) {window.alert(/[가-힣]/.test(e.message)?e.message:explain(e));}
      finally {
        savingNotifications = false;
        if (controls.isConnected) submit.disabled=false;
      }
    }
    controls.oninput=()=>{if (!notifications) el("schedule-feedback").textContent="";};
    if (notifications) {
      controls.addEventListener("change", () => { void persistOptions(); });
    }
    controls.onsubmit=async e=>{
      e.preventDefault();
      await persistOptions();
    };
    body.append(controls);
    if (section==="preferences") bindScheduleDropdowns();
  }
  async function historyList(token) {
    const head=node("div","skill-panel-head settings-head");
    const purge=button("",async()=>{
      if (!confirm("모든 세션의 실행 기록을 영구 삭제할까요? 복구할 수 없습니다. 예약과 대화 메시지는 유지됩니다.")) return;
      await api(base+"/runs","DELETE");
      await load();
    });
    window.actionIcon(purge, "remove", "실행 기록 전체 삭제");
    purge.id="schedule-purge";
    head.append(node("strong","","전체 실행 기록"),purge);
    const list=node("div");
    const choice=node("select");
    choice.id = "schedule-history-filter";
    choice.setAttribute("aria-label","실행 기록 필터");
    for(const [k,v] of Object.entries({all:"전체",scheduled:"예약",proactive:"자율 발화",failed:"실패 및 재시도"}))
      choice.add(new Option(v,k));
    choice.value=category;
    choice.onchange=()=>{category=choice.value;void load();};
    let before="";
    const more=button("더 보기",fetchPage);
    async function fetchPage(){
      const rows=(await api(base+"/runs?category="+category+before)).data;
      if(token!==sequence)return;
      for(const row of rows){
        const entry=node("details","schedule-card");
        entry.append(node("summary","", (labels[row.status]||row.status)+" · "+row.title),
          node("small","",clock.format(new Date(row.created*1000))+" · "+sessionName(row.session_id)),
          node("p","",row.detail || "상세 내용 없음"));
        if(row.occurrence) occurrence(entry,row.occurrence);
        if(row.model || row.tokens) entry.append(node("p","muted",[row.model,row.tokens?row.tokens+" 토큰":""].filter(Boolean).join(" · ")));
        if(data.sessions.some(s=>s.session_id===row.session_id&&!s.detached))entry.append(button("대화 열기",async()=>{el("chat-settings").close();await openSession(row.session_id);}));
        list.append(entry);
      }
      if(!list.childElementCount)list.append(node("p","muted","실행 기록이 없습니다."));
      more.hidden=rows.length<100;
      before="&before="+rows.at(-1)?.id;
    }
    body.append(button("예약 실행 내역 열기",()=>resultCenter.list()),head,choice,list,more);
    bindScheduleDropdowns();
    await fetchPage();
  }
  async function load(){
    const token=++sequence;
    submit.hidden=true;
    submit.disabled=false;
    body.scrollTop=0;
    el("schedule-feedback").textContent="";
    clearScheduleBody(node("p","muted","불러오는 중…"));
    for (const b of tabs.children) {
      if (b.dataset.tab===tab) b.setAttribute("aria-current","page");
      else b.removeAttribute("aria-current");
    }
    try {
      const result=await api(base+"/overview");
      if(token!==sequence)return;
      data=result;
      body.replaceChildren();
      if(tab==="list")showList();
      else if(tab==="runs")await historyList(token);
      else options(tab);
    }catch(e){if(token===sequence)clearScheduleBody(node("p","muted",explain(e)),button("다시 시도",load));}
  }
  function syncHeader() {
    const detail = compactSettings.matches && dialog.dataset.scheduleView === "detail";
    el("chat-settings-title").textContent = detail
      ? tabs.querySelector('[data-tab="'+tab+'"]').textContent : settingsTitles.schedule;
    const label = detail ? "예약 메뉴로 돌아가기" : "설정 목록으로 돌아가기";
    el("chat-settings-back").setAttribute("aria-label",label);
  }

  // The two top-level panels share the editor, scroll area and fixed save bar.
  function notifications() {
    tab = "notifications";
    el("notifications-settings-panel").append(el("schedule-content"));
    return load();
  }

  function enter() {
    tab = "list";
    dialog.dataset.scheduleView = compactSettings.matches ? "menu" : "split";
    syncHeader();
    el("chat-settings-title").focus({preventScroll: true});
    if (!compactSettings.matches) void load();
  }

  function back(fromHistory) {
    if (dialog.dataset.scheduleView === "detail") {
      if (!fromHistory) popModalHistoryFor(["schedule-detail"]);
      dialog.dataset.scheduleView = "menu";
      syncHeader();
      tabs.querySelector('[data-tab="'+tab+'"]').focus();
      return;
    }
    if (!fromHistory) popModalHistoryFor(["chat-settings-panel"]);
    reset();
    if (compactSettings.matches) {
      setSettingsView(null);
      el("schedule-settings-nav").focus();
    } else {
      void showChatSettingsPanel(defaultSettingsPanel);
      el(defaultSettingsPanel + "-settings-nav").focus();
    }
  }

  function reset() {
    sequence++;
    delete dialog.dataset.scheduleView;
    if (tab === "notifications") {
      el("schedule-settings-panel").append(el("schedule-content"));
      tab = "list";
    }
    clearScheduleBody();
    filter = stateFilter = "";
    category = "all";
    submit.hidden=true;
    el("schedule-feedback").textContent="";
    el("chat-settings-back").setAttribute("aria-label","설정 목록으로 돌아가기");
    for (const b of tabs.children) b.removeAttribute("aria-current");
  }

  for (const b of tabs.children) b.onclick = () => {
    tab = b.dataset.tab;
    if (compactSettings.matches) {
      pushModalHistory("schedule-detail");
      dialog.dataset.scheduleView = "detail";
      syncHeader();
      el("chat-settings-back").focus();
    }
    void load();
  };
  compactSettings.addEventListener("change",()=>{
    if (!dialog.dataset.scheduleView) return;
    const wasMenu = dialog.dataset.scheduleView === "menu";
    if (compactSettings.matches) pushModalHistory("schedule-detail");
    else popModalHistoryFor(["schedule-detail"]);
    dialog.dataset.scheduleView = compactSettings.matches ? "detail" : "split";
    syncHeader();
    if (wasMenu && !body.childElementCount) void load();
  });
  el("schedule-settings-nav").onclick=()=>void showChatSettingsPanel("schedule");
  el("notifications-settings-nav").onclick=()=>void showChatSettingsPanel("notifications");
  dialog.addEventListener("close",reset);
  window.scheduleUI={edit,load,actions,card,occurrence,enter,notifications,reset,back,syncHeader};

  let polling=false, pollAfter=0;
  const cursor=new Map();
  async function poll(){
    if(polling || Date.now()<pollAfter || document.hidden || el("app").hidden || el("app").inert)return;
    polling=true;
    const sid=selected?.session_id || "", token=viewToken;
    const after=cursor.get(sid) || Date.now()/1000;
    try{
      const result=await api(base+"/messages?sid="+encodeURIComponent(sid)+"&after="+after);
      if(token!==viewToken || document.hidden || el("app").hidden || el("app").inert)return;
      resultCenter.badge(result.inbox_unread);
      let dirty=false;
      for(const id of result.unread) if(id!==sid&&!unreadSessions.has(id)){unreadSessions.add(id);dirty=true;}
      el("brand-home").classList.toggle("instant-unread",result.unread.some(id=>id!==sid && id===instantConfig?.session_id));
      if(dirty)renderSessions();
      if(!sid)return;
      if(activeTurnFor(sid)) {
        // The installation decision can arrive while an internal resume turn is running.
        result.data=result.data.filter(turn=>turn.extension);
        if(!result.data.length)return;
      }
      for(const turn of result.data) {
        if(!turn.schedule_result && !turn.tool_schedule && !turn.optimization && !turn.extension) continue;
        const old=el("messages").querySelector('[data-turn-id="'+CSS.escape(turn.turn_id)+'"]');
        if(!old) continue;
        if(turn.extension && Number(old.querySelector(".extension-card")?.dataset.revision)>=turn.extension.revision) continue;
        if(turn.optimization && old.querySelector(".optimization-card")?.dataset.updated===turn.optimization.updated) continue;
        const prior=old.querySelector(".direct-run,.schedule-result");
        if(turn.schedule_result && prior?.classList.contains("schedule-result")) continue;
        if(!turn.schedule_result && turn.tool_schedule && prior?.dataset.runState===turn.tool_schedule.state && prior.dataset.runDelivery===turn.tool_schedule.delivery) continue;
        const fragment=document.createDocumentFragment();
        renderHistoryPage([turn],sid,fragment);
        old.replaceWith(fragment);
      }
      const fresh=result.data.filter(t=>!el("messages").querySelector('[data-turn-id="'+CSS.escape(t.turn_id)+'"]'));
      if(fresh.length){
        const pane=el("history");
        const nearEnd=pane.scrollHeight-pane.scrollTop-pane.clientHeight<120;
        const fragment=document.createDocumentFragment();
        renderHistoryPage(fresh,sid,fragment);
        el("messages").append(fragment);
        if(nearEnd)scrollToEnd();
        recordSessionMessage(sid, fresh.at(-1).completed_at);
      }
      if(result.data.length)await api(base+"/seen","POST",result.data.map(t=>t.turn_id));
      if(!activeTurnFor(sid))cursor.set(sid,result.data.at(-1)?.ready || after);
    }catch(error){
      if(error.retryAfter) pollAfter=Date.now()+error.retryAfter*1000;
    }
    finally{polling=false;}
  }
  setInterval(poll,5000);
  document.addEventListener("visibilitychange",poll);
})();
