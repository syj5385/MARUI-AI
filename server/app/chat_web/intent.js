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
  let mode = "original", target = null;
  const roots = new Map();
  try { if (localStorage.getItem(preference) === "intent") mode = "intent"; } catch {}
  const enabled = session => mode === "intent" && !isServiceChannel(session) && !session?.shared;
  function button(css, label, fn) {
    const b = node("button", css, label);
    b.type = "button";
    b.addEventListener("click", fn);
    return b;
  }
  function reply(entry) {
    target = entry;
    const bar = el("intent-context");
    bar.hidden = !entry;
    bar.replaceChildren();
    if (entry) {
      bar.append(node("span", "", "↳ " + title(entry)), button("", "취소", () => reply(null)));
      expandAndFocusPrompt();
    }
  }
  function title(e) {
    const text = e.input.trim().replace(/\s+/g, " ");
    return e.chip?.title || (text.length > 60 ? text.slice(0,60) + "…" : text) || "첨부 파일";
  }
  function move(container, item, before = null) {
    if (container.moveBefore && item.isConnected && container.isConnected) container.moveBefore(item, before);
    else container.insertBefore(item, before);
  }
  function paint(e) {
    const label = title(e);
    e.label.textContent = label;
    e.path.setAttribute("d", faces[e.chip?.icon] || faces.chat);
    e.tags.replaceChildren(...(e.chip?.keywords || []).slice(0,5).map(w => node("span","",w)));
    e.raw.setAttribute("aria-expanded", String(e.open));
    e.raw.setAttribute("aria-label", label + (e.open ? " 원문 접기" : " 원문 펼치기"));
    e.original.hidden = !e.open && !e.group.classList.contains("intent-follow");
    e.answer.hidden = e.folded && !e.group.classList.contains("intent-follow");
    e.group.classList.toggle("is-folded", e.folded);
    e.toggle.setAttribute("aria-expanded",String(!e.folded));
    e.toggle.title = e.folded ? "AI 답변 펼치기" : "AI 답변 접기";
    e.toggle.setAttribute("aria-label",e.toggle.title + " · " + e.toggle.textContent);
    e.ask.hidden = !e.done || !!e.parent;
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
    const mark = node("span","intent-mark");
    mark.setAttribute("aria-hidden","true");
    const raw = e.raw = button("intent-title", "", () => toggle(e,"open"));
    const svg = document.createElementNS("http://www.w3.org/2000/svg","svg");
    svg.setAttribute("viewBox","0 0 24 24");
    svg.setAttribute("aria-hidden","true");
    e.path = document.createElementNS(svg.namespaceURI,"path");
    svg.append(e.path);
    e.label = node("b");
    raw.append(svg,e.label);
    const stamp = e.user.querySelector("time")?.dateTime;
    const time = stamp ? new Intl.DateTimeFormat("ko-KR", {timeZone:"Asia/Seoul",hour:"2-digit",
      minute:"2-digit",hourCycle:"h23"}).format(new Date(stamp)) : "답변";
    e.toggle = button("intent-time",time,() => toggle(e,"folded"));
    if (stamp) e.toggle.setAttribute("data-time",stamp);
    e.tags = node("div","intent-words");
    line.append(raw,e.toggle,e.tags);
    e.original = node("div","intent-original");
    card.append(line,e.original);
    pin.append(mark,card);
    e.answer = node("div","intent-answer");
    e.ask = button("intent-ask","↳ 이어서 묻기",() => reply(e));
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
      if (!parent || parent === e || e.group.parentNode === parent.children) continue;
      e.group.classList.add("intent-follow");
      e.original.hidden = false;
      e.answer.hidden = false;
      move(parent.children,e.group);
      if (e.secure && parent.folded) toggle(parent,"folded");
    }
  }
  function restore(e) {
    for (const item of [e.user,e.user._attachedMedia,e.assistant]) {
      if (item) move(e.anchor.parentNode,item,e.anchor);
    }
    e.anchor.remove();
    e.group.remove();
    e.group = null;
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
        if (Array.isArray(flags)) [e.open,e.folded] = flags;
      } catch {}
    }
    const completedFollow = turn.intent_parent && turn.status === "completed" && e.group && !e.done;
    e.parent = turn.intent_parent || e.parent;
    e.chip = turn.intent_chip || e.chip;
    e.done = turn.status === "completed";
    e.secure = turn.message?.attachments?.some(f => f.name === "secure-input.marui.json");
    if (e.secure) e.folded = false;
    if (!enabled(selected) || !["queued","running","completed"].includes(turn.status)) {
      if (e.group) { restore(e); roots.delete(e.id); }
      return;
    }
    if (!e.group) mount(e);
    else paint(e);
    if (e.parent) {
      const parent = roots.get(e.parent);
      if (parent && (!e.done || e.secure) && parent.folded) toggle(parent,"folded");
      regroup();
      if (completedFollow && parent && !parent.folded && followLatest) {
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
    if (target === e) reply(null);
    restore(e);
    roots.delete(id);
  }
  function clear() { roots.clear(); reply(null); }
  function init() {
    const field = el("chat-style");
    field.value = mode;
    window.addEventListener("storage", event => {
      if (event.key !== preference || field.value === event.newValue) return;
      field.value = event.newValue === "intent" ? "intent" : "original";
      field.dispatchEvent(new Event("change"));
    });
    field.addEventListener("change", () => {
      mode = field.value;
      try { localStorage.setItem(preference,mode); } catch { showFeedback("이 화면에만 적용했습니다.",true); }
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
      if (followLatest) scrollToEnd();
    });
  }
  function prepare(payload,session) {
    if (!enabled(session)) return;
    payload.show_intent = true;
    if (target?.sid === session.session_id && !payload.reply_to_clarification)
      payload.intent_parent = target.id;
  }
  return {bind,clear,init,prepare,regroup,reveal,remove,resetReply:()=>reply(null)};
})();
