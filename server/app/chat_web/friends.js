(() => {
  const $ = (id) => document.getElementById(id);
  const state = {
    me: null,
    friends: [],
    incoming: [],
    outgoing: [],
    watchedSessionId: null,
    streamAbort: null,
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

  function closeFriendMenus() {
    document.querySelectorAll(".friend-row-menu").forEach((m) => m.remove());
  }

  function openFriendRowMenu(anchor, friend) {
    closeFriendMenus();
    const menu = node("div", "list-actions friend-row-menu");
    const resetBtn = node("button", "plain-button", "대화 초기화");
    resetBtn.type = "button";
    resetBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      closeFriendMenus();
      void resetSharedSession(friend);
    });
    const delBtn = node("button", "plain-button friend-action-danger", "친구 삭제");
    delBtn.type = "button";
    delBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      closeFriendMenus();
      void removeFriend(friend);
    });
    menu.append(resetBtn, delBtn);
    anchor.parentElement.append(menu);
    const onOutside = (ev) => {
      if (!menu.contains(ev.target) && ev.target !== anchor) {
        menu.remove();
        document.removeEventListener("click", onOutside, true);
      }
    };
    setTimeout(() => document.addEventListener("click", onOutside, true), 0);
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
    const activeId = window.getActiveSessionId ? window.getActiveSessionId() : state.watchedSessionId;
    list.replaceChildren(
      ...state.friends.map((f) => {
        const current = Boolean(activeId && activeId === f.shared_session_id);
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
          if (f.shared_session_id) void window.openChatSession?.(f.shared_session_id);
        });
        const more = node("button", "plain-icon session-more", "···");
        more.type = "button";
        more.setAttribute("aria-label", `${f.friend_name} 더보기`);
        more.title = "더보기";
        more.addEventListener("click", (e) => {
          e.stopPropagation();
          openFriendRowMenu(more, f);
        });
        li.append(btn, more);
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
            if (f.shared_session_id) void window.openChatSession?.(f.shared_session_id);
          });
          const resetBtn = node("button", "plain-button", "초기화");
          resetBtn.type = "button";
          resetBtn.addEventListener("click", () => void resetSharedSession(f));
          const delBtn = node("button", "plain-button friend-action-danger", "삭제");
          delBtn.type = "button";
          delBtn.addEventListener("click", () => void removeFriend(f));
          actions.append(openBtn, resetBtn, delBtn);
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
      // Ignore when not logged in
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

  async function resetSharedSession(friend) {
    if (!friend?.shared_session_id) return;
    if (!confirm(`${friend.friend_name}님과의 공유 대화 기록과 AI 문맥을 모두 초기화할까요?`)) return;
    showStatus("friends-status", "");
    try {
      await api(`/v1/friends/sessions/${encodeURIComponent(friend.shared_session_id)}/reset`, { method: "POST" });
      await refresh();
      window.reloadActiveSession?.(friend.shared_session_id, true);
    } catch (err) {
      showStatus("friends-status", err.message, true);
      alert(err.message);
    }
  }

  async function removeFriend(friend) {
    if (!confirm(`${friend.friend_name}님과의 친구 관계와 공유 대화를 삭제할까요?`)) return;
    showStatus("friends-status", "");
    try {
      await api(`/v1/friends/${encodeURIComponent(friend.friendship_id)}`, { method: "DELETE" });
      if (state.watchedSessionId === friend.shared_session_id) stopSharedWatch();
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
      showStatus("lab-status", data.shared_ai_include_context
        ? "공유 대화에서 @ai 호출 시 이전 사람 대화 맥락을 함께 전달합니다."
        : "공유 대화에서 @ai가 포함된 메시지만 AI에 전달합니다.");
    } catch (err) {
      showStatus("lab-status", err.message, true);
    }
  }

  function stopSharedWatch() {
    state.watchedSessionId = null;
    if (state.streamAbort) {
      state.streamAbort.abort();
      state.streamAbort = null;
    }
    renderDrawerFriends();
  }

  async function watchSharedSession(sessionId) {
    if (state.watchedSessionId === sessionId && state.streamAbort) {
      renderDrawerFriends();
      return;
    }
    stopSharedWatch();
    state.watchedSessionId = sessionId;
    renderDrawerFriends();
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
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += value;
        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() || "";
        for (const chunk of chunks) {
          let eventType = "message";
          for (const line of chunk.split("\n")) {
            if (line.startsWith("event:")) eventType = line.slice(6).trim();
          }
          if (eventType === "sync" || eventType === "reset") {
            window.reloadActiveSession?.(sessionId, eventType === "reset");
            void refresh();
          } else if (eventType === "closed") {
            stopSharedWatch();
            void refresh();
          }
        }
      }
    } catch (err) {
      if (err && err.name === "AbortError") return;
    }
    if (state.watchedSessionId === sessionId && state.streamAbort === controller) {
      setTimeout(() => {
        if (state.watchedSessionId === sessionId) void watchSharedSession(sessionId);
      }, 2500);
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
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bindEvents);
  } else {
    bindEvents();
  }

  window.friendsUI = {
    refresh,
    loadLabSettings,
    watchSharedSession,
    stopSharedWatch,
    leaveSharedView: stopSharedWatch,
  };
})();
