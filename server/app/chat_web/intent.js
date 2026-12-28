"use strict";

// Keep the original articles and their live previews. Only their presentation changes.
const intentTimeline = (() => {
  const preference = "marui-chat-style";
  const faces = {
    chat:"M3 4h18v13H9l-6 4Z", calendar:"M3 5h18v16H3zM7 3v4m10-4v4M3 10h18M7 15h3",
    home:"M2 11 12 2l10 9M5 9v12h14V9M10 21v-7h4v7", money:"M4 20h16M5 16v-5m7 5V4m7 12V8",
    document:"M5 2h10l4 4v16H5zM9 11h6m-6 5h6", code:"M7 6l-6 6 6 6M17 6l6 6-6 6M14 3l-4 18",
    search:"M17 10a7 7 0 1 0-14 0 7 7 0 0 0 14 0M15 15l6 6",
    travel:"M12 22S4 14 4 9a8 8 0 0 1 16 0c0 5-8 13-8 13ZM15 9a3 3 0 1 0-6 0 3 3 0 1 0 6 0",
    weather:"M17 12a5 5 0 1 0-10 0 5 5 0 1 0 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1"
  };
  let mode = "original";
  const roots = new Map();
  try { if (localStorage.getItem(preference) === "intent") mode = "intent"; } catch {}
  const enabled = session => mode === "intent" && !isServiceChannel(session) && !session?.shared;
  function button(css, label, fn) {
    const b = node("button", css, label);
    b.type = "button";
    b.addEventListener("click", fn);
    return b;
  }
  // Drafts live only for this pane's lifetime. Never put unsent text in turn history.
  const drafts = new Map();
  function replyField(e) {
    const host = node("div","intent-reply");
    const field = node("textarea","intent-field");
    field.rows = 1;
    field.maxLength = 32000;
    field.autocomplete = "off";
    field.enterKeyHint = "send";
    field.placeholder = "이어서 질문하세요…";
    field.setAttribute("aria-label", title(e)+"에 이어서 질문");
    const key = e.sid + ":" + e.id;
    field.value = drafts.get(key) || "";
    const send = button("send-btn", "", submit);
    send.setAttribute("aria-label","후속 질문 보내기");
    send.append(svgIcon(["M12 20V4M5 11l7-7 7 7"],19));
    const thumb = node("span","intent-scroll-thumb");
    thumb.setAttribute("aria-hidden","true");
    thumb.hidden = true;
    function syncThumb() {
      const height = field.clientHeight, range = field.scrollHeight - height;
      thumb.hidden = !height || range <= 1;
      if (thumb.hidden) return;
      const track = height - 8;
      const size = Math.max(16, track * height / field.scrollHeight);
      const fraction = Math.min(1, Math.max(0, field.scrollTop / range));
      thumb.style.height = size+"px";
      thumb.style.transform = "translateY("+(4+(track-size)*fraction)+"px)";
    }
    const observer = new ResizeObserver(syncThumb);
    field.addEventListener("scroll",syncThumb);
    // Preserve focus until click. Cancelling pointerdown also suppresses taps in WebKit.
    send.addEventListener("mousedown", event => event.preventDefault());
    function resize() {
      send.disabled = !field.value.trim();
      if (!host.matches(":focus-within")) {
        field.style.removeProperty("height");
        field.scrollTop = 0;
        return;
      }
      if (field.clientWidth) {
        field.style.height = "auto";
        field.style.height = field.scrollHeight+"px";
        syncThumb();
      }
    }
    function submit() {
      const message = field.value.trim();
      if (sending || !message || !enabled(selected) || selected?.session_id !== e.sid) return;
      const before = field.value;
      field.blur();
      send.blur();
      void run(async () => {
        send.disabled = true;
        try {
          const sent = await sendMessage(message,{topicParent:e.id});
          if (sent && drafts.get(key) === before) {
            drafts.delete(key);
            const current = roots.get(e.id)?.ask.querySelector("textarea");
            if (current && current.value === before) {
              current.value = "";
              current.dispatchEvent(new Event("input"));
            }
          }
        } finally { resize(); }
      });
    }
    field.addEventListener("input", () => {
      if (field.value) drafts.set(key,field.value);
      else drafts.delete(key);
      resize();
    });
    field.addEventListener("keydown", ev => {
      if (ev.key !== "Enter" || ev.isComposing || ev.keyCode === 229 || ev.shiftKey ||
          ev.altKey || ev.ctrlKey || ev.metaKey) return;
      ev.preventDefault();
      if (!ev.repeat) submit();
    });
    field.addEventListener("focus", () => {
      closeSheet();
      observer.observe(field);
      arm();
      resize();
      requestAnimationFrame(()=> keepFieldVisible(field));
    });
    host.addEventListener("focusout", event => {
      if (host.contains(event.relatedTarget)) return;
      observer.disconnect();
      resize();
      releaseSoon();
    });
    host.append(field,send,thumb);
    e.resize = resize;
    requestAnimationFrame(resize);
    return host;
  }

  let phase = "closed", initialized = false, motion, wasKeyboard = false;
  const tag = "intent-input";
  const activeField = () => document.activeElement?.matches("#prompt,.intent-field") ? document.activeElement : null;
  const hasDraft = () => Boolean(el("prompt").value.trim() || attachments.length);
  function arm() {
    if (modalHistoryStack.at(-1)!==tag && !panes.skipping) pushModalHistory(tag);
  }
  function releaseSoon() {
    setTimeout(()=>{
      if (phase==="closed" && !activeField() && modalHistoryStack.at(-1)===tag)
        popModalHistoryFor([tag]);
    },80);
  }
  function sync() {
    if (!initialized) return;
    const on = enabled(selected);
    const area = el("composer-area");
    const changed = area.classList.contains("thread-mode") !== on;
    area.classList.toggle("thread-mode",on);
    el("history").classList.toggle("topic-scroll",on);
    if (changed && !on) {
      phase="closed";
      motion?.cancel();
      setPromptCollapsed(false);
      releaseSoon();
    }
    const closed = phase==="closed";
    el("topic-sheet").inert = on && closed;
    el("topic-sheet").dataset.phase = phase;
    el("topic-pen").hidden = !on || !closed;
    el("topic-pen").classList.toggle("has-draft",hasDraft());
    el("topic-pen").setAttribute("aria-label",hasDraft()?"새 주제 초안 열기":"새 주제 작성");
    el("topic-stop").hidden = !on || !closed || !activeTurnFor()?.cancellable;
    el("topic-close").hidden = !on || closed;
    if (on && !closed && isPromptCollapsed() !== (phase==="compact"))
      setPromptCollapsed(phase==="compact");
  }
  function openSheet(expanded,focus=false) {
    if (!enabled(selected)) return;
    const start=phase==="closed";
    phase=expanded?"expanded":"compact";
    sync();
    arm();
    const sheet=el("topic-sheet");
    if (start && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      motion?.cancel();
      motion=sheet.animate([{transform:"scale(.025,.18)",opacity:0},
        {offset:.65,transform:"scale(1.011,1.026)",opacity:1},
        {offset:.83,transform:"scale(.994,.99)"},{transform:"scale(1)",opacity:1}],
        {duration:420,easing:"cubic-bezier(.2,.72,.4,1)"});
    }
    if (focus) el("prompt").focus({preventScroll:true});
  }
  function closeSheet(animate=true) {
    if (phase==="closed") return;
    const sheet=el("topic-sheet");
    if (document.activeElement===el("prompt")) el("prompt").blur();
    closePicker();
    hideCommands();
    phase="closed";
    motion?.cancel();
    sync();
    if (animate && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      motion=sheet.animate([{visibility:"visible",transform:"scale(1)",opacity:1},
        {offset:.2,visibility:"visible",transform:"scale(1.009,1.02)",opacity:1},
        {visibility:"visible",transform:"scale(.025,.18)",opacity:0}],
        {duration:310,easing:"cubic-bezier(.6,.05,.8,.35)"});
    }
    releaseSoon();
  }
  function back() {
    if (!enabled(selected)) return false;
    const field=activeField();
    if (field) {
      field.blur();
      if (field===el("prompt") && !hasDraft()) openSheet(false);
    } else if (phase==="expanded" && !hasDraft()) openSheet(false);
    else if (phase!=="closed") closeSheet();
    else return false;
    if (phase!=="closed") arm();
    return true;
  }
  function keepFieldVisible(field) {
    if (field!==document.activeElement || !field.matches(".intent-field")) return;
    const h=el("history");
    const delta=field.getBoundingClientRect().bottom-h.getBoundingClientRect().bottom+80;
    if (delta>0) h.scrollTop+=delta;
  }
  function initDock() {
    initialized=true;
    const pen=el("topic-pen");
    pen.append(svgIcon(["M14 5l5 5M4 20l5-1L21 7q1.5-1.5 0-3l-1-1q-1.5-1.5-3 0ZM12 20h9"],24));
    pen.addEventListener("click",()=>openSheet(hasDraft()));
    el("topic-close").append(svgIcon(["M5 9l7 7 7-7"],18));
    el("topic-close").addEventListener("pointerdown",ev=>ev.preventDefault());
    el("topic-close").addEventListener("click",back);
    el("topic-stop").addEventListener("click",()=>el("stop").click());
    el("prompt").addEventListener("blur",()=>{
      setTimeout(()=>{
        if (phase==="expanded" && !hasDraft() && !el("topic-sheet").contains(document.activeElement)
            && !document.querySelector("dialog[open]:not(.preview-viewer)")) openSheet(false);
      },100);
    });
    window.visualViewport?.addEventListener("resize",()=>{
      const visible=innerHeight-visualViewport.height>120 && visualViewport.scale===1;
      if (enabled(selected)) {
        const field=activeField();
        if (field && wasKeyboard && !visible) back();
        if (field && visible) keepFieldVisible(field);
      }
      wasKeyboard=visible;
    });
    sync();
  }
  function title(e) {
    const text = e.input.trim().replace(/\s+/g, " ");
    return e.chip?.title || (text.length > 60 ? text.slice(0,60) + "…" : text) || "첨부 파일";
  }
  function move(container, item, before = null) {
    if (container.moveBefore && item.isConnected && container.isConnected) container.moveBefore(item, before);
    else container.insertBefore(item, before);
  }
  function enter() {
    if (!enabled(selected)) return;
    if (selected?.session_id) {
      closeSheet(false);
      return;
    }
    const start = () => {
      if (!selected?.session_id && enabled(selected) && phase==="closed") openSheet(false);
    };
    if (el("chat-settings").open) el("chat-settings").addEventListener("close",start,{once:true});
    else start();
  }

  function ordered(history) {
    if (!enabled(selected)) return history;
    const slots = new Map();
    for (const turn of history) {
      const first = turn.intent_attempts?.[0]?.turn_id;
      slots.set(first || turn.turn_id || turn,turn);
    }
    return [...slots.values()];
  }

  function replaceSlot(id) {
    const e = roots.get(id);
    if (!e) return null;
    const slot = document.createComment("retry");
    e.group.before(slot);
    e.group.remove();
    e.anchor.remove();
    roots.delete(id);
    updateIssues(e.parent);
    return slot;
  }

  function updateIssues(id) {
    const parent = roots.get(id);
    if (!parent) return;
    const count = [...roots.values()].filter(e => e.parent===id && e.problem && !e.group.hidden).length;
    parent.issue.hidden = !count || !parent.folded;
    parent.issue.textContent = count ? " · ! "+count : "";
    parent.issue.title = "중단·실패한 후속 질문 "+count+"건";
  }

  const reasons = {cancelled:"응답 중단",failed:"응답 실패",timed_out:"응답 시간 초과",unknown:"결과 확인 필요"};
  function dismiss(e) {
    if (!e.group?.isConnected || e.group.hidden) return;
    e.group.hidden = true;
    updateIssues(e.parent);
    const key = "marui-dismissed:"+e.id;
    try { localStorage.setItem(key,"1"); } catch {}
    const undo = button("intent-undo","이 기기에서 삭제됨 · 실행 취소",()=>{
      try { localStorage.removeItem(key); } catch {}
      if (e.group) e.group.hidden=false;
      updateIssues(e.parent);
      undo.remove();
    });
    el("composer-area").append(undo);
    setTimeout(()=>undo.remove(),5000);
  }
  function recovery(e) {
    if (!e.problem || (e.recovery && e.group.contains(e.recovery))) return;
    const turn=e.turn;
    const bar=e.recovery=node("div","intent-recovery "+turn.status);
    const label=node("span","",reasons[turn.status]);
    label.setAttribute("role","status");
    bar.append(label,button("","재시도",()=>{
      if (sending || isCurrentBusy()) return showFeedback("진행 중인 응답이 끝난 뒤 재시도하세요.");
      if (confirm("이미 실행된 작업이 있는지 확인하세요. 원래 요청을 다시 보낼까요?"))
        void retryFailedTurn(turn,e.source,e.user,e.assistant);
    }));
    if (e.parent) bar.append(button("","수정",()=>{
      const field = roots.get(e.parent)?.ask.querySelector("textarea");
      if (!field) return showFeedback("이전 질문을 먼저 불러오세요.");
      if (field.value && field.value!==e.input && !confirm("작성 중인 초안을 바꿀까요?")) return;
      field.value=e.input;
      field.dispatchEvent(new Event("input"));
      field.focus();
    }));
    const del=button("intent-delete","삭제",()=>dismiss(e));
    del.setAttribute("aria-label","이 기기에서 삭제");
    bar.append(del);
    e.pin.querySelector(".intent-card").append(bar);
    let start;
    e.pin.addEventListener("touchstart",ev=>{start=ev.touches.length===1?ev.touches[0]:null;},{passive:true});
    e.pin.addEventListener("touchend",ev=>{
      const t=ev.changedTouches[0];
      if (start && start.clientX-t.clientX>65 && Math.abs(t.clientY-start.clientY)<32) dismiss(e);
      start=null;
    },{passive:true});
    try { e.group.hidden = localStorage.getItem("marui-dismissed:"+e.id)==="1"; } catch {}
    updateIssues(e.parent);
  }
  function paint(e) {
    const label = title(e);
    e.label.textContent = label;
    e.edit.hidden = !!e.parent;
    e.ask.querySelector("textarea").setAttribute("aria-label",label+"에 이어서 질문");
    recovery(e);
    updateIssues(e.id);
    if (e.turn?.intent_attempts?.length && !e.answer.querySelector(":scope > .attempt-log")) {
      const log=node("details","attempt-log");
      log.append(node("summary","","재시도 내역 "+e.turn.intent_attempts.length+"건"));
      for (const a of e.turn.intent_attempts)
        log.append(node("div","",(reasons[a.status]||a.status)+" · "+new Date(a.created_at*1000).toLocaleString("ko-KR")));
      e.answer.prepend(log);
    }
    e.path.setAttribute("d", faces[e.chip?.icon] || faces.chat);
    e.tags.replaceChildren(...(e.chip?.keywords || []).slice(0,2).map(w => node("span","",w)));
    e.mark.replaceChildren(svgIcon([e.folded ? "M5 12h14M12 5v14" : "M5 12h14"],18));
    e.arrow.setAttribute("d", e.open ? "M5 15l7-7 7 7" : "M5 9l7 7 7-7");
    e.raw.setAttribute("aria-expanded", String(e.open));
    e.raw.setAttribute("aria-label", label + (e.open ? " 원문 접기" : " 원문 펼치기"));
    e.original.hidden = !e.open && !e.group.classList.contains("intent-follow");
    e.answer.hidden = e.folded && !e.group.classList.contains("intent-follow");
    e.group.classList.toggle("is-folded", e.folded);
    e.toggle.setAttribute("aria-expanded",String(!e.folded));
    e.toggle.title = e.folded ? "AI 답변 펼치기" : "AI 답변 접기";
    e.toggle.setAttribute("aria-label",e.toggle.title + " · " + e.toggle.textContent);
    e.ask.hidden = !e.done || !!e.parent;
    if (!e.ask.hidden && !e.folded) requestAnimationFrame(e.resize);
  }
  function toggle(e, key) {
    const history = el("history");
    const y = e.pin.getBoundingClientRect().top;
    const stuck = e.group.getBoundingClientRect().top < y - 1;
    e[key] = !e[key];
    paint(e);
    try { localStorage.setItem("marui-fold:"+e.id, JSON.stringify([e.open,e.folded])); } catch {}
    if (stuck && (key === "folded" || e.pin.getBoundingClientRect().top < y - 1))
      history.scrollTop += e.group.getBoundingClientRect().top - y;
  }
  function editChip(e) {
    const dialog = el("intent-editor"), form = el("intent-edit-form");
    const heading = el("intent-edit-title"), first = el("intent-edit-first"), second = el("intent-edit-second");
    const cancel = el("intent-edit-cancel"), save = el("intent-edit-save"), error = el("intent-edit-error");
    heading.value = [...title(e)].slice(0,40).join("");
    first.value = e.chip?.keywords?.[0] || "";
    second.value = e.chip?.keywords?.[1] || "";
    error.hidden = true;
    const fields = [heading, first, second];
    const original = fields.map(field => field.value);
    const preview = el("intent-preview"), sample = node("div"), caption = node("b"), tags = node("small");
    sample.append(caption,tags);
    preview.replaceChildren(e.path.parentNode.cloneNode(true), sample, node("time","",e.toggle.textContent));
    function refresh() {
      error.hidden = true;
      caption.textContent = heading.value.trim() || "제목";
      tags.textContent = [first, second].map(f=>f.value.trim()).filter(Boolean).map(w=>"#"+w).join("  ");
      fields.forEach((field,i)=>{
        const count = [...field.value].length, max = i ? 16 : 40;
        const counter = el(["intent-title-count","intent-first-count","intent-second-count"][i]);
        counter.textContent = count + " / " + max;
        counter.classList.toggle("over-limit",count>max);
      });
    }
    form.oninput = refresh;
    el("intent-restore").onclick = () => {
      fields.forEach((field,i)=>field.value=original[i]);
      refresh();
    };
    el("intent-clear").onclick = () => { heading.value=""; refresh(); heading.focus(); };
    el("intent-close").onclick = () => dialog.close();
    refresh();
    function invalid(field, message) {
      error.textContent = message;
      error.hidden = false;
      field.focus();
    }
    cancel.onclick = () => dialog.close();
    dialog.oncancel = event => { if (save.disabled) event.preventDefault(); };
    dialog.onclose = () => {
      form.onsubmit = cancel.onclick = dialog.oncancel = dialog.onclose = null;
      form.oninput = el("intent-restore").onclick = el("intent-close").onclick = el("intent-clear").onclick = null;
      preview.replaceChildren();
      form.reset();
      popModalHistoryFor([dialog.id]);
    };
    form.onsubmit = async event => {
      event.preventDefault();
      if (save.disabled) return;
      const name = heading.value.trim();
      if (!name || [...name].length > 40) return invalid(heading,"제목을 1~40자로 입력하세요.");
      const keywords = [];
      for (const field of [first, second]) {
        const word = field.value.trim();
        if (!word) continue;
        if ([...word].length > 16) return invalid(field,"키워드는 각각 16자까지 입력할 수 있습니다.");
        if (keywords.includes(word)) return invalid(field,"서로 다른 키워드를 입력하세요.");
        keywords.push(word);
      }
      error.hidden = true;
      for (const field of form.elements) field.disabled = true;
      try {
        const data = await api(sessionsAPI+"/"+e.sid+"/turns/"+e.id+"/intent-chip", "PUT", {title:name, keywords});
        const current = roots.get(e.id);
        if (current?.sid === e.sid) {
          current.chip = current.turn.intent_chip = data.intent_chip;
          paint(current);
        }
        dialog.close();
      } catch (failure) {
        error.textContent = describe(failure);
        error.hidden = false;
      } finally {
        for (const field of form.elements) field.disabled = false;
      }
    };
    dialog.showModal();
    pushModalHistory(dialog.id);
    form.querySelector(".decision-body").scrollTop = 0;
  }

  function mount(e) {
    if (e.group || !e.user.parentNode) return;
    const anchor = e.anchor = document.createComment("turn");
    e.user.before(anchor);
    const group = e.group = node("section","intent-group");
    group.dataset.intentId = e.id;
    anchor.after(group);
    const pin = e.pin = node("div","intent-pin");
    const card = node("div","intent-card");
    const line = node("div","intent-line");
    const mark = e.mark = node("span","intent-mark");
    mark.setAttribute("aria-hidden","true");
    const raw = e.raw = button("intent-title", "", () => toggle(e,"open"));
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    e.path = document.createElementNS(svg.namespaceURI,"path");
    svg.append(e.path);
    e.label = node("b");
    const arrow = svgIcon([""]);
    arrow.classList.add("intent-arrow");
    e.arrow = arrow.firstElementChild;
    e.issue=node("span","intent-issue");
    raw.append(svg,e.label,e.issue,arrow);
    const stamp = e.user.querySelector("time")?.dateTime;
    const time = stamp ? new Intl.DateTimeFormat("ko-KR", {timeZone:"Asia/Seoul",hour:"2-digit",
      minute:"2-digit",hourCycle:"h23"}).format(new Date(stamp)) : "답변";
    e.toggle = button("intent-time",time,() => toggle(e,"folded"));
    if (stamp) e.toggle.setAttribute("data-time",stamp);
    e.tags = node("div","intent-words");
    const actions = node("div","intent-actions");
    const copy = window.actionIcon(node("button"),"copy","원문 복사");
    bindMessageCopy(copy, e.user.querySelector(".content"), "원문");
    const resend = button("", "", () => {
      const prompt = el("prompt");
      if (prompt.value && prompt.value !== e.input && !confirm("작성 중인 내용을 이 질문으로 바꿀까요?")) return;
      openSheet(true);
      prompt.value = e.input;
      prompt.dispatchEvent(new Event("input", {bubbles:true}));
      expandAndFocusPrompt();
    });
    window.actionIcon(resend, "reload", "다시 보내기");
    const edit = e.edit = window.actionIcon(button("intent-edit", "", () => editChip(e)), "edit", "편집");
    edit.setAttribute("aria-haspopup","dialog");
    actions.append(copy,resend,edit);
    const tools = node("div","intent-tools");
    tools.append(actions,e.tags);
    line.append(raw,e.toggle);
    e.original = node("div","intent-original");
    card.append(line,e.original,tools);
    pin.append(mark,card);
    e.answer = node("div","intent-answer");
    e.ask = replyField(e);
    e.children = node("div","intent-children");
    group.append(pin,e.answer);
    move(e.original,e.user);
    if (e.user._attachedMedia) move(e.original,e.user._attachedMedia);
    move(e.answer,e.assistant);
    e.answer.append(e.children,e.ask);
    roots.set(e.id,e);
    paint(e);
  }
  function regroup() {
    for (const e of roots.values()) {
      const parent = roots.get(e.parent);
      if (!parent || parent === e || !e.group) continue;
      if (!e.group.classList.contains("intent-follow")) {
        e.group.classList.add("intent-follow");
        const time = e.user.querySelector(".message-time");
        if (time?.dateTime) {
          time.title = time.textContent;
          time.textContent = e.toggle.textContent;
        }
      }
      e.original.hidden = false;
      e.answer.hidden = false;
      if (e.group.parentNode !== parent.children) move(parent.children,e.group);
      updateIssues(parent.id);
      if (e.secure && parent.folded) toggle(parent,"folded");
    }
  }
  function restore(e) {
    const time = e.user.querySelector(".message-time");
    if (time?.title && e.group.classList.contains("intent-follow")) {
      time.textContent = time.title;
      time.removeAttribute("title");
    }
    for (const item of [e.user,e.user._attachedMedia,e.assistant]) {
      if (item) move(e.anchor.parentNode,item,e.anchor);
    }
    e.anchor.remove();
    e.group.remove();
    e.group = null;
    e.recovery=null;
  }
  function bind(user, assistant, turn, input) {
    if (!user || !assistant || !turn.turn_id || !user.classList.contains("user") ||
        selected?.shared || isServiceChannel() || turn.external_request_id) return;
    let e = user._intent;
    if (!e) {
      e = user._intent = {id:turn.turn_id, sid:selected?.session_id, user,assistant,
        input:input?.content || "",open:false,folded:false};
      try {
        const flags = JSON.parse(localStorage.getItem("marui-fold:"+e.id));
        if (Array.isArray(flags)) { [e.open,e.folded] = flags; e.savedFold=true; }
      } catch {}
    }
    const startingFollow = turn.intent_parent && !e.group && ["queued","running"].includes(turn.status);
    const completedFollow = turn.intent_parent && turn.status === "completed" && e.group && !e.done;
    e.parent = turn.intent_parent || e.parent;
    if (turn.intent_chip && (!e.chip?.edited || turn.intent_chip.edited)) e.chip = turn.intent_chip;
    e.turn=turn;
    e.source=input || {content:e.input,attachments:[]};
    if (!e.problem && reasons[turn.status] && !e.parent && !e.savedFold) e.folded=true;
    e.problem=Boolean(reasons[turn.status]);
    e.done = turn.status === "completed";
    e.secure = turn.message?.attachments?.some(f => f.name === "secure-input.marui.json");
    if (e.secure) e.folded = false;
    if (!enabled(selected) || turn.schedule_result || (!e.problem && !["queued","running","completed"].includes(turn.status))) {
      if (e.group) { restore(e); roots.delete(e.id); }
      return;
    }
    if (!e.group) mount(e);
    else paint(e);
    if (e.parent) {
      const parent = roots.get(e.parent);
      if (parent && ((!e.done && !e.problem) || e.secure) && parent.folded) toggle(parent,"folded");
      regroup();
      if (parent && !parent.folded && (startingFollow || (completedFollow && followLatest))) {
        requestAnimationFrame(() => {
          if (!e.group?.isConnected || !parent.pin.isConnected) return;
          const h = el("history");
          h.scrollTop += e.group.getBoundingClientRect().top - h.getBoundingClientRect().top
            - parent.pin.offsetHeight - parseFloat(getComputedStyle(h).paddingTop);
        });
      }
    }
  }
  function reveal(element) {
    const group = element?.closest(".intent-group:not(.intent-follow)");
    const e = roots.get(group?.dataset.intentId);
    if (e?.folded) toggle(e,"folded");
  }
  function remove(id) {
    const e = roots.get(id);
    if (!e) return;
    drafts.delete(e.sid+":"+e.id);
    restore(e);
    roots.delete(id);
  }
  function clear() { roots.clear(); closeSheet(false); sync(); }
  function init() {
    const viewport = el("history");
    const size = new ResizeObserver(([entry]) => {
      viewport.style.setProperty("--intent-room", entry.contentRect.height + "px");
    });
    size.observe(viewport);
    const field = el("chat-style");
    field.value = mode;
    initDock();
    window.addEventListener("storage", event => {
      if (event.key !== preference || field.value === event.newValue) return;
      field.value = event.newValue === "intent" ? "intent" : "original";
      field.dispatchEvent(new Event("change"));
    });
    field.addEventListener("change", () => {
      mode = field.value;
      try { localStorage.setItem(preference,mode); } catch { showFeedback("이 화면에만 적용했습니다.",true); }
      const reloadFailures = el("messages").querySelector(".failed-row,.intent-recovery,.attempt-log");
      if (enabled(selected)) {
        for (const article of el("messages").querySelectorAll(".message.user")) {
          const e = article._intent;
          if (e && e.assistant.isConnected && !article.closest(".failed-row")) mount(e);
        }
        regroup();
      } else {
        for (const e of [...roots.values()].reverse()) if (e.anchor.parentNode) restore(e);
        clear();
      }
      sync();
      updateControls();
      if (reloadFailures && selected && !isCurrentBusy()) {
        void run(()=>openSession(selected.session_id));
      } else if (enabled(selected)) enter();
      if (followLatest) scrollToEnd();
    });
  }
  function prepare(payload,session,parent) {
    if (!enabled(session) && !parent) return;
    payload.show_intent = true;
    if (parent) payload.intent_parent = parent;
  }
  return {enter,ordered,replaceSlot,bind,clear,init,prepare,regroup,reveal,remove,enabled,sync,openSheet,closeSheet,back};
})();
