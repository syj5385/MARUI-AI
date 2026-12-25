(() => {
  const $ = (id) => document.getElementById(id);
  const state = {
    me: null,
    friends: [],
    incoming: [],
    outgoing: [],
    activeSessionId: null,
    activeRoom: null,
    messages: [],
    streamAbort: null,
    streamingTurnId: null,
    streamingText: "",
    awaitingMasterApproval: false,
    sending: false,
    labLoaded: false,
  };

  function node(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined && text !== null) el.textContent = text;
    return el;
  }

  async function api(path, options = {}) {
    const headers = { "x-chat-client": "web", ...(options.headers || {}) };
    const init = {
      method: options.method || "GET",
      credentials: "include",
      headers,
      signal: options.signal,
    };
    if (options.body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(options.body);
    }
    const res = await fetch(path, init);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = (data && data.error && data.error.message) || data.detail || "요청을 처리하지 못했습니다.";
      throw new Error(msg);
    }
    return data;
  }

  function showStatus(id, text, isError = false) {
    const box = $(id);
    if (!box) return;
    if (!text) {
      box.hidden = true;
      box.textContent = "";
      box.classList.remove("error");
      return;
    }
    box.hidden = false;
    box.textContent = text;
    box.classList.toggle("error", Boolean(isError));
  }

  function formatAge(iso) {
    if (!iso) return "";
    const ts = Date.parse(iso);
    if (!Number.isFinite(ts)) return "";
    const diff = Math.max(0, Math.floor((Date.now() - ts) / 1000));
    if (diff < 60) return "방금";
    if (diff < 3600) return `${Math.floor(diff / 60)}분 전`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}시간 전`;
    return `${Math.floor(diff / 86400)}일 전`;
  }

  function renderMarkdown(container, text) {
    if (window.markdownit) {
      try {
        if (!renderMarkdown._md) {
          renderMarkdown._md = window.markdownit({ html: false, linkify: true, breaks: true });
        }
        container.innerHTML = renderMarkdown._md.render(String(text || ""));
        return;
      } catch {
        // Fallback to plain text
      }
    }
    container.textContent = String(text || "");
  }

  function renderDrawerFriends() {
    const list = $("friend-session-list");
    const empty = $("no-friend-sessions");
    const badge = $("friend-request-badge");
    if (!list) return;
    const incomingCount = state.incoming.length;
    if (badge) {
      badge.hidden = incomingCount === 0;
      badge.textContent = String(incomingCount);
    }
    const settingsBadge = $("friends-nav-badge");
    if (settingsBadge) {
      settingsBadge.hidden = incomingCount === 0;
      settingsBadge.textContent = String(incomingCount);
    }
    if (empty) empty.hidden = state.friends.length > 0;
    list.replaceChildren(
      ...state.friends.map((f) => {
        const current = Boolean(state.activeSessionId && state.activeSessionId === f.shared_session_id);
        const li = node("li", "session-row");
        if (current) li.classList.add("is-current");
        const btn = node("button", "session-button");
        btn.type = "button";
        if (current) btn.setAttribute("aria-current", "true");
        const title = node("span", "session-title");
        title.append(node("span", "session-title-text", f.friend_name));
        const meta = node("small");
        if (current) {
          meta.append(node("span", "badge-pri session-current-badge", "열림"));
        }
        const stamp = f.last_message_at || f.accepted_at || f.created_at;
        if (stamp) {
          const age = node("time", "session-age", formatAge(stamp));
          age.dateTime = stamp;
          meta.append(age);
        }
        btn.append(title, meta);
        btn.addEventListener("click", () => {
          window.closeChatSidebar?.();
          if (f.shared_session_id) void openSharedSession(f.shared_session_id);
        });
        li.append(btn);
        return li;
      }),
    );
  }

  function renderFriendsPanel() {
    const meEl = $("friends-me-name");
    if (meEl && state.me) {
      meEl.textContent = state.me.display_name || state.me.owner_id;
    }

    const incomingList = $("friends-incoming-list");
    const incomingEmpty = $("friends-incoming-empty");
    if (incomingList) {
      if (incomingEmpty) incomingEmpty.hidden = state.incoming.length > 0;
      incomingList.replaceChildren(
        ...state.incoming.map((req) => {
          const li = node("li", "friend-row");
          li.append(node("span", "friend-row-name", req.requester_name));
          const actions = node("div", "friend-row-actions");
          const accept = node("button", "plain-button friend-action-primary", "수락");
          accept.type = "button";
          accept.addEventListener("click", () => void acceptRequest(req.friendship_id));
          const reject = node("button", "plain-button friend-action-danger", "거절");
          reject.type = "button";
          reject.addEventListener("click", () => void rejectRequest(req.friendship_id));
          actions.append(accept, reject);
          li.append(actions);
          return li;
        }),
      );
    }

    const outgoingList = $("friends-outgoing-list");
    const outgoingEmpty = $("friends-outgoing-empty");
    if (outgoingList) {
      if (outgoingEmpty) outgoingEmpty.hidden = state.outgoing.length > 0;
      outgoingList.replaceChildren(
        ...state.outgoing.map((req) => {
          const li = node("li", "friend-row");
          li.append(node("span", "friend-row-name", req.target_name));
          const cancel = node("button", "plain-button friend-action-danger", "취소");
          cancel.type = "button";
          cancel.addEventListener("click", () => void rejectRequest(req.friendship_id));
          li.append(cancel);
          return li;
        }),
      );
    }

    const friendsList = $("friends-accepted-list");
    const friendsEmpty = $("friends-accepted-empty");
    if (friendsList) {
      if (friendsEmpty) friendsEmpty.hidden = state.friends.length > 0;
      friendsList.replaceChildren(
        ...state.friends.map((f) => {
          const li = node("li", "friend-row");
          const info = node("div", "friend-row-info");
          info.append(
            node("span", "friend-row-name", f.friend_name),
            node("small", "muted", f.is_master ? "내 AI 세션 공유 (마스터)" : `${f.master_name}의 AI 세션 (게스트)`),
          );
          const actions = node("div", "friend-row-actions");
          const openBtn = node("button", "plain-button friend-action-primary", "대화");
          openBtn.type = "button";
          openBtn.addEventListener("click", () => {
            const dlg = $("chat-settings");
            if (dlg && dlg.open) dlg.close();
            if (f.shared_session_id) void openSharedSession(f.shared_session_id);
          });
          const delBtn = node("button", "plain-button friend-action-danger", "삭제");
          delBtn.type = "button";
          delBtn.addEventListener("click", () => void removeFriend(f));
          actions.append(openBtn, delBtn);
          li.append(info, actions);
          return li;
        }),
      );
    }
  }

  async function refresh() {
    try {
      const data = await api("/v1/friends");
      state.me = data.me;
      state.friends = data.friends || [];
      state.incoming = data.incoming || [];
      state.outgoing = data.outgoing || [];
      renderDrawerFriends();
      renderFriendsPanel();
    } catch {
      // Ignore when not logged in yet
    }
  }

  async function searchUsers(query) {
    const list = $("friends-search-results");
    if (!list) return;
    const q = (query || "").trim();
    if (!q) {
      list.replaceChildren();
      showStatus("friends-status", "");
      return;
    }
    showStatus("friends-status", "");
    try {
      const { items } = await api("/v1/friends/search?q=" + encodeURIComponent(q));
      if (!items || items.length === 0) {
        list.replaceChildren(node("li", "muted friend-empty", "검색 결과가 없습니다."));
        return;
      }
      list.replaceChildren(
        ...items.map((u) => {
          const li = node("li", "friend-row");
          li.append(node("span", "friend-row-name", u.display_name));
          const actions = node("div", "friend-row-actions");
          if (u.relation === "none") {
            const btn = node("button", "plain-button friend-action-primary", "친구 요청");
            btn.type = "button";
            btn.addEventListener("click", () => void sendRequest(u.owner_id, u.display_name));
            actions.append(btn);
          } else if (u.relation === "pending_sent") {
            actions.append(node("span", "muted", "요청됨"));
          } else if (u.relation === "pending_received") {
            const btn = node("button", "plain-button friend-action-primary", "수락");
            btn.type = "button";
            btn.addEventListener("click", () => void acceptRequest(u.friendship_id));
            actions.append(btn);
          } else if (u.relation === "accepted") {
            actions.append(node("span", "muted", "친구"));
          }
          li.append(actions);
          return li;
        }),
      );
    } catch (err) {
      showStatus("friends-status", err.message, true);
    }
  }

  async function sendRequest(targetOwnerId, name) {
    showStatus("friends-status", "");
    try {
      await api("/v1/friends/requests", {
        method: "POST",
        body: { target_owner_id: targetOwnerId },
      });
      showStatus("friends-status", `${name}님에게 친구 요청을 보냈습니다.`);
      await refresh();
      const input = $("friends-search-input");
      if (input && input.value.trim()) await searchUsers(input.value);
    } catch (err) {
      showStatus("friends-status", err.message, true);
    }
  }

  async function acceptRequest(friendshipId) {
    showStatus("friends-status", "");
    try {
      const accepted = await api(`/v1/friends/requests/${encodeURIComponent(friendshipId)}/accept`, { method: "POST" });
      showStatus("friends-status", `${accepted.friend_name}님과 친구가 되어 공유 대화가 생성되었습니다.`);
      await refresh();
      const input = $("friends-search-input");
      if (input && input.value.trim()) await searchUsers(input.value);
    } catch (err) {
      showStatus("friends-status", err.message, true);
    }
  }

  async function rejectRequest(friendshipId) {
    showStatus("friends-status", "");
    try {
      await api(`/v1/friends/requests/${encodeURIComponent(friendshipId)}/reject`, { method: "POST" });
      await refresh();
      const input = $("friends-search-input");
      if (input && input.value.trim()) await searchUsers(input.value);
    } catch (err) {
      showStatus("friends-status", err.message, true);
    }
  }

  async function removeFriend(friend) {
    if (!confirm(`${friend.friend_name}님과의 친구 관계와 공유 대화를 삭제할까요?`)) return;
    showStatus("friends-status", "");
    try {
      await api(`/v1/friends/${encodeURIComponent(friend.friendship_id)}`, { method: "DELETE" });
      if (state.activeSessionId === friend.shared_session_id) leaveSharedView();
      await refresh();
    } catch (err) {
      showStatus("friends-status", err.message, true);
    }
  }

  async function loadLabSettings() {
    showStatus("lab-status", "");
    try {
      const data = await api("/v1/settings/lab");
      const toggle = $("lab-shared-context-toggle");
      if (toggle) toggle.checked = Boolean(data.shared_ai_include_context);
      state.labLoaded = true;
    } catch (err) {
      showStatus("lab-status", err.message, true);
    }
  }

  async function saveLabSettings(includeContext) {
    showStatus("lab-status", "");
    try {
      const data = await api("/v1/settings/lab", {
        method: "PUT",
        body: { shared_ai_include_context: Boolean(includeContext) },
      });
      if (state.activeRoom && state.activeRoom.is_master) {
        state.activeRoom.shared_ai_include_context = Boolean(data.shared_ai_include_context);
        renderSharedHeader();
      }
      showStatus("lab-status", data.shared_ai_include_context
        ? "공유 대화에서 @ai 호출 시 이전 사람 대화 맥락을 함께 전달합니다."
        : "공유 대화에서 @ai가 포함된 메시지만 AI에 전달합니다.");
    } catch (err) {
      showStatus("lab-status", err.message, true);
    }
  }

  function closeStream() {
    if (state.streamAbort) {
      state.streamAbort.abort();
      state.streamAbort = null;
    }
  }

  function renderSharedHeader() {
    const room = state.activeRoom;
    if (!room) return;
    const roleBadge = $("shared-role-badge");
    const ctxBadge = $("shared-context-badge");
    if (roleBadge) roleBadge.textContent = room.is_master ? "내 AI 세션 (마스터)" : `${room.master.display_name} AI 세션`;
    if (ctxBadge) ctxBadge.textContent = room.shared_ai_include_context ? "맥락 포함" : "@ai 멘션만";
    const topTitle = $("topbar-session-title");
    const topBadge = $("topbar-session-badge");
    if (topTitle) topTitle.textContent = room.peer.display_name;
    if (topBadge) topBadge.textContent = "공유 대화";
  }

  function renderSharedMessages(scrollToBottom = true) {
    const container = $("shared-messages");
    if (!container) return;
    const nodes = [];
    for (const msg of state.messages) {
      if (msg.sender_type === "system") {
        nodes.push(node("div", "shared-system-msg", msg.content));
        continue;
      }
      const isSelf = msg.sender_type === "user" && Boolean(msg.is_self);
      const isAi = msg.sender_type === "ai";
      if (isAi) {
        const article = node("article", "message assistant");
        const content = node("div", "content markdown-body");
        renderMarkdown(content, msg.content);
        article.append(content);
        nodes.push(article);
        continue;
      }
      if (isSelf) {
        const article = node("article", "message user");
        const content = node("div", "content");
        content.textContent = msg.content;
        article.append(content);
        nodes.push(article);
        continue;
      }
      const group = node("div", "shared-peer-group");
      group.append(node("div", "shared-sender-name", msg.sender_name));
      const article = node("article", "message peer");
      const content = node("div", "content");
      content.textContent = msg.content;
      article.append(content);
      group.append(article);
      nodes.push(group);
    }

    if (state.streamingTurnId) {
      const article = node("article", "message assistant");
      const content = node("div", "content markdown-body");
      if (state.streamingText) {
        renderMarkdown(content, state.streamingText);
      } else if (state.awaitingMasterApproval) {
        content.textContent = state.activeRoom && state.activeRoom.is_master
          ? "도구/작업 승인이 필요합니다. 승인 후 응답이 이어집니다."
          : "마스터의 승인을 기다리는 중...";
      } else {
        content.textContent = "AI가 답변을 작성하고 있습니다...";
      }
      article.append(content);
      nodes.push(article);
    }

    container.replaceChildren(...nodes);
    if (scrollToBottom) {
      const scroller = $("shared-history");
      if (scroller) scroller.scrollTop = scroller.scrollHeight;
    }
  }

  function upsertMessage(msg) {
    if (!msg || !msg.message_id) return;
    const idx = state.messages.findIndex((m) => m.message_id === msg.message_id);
    if (idx >= 0) state.messages[idx] = msg;
    else state.messages.push(msg);
  }

  async function startSharedStream(sessionId) {
    closeStream();
    const controller = new AbortController();
    state.streamAbort = controller;
    try {
      const res = await fetch(`/v1/friends/sessions/${encodeURIComponent(sessionId)}/stream`, {
        method: "GET",
        credentials: "include",
        headers: { "x-chat-client": "web", Accept: "text/event-stream" },
        signal: controller.signal,
      });
      if (!res.ok || !res.body) return;
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      let eventType = "message";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += value;
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() || "";
        for (const chunk of chunks) {
          eventType = "message";
          const dataLines = [];
          for (const line of chunk.split("\n")) {
            if (line.startsWith("event:")) eventType = line.slice(6).trim();
            else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
          }
          if (!dataLines.length) continue;
          let payload;
          try {
            payload = JSON.parse(dataLines.join("\n"));
          } catch {
            continue;
          }
          handleStreamEvent(sessionId, eventType, payload);
        }
      }
    } catch (err) {
      if (err && err.name === "AbortError") return;
    }
    if (state.activeSessionId === sessionId && state.streamAbort === controller) {
      setTimeout(() => {
        if (state.activeSessionId === sessionId) void startSharedStream(sessionId);
      }, 2000);
    }
  }

  function handleStreamEvent(sessionId, eventType, payload) {
    if (state.activeSessionId !== sessionId) return;
    if (eventType === "message" && payload.message) {
      upsertMessage(payload.message);
      if (payload.message.sender_type === "ai" && payload.turn_id === state.streamingTurnId) {
        state.streamingTurnId = null;
        state.streamingText = "";
        state.awaitingMasterApproval = false;
      }
      renderSharedMessages(true);
      void refresh();
    } else if (eventType === "ai_delta" && payload.text) {
      state.streamingTurnId = payload.turn_id || state.streamingTurnId;
      state.streamingText += payload.text;
      renderSharedMessages(true);
    } else if (eventType === "ai_status") {
      state.streamingTurnId = payload.turn_id || state.streamingTurnId;
      state.awaitingMasterApproval = payload.status === "awaiting_master_approval";
      renderSharedMessages(true);
    } else if (eventType === "ai_approval") {
      state.streamingTurnId = payload.turn_id || state.streamingTurnId;
      state.awaitingMasterApproval = true;
      renderSharedMessages(true);
    } else if (eventType === "ai_done") {
      state.streamingTurnId = null;
      state.streamingText = "";
      state.awaitingMasterApproval = false;
      renderSharedMessages(true);
    } else if (eventType === "reset") {
      state.messages = payload.message ? [payload.message] : [];
      state.streamingTurnId = null;
      state.streamingText = "";
      state.awaitingMasterApproval = false;
      renderSharedMessages(true);
      void refresh();
    } else if (eventType === "closed") {
      leaveSharedView();
      void refresh();
    }
  }

  async function openSharedSession(sessionId) {
    const view = $("shared-chat-view");
    const history = $("history");
    const composer = $("composer-area");
    if (!view) return;
    window.closeChatSidebar?.();
    showStatus("shared-status", "");
    try {
      const room = await api(`/v1/friends/sessions/${encodeURIComponent(sessionId)}`);
      state.activeSessionId = sessionId;
      state.activeRoom = room;
      state.messages = room.messages || [];
      state.streamingTurnId = room.active_turn_id || null;
      state.streamingText = "";
      state.awaitingMasterApproval = Boolean(room.awaiting_master_approval);
      if (history) history.hidden = true;
      if (composer) composer.hidden = true;
      view.hidden = false;
      renderDrawerFriends();
      renderSharedHeader();
      renderSharedMessages(true);
      void startSharedStream(sessionId);
      $("shared-prompt")?.focus();
    } catch (err) {
      showStatus("shared-status", err.message, true);
    }
  }

  function leaveSharedView() {
    closeStream();
    state.activeSessionId = null;
    state.activeRoom = null;
    state.messages = [];
    state.streamingTurnId = null;
    state.streamingText = "";
    state.awaitingMasterApproval = false;
    const view = $("shared-chat-view");
    const history = $("history");
    const composer = $("composer-area");
    if (view) view.hidden = true;
    if (history) history.hidden = false;
    if (composer) composer.hidden = false;
    renderDrawerFriends();
  }

  async function sendSharedMessage() {
    if (state.sending || !state.activeSessionId) return;
    const input = $("shared-prompt");
    if (!input) return;
    const content = input.value.trim();
    if (!content) return;
    state.sending = true;
    showStatus("shared-status", "");
    try {
      const res = await api(`/v1/friends/sessions/${encodeURIComponent(state.activeSessionId)}/messages`, {
        method: "POST",
        body: { content },
      });
      input.value = "";
      if (res.message) upsertMessage(res.message);
      if (res.ai_turn_id) {
        state.streamingTurnId = res.ai_turn_id;
        state.streamingText = "";
        state.awaitingMasterApproval = false;
      }
      if (res.ai_notice) showStatus("shared-status", res.ai_notice, true);
      renderSharedMessages(true);
      void refresh();
    } catch (err) {
      showStatus("shared-status", err.message, true);
    } finally {
      state.sending = false;
      input.focus();
    }
  }

  async function resetSharedSession() {
    if (!state.activeSessionId) return;
    if (!confirm("공유 대화 기록과 AI 세션 문맥을 모두 초기화할까요?")) return;
    showStatus("shared-status", "");
    try {
      const res = await api(`/v1/friends/sessions/${encodeURIComponent(state.activeSessionId)}/reset`, {
        method: "POST",
      });
      state.messages = res.message ? [res.message] : [];
      state.streamingTurnId = null;
      state.streamingText = "";
      state.awaitingMasterApproval = false;
      renderSharedMessages(true);
      void refresh();
    } catch (err) {
      showStatus("shared-status", err.message, true);
    }
  }

  function bindEvents() {
    const searchForm = $("friends-search-form");
    if (searchForm) {
      searchForm.addEventListener("submit", (e) => {
        e.preventDefault();
        void searchUsers($("friends-search-input")?.value || "");
      });
    }
    const labToggle = $("lab-shared-context-toggle");
    if (labToggle) {
      labToggle.addEventListener("change", () => {
        void saveLabSettings(labToggle.checked);
      });
    }
    const sendBtn = $("shared-send");
    if (sendBtn) sendBtn.addEventListener("click", () => void sendSharedMessage());
    const prompt = $("shared-prompt");
    if (prompt) {
      prompt.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          void sendSharedMessage();
        }
      });
    }
    const mentionBtn = $("shared-mention-ai");
    if (mentionBtn && prompt) {
      mentionBtn.addEventListener("click", () => {
        const cur = prompt.value;
        if (!/(?:^|\s)@ai(?:\s|$)/i.test(cur)) {
          prompt.value = cur ? `@ai ${cur}` : "@ai ";
        }
        prompt.focus();
      });
    }
    const resetBtn = $("shared-reset-btn");
    if (resetBtn) resetBtn.addEventListener("click", () => void resetSharedSession());
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bindEvents);
  } else {
    bindEvents();
  }

  window.friendsUI = {
    refresh,
    loadLabSettings,
    openSharedSession,
    leaveSharedView,
    isActive: () => Boolean(state.activeSessionId),
  };
})();
