"use strict";

// LAN HTTP lacks randomUUID, but getRandomValues remains available.
function newRequestId() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return Array.from(bytes, (b, i) =>
    ([4, 6, 8, 10].includes(i) ? "-" : "") + b.toString(16).padStart(2, "0")).join("");
}

const el = (id) => document.getElementById(id);
const sessionsAPI = "/v1/sessions";
const names = { codex: "Codex", antigravity: "Antigravity" };
const statuses = { active: "활성", idle: "대기", closed: "닫힘", expired: "만료", unavailable: "사용 불가" };
const levels = { none: "없음", minimal: "최소", low: "낮음", medium: "보통", high: "높음", xhigh: "매우 높음", max: "최대" };
const effortNames = { none: "None", minimal: "Minimal", low: "Low", medium: "Medium", high: "High", xhigh: "Extra High", max: "Max", ultra: "Ultra" };
const errors = {
  clarification_outdated: "이미 이어진 대화입니다. 최신 메시지를 확인해 주세요.",
  invalid_api_key: "Gateway 키를 확인하세요.",
  codex_access_required: "이 키에 Codex 권한이 없습니다.",
  antigravity_owner_required: "이 키에 Antigravity 권한이 없습니다.",
  isolation_policy_unavailable: "Gateway 격리 검사에 실패했습니다. 서버 안내의 Ubuntu 설치 항목에서 AppArmor 설정과 Gateway 로그를 확인하세요.",
  codex_sign_in_required: "서버에서 Codex 로그인이 필요합니다.",
  unexpected_backend_tool: "Codex가 이 대화에서 지원하지 않는 도구를 호출해 응답이 중단됐습니다.",
  backend_overloaded: "모델 서버가 혼잡합니다. 잠시 후 다시 시도하세요.",
  backend_backoff: "Codex 연결을 복구하는 중입니다. 잠시 후 다시 시도하세요.",
  antigravity_sign_in_required: "서버에서 Antigravity 로그인이 필요합니다.",
  session_requires_resume: "이 대화를 재개한 뒤 다시 보내세요.",
  marui_claim_invalid: "마루이 앱의 실행 요청이 만료됐거나 권한이 변경됐습니다.",
  service_channel_execution_only: "서비스에 전달할 요청은 일반 대화에서 보내세요.",
  service_config_changed: "서비스 설정이 변경되었습니다. 편집창을 다시 열어 주세요.",
  connected_service_settings_read_only: "모델과 연결 설정은 연결한 앱에서 관리합니다.",
  service_already_registered: "이미 등록된 서비스 ID입니다.",
  service_channel_busy: "진행 중인 서비스 작업이 끝난 뒤 다시 시도하세요.",
  memory_version_conflict: "장기기억이 다른 곳에서 변경됐습니다. 다시 불러오세요.",
  invalid_service_skill: "이 키에서 사용할 수 있는 스킬을 선택하세요.",
  invalid_service_mcp_binding: "등록된 MCP 연결을 선택하세요.",
  marui_execution_disabled: "이 키에 외부 기기에서의 실행 권한이 없습니다.",
  marui_target_inactive: "마루이 대화가 활성 상태를 벗어나 실행을 중단했습니다.",
  marui_app_offline: "마루이 앱을 열어 연결한 뒤 다시 보내세요.",
  marui_request_active: "마루이 앱이 이 대화의 이전 요청을 처리 중입니다.",
  session_busy: "이 대화에서 이미 답변을 생성 중입니다.",
  instant_context_failed: "대화 맥락을 처리하지 못했습니다. 기존 맥락은 유지됩니다. 다시 시도해 주세요.",
  unsupported_reasoning_effort: "이 모델이 지원하는 추론 수준을 선택하세요.",
  antigravity_option_unavailable: "이 모델이 지원하는 설정을 다시 선택하세요.",
  model_image_input_unsupported: "사진이나 동영상을 보내려면 이미지 입력을 지원하는 모델을 선택하세요.",
  too_many_attachment_images: "한 메시지에 사진과 동영상 프레임을 합쳐 4장까지 보낼 수 있습니다.",
  rate_limit: "요청이 많습니다. 잠시 후 다시 시도하세요.",
  cancelled: "응답을 중지했습니다.",
  approval_closed: "이미 처리됐거나 만료된 권한 요청입니다.",
  operator_required: "운영 Gateway 키로 접속해야 권한을 승인할 수 있습니다.",
  shell_approval_required: "셸 명령 승인 권한이 있는 Gateway 키로 접속하세요.",
  general_tool_access_required: "키 관리에서 게이트웨이 내 파일 수정 승인 권한을 부여해야 합니다.",
  invalid_execution_plan: "모델이 실행 가능한 계획을 작성하지 못했습니다. 다시 시도해 주세요.",
  plan_decision_stale: "계획 상태가 바뀌었습니다. 최신 계획을 확인해 주세요.",
  empty_response: "모델이 답변을 반환하지 않았습니다.",
  turn_timeout: "모델이 제한 시간 안에 답변을 마치지 못했습니다.",
  queue_timeout: "서버 대기 시간이 초과됐습니다.",
  turn_retry_unavailable: "이 응답은 다시 시도할 수 없습니다.",
};
const toolNotices = {
  approval_policy_denied: "서버 권한 정책에 따라 도구 실행이 차단됐습니다.",
  approval_operator_required: "이 도구를 승인할 권한이 현재 Gateway 키에 없습니다.",
  approval_user_denied: "도구 실행 요청을 거부했습니다.",
  approval_timed_out: "승인 시간이 지나 도구 실행 요청이 만료됐습니다.",
  approval_unavailable: "이 도구의 권한 요청을 처리할 수 없습니다.",
  general_instant_updated: "INSTANT.md의 Instant 지침을 갱신했습니다.",
  general_schedule_updated: "SCHEDULE.md의 예약 지침을 갱신했습니다.",
  general_agent_updated: "AGENT.md의 공통 지침을 갱신했습니다.",
  general_profile_updated: "USER.md의 사용자 정보를 갱신했습니다.",
  general_style_updated: "RESPONSE_STYLE.md의 답변 선호를 갱신했습니다.",
  general_instruction_remembered: "이 내용을 장기기억에 저장했습니다.",
  general_memory_invalid_format: "장기기억 저장 요청의 형식을 확인하지 못했습니다.",
  general_memory_unverified: "장기기억에 저장할 내용의 근거를 확인하지 못했습니다.",
  general_memory_target_unverified: "수정할 기존 장기기억 항목을 확인하지 못했습니다.",
  general_memory_write_failed: "장기기억 파일을 저장하지 못했습니다.",
};
const finished = new Set(["turn.completed", "turn.failed", "turn.timed_out", "turn.cancelled"]);
const retryable = new Set(["failed", "cancelled", "timed_out", "unknown"]);
const number = new Intl.NumberFormat("ko-KR");
const messageTime = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul", dateStyle: "medium", timeStyle: "short", hourCycle: "h23",
});
const welcomeHeadings = [
  "집사야, 츄르 하나만 까주면 안 돼?",
  "마루랑 루이 배고프다옹,\n밥그릇 좀 봐줘!",
  "집사, 오늘 간식 당번은 누구야?",
  "이거 봐라옹,\n장난감 좀 흔들어줘!",
  "집사야, 턱 밑 한 번만 긁어주면 안 돼?",
  "캔 따는 소리 들린 것 같은데…\n기분 탓인가?",
  "마루랑 루이 심심해,\n같이 놀아줘 집사!",
  "집사야, 따끈한 무릎 자리 좀 비워줄래?",
  "창문 조금만 열어줘,\n바깥 구경할 시간이야!",
  "집사, 우리 오늘 말 잘 들었지?\n간식 줘!",
];
let lastWelcomeIndex = -1;
function pickWelcomeHeading() {
  let index = Math.floor(Math.random() * welcomeHeadings.length);
  if (welcomeHeadings.length > 1 && index === lastWelcomeIndex) {
    index = (index + 1 + Math.floor(Math.random() * (welcomeHeadings.length - 1))) % welcomeHeadings.length;
  }
  lastWelcomeIndex = index;
  return welcomeHeadings[index];
}
const promptPlaceholders = [
  "머릿속에 맴도는 생각, 여기다 털어놓아 보세요…",
  "오늘의 궁금증은 뭔가요? 고양이도 귀를 쫑긋 세웠어요",
  "무엇이든 물어보세요. 눈치 안 보고 답해드릴게요",
  "아무 말이나 던져보세요. 잘 받아서 정리해 드릴게요",
  "지금 막 떠오른 아이디어, 까먹기 전에 적어볼까요?",
  "어려운 문제일수록 좋아요. 같이 풀어봐요",
  "할 말이 없어도 괜찮아요. 심심하면 수다라도 떨어요",
  "오늘 해결하고 싶은 일, 여기서 시작해 볼까요?",
  "코드든 고민이든, 편하게 한 줄 남겨보세요",
  "자, 다음 이야기는 무엇으로 시작할까요?",
];
let lastPlaceholderIndex = -1;
function refreshPromptPlaceholder() {
  const input = el("prompt");
  if (!input || !promptPlaceholders.length) return;
  let index = Math.floor(Math.random() * promptPlaceholders.length);
  if (promptPlaceholders.length > 1 && index === lastPlaceholderIndex) {
    index = (index + 1 + Math.floor(Math.random() * (promptPlaceholders.length - 1))) % promptPlaceholders.length;
  }
  lastPlaceholderIndex = index;
  input.placeholder = promptPlaceholders[index];
}
const loginButton = el("login-form").querySelector("button[type=submit]");
const compactSettings = window.matchMedia("(max-width: 40rem)");
const tagColors = [
  { id: "red", name: "빨강", hex: "#e05252" },
  { id: "orange", name: "주황", hex: "#e68a3c" },
  { id: "yellow", name: "노랑", hex: "#d9a938" },
  { id: "green", name: "초록", hex: "#48a868" },
  { id: "sky", name: "하늘", hex: "#4298d9" },
  { id: "blue", name: "파랑", hex: "#556cd6" },
  { id: "purple", name: "보라", hex: "#8c5fd6" },
  { id: "pink", name: "분홍", hex: "#d9669a" },
];
const tagsStorageKey = "marui-session-tags-v1";
const tagStore = (() => {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(tagsStorageKey) || "{}");
    const tags = Array.isArray(parsed.tags)
      ? parsed.tags.filter((t) => t && typeof t.id === "string" && typeof t.name === "string" && typeof t.color === "string")
      : [];
    const bindings = parsed.bindings && typeof parsed.bindings === "object" ? parsed.bindings : {};
    return { tags, bindings };
  } catch {
    return { tags: [], bindings: {} };
  }
})();
const openTagFolders = new Set();

function saveTagStore() {
  try {
    window.localStorage.setItem(tagsStorageKey, JSON.stringify(tagStore));
  } catch {
    // Ignore storage errors in private browsing.
  }
}

function getSessionTagIds(sessionId) {
  const valid = new Set(tagStore.tags.map((t) => t.id));
  const list = tagStore.bindings[sessionId];
  return Array.isArray(list) ? list.filter((id) => valid.has(id)) : [];
}

function tagSvgIcon(color, size = 15, filled = false) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", filled ? color : "none");
  svg.setAttribute("stroke", color);
  svg.setAttribute("stroke-width", "1.9");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.style.flex = "none";
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M12 2H2v10l9.29 9.29a1 1 0 0 0 1.41 0l6.59-6.59a1 1 0 0 0 0-1.41L12 2Z");
  svg.append(path);
  const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
  dot.setAttribute("cx", "7");
  dot.setAttribute("cy", "7");
  dot.setAttribute("r", "1.4");
  dot.setAttribute("fill", filled ? "#fff" : color);
  dot.setAttribute("stroke", "none");
  svg.append(dot);
  return svg;
}

const retriedStorageKey = "marui-retried-turns";
const retriedTurns = new Set((() => {
  try {
    const saved = JSON.parse(window.localStorage.getItem(retriedStorageKey) || "[]");
    return Array.isArray(saved) ? saved.filter((id) => typeof id === "string") : [];
  } catch {
    return [];
  }
})());
function markTurnRetried(turnId) {
  if (!turnId) return;
  retriedTurns.add(turnId);
  try {
    const list = [...retriedTurns];
    window.localStorage.setItem(retriedStorageKey, JSON.stringify(list.slice(-500)));
  } catch {
    // Ignore storage errors in private browsing.
  }
}
const maruiAndroid = /\bMaruiAndroid\//.test(navigator.userAgent);
const nativeFileDownloads = /\bMaruiAndroidFileDownloads\b/.test(navigator.userAgent);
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
const messageSources = new WeakMap();
const previews = new Map();
const lazyImages = new IntersectionObserver((entries) => {
  for (const { target, isIntersecting } of entries) {
    if (!isIntersecting) continue;
    lazyImages.unobserve(target);
    void loadImage(previews.get(target)).catch(() => {});
  }
}, { root: el("history"), rootMargin: "120px" });
let viewedImage;
let models = [];
let sessions = [];
let nextOffset = null;
let selected = null;
let agentOptions = [];
let agentReasoning = null;
let agentImages = false;
let attachments = [];
let usage = null;
let sending = false;
let viewToken = 0;
const activeTurns = new Map();
const unreadSessions = new Set();
let editingSession = null;
let openPicker = null;

// A one-off confirmation can briefly cover a task without ending its notice.
const progressNotices = new Map();
let feedbackTimer;

function renderProgressNotice() {
  if (feedbackTimer !== undefined) return;
  const message = [...progressNotices.values()].at(-1) || "";
  if (el("status").textContent !== message) notice("status", message);
}

function showProgressNotice(owner, message) {
  progressNotices.delete(owner);
  progressNotices.set(owner, message);
  renderProgressNotice();
}

function clearProgressNotice(owner) {
  if (progressNotices.delete(owner)) renderProgressNotice();
}

function showFeedback(text = "", isError = false) {
  clearTimeout(feedbackTimer);
  feedbackTimer = undefined;
  if (!text) return renderProgressNotice();
  notice("status", text, isError);
  feedbackTimer = setTimeout(() => {
    feedbackTimer = undefined;
    renderProgressNotice();
  }, 3000);
}

function notice(id, text = "", isError = false) {
  const item = el(id);
  item.textContent = text;
  item.hidden = !text;
  item.classList.toggle("error", isError);
}

function describe(error) {
  return errors[error.code] || (error.code ? "Gateway 오류 · " + error.code : error.message);
}

async function request(path, options = {}) {
  const headers = new Headers(options.headers);
  headers.set("X-Chat-Client", "web");
  if (options.body) headers.set("Content-Type", "application/json");
  const response = await fetch(path, {
    ...options, headers, cache: "no-store", credentials: "same-origin", redirect: "error",
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error("Gateway 응답 · HTTP " + response.status);
    error.status = response.status;
    error.code = data.error?.code;
    error.detail = data.error?.message;
    throw error;
  }
  return response;
}

async function api(path, method = "GET", body, headers) {
  return (await request(path, { method, body: body === undefined ? undefined : JSON.stringify(body), headers })).json();
}

const statusCheckInterval = 3000;
const reconnectingStatus = "연결을 다시 시도하는 중…";

function waitForStatusCheck(delay) {
  return new Promise((resolve) => {
    function wake() {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
      window.removeEventListener("online", wake);
      window.removeEventListener("pageshow", wake);
      resolve();
    }
    function onVisibilityChange() {
      if (!document.hidden) wake();
    }
    const timer = setTimeout(wake, delay);
    document.addEventListener("visibilitychange", onVisibilityChange);
    window.addEventListener("online", wake);
    window.addEventListener("pageshow", wake);
  });
}

async function fetchChatStatus(path) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 15000);
  try {
    return await (await request(path, { signal: controller.signal })).json();
  } finally {
    clearTimeout(timer);
  }
}

async function readChatStatus(path, visible, { delay = 0, shouldPoll = () => true } = {}) {
  const connection = Symbol("connection");
  let retryDelay = statusCheckInterval;
  try {
    while (shouldPoll()) {
      if (delay) await waitForStatusCheck(delay);
      if (!shouldPoll()) return null;
      try {
        return await fetchChatStatus(path);
      } catch (error) {
        const temporary = error instanceof TypeError || error.name === "AbortError"
          || error.status === 408 || error.status === 429 || error.status >= 500;
        if (!temporary) throw error;
        if (visible()) {
          showProgressNotice(connection, reconnectingStatus);
        }
        delay = retryDelay;
        retryDelay = Math.min(retryDelay * 2, 15000);
      }
    }
    return null;
  } finally {
    clearProgressNotice(connection);
  }
}

function sessionPath(id = selected?.session_id) {
  return sessionsAPI + "/" + encodeURIComponent(id);
}

function activeTurnsFor(id = selected?.session_id) {
  return id ? activeTurns.get(id) || [] : [];
}

function activeTurnFor(id = selected?.session_id) {
  const turns = activeTurnsFor(id).filter((state) => !state.superseded);
  return turns.find((state) => state.status === "running") || turns[0] || null;
}

function addActiveTurn(sessionId, state) {
  const turns = activeTurns.get(sessionId);
  if (turns) turns.push(state);
  else activeTurns.set(sessionId, [state]);
}

function removeActiveTurn(sessionId, state) {
  const turns = activeTurns.get(sessionId);
  if (!turns) return;
  const index = turns.indexOf(state);
  if (index >= 0) turns.splice(index, 1);
  if (!turns.length) activeTurns.delete(sessionId);
}

function isCurrentBusy() {
  return sending || Boolean(activeTurnFor());
}

function renderQueuedTurns() {
  const box = el("queued-turns");
  if (!box) return;
  const sid = selected?.session_id;
  if (!sid || isServiceChannel()) {
    box.replaceChildren();
    box.hidden = true;
    return;
  }
  const queued = activeTurnsFor(sid).filter((state) => state.status === "queued" && !state.textEl && !state.superseded);
  if (!queued.length) {
    box.replaceChildren();
    box.hidden = true;
    return;
  }
  const hasRunning = activeTurnsFor(sid).some((state) => state.status === "running" && !state.superseded);
  box.replaceChildren(...queued.map((state, index) => {
    const row = node("div", "queued-turn-item");
    const badge = node("span", "queued-turn-badge", `${index + 1} queued`);
    const rawText = (state.input?.content || "").replace(/\s+/g, " ").trim();
    const attachCount = state.input?.attachments?.length || 0;
    const summary = rawText || (attachCount ? `첨부 ${attachCount}개` : "대기 중인 요청");
    const text = node("span", "queued-turn-text", attachCount && rawText ? `${summary} [첨부 ${attachCount}]` : summary);
    text.title = state.input?.content || summary;
    const actions = node("div", "queued-turn-actions");
    const sendNow = node("button", "button primary queued-send-now", "즉시 보내기");
    sendNow.type = "button";
    sendNow.disabled = sending || state.merging;
    sendNow.title = hasRunning ? "이전 요청을 중지하고 이전 요청과 합쳐서 즉시 보냅니다." : "지금 바로 보냅니다.";
    const cancel = window.actionIcon(node("button", "queued-cancel"), "close", "대기 취소");
    cancel.type = "button";
    cancel.disabled = sending || state.merging;
    cancel.title = "대기 취소";
    sendNow.addEventListener("click", () => void sendQueuedNow(state));
    cancel.addEventListener("click", async () => {
      state.merging = true;
      renderQueuedTurns();
      try {
        state.superseded = true;
        markTurnRetried(state.turnId);
        await api(state.path + "/cancel", "POST");
      } catch (error) {
        state.superseded = false;
        state.merging = false;
        if (selected?.session_id === sid) showFeedback(describe(error), true);
        renderQueuedTurns();
      }
    });
    actions.append(sendNow, cancel);
    row.append(badge, text, actions);
    return row;
  }));
  box.hidden = false;
}

async function sendQueuedNow(state) {
  if (sending || state.merging || state.superseded) return;
  const sid = state.sessionId;
  const token = viewToken;
  state.merging = true;
  sending = true;
  updateControls();
  renderQueuedTurns();
  try {
    const res = await api(state.path + "/send-now", "POST");
    for (const id of res.superseded_turn_ids || []) {
      markTurnRetried(id);
      if (selected?.session_id === sid) removeTurnMessages(id);
      const target = activeTurnsFor(sid).find((item) => item.turnId === id);
      if (target) {
        target.superseded = true;
        detachTurn(target);
      }
    }
    let userEl = null;
    let textEl = null;
    if (token === viewToken && selected?.session_id === sid) {
      if (res.input?.content) {
        userEl = appendMessage("user", res.input.content, res.input.attachments, res.turn.created_at).parentElement;
      }
      textEl = appendMessage("assistant", "");
      scrollToEnd();
    }
    sending = false;
    void startBackgroundTurn(sid, res.turn.turn_id, res.turn.status, res.input || null,
      { userEl, textEl, createdAt: res.turn.created_at });
  } catch (error) {
    state.merging = false;
    if (error.status === 401) window.location.reload();
    else if (selected?.session_id === sid) showFeedback(describe(error), true);
  } finally {
    sending = false;
    updateControls();
    renderQueuedTurns();
  }
}

function isServiceChannel(session = selected) {
  return session?.channel_type === "service_channel" || session?.channel_type === "managed_service";
}

function useMaruiExecution() {
  return selected?.marui_execution && el("marui-execution-enabled").checked;
}

function available() {
  return selected?.backend === "antigravity" && agentOptions.some((item) => item.category === "model")
    ? agentOptions.find((item) => item.category === "model").choices.map((entry) => ({
      backend: "antigravity", id: entry.value, name: entry.name,
    }))
    : models.filter((entry) => !selected || entry.backend === selected.backend);
}

function selectedModel() {
  return available().find((entry) => entry.backend + ":" + entry.id === el("model").value);
}

function allowsImages() {
  const model = selectedModel();
  return model?.backend === "antigravity" ? agentImages : model?.imageInput === true;
}

function reasonOptions() {
  const entry = selectedModel();
  if (!entry) return [];
  if (entry.backend === "antigravity") {
    return (agentOptions.find((item) => item.category === "reasoning") || agentReasoning)?.choices || [];
  }
  return (entry.reasoning || []).map((level) => ({ value: level, name: level }));
}

function setReasons(chosen) {
  const entries = reasonOptions();
  const model = selectedModel();
  if (!selected && !chosen) {
    const medium = entries.find((entry) => entry.value.toLowerCase() === "medium");
    if (medium) chosen = medium.value;
  }
  const defaultReason = model?.backend === "codex" ? model.defaultReason : model?.backend === "antigravity"
    ? (agentOptions.find((item) => item.category === "reasoning") || agentReasoning)?.current_value : null;
  const defaultName = effortNames[defaultReason] || entries.find((entry) => entry.value === defaultReason)?.name || defaultReason;
  const select = el("reasoning");
  const fallback = new Option(defaultName ? "기본값 · " + defaultName : "기본값", "");
  fallback.dataset.shortLabel = defaultName || "기본값";
  select.replaceChildren(fallback);
  for (const entry of entries) select.add(new Option(effortNames[entry.value] || entry.name, entry.value));
  if (chosen && !entries.some((entry) => entry.value === chosen)) {
    if (selected) select.add(new Option(effortNames[chosen] || chosen, chosen));
    else return;
  }
  select.value = chosen || "";
}

function setModelControls() {
  const options = available();
  const select = el("model");
  select.replaceChildren();
  for (const model of options) {
    select.add(new Option(names[model.backend] + " · " + model.name, model.backend + ":" + model.id));
  }
  if (selected) {
    const value = selected.backend + ":" + selected.model;
    if (!options.some((entry) => entry.backend + ":" + entry.id === value)) {
      select.add(new Option(names[selected.backend] + " · " + selected.model, value));
    }
    select.value = value;
  } else {
    const savedModel = commonSettingsState.default_backend && commonSettingsState.default_model
      ? options.find((entry) => entry.backend === commonSettingsState.default_backend && entry.id === commonSettingsState.default_model)
      : null;
    const model = savedModel
      || options.find((entry) => entry.backend === "antigravity"
        && (entry.id === "gemini-4-carbon" || entry.name.trim().toLowerCase() === "gemini 4 carbon"))
      || options.find((entry) => entry.backend === "codex" && entry.default)
      || options.find((entry) => entry.default);
    if (model) select.value = model.backend + ":" + model.id;
    if (!options.length) select.add(new Option("사용 가능한 모델 없음", ""));
  }
  const reason = agentOptions.find((item) => item.category === "reasoning")?.current_value;
  const preferredReason = !selected && commonSettingsState.default_reasoning_effort
    ? commonSettingsState.default_reasoning_effort : null;
  setReasons(reason || selected?.reasoning_effort || preferredReason);
  updateControls();
}

function closePicker(restoreFocus = false) {
  if (!openPicker) return;
  const button = el(openPicker + "-picker");
  el(openPicker + "-menu").hidden = true;
  button.setAttribute("aria-expanded", "false");
  openPicker = null;
  if (restoreFocus && !button.disabled) button.focus();
}

let draftModelValue = "";
let draftReasoningIndex = 0;
let draftReasoningOptions = [];

function buildReasoningChoices(entry, agentConfig, defaultLabel = "기본값") {
  let entries = [];
  if (entry) {
    entries = entry.backend === "antigravity"
      ? agentConfig?.choices || []
      : (entry.reasoning || []).map((level) => ({ value: level, name: level }));
  }
  const defaultReason = entry?.backend === "codex" ? entry.defaultReason : entry?.backend === "antigravity"
    ? agentConfig?.current_value : null;
  const defaultName = effortNames[defaultReason] || entries.find((item) => item.value === defaultReason)?.name || defaultReason;
  const choices = [{ value: "", text: defaultName ? defaultLabel + " · " + defaultName : defaultLabel, shortLabel: defaultName || defaultLabel }];
  for (const item of entries) {
    const label = effortNames[item.value] || item.name;
    choices.push({ value: item.value, text: label, shortLabel: label });
  }
  return choices;
}

function updateReasoningSliderValue(slider, options, selectedIndex) {
  slider.value = String(selectedIndex);
  const text = options[selectedIndex]?.text || "기본값";
  slider.setAttribute("aria-valuetext", text);
  const valueLabel = el(slider.id + "-value");
  if (valueLabel) valueLabel.textContent = text;
  const ticks = el(slider.id + "-ticks").children;
  for (let index = 0; index < ticks.length; index++) {
    if (index === selectedIndex) ticks[index].setAttribute("aria-current", "true");
    else ticks[index].removeAttribute("aria-current");
  }
}

function setReasoningSliderDisabled(slider, disabled) {
  slider.disabled = disabled;
  for (const tick of el(slider.id + "-ticks").children) tick.disabled = disabled;
}

function renderReasoningSlider(slider, options, selectedIndex, disabled, selectIndex) {
  slider.max = String(Math.max(0, options.length - 1));
  el(slider.id + "-ticks").replaceChildren(...options.map((option, index) => {
    const tick = node("button", "reasoning-tick", option.shortLabel || option.text);
    tick.type = "button";
    tick.addEventListener("click", () => selectIndex(index));
    return tick;
  }));
  updateReasoningSliderValue(slider, options, selectedIndex);
  setReasoningSliderDisabled(slider, disabled || options.length < 2);
}

function renderModelDialog() {
  const list = el("model-dialog-list");
  const select = el("model");
  list.replaceChildren();
  for (const option of select.options) {
    const choice = node("button", "button setting-option", option.text);
    choice.type = "button";
    choice.disabled = select.disabled;
    choice.setAttribute("role", "radio");
    choice.setAttribute("aria-checked", String(option.value === draftModelValue));
    choice.addEventListener("click", () => {
      if (select.disabled || draftModelValue === option.value) return;
      draftModelValue = option.value;
      const prevValue = draftReasoningOptions[draftReasoningIndex]?.value || "";
      const model = available().find((item) => item.backend + ":" + item.id === draftModelValue);
      const agentConfig = agentOptions.find((item) => item.category === "reasoning") || agentReasoning;
      draftReasoningOptions = buildReasoningChoices(model, agentConfig);
      const keepIndex = draftReasoningOptions.findIndex((item) => item.value === prevValue);
      draftReasoningIndex = keepIndex >= 0 ? keepIndex : 0;
      renderModelDialog();
    });
    list.append(choice);
  }
  const slider = el("reasoning-slider");
  renderReasoningSlider(slider, draftReasoningOptions, draftReasoningIndex, select.disabled, (index) => {
    draftReasoningIndex = index;
    updateReasoningSliderValue(slider, draftReasoningOptions, index);
  });
}

function bindSettingsPicker() {
  const button = el("settings-picker");
  const dialog = el("model-dialog");
  const slider = el("reasoning-slider");
  button.addEventListener("click", () => {
    closePicker();
    if (dialog.open) return;
    const modelSelect = el("model");
    const reasonSelect = el("reasoning");
    draftModelValue = modelSelect.value;
    draftReasoningOptions = Array.from(reasonSelect.options, (option) => ({
      value: option.value,
      text: option.text,
      shortLabel: option.dataset.shortLabel || option.text,
    }));
    draftReasoningIndex = Math.max(0, reasonSelect.selectedIndex);
    renderModelDialog();
    dialog.showModal();
    pushModalHistory("model-dialog");
  });
  slider.addEventListener("input", () => {
    const index = Number(slider.value);
    if (Number.isInteger(index) && index >= 0 && index < draftReasoningOptions.length) {
      draftReasoningIndex = index;
      updateReasoningSliderValue(slider, draftReasoningOptions, index);
    }
  });
  el("cancel-model-dialog").addEventListener("click", () => dialog.close());
  el("apply-model-dialog").addEventListener("click", () => {
    const modelSelect = el("model");
    const reasonSelect = el("reasoning");
    if (!modelSelect.disabled) {
      const targetReason = draftReasoningOptions[draftReasoningIndex]?.value ?? "";
      if (modelSelect.value !== draftModelValue) {
        modelSelect.value = draftModelValue;
        setReasons(targetReason);
      } else {
        reasonSelect.value = targetReason;
      }
      updateControls();
    }
    dialog.close();
  });
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
  dialog.addEventListener("close", () => {
    if (!closingFromPopstate) popModalHistoryFor(["model-dialog"]);
  });
  document.addEventListener("focusin", (event) => {
    if (!event.target.closest(".setting-picker")) closePicker();
  });
}

let draftPlan = false;
function planEnabled() {
  return selected ? localStorage.getItem("plan-mode:" + selected.session_id) === "1" : draftPlan;
}
el("plan-toggle").addEventListener("click", () => {
  const on = !planEnabled();
  if (selected) localStorage.setItem("plan-mode:" + selected.session_id, on ? "1" : "0");
  else draftPlan = on;
  updateControls();
});

function updateControls() {
  const plan = planEnabled();
  el("plan-toggle").setAttribute("aria-pressed", String(plan));
  el("plan-toggle").disabled = sending || useMaruiExecution();
  const serviceChannel = isServiceChannel();
  const active = activeTurnFor();
  const busy = isCurrentBusy();
  el("attachments").hidden = serviceChannel || !attachments.length;
  el("composer").hidden = serviceChannel;
  el("composer").inert = serviceChannel;
  el("model-note").hidden = serviceChannel;
  el("service-channel-note").hidden = !serviceChannel;
  el("edit-service").hidden = !serviceChannel || selected.status === "closed";
  const locked = selected?.instant || selected?.backend === "codex";
  const closed = ["closed", "expired"].includes(selected?.status);
  const provider = selected ? models.some((entry) => entry.backend === selected.backend) || agentOptions.length > 0 : !!selectedModel();
  el("model").disabled = serviceChannel || busy || locked || closed || !provider;
  el("reasoning").disabled = el("model").disabled || el("reasoning").options.length < 2;
  const button = el("settings-picker");
  button.disabled = el("model").disabled;
  const model = selectedModel()?.name || el("model").selectedOptions[0]?.text.split(" · ").at(-1) || "모델";
  const reason = el("reasoning").selectedOptions[0];
  const reasonLabel = reason?.dataset.shortLabel || reason?.text || "기본값";
  el("model-label").textContent = model.replace(/^GPT[- ](\d+(?:\.\d+)*)(?:[- ])(.+)$/i, "$1 $2");
  el("reasoning-label").textContent = reasonLabel;
  button.setAttribute("aria-label", "모델과 추론 수준 선택 · " + model + " · " + reasonLabel);
  const remote = useMaruiExecution();
  const hasDraft = Boolean(el("prompt").value.trim() || attachments.length);
  const promptDisabled = serviceChannel || (closed && !remote) || (remote && busy);
  el("marui-execution-enabled").disabled = busy;
  el("attach-picker").disabled = serviceChannel || sending || closed || !provider || remote;
  el("attach-media").disabled = !allowsImages();
  if (openPicker && el(openPicker + "-picker").disabled) closePicker();
  el("send").disabled = promptDisabled || sending || selected?.status === "unavailable" || !provider;
  el("prompt").disabled = promptDisabled;
  el("prompt").readOnly = sending;
  el("resume").hidden = !closed || !provider;
  el("resume").disabled = busy;
  const canStop = Boolean(active?.cancellable) && !hasDraft;
  el("send").hidden = canStop;
  el("stop").hidden = !canStop;
  el("rename").disabled = false;
  el("fork").disabled = busy || closed || !provider;
  el("model-note").textContent = selected?.instant ? "일반 설정에서 Instant 기본 모델을 변경할 수 있습니다." : locked ? "Codex 모델과 추론 수준은 새 대화에서 선택할 수 있습니다." : "";
  for (const retryBtn of el("messages").querySelectorAll(".retry-turn")) retryBtn.disabled = busy;
}

async function run(task) {
  showFeedback();
  try {
    await task();
  } catch (error) {
    if (error.status === 401) window.location.reload();
    else showFeedback(describe(error), true);
  } finally {
    updateControls();
  }
}

function pinIcon(size = 13, css = "session-pin") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  if (css) svg.setAttribute("class", css);
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "currentColor");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M16 3a1 1 0 0 1 .7 1.7L15 6.4V11l2.7 2.7a1 1 0 0 1-.7 1.7H13v5.1l-1 1.5-1-1.5V15.4H7a1 1 0 0 1-.7-1.7L9 11V6.4L7.3 4.7A1 1 0 0 1 8 3h8z");
  svg.append(path);
  return svg;
}

function svgIcon(paths, size = 16) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.85");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  for (const d of paths) {
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

function renderMarkdownPreview(container, source, emptyText = "내용이 없습니다.") {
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

function renderMemoryTree(container, names, selectedName, onSelect) {
  const root = { dirs: new Map(), files: [] };
  for (const fullPath of names) {
    const parts = fullPath.split("/").filter(Boolean);
    const fileName = fullPath.endsWith("/") ? null : parts.pop();
    let cursor = root;
    for (const part of parts) {
      if (!cursor.dirs.has(part)) cursor.dirs.set(part, { dirs: new Map(), files: [] });
      cursor = cursor.dirs.get(part);
    }
    if (fileName) cursor.files.push({ label: fileName, path: fullPath });
  }
  function build(branch, list) {
    for (const [dirName, child] of branch.dirs) {
      const li = node("li");
      const folder = node("button", "memory-tree-folder");
      folder.type = "button";
      folder.setAttribute("aria-expanded", "true");
      folder.append(svgIcon(["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"], 14), node("span", "", dirName));
      const nested = node("ul");
      folder.addEventListener("click", () => {
        nested.hidden = !nested.hidden;
        folder.setAttribute("aria-expanded", String(!nested.hidden));
      });
      build(child, nested);
      if (!nested.childElementCount) nested.append(node("li", "muted", "빈 폴더"));
      li.append(folder, nested);
      list.append(li);
    }
    for (const file of branch.files) {
      const li = node("li");
      const btn = node("button", "memory-tree-item");
      btn.type = "button";
      if (file.path === selectedName) btn.setAttribute("aria-current", "true");
      btn.append(
        svgIcon(["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z", "M14 2v6h6"], 14),
        node("span", "", file.label),
      );
      btn.addEventListener("click", () => onSelect(file.path, btn));
      li.append(btn);
      list.append(li);
    }
  }
  container.replaceChildren();
  build(root, container);
}

function node(tag, css, text) {
  const element = document.createElement(tag);
  if (css) element.className = css;
  if (text !== undefined) element.textContent = text;
  return element;
}

function sessionAge(timestamp, now = Date.now()) {
  const minutes = Math.max(0, Math.floor((now - Date.parse(timestamp)) / 60000));
  if (minutes === 0) return "방금 전";
  if (minutes < 60) return minutes + "분 전";
  if (minutes < 1440) return Math.floor(minutes / 60) + "시간 전";
  return Math.floor(minutes / 1440) + "일 전";
}

function refreshSessionAges() {
  for (const label of document.querySelectorAll(".session-age")) {
    label.textContent = sessionAge(label.dateTime);
  }
}
setInterval(refreshSessionAges, 15000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) refreshSessionAges();
});

function recordSessionMessage(sessionId, timestamp) {
  if (!timestamp) return;
  const session = sessions.find(item => item.session_id === sessionId);
  for (const item of [session, selected]) {
    if (item?.session_id === sessionId && !(Date.parse(item.last_message_at) >= Date.parse(timestamp))) {
      item.last_message_at = timestamp;
    }
  }
}

function renderSessionItem(session) {
  const button = node("button", "session-button");
  button.type = "button";
  if (session.session_id === selected?.session_id) button.setAttribute("aria-current", "true");
  const title = node("span", "session-title");
  if (session.pinned_at) title.append(pinIcon());
  title.append(node("span", "session-title-text", session.name || "이름 없는 대화"));
  const meta = node("small");

  const sessionTagIds = getSessionTagIds(session.session_id);
  if (sessionTagIds.length) {
    const dots = node("span", "session-tag-dots");
    for (const tagId of sessionTagIds) {
      const tag = tagStore.tags.find((entry) => entry.id === tagId);
      if (!tag) continue;
      const dot = node("span", "session-tag-dot");
      dot.style.backgroundColor = tag.color;
      dot.title = tag.name;
      dots.append(dot);
    }
    if (dots.childElementCount) title.prepend(dots);
  }
  const sessionTurns = activeTurnsFor(session.session_id);
  if (sessionTurns.length) {
    const queuedCount = sessionTurns.filter((state) => state.status === "queued").length;
    const label = sessionTurns.length > 1 && queuedCount ? `응답 중 · 대기 ${queuedCount}` : "응답 중";
    meta.append(node("span", "session-activity running", label));
  } else if (unreadSessions.has(session.session_id)) {
    meta.append(node("span", "session-activity", "답변 완료"));
  }
  if (session.last_message_at) {
    const age = node("time", "session-age", sessionAge(session.last_message_at));
    age.dateTime = session.last_message_at;
    meta.append(age);
  }
  button.append(title, meta);
  button.addEventListener("click", () => run(() => openSession(session.session_id)));
  const item = node("li", "session-row");
  if (isServiceChannel(session)) {
    item.append(button);
    return item;
  }
  const menu = node("details", "session-menu");
  const trigger = node("summary", "", "⋯");
  trigger.setAttribute("aria-label", (session.name || "이름 없는 대화") + " 편집");
  const actions = node("div", "list-actions");
  const pinLabel = session.pinned_at ? "고정 해제" : "상단에 고정";
  const pin = node("button", "plain-icon list-action-icon" + (session.pinned_at ? " is-pinned" : ""));
  pin.setAttribute("aria-label", pinLabel);
  pin.title = pinLabel;
  pin.append(session.pinned_at
    ? pinIcon(15, "")
    : svgIcon(["M12 17v5", "M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"], 15));
  const tagBtn = node("button", "plain-icon list-action-icon");
  tagBtn.setAttribute("aria-label", "태그");
  tagBtn.title = "태그";
  tagBtn.append(tagSvgIcon("currentColor", 15, false));
  const rename = node("button", "plain-icon list-action-icon");
  rename.setAttribute("aria-label", "이름 변경");
  rename.title = "이름 변경";
  rename.append(svgIcon(["M12 20h9", "M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"], 15));
  const remove = node("button", "plain-icon list-action-icon delete-action");
  remove.setAttribute("aria-label", "삭제");
  remove.title = "삭제";
  remove.append(svgIcon(["M3.75 6.75h16.5", "M9 6.75V4.5h6v2.25", "M6 6.75l1 13h10l1-13", "M10 10.5v5.75", "M14 10.5v5.75"], 15));
  pin.type = tagBtn.type = rename.type = remove.type = "button";
  pin.addEventListener("click", () => {
    menu.open = false;
    void run(async () => {
      const updated = await api(sessionsAPI + "/" + encodeURIComponent(session.session_id), "PATCH", { pinned: !session.pinned_at });
      if (selected?.session_id === updated.session_id) selected.pinned_at = updated.pinned_at;
      remember(updated);
      await loadSessions();
    });
  });
  tagBtn.addEventListener("click", () => {
    menu.open = false;
    openTagDialog(session);
  });
  rename.addEventListener("click", () => {
    menu.open = false;
    openRename(session);
  });
  remove.addEventListener("click", () => {
    menu.open = false;
    editingSession = session;
    el("delete-caption").textContent = (session.name || "이름 없는 대화") + "의 대화 기록과 연결된 예약이 삭제됩니다.";
    el("delete-dialog").showModal();
  });
  actions.append(pin, tagBtn, rename, remove);
  menu.append(trigger, actions);
  menu.addEventListener("toggle", () => {
    if (!menu.open) return;
    for (const other of el("sidebar").querySelectorAll(".session-menu[open]")) {
      if (other !== menu) other.open = false;
    }
  });
  item.append(button, menu);
  return item;
}

function renderTagFolders(conversations) {
  const container = el("tag-list");
  el("no-tags").hidden = tagStore.tags.length > 0;
  container.replaceChildren(...tagStore.tags.map((tag) => {
    const folder = node("details", "tag-folder");
    if (openTagFolders.has(tag.id)) folder.open = true;
    const matched = conversations.filter((session) => getSessionTagIds(session.session_id).includes(tag.id));
    const summary = node("summary", "tag-folder-summary");
    summary.append(
      tagSvgIcon(tag.color, 15, true),
      node("span", "tag-folder-name", tag.name),
      node("small", "tag-folder-count", String(matched.length)),
    );
    folder.append(summary);
    if (matched.length) {
      const list = node("ul", "tag-session-list");
      list.replaceChildren(...matched.map(renderSessionItem));
      folder.append(list);
    } else {
      folder.append(node("p", "muted tag-empty", "포함된 대화가 없습니다."));
    }
    folder.addEventListener("toggle", () => {
      if (folder.open) openTagFolders.add(tag.id);
      else openTagFolders.delete(tag.id);
    });
    return folder;
  }));
}

function renderSessions() {
  const activeId = selected?.session_id || null;
  const activeSession = activeId && !selected?.instant
    ? (sessions.find((session) => session.session_id === activeId) || selected)
    : null;
  const conversations = sessions.filter((session) => !session.instant && !isServiceChannel(session));
  const pinned = conversations
    .filter((session) => Boolean(session.pinned_at) && session.session_id !== activeId)
    .sort((first, second) => (Date.parse(second.pinned_at) || 0) - (Date.parse(first.pinned_at) || 0));
  const regular = conversations.filter((session) => !session.pinned_at && session.session_id !== activeId);
  const services = sessions.filter((session) => isServiceChannel(session) && session.session_id !== activeId);
  el("active-session-group").hidden = !activeSession;
  el("active-session-list").replaceChildren(...(activeSession ? [renderSessionItem(activeSession)] : []));
  el("pinned-sessions-group").hidden = pinned.length === 0;
  el("pinned-session-list").replaceChildren(...pinned.map(renderSessionItem));
  el("no-sessions").hidden = regular.length > 0;
  el("no-service-sessions").hidden = services.length > 0;
  el("more-sessions").hidden = nextOffset === null;
  el("session-list").replaceChildren(...regular.map(renderSessionItem));
  renderTagFolders(conversations);
  el("service-session-list").replaceChildren(...services.map(renderSessionItem));
  updateControls();
}

function remember(session) {
  const index = sessions.findIndex((item) => item.session_id === session.session_id);
  if (index === -1) sessions.unshift(session);
  else sessions[index] = { ...sessions[index], ...session };
  renderSessions();
}

async function loadSessions(offset = 0) {
  const page = await api(sessionsAPI + "?limit=50&offset=" + offset);
  const known = new Map((offset ? sessions : []).map((item) => [item.session_id, item]));
  for (const item of page.data) known.set(item.session_id, item);
  sessions = [...known.values()];
  for (const item of page.data) if (item.title_pending) void watchTitle(item.session_id);
  nextOffset = page.next_offset;
  renderSessions();
}

function sessionLink(id) {
  if (nativeFileDownloads) {
    // The installed Android client opens its save dialog only from this exact URL.
    window.history.replaceState({ ...window.history.state, session: id }, "", "/conversions");
    return;
  }
  const url = new URL(window.location.href);
  if (id) url.searchParams.set("session", id);
  else url.searchParams.delete("session");
  window.history.replaceState(window.history.state, "", url);
}

function renderDetails() {
  const serviceChannel = isServiceChannel();
  const instant = Boolean(selected?.instant);
  const action = instant ? "새 일반 대화" : "Instant로 이동";
  el("brand-home").title = action;
  el("brand-home").setAttribute("aria-label", action);
  el("brand-home").querySelector(".cat-speech").textContent = action;
  el("instant-help").hidden = !instant;
  el("instant-clear").hidden = !instant;
  el("info-channel-type").textContent = instant ? "Instant 대화" : serviceChannel ? "서비스 채널" : "일반 대화";
  el("marui-execution").hidden = !selected?.marui_execution;
  el("info-status").textContent = serviceChannel ? (selected.service_online ? "서비스 온라인" : "서비스 오프라인")
    : (selected ? statuses[selected.status] || selected.status : "새 대화");
  el("info-backend").textContent = selected ? names[selected.backend] : "—";
  el("info-model").textContent = selected?.model || "—";
  const reason = agentOptions.find((entry) => entry.category === "reasoning")?.current_value || selected?.reasoning_effort;
  el("info-reasoning").textContent = selected ? levels[reason] || reason || "기본값" : "—";
  if (el("info-id").textContent !== (selected?.session_id || "—")) hideSchedules();
  el("info-id").textContent = selected?.session_id || "—";
  el("session-actions").hidden = !selected || instant || serviceChannel;
  const meter = el("context-meter");
  meter.hidden = true;
  if (Number.isFinite(usage?.context_used_tokens) && usage.context_window_tokens > 0) {
    const used = usage.context_used_tokens;
    const size = usage.context_window_tokens;
    meter.value = Math.min(100, Math.round(used / size * 100));
    meter.hidden = false;
    el("usage").textContent = "컨텍스트 " + number.format(used) + " / " + number.format(size) + " 토큰"
      + (usage.cost ? "\n누적 비용 " + number.format(usage.cost.amount) + " " + usage.cost.currency : "");
  } else if (Number.isFinite(usage?.total_tokens)) {
    el("usage").textContent = "최근 응답 " + number.format(usage.total_tokens) + " 토큰"
      + "\n입력 " + number.format(usage.input_tokens || 0) + " · 출력 " + number.format(usage.output_tokens || 0);
  } else {
    el("usage").textContent = selected ? "서버가 보고한 사용량이 아직 없습니다." : "답변이 도착하면 제공된 사용량을 표시합니다.";
  }
}

function youtubeVideo(value) {
  let url;
  try { url = new URL(value); } catch { return null; }
  if (!["https:", "http:"].includes(url.protocol) || url.username || url.password || url.port) return null;
  const path = url.pathname.split("/").filter(Boolean);
  let id;
  if (url.hostname === "youtu.be" && path.length === 1) id = path[0];
  if (["youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"].includes(url.hostname)) {
    if (url.pathname === "/watch") id = url.searchParams.get("v");
    if (path.length === 2 && ["shorts", "embed", "live"].includes(path[0])) id = path[1];
  }
  if (!/^[\w-]{11}$/.test(id || "")) return null;
  const time = url.searchParams.get("t") || url.searchParams.get("start") || "";
  const stamp = time.match(/^(?:(\d+)h)?(?:(\d+)m)?(\d+)s?$/);
  const start = stamp ? Number(stamp[1] || 0)*3600 + Number(stamp[2] || 0)*60 + Number(stamp[3]) : 0;
  return {id, start: Number.isSafeInteger(start) ? start : 0};
}

function appendYoutubePlayers(target) {
  const links = Array.from(target.querySelectorAll("a[href]"), a => a.href);
  const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const text = walker.currentNode;
    if (text.parentElement.closest("a, pre, code")) continue;
    for (const match of text.textContent.matchAll(/https?:\/\/[^\s<>"'()]+/gi)) {
      links.push(match[0].replace(/[.,!?;:\]\}]+$/, ""));
    }
  }
  const seen = new Set();
  for (const link of links) {
    const video = youtubeVideo(link);
    if (!video || seen.has(video.id)) continue;
    seen.add(video.id);
    const card = node("div", "youtube-card");
    const external = node("a", "", "유튜브에서 열기");
    external.href = "https://www.youtube.com/watch?v=" + video.id + (video.start ? "&t=" + video.start : "");
    external.target = "_blank";
    external.rel = "noopener noreferrer";
    if (!maruiAndroid || navigator.userAgent.includes("MaruiAndroidYouTube")) {
      const button = node("button", "", "채팅에서 재생");
      button.type = "button";
      button.addEventListener("click", () => {
        const frame = document.createElement("iframe");
        frame.title = "YouTube 동영상 플레이어";
        frame.referrerPolicy = "strict-origin-when-cross-origin";
        frame.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
        frame.allowFullscreen = true;
        const url = new URL("https://www.youtube-nocookie.com/embed/" + video.id);
        url.searchParams.set("playsinline", "1");
        url.searchParams.set("autoplay", "1");
        if (video.start) url.searchParams.set("start", video.start);
        frame.src = url.href;
        button.replaceWith(frame);
      });
      card.append(button);
    }
    card.append(external);
    target.append(card);
  }
}

function renderMessage(target, source) {
  messageSources.set(target, source);
  if (!markdown) {
    target.textContent = source;
    return;
  }
  target.innerHTML = markdown.render(source);
  for (const code of target.querySelectorAll("pre > code")) {
    const pre = code.parentElement;
    const block = node("div", "message-code-block");
    const copy = node("button", "block-copy", "복사하기");
    const icon = node("span", "copy-icon");
    icon.setAttribute("aria-hidden", "true");
    copy.prepend(icon);
    bindMessageCopy(copy, code, "블록 내용");
    pre.replaceWith(block);
    block.append(copy, pre);
  }
  appendYoutubePlayers(target);
}

async function loadImage(item) {
  if (!item) return;
  if (item.src) return item.src;
  if (item.pending) return item.pending;
  item.pending = (async () => {
    try {
      item.label.textContent = "불러오는 중";
      const response = await request(item.file.url, { signal: item.controller.signal });
      item.blob = await response.blob();
      if (item.controller.signal.aborted) return;
      item.src = URL.createObjectURL(item.blob);
      item.preview.src = item.src;
      item.preview.hidden = false;
      item.label.hidden = true;
      return item.src;
    } catch (error) {
      item.label.textContent = "다시 불러오기";
      throw error;
    } finally {
      item.pending = null;
    }
  })();
  return item.pending;
}

function appendImages(article, files, assistant) {
  const images = files.filter((file) => file.kind === "image" && (file.url || file.frames?.[0]));
  if (!images.length) return;
  const gallery = node("div", "message-images");
  for (const file of images) {
    const button = node("button", "image-thumb");
    button.type = "button";
    button.setAttribute("aria-label", file.name + " 전체화면 보기");
    const label = node("span", "", "사진");
    const preview = node("img");
    preview.alt = "";
    preview.hidden = true;
    button.append(label, preview);
    gallery.append(button);
    const item = { file, assistant, preview, label, controller: new AbortController() };
    previews.set(button, item);
    if (file.frames?.[0]) {
      const bytes = Uint8Array.from(atob(file.frames[0]), (character) => character.charCodeAt(0));
      item.src = URL.createObjectURL(new Blob([bytes], { type: "image/jpeg" }));
      preview.src = item.src;
      preview.hidden = false;
      label.hidden = true;
    } else lazyImages.observe(button);
    button.addEventListener("click", () => void openImage(item));
  }
  article.append(gallery);
}

window.addEventListener("message", event => {
  if (event.origin !== "null" || event.data?.type !== "marui-preview-height") return;
  const height = event.data.height;
  if (!Number.isSafeInteger(height) || height < 1) return;
  for (const frame of document.querySelectorAll("iframe.reply-preview")) {
    if (frame.contentWindow === event.source) {
      // Include the border in the outer height; keep layout messages scoped to their sender.
      frame.style.height = (height + 2) + "px";
      break;
    }
  }
});

// Sandbox frames receive presentation values only, never chat data or credentials.
function sendCardTheme(frame) {
  const root = document.documentElement;
  const style = getComputedStyle(root);
  const tokens = ["bg", "surface", "border", "text", "muted", "accent", "accentFg", "accentSoft", "userBubble"];
  frame.contentWindow?.postMessage({
    type: "marui-card-theme", mode: root.dataset.mode,
    colors: Object.fromEntries(tokens.map(key => [key, style.getPropertyValue("--" + key).trim()])),
    font: getComputedStyle(document.body).fontFamily, size: style.fontSize,
  }, "*");
}

function syncCardThemes() {
  document.querySelectorAll("iframe.reply-preview").forEach(sendCardTheme);
}
window.addEventListener("marui-theme-change", syncCardThemes);

const interactiveErrors = {
  service_not_active: "가계부 서비스와 해당 서비스의 러너 연결을 확인하세요.",
  skill_operation_denied: "키 권한과 가계부 서비스에 연결된 스킬을 확인하세요.",
  sheet_period_mismatch: "거래일과 장부의 회계 기간이 다릅니다. 날짜와 문서를 확인하세요.",
  invalid_amount: "금액을 1원부터 10억원 사이의 정수로 입력하세요.",
  card_state_conflict: "다른 화면에서 변경했습니다. 새로고침 후 확인하세요.",
  draft_expired: "초안이 만료됐습니다. 수정 후 다시 확인하세요.",
  write_needs_verification: "저장 여부 확인이 필요합니다. 같은 초안에서 다시 확인하세요.",
  draft_needs_verification: "시트에서 거래를 찾지 못했습니다. 중복 방지를 위해 다시 쓰지 않았습니다.",
  runner_disconnected: "이 대화의 Ubuntu runner 연결을 확인하세요.",
  preview_stream_unavailable: "영상 소스, runner의 외부 네트워크 설정 및 FFmpeg 설치를 확인하세요.",
  preview_busy: "현재 실행 중인 작업이나 영상이 있습니다.",
  preview_already_requested: "이미 전달한 요청입니다. 실행 상태를 확인하세요.",
  preview_result_unknown: "응답 시간이 초과됐습니다. 실행 상태를 확인하세요.",
};

async function playPreviewStream(url, image, signal) {
  const response = await request(url + "/live", {method: "POST", signal});
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  let objectUrl;
  try {
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      pending += decoder.decode(value, {stream: true});
      let newline;
      while ((newline = pending.indexOf("\n")) !== -1) {
        const bytes = Uint8Array.from(atob(pending.slice(0, newline)), c => c.charCodeAt(0));
        pending = pending.slice(newline + 1);
        const next = URL.createObjectURL(new Blob([bytes], {type: "image/jpeg"}));
        image.src = next;
        if (objectUrl) URL.revokeObjectURL(objectUrl);
        objectUrl = next;
      }
      if (pending.length > 700000) throw new Error("영상 프레임을 읽을 수 없습니다.");
    }
  } finally {
    await reader.cancel().catch(() => {});
    image.removeAttribute("src");
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  }
}

function appendInteractiveControls(entry, file, frame) {
  const details = node("details", "interactive-controls");
  details.append(node("summary", "", "실행 및 실시간 보기"));
  const panel = node("div");
  const output = node("pre", "interactive-result");
  output.setAttribute("role", "status");
  details.append(panel, output);
  entry.append(details);
  let loaded = false;
  let live;
  const stop = () => live?.abort();

  function actionControl(action) {
    const form = node("form");
    const inputs = new Map();
    for (const field of action.inputs) {
      const label = node("label", "", field.label);
      const input = node("input");
      input.maxLength = 4096;
      label.append(input);
      form.append(label);
      inputs.set(field.id, input);
    }
    const button = node("button", "", action.label);
    button.type = "submit";
    form.append(button);
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (button.disabled) return;
      button.disabled = true;
      output.textContent = "runner에서 실행 중…";
      try {
        const result = await api(file.url + "/actions/" + action.id, "POST", {
          request_id: newRequestId(),
          inputs: Object.fromEntries(Array.from(inputs, ([key, input]) => [key, input.value])),
        });
        output.textContent = JSON.stringify(result, null, 2);
        frame?.contentWindow?.postMessage({type: "marui-action-result", id: action.id, result}, "*");
      } catch (error) {
        output.textContent = interactiveErrors[error.code] || describe(error);
      } finally {
        button.disabled = false;
      }
    });
    return form;
  }

  function streamControl(stream) {
    const image = node("img", "reply-preview");
    image.alt = stream.label;
    image.hidden = true;
    const button = node("button", "", stream.label + " · 실시간 보기");
    button.type = "button";
    button.addEventListener("click", async () => {
      if (live) return stop();
      live = new AbortController();
      const observer = new MutationObserver(() => { if (!details.isConnected) stop(); });
      observer.observe(document.body, {childList: true, subtree: true});
      window.addEventListener("pagehide", stop);
      button.textContent = "영상 닫기";
      output.textContent = "영상 연결 중…";
      image.onload = () => { image.hidden = false; if (output.textContent === "영상 연결 중…") output.textContent = ""; };
      try {
        await playPreviewStream(file.url, image, live.signal);
        output.textContent = "영상 연결이 종료됐습니다.";
      } catch (error) {
        output.textContent = live.signal.aborted ? "" : interactiveErrors[error.code] || describe(error);
      } finally {
        observer.disconnect();
        window.removeEventListener("pagehide", stop);
        live = null;
        image.hidden = true;
        button.textContent = stream.label + " · 실시간 보기";
      }
    });
    panel.append(button, image);
  }

  details.addEventListener("toggle", async () => {
    if (!details.open) return stop();
    if (loaded) return;
    loaded = true;
    try {
      const view = await api(file.url + "/controls");
      if (!view.inline) panel.append(...view.actions.map(actionControl));
      if (view.stream) streamControl(view.stream);
    } catch (error) {
      loaded = false;
      output.textContent = describe(error);
    }
  });
}

const cardFrames = new WeakMap();

function cardButton(label, action) {
  const button = node("button", "", label);
  button.type = "button";
  button.addEventListener("click", action);
  return button;
}

function approveCard(target, action, inputs) {
  return new Promise(resolve => {
    const box = node("section", "card-approval");
    const end = approved => {
      clearTimeout(timer);
      box.remove();
      resolve(approved && target.isConnected);
    };
    const timer = setTimeout(() => end(false), 60000);
    box.append(node("strong", "", "러너에서 Python 실행 · " + action.label));
    for (const field of action.inputs) box.append(node("p", "", field.label + " · " + inputs[field.id]));
    box.append(cardButton("취소", () => end(false)), cardButton("실행 확인", () => end(true)));
    target.append(box);
    box.scrollIntoView({block:"nearest"});
  });
}

async function runCardMessage(card, method, payload) {
  const {file, target} = card;
  if (method === "load") {
    const response = await api(file.url + "/state");
    card.revision = response.revision;
    return response.state;
  }
  if (method === "save") {
    const response = await api(file.url + "/state", "PUT", {revision:card.revision, state:payload});
    card.revision = response.revision;
    return true;
  }
  if (method !== "invoke") throw new Error("invalid_preview_action");
  const view = await api(file.url + "/controls");
  const action = view.actions.find(item => item.id === payload?.id);
  const inputs = payload?.inputs;
  if (!action || !inputs || Object.keys(inputs).length !== action.inputs.length ||
      action.inputs.some(f => typeof inputs[f.id] !== "string" || inputs[f.id].length > 4096))
    throw new Error("invalid_preview_action");
  if (!target.isConnected || !await approveCard(target, action, inputs)) throw new Error("cancelled");
  const key = "marui.pending." + file.url + "/" + action.id;
  const bytes = new TextEncoder().encode(JSON.stringify(action.inputs.map(f => inputs[f.id])));
  // Without Web Crypto, let the Gateway compare input hashes on retry.
  const hash = crypto.subtle ? Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))).join(".") : null;
  const previous = JSON.parse(sessionStorage.getItem(key) || "null");
  const request_id = previous?.hash === hash ? previous.request_id : newRequestId();
  sessionStorage.setItem(key, JSON.stringify({hash, request_id}));
  target.textContent = "실행 중…";
  try {
    const result = await api(file.url + "/actions/" + action.id, "POST", {inputs, request_id});
    sessionStorage.removeItem(key);
    return result;
  } catch (error) {
    // A different payload was rejected before execution. Require another explicit click.
    if (hash === null && error.code === "idempotency_conflict") sessionStorage.removeItem(key);
    throw error;
  } finally { target.textContent = ""; }
}

window.addEventListener("message", async event => {
  if (event.origin !== "null" || event.data?.type !== "marui-card" || !event.ports[0]) return;
  const frame = Array.from(document.querySelectorAll("iframe.reply-preview")).find(f => f.contentWindow === event.source);
  const card = cardFrames.get(frame);
  if (!card) return;
  const port = event.ports[0];
  if (card.busy) return port.postMessage({error:"preview_busy"});
  card.busy = true;
  try {
    const value = await runCardMessage(card, event.data.method, event.data.payload);
    port.postMessage({value});
  } catch (e) {
    const code = e.code || e.message;
    if (event.data.method === "invoke" && code !== "cancelled")
      card.target.textContent = interactiveErrors[code] || describe(e);
    port.postMessage({error:code});
  } finally { card.busy = false; port.close(); }
});

function expenseCard(entry, file) {
  const root = node("section", "expense-card");
  const form = node("form");
  const fields = {};
  function field(name, title, choices, type = "text") {
    const label = node("label", "", title);
    const input = node(choices ? "select" : "input");
    if (choices) for (const value of choices) input.add(new Option(value, value));
    else input.type = type;
    input.required = name !== "memo" && name !== "spreadsheet";
    input.name = name;
    fields[name] = input;
    label.append(input);
    form.append(label);
    return input;
  }
  const doc = field("spreadsheet", "저장할 문서", []);
  doc.parentElement.hidden = true;
  const date = field("date", "거래일", null, "date");
  date.value = new Date(Date.now()+32400000).toISOString().slice(0,10);
  const payment = field("payment_method", "결제수단", ["생활비통장","기타"]);
  field("category", "분류", ["공동 식비","생활용품","관리비","OTT 및 통신비","기름값","여행비","비상금","보험","기타"]);
  const amount = field("amount", "금액 (원)", null, "number");
  amount.min = "1"; amount.max = "1000000000"; amount.inputMode = "numeric";
  field("item", "항목").maxLength = 120;
  field("memo", "메모 (선택)").maxLength = 400;
  const submit = node("button", "", "업로드 내용 확인");
  submit.type = "submit";
  form.append(submit);
  const review = node("div", "expense-review");
  const status = node("p");
  status.setAttribute("role","status");
  const summary = node("div", "expense-summary");
  const refresh = cardButton("새로고침", () => run("refresh"));
  root.append(node("strong", "", "공동생활비"), form, review, status, summary, refresh);
  entry.append(root);
  let state = {}, busy = false, pending;
  const won = value => Number(value).toLocaleString("ko-KR") + "원";
  function render() {
    review.replaceChildren();
    form.hidden = Boolean(state.draft);
    const saved = state.receipt;
    if (saved && !doc.value && saved.entry.spreadsheet_id && !doc.options.length) {
      doc.add(new Option(saved.entry.spreadsheet_id, saved.entry.spreadsheet_id));
      date.value = saved.entry.date;
    }
    if (saved) review.append(node("p","", "저장 확인 완료 · " + saved.entry.item + " " + won(saved.entry.amount) + " · " + saved.range));
    if (!state.draft) return;
    const e = state.draft.entry;
    date.value = e.date;
    if (e.payment_method && ![...payment.options].some(opt => opt.value === e.payment_method)) {
      payment.add(new Option(e.payment_method, e.payment_method));
    }
    for (const [key,input] of Object.entries(fields)) if (e[key] != null) input.value = e[key];
    review.append(node("strong","","Google Sheets에 저장할 내용"),
      node("p","",[e.date,e.item,won(e.amount),e.category,e.payment_method,e.settlement_status,e.memo].filter(Boolean).join(" · ")),
      node("p","",e.tab + " · 문서 끝자리 " + e.spreadsheet_id.slice(-6)),
      cardButton("수정", () => run("cancel")), cardButton("확인하고 저장", () => run("confirm")));
  }
  async function send(operation, inputs) {
    const signature = JSON.stringify([operation,inputs]);
    if (!pending || pending.signature !== signature) pending = {signature, request_id:newRequestId()};
    const result = await api(file.url + "/expense/" + operation, "POST", {request_id:pending.request_id, inputs});
    pending = null;
    return result;
  }
  async function reload() {
    const before = state.draft;
    state = (await api(file.url + "/state")).state;
    if (before && state.receipt) fields.item.value = fields.amount.value = fields.memo.value = "";
    render();
  }
  async function updateSummary() {
    const input = {date:date.value, spreadsheet:state.draft?.entry.spreadsheet_id || doc.value};
    const result = await send("refresh", input);
    if (result.payment_methods?.length) {
      const selected = state.draft?.entry.payment_method || payment.value;
      payment.replaceChildren(...result.payment_methods.map(value => new Option(value, value)));
      if (result.payment_methods.includes(selected)) payment.value = selected;
    }
    doc.replaceChildren(new Option("문서를 선택하세요",""));
    for (const d of result.documents) {
      const label = d.title || (d.spreadsheet_id === result.selected && result.summary ?
        "공동생활비 · …" + d.spreadsheet_id.slice(-6) : "문서 · …" + d.spreadsheet_id.slice(-6));
      doc.add(new Option(label,d.spreadsheet_id));
    }
    doc.value = result.selected || "";
    doc.parentElement.hidden = result.documents.length < 2;
    doc.required = !doc.parentElement.hidden;
    const s = result.summary;
    if (!s) { summary.textContent = result.documents.length ? "저장할 문서를 선택하세요." : "연결된 문서가 없습니다."; return; }
    summary.replaceChildren(node("small","",s.period),node("strong","","회계월 합계  " + won(s.total)));
    for (const item of s.recent) summary.append(node("div","",[item.date,item.item,won(item.amount)].join(" · ")));
  }
  async function run(op) {
    if (busy) return;
    busy = true;
    const values = Object.fromEntries(new FormData(form));
    root.querySelectorAll("button,input,select").forEach(el => el.disabled = true);
    status.textContent = {confirm:"저장 후 시트를 확인하고 있습니다…",prepare:"입력 내용을 확인하고 있습니다…"}[op] || "불러오는 중…";
    try {
      if (op === "refresh") await reload();
      else {
        const d = state.draft;
        state = await send(op, op === "prepare" ? values : {draft_id:d.draft_id,version:String(d.version)});
        if (state.receipt) fields.item.value = fields.amount.value = fields.memo.value = "";
        render();
      }
      status.textContent = "";
      if (op === "refresh" || state.receipt) {
        summary.textContent = "시트 조회 중…";
        try { await updateSummary(); }
        catch (e) { summary.textContent = "합계 조회 실패 · " + (interactiveErrors[e.code] || describe(e)); }
      }
    } catch (e) {
      if (op !== "refresh") await reload().catch(() => {});
      if (op === "confirm" && state.receipt) {
        await updateSummary().catch(error => { summary.textContent = "합계 조회 실패 · " + describe(error); });
      }
      status.textContent = state.receipt && op === "confirm" ? "" :
        interactiveErrors[e.code] || (op === "confirm" ? "저장 여부를 확인하세요. " : "") + describe(e);
    } finally {
      root.querySelectorAll("button,input,select").forEach(el => el.disabled = false);
      busy = false;
    }
  }
  form.addEventListener("submit", e => { e.preventDefault(); run("prepare"); });
  doc.onchange = date.onchange = () => { if (date.value) run("refresh"); };
  const observer = new IntersectionObserver(entries => {
    if (entries.some(item => item.isIntersecting)) { observer.disconnect(); run("refresh"); }
  });
  observer.observe(root);
}

function paperclipIcon() {
  return svgIcon(["m20.8 11.6-9.2 9.2a6 6 0 0 1-8.5-8.5L13.7 1.7a4 4 0 0 1 5.7 5.7L8.8 18a2 2 0 0 1-2.8-2.8l9.9-9.9"]);
}

let attachmentListSequence = 0;

function appendDownloads(article, files = []) {
  article.querySelector(".message-downloads")?.remove();
  const attachments = files.filter((file) => file.kind === "file"
    && /^\/v1\/sessions\/sess_[a-f0-9]{32}\/turns\/turn_[a-f0-9]{32}\/artifacts\/\d+$/.test(file.url));
  if (!attachments.length) return;
  const list = node("ul", "message-downloads");
  list.setAttribute("aria-label", "답변 첨부 파일");
  const links = [];
  const seenNames = new Map();
  for (const file of attachments) {
    const version = (seenNames.get(file.name) || 0) + 1;
    seenNames.set(file.name, version);
    const duplicateName = attachments.some(other => other !== file && other.name === file.name);
    const label = file.name + (duplicateName ? " (" + version + "번째 파일)" : "");
    const entry = node("li");
    const link = node("a", "attachment-link");
    link.setAttribute("aria-label", label + " 다운로드");
    link.append(paperclipIcon(), node("span", "", label));
    if (nativeFileDownloads) {
      link.href = "/conversions/file-action?" + new URLSearchParams({ file: file.url });
    } else {
      link.href = file.url;
      link.download = file.name;
    }
    if (file.preview_unavailable) {
      entry.append(node("p", "preview-error", "미리보기 전용입니다. 실행 형식이나 러너 연결을 확인해야 합니다. 이 화면에서는 저장할 수 없습니다."));
    }
    if (file.template === "shared_expense" && file === attachments.find(a => a.template === "shared_expense")) {
      entry.dataset.previewWidth = "medium";
      expenseCard(entry, file);
    } else if (file.template === "shared_expense" || (file.name === "index.html" && attachments.some(a => a.legacy_card))) {
      // Preserve the source download without mounting the old simulated form.
    } else if (file.preview === "interactive" && file.preview_has_html === false) {
      entry.dataset.previewWidth = file.preview_width || "medium";
      appendInteractiveControls(entry, file, null);
    } else if (["ui", "interactive", "audio", "video", "image"].includes(file.preview)) {
      const preview = document.createElement(({ui: "iframe", interactive: "iframe", image: "img"})[file.preview] || file.preview);
      entry.dataset.previewWidth = file.preview_width || "medium";
      preview.className = "reply-preview";
      preview.setAttribute("aria-label", label);
      if (preview.tagName === "IFRAME") {
        preview.title = label;
        preview.addEventListener("load", () => {
          sendCardTheme(preview);
          preview.contentWindow?.postMessage("marui-measure-preview", "*");
        });
        preview.setAttribute("sandbox", "allow-scripts");
        preview.referrerPolicy = "no-referrer";
        preview.loading = "lazy";
      } else if (file.preview === "image") {
        preview.alt = label;
        preview.addEventListener("error", () => preview.parentElement?.replaceWith(node("p", "preview-error", "사진 미리보기를 열 수 없습니다. 원본을 다운로드해 주세요.")));
        preview.loading = "lazy";
      } else {
        preview.controls = true;
        preview.preload = "none";
        preview.setAttribute("playsinline", "");
        preview.addEventListener("error", () => {
          if (!entry.querySelector(".preview-error")) {
            entry.append(node("p", "preview-error", "재생할 수 없습니다. 파일을 내려받아 열어주세요."));
          }
        });
      }
      preview.src = file.url + "?preview=true";
      if (file.preview === "image") {
        const button = node("button", "file-image-preview");
        button.type = "button";
        button.setAttribute("aria-label", label + " 전체화면 보기");
        button.append(preview);
        button.addEventListener("click", () => void openImage({ file, assistant: true, controller: new AbortController() }));
        entry.append(button);
      } else entry.append(preview);
      if (file.preview === "interactive" && file.inline) {
        const target = node("div", "card-status");
        target.setAttribute("role", "status");
        entry.append(target);
        cardFrames.set(preview, {file, target, revision:0});
        if (file.has_stream) appendInteractiveControls(entry, file, preview);
      } else if (file.preview === "interactive") appendInteractiveControls(entry, file, preview);
    }
    links.push(link);
    if (entry.childElementCount) list.append(entry);
  }
  // Only the links collapse. Keep the card mounted so input and media state survive.
  let destination = list;
  if (list.querySelector("[data-preview-width]")) {
    const group = node("li", "card-attachments");
    const panel = node("ul", "card-file-list");
    panel.id = "card-files-" + (++attachmentListSequence);
    panel.hidden = true;
    const toggle = cardButton("첨부 파일", () => {
      panel.hidden = !panel.hidden;
      toggle.setAttribute("aria-expanded", String(!panel.hidden));
    });
    toggle.className = "card-files-toggle";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", panel.id);
    group.append(toggle, panel);
    list.append(group);
    destination = panel;
  }
  for (const link of links) {
    const item = node("li");
    item.append(link);
    destination.append(item);
  }
  article.append(list);
}

async function openImage(item) {
  const viewer = el("image-viewer");
  viewedImage = item;
  el("image-title").textContent = item.file.name;
  el("full-image").alt = item.file.name;
  el("image-save").hidden = el("image-share").hidden = true;
  notice("image-status");
  viewer.showModal();
  try {
    const attachment = item.file.kind === "file";
    const src = attachment ? item.file.url + "?preview=true" : await loadImage(item);
    if (!src || viewedImage !== item || !viewer.open) return;
    el("full-image").src = src;
    if (attachment) {
      await el("full-image").decode();
      if (!maruiAndroid) {
        const response = await request(item.file.url + "?original_image=true", { signal: item.controller.signal });
        item.blob = await response.blob();
      }
      if (viewedImage !== item || !viewer.open) return;
    }
    el("image-save").hidden = el("image-share").hidden = !item.assistant;
  } catch {
    if (viewedImage === item && viewer.open) notice("image-status", "사진을 불러오지 못했습니다. 닫은 뒤 다시 열어 주세요.");
  }
}

async function imageAction(action) {
  const item = viewedImage;
  if (!item?.assistant) return;
  if (maruiAndroid) {
    if (item.file.kind === "file" && !navigator.userAgent.includes("MaruiAndroidArtifactImages")) {
      if (action === "save" && nativeFileDownloads) location.assign("/conversions/file-action?" + new URLSearchParams({ file: item.file.url }));
      else notice("image-status", "첨부 사진을 공유하려면 마루이 앱을 2.11 이상으로 업데이트하세요.");
      return;
    }
    location.assign("/conversions/image-action?" + new URLSearchParams({ action, image: item.file.url }));
    return;
  }
  if (!item.blob) return;
  if (action === "save") {
    const link = node("a");
    link.href = item.file.kind === "file" ? item.file.url : item.src;
    link.download = item.file.name;
    document.body.append(link);
    link.click();
    link.remove();
    return;
  }
  const file = new File([item.blob], item.file.name, { type: item.blob.type });
  try {
    if (navigator.canShare?.({ files: [file] })) {
      await navigator.share({ files: [file] });
      return;
    }
    if (!navigator.clipboard?.write || typeof ClipboardItem !== "function") throw new Error();
    const canvas = document.createElement("canvas");
    const image = el("full-image");
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    canvas.getContext("2d").drawImage(image, 0, 0);
    await navigator.clipboard.write([new ClipboardItem({ "image/png": new Promise((resolve, reject) =>
      canvas.toBlob((blob) => blob ? resolve(blob) : reject(new Error()), "image/png")) })]);
    notice("image-status", "이미지를 복사했습니다. 공유할 곳에 붙여넣으세요.");
  } catch (error) {
    if (error.name !== "AbortError") notice("image-status", "이 브라우저에서는 이미지를 바로 공유할 수 없습니다. 저장한 뒤 공유하세요.");
  }
}

function setMessageTime(message, timestamp) {
  const label = message.parentElement.querySelector(".message-time");
  const date = timestamp ? new Date(timestamp) : null;
  label.hidden = !date || !Number.isFinite(date.getTime());
  if (!label.hidden) {
    label.dateTime = date.toISOString();
    label.textContent = messageTime.format(date);
  }
}

function responseTime(turn) {
  if (turn.service_batch) return turn.service_batch.completed_at;
  if (turn.service_forward) return turn.service_forward.completed_at;
  return turn.marui_forward ? turn.marui_forward.completed_at : turn.completed_at;
}

function bindMessageCopy(button, text, label) {
  button.type = "button";
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(messageSources.get(text) ?? text.textContent);
      showFeedback(label + "을 복사했습니다.");
    } catch {
      const range = document.createRange();
      range.selectNodeContents(text);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      if (text.matches("pre > code") && document.execCommand?.("copy")) {
        selection.removeAllRanges();
        showFeedback(label + "을 복사했습니다.");
      } else {
        showFeedback("선택한 " + label + "을 직접 복사하세요.");
      }
    }
  });
}

function appendMessage(role, content, files = [], timestamp) {
  const article = node("article", "message " + role);
  const header = node("header", "", role === "user" ? "나" : names[selected?.backend] || "응답");
  const timeEl = node("time", "message-time");
  const text = node("div", "content");
  renderMessage(text, content);
  if (role === "assistant") {
    const footer = node("footer", "message-footer");
    const copy = node("button", "plain-icon message-copy");
    copy.title = "답변 복사";
    copy.setAttribute("aria-label", "답변 복사");
    const icon = node("span", "copy-icon");
    icon.setAttribute("aria-hidden", "true");
    copy.append(icon);
    bindMessageCopy(copy, text, "답변");
    footer.append(timeEl, copy);
    article.append(header, text, footer);
  } else {
    header.append(timeEl);
    if (role === "user" && content?.trim()) {
      const copy = window.actionIcon(node("button", "message-copy"), "copy", "보낸 내용 복사");
      bindMessageCopy(copy, text, "보낸 내용");
      header.append(copy);
    }
    article.append(header, text);
  }
  setMessageTime(text, timestamp);
  if (role === "user" && files.length) {
    const list = node("ul", "attachment-list");
    for (const file of files) {
      if (file.kind !== "image" || !(file.url || file.frames?.[0])) list.append(node("li", "", file.name));
    }
    if (list.childElementCount) article.append(list);
  }
  appendImages(article, files, role === "assistant");
  el("messages").append(article);
  el("welcome").hidden = true;
  return text;
}

let followLatest = true;
let programmaticScroll = false;
function scrollToEnd() {
  const history = el("history");
  followLatest = true;
  history.classList.add("follow-latest");
  programmaticScroll = true;
  history.scrollTop = history.scrollHeight;
  requestAnimationFrame(() => { programmaticScroll = false; });
}

function resendIcon() {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("width", "14");
  svg.setAttribute("height", "14");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2.1");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M21 12a9 9 0 1 1-2.64-6.36L21 8M21 3v5h-5");
  svg.append(path);
  return svg;
}

async function retryFailedTurn(turn, input, failedRow, assistantArticle) {
  if (isCurrentBusy() || !selected) return;
  const sid = selected.session_id;
  const token = viewToken;
  sending = true;
  showFeedback();
  updateControls();
  try {
    const base = sessionPath(sid);
    if (["closed", "expired"].includes(selected.status)) {
      selected = { ...selected, ...await api(base + "/resume", "POST") };
      remember(selected);
      renderDetails();
    }
    const next = await api(base + "/turns/" + encodeURIComponent(turn.turn_id) + "/retry", "POST", undefined,
      { "Idempotency-Key": newRequestId() });
    markTurnRetried(turn.turn_id);
    if (failedRow?.isConnected) failedRow.remove();
    if (assistantArticle?.isConnected) assistantArticle.remove();
    let userEl = null;
    let textEl = null;
    if (token === viewToken && selected?.session_id === sid) {
      userEl = appendMessage("user", input.content, input.attachments, next.created_at).parentElement;
      textEl = appendMessage("assistant", "");
    }
    sending = false;
    void startBackgroundTurn(sid, next.turn_id, next.status, input, { userEl, textEl });
  } catch (error) {
    if (error.status === 401) window.location.reload();
    else showFeedback(describe(error), true);
  } finally {
    sending = false;
    updateControls();
  }
}

function showClarification(text, turn) {
  const prompt = turn.message?.clarification;
  const article = text.parentElement;
  if (!prompt || !turn.turn_id || isServiceChannel() || article.querySelector(".clarification")) return;
  const form = node("form", "clarification");
  const group = node("fieldset");
  group.append(node("legend", "", prompt.question));
  for (const label of prompt.options) {
    const row = node("label", "clarification-option");
    const radio = node("input");
    radio.type = "radio";
    radio.name = "choice";
    radio.value = label;
    row.append(radio, node("span", "", label));
    group.append(row);
  }
  const extra = node("label", "clarification-note", "추가 의견");
  const note = node("textarea");
  note.rows = 2;
  extra.append(note);
  const submit = node("button", "", "답변 보내기");
  submit.type = "submit";
  submit.disabled = true;
  group.append(extra, submit);
  form.append(group);
  form.oninput = () => { submit.disabled = !(form.elements.choice.value || note.value.trim()); };
  form.onsubmit = event => {
    event.preventDefault();
    if (article !== el("messages").querySelector(".message:last-of-type") || el("send").disabled || sending || isCurrentBusy()) return;
    const choice = form.elements.choice.value;
    const opinion = note.value.trim();
    if (!choice && !opinion) return;
    const reply = choice && opinion ? choice + "\n\n추가 의견: " + opinion : choice || opinion;
    group.disabled = true;
    void run(async () => {
      try {
        await sendMessage(reply, { clarificationTurn: turn.turn_id });
      } finally {
        group.disabled = false;
      }
    });
  };
  text.after(form);
}

function showTurnOutcome(text, turn, input, userArticle = null) {
  if (turn.status === "completed") showClarification(text, turn);
  showTurnDeliveries(text, turn);
  showWorkResult(text, turn);
  if (turn.schedule) window.scheduleUI?.card(text.parentElement, turn.schedule);
  const canRetry = retryable.has(turn.status);
  const details = (turn.notices || []).map((code) => toolNotices[code]).filter(Boolean);
  const assistantArticle = text.parentElement;
  if (details.length) {
    const noticeBox = node("div", "turn-notices");
    noticeBox.setAttribute("role", "status");
    for (const detail of details) noticeBox.append(node("p", "muted", detail));
    assistantArticle.append(noticeBox);
  }
  if (!canRetry) return;

  const headline = errors[turn.error] || "응답을 완료하지 못했습니다.";
  if (turn.status !== "cancelled") {
    const detail = turn.backend_message;
    const reason = detail || (turn.error ? "오류 코드 · " + turn.error : "");
    const box = node("div", "turn-error");
    box.setAttribute("role", "status");
    box.append(node("div", "", headline));
    if (reason) box.append(node("div", "provider-message", reason));
    text.append(box);
    messageSources.set(text, [messageSources.get(text), headline, reason].filter(Boolean).join("\n\n"));
  }
  const hasAssistantBody = Boolean(messageSources.get(text) || turn.message?.images?.length
    || turn.message?.attachments?.length || details.length);
  const badge = node("span", "send-failure");
  badge.setAttribute("role", "status");
  const icon = node("span", "send-failure-icon");
  icon.setAttribute("role", "img");
  icon.setAttribute("aria-label", "전송 실패 · " + headline);
  icon.title = headline;
  badge.append(icon);

  let failedContainer = userArticle;
  if (userArticle?.isConnected) {
    const row = node("div", "failed-row");
    userArticle.before(row);
    row.append(badge, userArticle);
    failedContainer = row;
    if (!hasAssistantBody) assistantArticle.remove();
    else {
      const copyBtn = assistantArticle.querySelector(".message-copy");
      if (copyBtn && !messageSources.get(text) && !turn.message?.images?.length) copyBtn.hidden = true;
    }
  } else {
    badge.append(node("span", "send-failure-text", headline));
    assistantArticle.append(badge);
    const copyBtn = assistantArticle.querySelector(".message-copy");
    if (copyBtn && !messageSources.get(text) && !turn.message?.images?.length) copyBtn.hidden = true;
  }

  if (input?.content) {
    const retry = node("button", "retry-turn");
    retry.type = "button";
    retry.title = "재전송 · " + headline;
    retry.setAttribute("aria-label", "재전송");
    retry.disabled = isCurrentBusy();
    retry.append(resendIcon());
    retry.addEventListener("click", () => void retryFailedTurn(turn, input, failedContainer, assistantArticle));
    badge.append(retry);
  }
}

function removeTurnMessages(turnId) {
  for (const message of el("messages").querySelectorAll(`[data-turn-id="${CSS.escape(turnId)}"]`)) {
    (message.closest(".failed-row") || message).remove();
  }
}

function isPromptCollapsed() {
  return el("composer").classList.contains("is-collapsed");
}

function setPromptCollapsed(collapsed) {
  if (collapsed && !el("messages").firstElementChild) return;
  if (collapsed) closePicker();
  el("composer").classList.toggle("is-collapsed", collapsed);
  el("prompt-wrap").inert = collapsed;
  const send = el("send");
  const label = collapsed ? "입력창 열기" : "보내기";
  send.title = label;
  send.setAttribute("aria-label", label);
}

let scrollHistoryAfterExpandUntil = 0;

function syncVisualViewport() {
  const appOpen = !el("app").hidden;
  document.body.classList.toggle("chat-viewport-lock", appOpen);
  const vv = window.visualViewport;
  if (!vv) return;
  const height = Math.max(200, Math.round(vv.height));
  const offsetTop = Math.max(0, Math.round(vv.offsetTop));
  document.body.style.setProperty("--viewport-height", `${height}px`);
  document.body.style.setProperty("--viewport-offset-top", `${appOpen ? offsetTop : 0}px`);
  const keyboardOpen = window.innerHeight - vv.height > 120;
  document.body.classList.toggle("keyboard-open", keyboardOpen);
  if (appOpen && window.scrollY !== 0) {
    window.scrollTo(0, 0);
  }
  if (Date.now() <= scrollHistoryAfterExpandUntil) {
    scrollToEnd();
  }
}

function expandAndFocusPrompt() {
  setPromptCollapsed(false);
  scrollHistoryAfterExpandUntil = Date.now() + 700;
  const prompt = el("prompt");
  if (prompt.disabled) {
    requestAnimationFrame(scrollToEnd);
    return;
  }
  void prompt.offsetHeight;
  prompt.focus({ preventScroll: true });
  const end = prompt.value.length;
  try {
    prompt.setSelectionRange(end, end);
  } catch {
    // Ignore selection errors on unsupported inputs.
  }
  const keepVisible = () => {
    syncVisualViewport();
    if (document.activeElement !== prompt && !prompt.disabled) {
      prompt.focus({ preventScroll: true });
    }
    scrollToEnd();
  };
  requestAnimationFrame(keepVisible);
  setTimeout(keepVisible, 240);
  setTimeout(() => {
    if (Date.now() <= scrollHistoryAfterExpandUntil) scrollToEnd();
  }, 450);
}

if (window.visualViewport) {
  window.visualViewport.addEventListener("resize", syncVisualViewport);
  window.visualViewport.addEventListener("scroll", syncVisualViewport);
  syncVisualViewport();
}

function followHistoryGestures() {
  const history = el("history");
  const atBottom = () => history.scrollHeight - history.scrollTop - history.clientHeight <= 2;
  // Remember the reader's position before layout grows, including delayed images,
  // streamed Markdown, the keyboard and the final replacement of a service answer.
  let lastHeight = history.clientHeight;
  const resize = new ResizeObserver(() => {
    lastHeight = history.clientHeight;
    if (followLatest && !atBottom()) scrollToEnd();
  });
  resize.observe(el("messages"));
  resize.observe(history);
  let lastScrollTop = history.scrollTop;
  let start;
  function readEarlier() {
    if (history.scrollTop > 0) {
      followLatest = false;
      scrollHistoryAfterExpandUntil = 0;
    }
    setPromptCollapsed(true);
  }
  history.addEventListener("scroll", () => {
    const current = history.scrollTop;
    if (atBottom()) followLatest = true;
    else if (lastHeight === history.clientHeight && current < lastScrollTop) followLatest = false;
    history.classList.toggle("follow-latest", followLatest);
    if (!followLatest) scrollHistoryAfterExpandUntil = 0;
    if (!programmaticScroll && isPromptCollapsed() && current > lastScrollTop && atBottom()) {
      setPromptCollapsed(false);
    }
    lastScrollTop = current;
  }, { passive: true });
  history.addEventListener("touchstart", (event) => {
    start = event.touches.length === 1 ? event.touches[0] : null;
  }, { passive: true });
  history.addEventListener("touchmove", (event) => {
    if (!start || event.touches.length !== 1) {
      start = null;
      return;
    }
    const touch = event.touches[0];
    const vertical = touch.clientY - start.clientY;
    const horizontal = touch.clientX - start.clientX;
    if (touch.identifier === start.identifier && Math.abs(vertical) >= 22
        && Math.abs(vertical) > 1.25 * Math.abs(horizontal)) {
      if (vertical > 0) readEarlier();
      else if (atBottom()) setPromptCollapsed(false);
      start = null;
    }
  }, { passive: true });
  for (const event of ["touchend", "touchcancel"]) {
    history.addEventListener(event, () => { start = null; }, { passive: true });
  }
  history.addEventListener("wheel", (event) => {
    if (!event.ctrlKey && Math.abs(event.deltaY) >= 4 && Math.abs(event.deltaY) > Math.abs(event.deltaX)) {
      if (event.deltaY < 0) readEarlier();
      else if (atBottom()) setPromptCollapsed(false);
    }
  }, { passive: true });
  history.addEventListener("keydown", (event) => {
    if (event.target !== history) return;
    if (["ArrowUp", "PageUp", "Home"].includes(event.key)) readEarlier();
    if (["ArrowDown", "PageDown", "End"].includes(event.key) && atBottom()) setPromptCollapsed(false);
  });
}

function clearTranscript() {
  followLatest = true;
  if (el("image-viewer").open) el("image-viewer").close();
  for (const [button, item] of previews) {
    lazyImages.unobserve(button);
    item.controller.abort();
    if (item.src?.startsWith("blob:")) URL.revokeObjectURL(item.src);
  }
  previews.clear();
  el("messages").replaceChildren();
  el("instant-older").hidden = true;
  el("welcome").hidden = false;
  const serviceChannel = isServiceChannel();
  el("welcome").querySelector("h2").textContent = serviceChannel ? "서비스 실행 기록" : pickWelcomeHeading();
  el("welcome").querySelector("p").textContent = serviceChannel ? "스킬이 전달한 작업과 결과를 이곳에서 확인합니다."
    : selected?.instant ? "Instant · 간단한 질문이나 요청을 바로 보내세요." : "모델과 추론 수준을 고른 뒤 질문을 보내세요.";
  setPromptCollapsed(false);
  usage = null;
}

async function loadHistory(token = viewToken) {
  const sid = selected?.session_id;
  if (!sid) return new Set();
  let offset = 0;
  if (selected.instant) return loadInstantPage(token);
  const history = [];
  do {
    const page = await api(sessionPath(sid) + "/history?include_incomplete=true&limit=100&offset=" + offset);
    if (token !== viewToken) return null;
    history.push(...page.data);
    offset = page.next_offset;
  } while (offset !== null);
  clearTranscript();
  return renderHistoryPage(history, sid);
}

async function loadInstantPage(token, before = null) {
  const sid = selected.session_id;
  const older = el("instant-older");
  const page = await api(sessionPath(sid) + "/history?include_incomplete=true&limit=30&before=" + (before || Number.MAX_SAFE_INTEGER));
  if (token !== viewToken) return null;
  if (!before) clearTranscript();
  const messages = el("messages");
  const anchor = messages.firstElementChild;
  const top = anchor?.getBoundingClientRect().top;
  const fragment = document.createDocumentFragment();
  const info = renderHistoryPage(page.data, sid, fragment, Boolean(before));
  messages.prepend(fragment);
  older.hidden = !page.before;
  older.onclick = () => run(async () => {
    older.disabled = true;
    try { await loadInstantPage(token, page.before); }
    finally { older.disabled = false; }
  });
  if (before && anchor) {
    followLatest = false;
    el("history").scrollTop += anchor.getBoundingClientRect().top - top;
  } else scrollToEnd();
  return info;
}

function renderHistoryPage(history, sid, fragment = null, older = false) {
  const restoredRequests = new Set();
  const renderedTurnIds = new Set();
  for (const turn of history) {
    if (turn.turn_id && retriedTurns.has(turn.turn_id)) continue;
    if (turn.turn_id) renderedTurnIds.add(turn.turn_id);
    if (turn.external_request_id) restoredRequests.add(turn.external_request_id);
    let userArticle = null;
    if (turn.input?.content) {
      userArticle = appendMessage("user", turn.input.content, turn.input.attachments, turn.created_at).parentElement;
      if (turn.turn_id) userArticle.dataset.turnId = turn.turn_id;
      if (fragment) fragment.append(userArticle);
      contextMarker(userArticle, turn.context_event);
    }
    if (turn.message?.content || turn.message?.images?.length || turn.message?.attachments?.length
        || retryable.has(turn.status) || turn.notices?.length) {
      const text = appendMessage("assistant", turn.message?.content || "", turn.message?.images, responseTime(turn));
      if (fragment) fragment.append(text.parentElement);
      if (turn.turn_id) text.parentElement.dataset.turnId = turn.turn_id;
      appendDownloads(text.parentElement, turn.message?.attachments);
      showTurnOutcome(text, turn, turn.input, userArticle);
      if (turn.plan) {
        void watchPlan(sessionPath(sid) + "/turns/" + encodeURIComponent(turn.turn_id), turn, text, sid)
          .catch(error => showFeedback(describe(error), true));
      } else if (forwardPending(turn.service_batch)) {
        const path = sessionPath(sid) + "/turns/" + encodeURIComponent(turn.turn_id);
        void watchServiceBatch(path, turn, text, sid).catch(() => {});
      } else if (forwardPending(turn.marui_forward)) {
        const path = sessionPath(sid) + "/turns/" + encodeURIComponent(turn.turn_id);
        void watchForward(path, turn.marui_forward, text, sid).catch(() => {});
      }
      if (forwardPending(turn.service_forward)) {
        void watchServiceForward(turn.service_forward, text, sid).catch(() => {});
      }
    }
    if (!older && turn.usage) usage = turn.usage;
  }
  if (!fragment) scrollToEnd();
  return { restoredRequests, renderedTurnIds };
}

function closeSidebar() {
  setSidebar(false);
}

function setSidebar(open, keepHistory = false) {
  const sidebar = el("sidebar");
  if (sidebar.classList.contains("open") === open) return;
  if (open) pushModalHistory("sidebar");
  else if (!keepHistory && !closingFromPopstate) popModalHistoryFor(["sidebar"]);
  sidebar.classList.toggle("open", open);
  sidebar.inert = !open;
  document.querySelector(".chat-main").inert = open;
  el("show-sessions").setAttribute("aria-expanded", String(open));
  el("drawer-backdrop").classList.toggle("open", open);
}

function dismissDrawer() {
  if (!el("drawer-backdrop").classList.contains("open")) return;
  if (el("sidebar").classList.contains("open")) {
    setSidebar(false);
    el("show-sessions").focus();
  }
}

function dismissOnSwipe(panel, direction) {
  let start;
  panel.addEventListener("touchstart", (event) => {
    start = event.touches.length === 1 ? event.touches[0] : null;
  }, { passive: true });
  panel.addEventListener("touchend", (event) => {
    if (!start) return;
    const end = Array.from(event.changedTouches).find((touch) => touch.identifier === start.identifier);
    if (end) {
      const horizontal = direction * (end.clientX - start.clientX);
      const vertical = Math.abs(end.clientY - start.clientY);
      if (horizontal >= 55 && horizontal > 1.35 * vertical) {
        if (event.cancelable) event.preventDefault();
        dismissDrawer();
      }
    }
    start = null;
  }, { passive: false });
  panel.addEventListener("touchcancel", () => { start = null; });
}

function detachActiveView() {
  progressNotices.clear();
  showFeedback();
  for (const turns of activeTurns.values()) {
    for (const state of turns) {
      if (state.textEl) detachTurn(state);
    }
  }
}

const watchingTitles = new Set();
async function watchTitle(id) {
  if (watchingTitles.has(id)) return;
  watchingTitles.add(id);
  try {
    for (let attempt = 0; attempt < 18; attempt++) {
      if (attempt) await waitForStatusCheck(statusCheckInterval);
      const previous = sessions.find(row => row.session_id === id)?.name;
      const current = await api(sessionPath(id));
      const item = sessions.find(row => row.session_id === id);
      if (item && item.name === previous && current.name) {
        item.name = current.name;
        if (selected?.session_id === id) selected.name = current.name;
        renderSessions();
      }
      if (!current.title_pending) return;
    }
  } catch {
    // A later session refresh will load the persisted name.
  } finally {
    watchingTitles.delete(id);
  }
}

async function openSession(id) {
  const token = ++viewToken;
  detachActiveView();
  closeSidebar();
  const session = await api(sessionsAPI + "/" + encodeURIComponent(id));
  if (token !== viewToken) return;
  selected = session;
  if (session.title_pending) void watchTitle(id);
  unreadSessions.delete(session.session_id);
  sessionLink(session.session_id);
  el("marui-execution-enabled").checked = Boolean(session.marui_execution);
  agentOptions = [];
  clearTranscript();
  refreshPromptPlaceholder();
  setModelControls();
  renderDetails();
  remember(selected);
  const historyInfo = await loadHistory(token);
  if (token !== viewToken || historyInfo === null) return;
  const { restoredRequests, renderedTurnIds } = historyInfo;
  if (isServiceChannel()) return;
  if (!selected.instant && selected.backend === "antigravity" && ["active", "idle"].includes(selected.status) && !session.current_turn) {
    try {
      const options = (await api(sessionPath() + "/options")).data;
      if (token !== viewToken) return;
      agentOptions = options;
    } catch (error) {
      if (token === viewToken) showFeedback(describe(error), true);
    }
  }
  renderDetails();
  setModelControls();
  const pendingMarui = session.marui_active_request;
  const existingTurns = activeTurnsFor(session.session_id);
  const serverPending = session.pending_turns?.length
    ? session.pending_turns
    : (session.current_turn ? [session.current_turn] : []);
  const pendingItems = [];
  const seenTurnIds = new Set();
  for (const state of existingTurns) {
    if (!state.superseded && !renderedTurnIds.has(state.turnId) && !seenTurnIds.has(state.turnId)) {
      seenTurnIds.add(state.turnId);
      pendingItems.push({ kind: "existing", state });
    }
  }
  for (const pendingTurn of serverPending) {
    if (!retriedTurns.has(pendingTurn.turn_id) && !renderedTurnIds.has(pendingTurn.turn_id) && !seenTurnIds.has(pendingTurn.turn_id)) {
      seenTurnIds.add(pendingTurn.turn_id);
      pendingItems.push({ kind: "server", turn: pendingTurn });
    }
  }
  if (pendingItems.length) {
    let hasMainBubble = false;
    for (const item of pendingItems) {
      if (item.kind === "existing") {
        if (item.state.status === "running" || !hasMainBubble) {
          hasMainBubble = true;
          let userEl = null;
          if (item.state.input?.content) {
            userEl = appendMessage("user", item.state.input.content, item.state.input.attachments, item.state.createdAt).parentElement;
          }
          const textEl = appendMessage("assistant", "");
          attachTurn(item.state, textEl, userEl);
        }
      } else {
        const pendingTurn = item.turn;
        let userEl = null;
        let textEl = null;
        if (pendingTurn.status === "running" || !hasMainBubble) {
          hasMainBubble = true;
          if (pendingTurn.input?.content) {
            userEl = appendMessage("user", pendingTurn.input.content, pendingTurn.input.attachments, pendingTurn.created_at).parentElement;
          }
          textEl = appendMessage("assistant", "");
        }
        void startBackgroundTurn(session.session_id, pendingTurn.turn_id, pendingTurn.status,
          pendingTurn.input || null, { userEl, textEl, createdAt: pendingTurn.created_at });
      }
    }
    updateControls();
    renderQueuedTurns();
  } else if (pendingMarui && !restoredRequests.has(pendingMarui.request_id)) {
    appendMessage("user", pendingMarui.message, [], pendingMarui.created_at);
    const response = appendMessage("assistant", "");
    void showMaruiResult(sessionPath() + "/marui/requests", pendingMarui, response, session.session_id).catch(() => {});
  } else {
    renderQueuedTurns();
  }
}

function newSession() {
  viewToken++;
  detachActiveView();
  selected = null;
  sessionLink(null);
  agentOptions = [];
  clearTranscript();
  closeSidebar();
  refreshPromptPlaceholder();
  setModelControls();
  renderDetails();
  renderQueuedTurns();
  renderSessions();
}

async function connect() {
  const capability = await api("/v1/capabilities");
  if (!el("signin-loading").hidden) el("signin-loading-text").textContent = "대화 화면 불러오는 중…";
  const requestedSession = new URL(window.location.href).searchParams.get("session")
    || (nativeFileDownloads ? window.history.state?.session : null);
  const permitted = capability.agent_backends;
  const outcomes = await Promise.allSettled(permitted.map(async (backend) => {
    if (backend === "codex") {
      const catalog = (await api("/v1/models?details=true")).data;
      return catalog.map((entry) => ({
        backend, id: entry.id, name: entry.name, default: entry.default,
        defaultReason: entry.default_reasoning_effort, reasoning: entry.reasoning_efforts, imageInput: entry.image_input,
      }));
    }
    const catalog = await api("/v1/antigravity/models?details=true");
    agentReasoning = catalog.reasoning;
    agentImages = catalog.image_input;
    return catalog.data.map((entry) => ({
      backend, id: entry.value, name: entry.name, default: entry.value === catalog.default,
    }));
  }));
  models = outcomes.flatMap((item) => item.status === "fulfilled" ? item.value : []);
  try {
    const general = await api("/v1/settings/general");
    commonSettingsState = {
      service_cache_enabled: general.service_cache_enabled !== false,
      service_session_cache_enabled: general.service_session_cache_enabled !== false,
      disabled_service_ids: Array.isArray(general.disabled_service_ids) ? [...general.disabled_service_ids] : [],
      default_backend: general.default_backend || null,
      default_model: general.default_model || null,
      default_reasoning_effort: general.default_reasoning_effort || null,
      services: Array.isArray(general.services) ? general.services : [],
      total_cached_count: Number(general.total_cached_count || 0),
    };
  } catch {}
  try {
    instantConfig = await api(sessionsAPI + "/instant", "POST");
    renderInstantSettings();
  } catch (error) {
    instantConfig = null;
    showFeedback(describe(error), true);
  }
  await loadSessions();
  el("signin").hidden = true;
  el("app").hidden = false;
  el("show-sessions").hidden = false;
  syncVisualViewport();
  el("show-details").hidden = false;
  el("signed-out-nav").hidden = true;
  closeSidebar();
  renderThemeOptions();
  if (requestedSession && /^sess_[a-f0-9]{32}$/.test(requestedSession)) {
    await run(async () => {
      try {
        await openSession(requestedSession);
      } catch (error) {
        newSession();
        throw error;
      }
    });
  } else if (instantConfig) {
    await openSession(instantConfig.session_id);
  } else {
    newSession();
  }
  const failures = outcomes.filter((item) => item.status === "rejected").map((item) => describe(item.reason));
  if (failures.length) showFeedback(failures.join(" · "), true);
}

async function readEvents(response, onFrame) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  try {
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) return;
      buffer += value;
      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, boundary).split("\n");
        buffer = buffer.slice(boundary + 2);
        const id = frame.find((line) => line.startsWith("id: "))?.slice(4);
        const event = frame.find((line) => line.startsWith("event: "))?.slice(7);
        const payload = frame.find((line) => line.startsWith("data: "))?.slice(6);
        if (event && payload && onFrame(id, event, JSON.parse(payload))) return;
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

function approvalDetails(approval) {
  const preview = approval.project_preview;
  if (approval.scope !== "service_terminal" || !preview) return node("pre", "", approval.details);

  const job = JSON.parse(approval.details);
  const body = node("div", "project-preview");
  body.append(node("p", "muted", job.project + " · " + preview.stage));
  const summary = node("div", "project-summary");
  function section(title, items) {
    if (!items.length) return;
    const list = node("ul");
    for (const item of items) list.append(node("li", "", item));
    summary.append(node("strong", "", title), list);
  }
  if (preview.purpose) {
    summary.append(node("small", "muted", "모델이 설명한 작업"), node("p", "", preview.purpose));
    section("관련 파일", preview.related_files);
    section("수행할 동작", preview.actions);
    summary.append(node("strong", "", "예상 변경 사항"), node("p", "", preview.expected_changes));
    body.append(summary);
  }
  if (job.output_files.length) body.append(node("p", "", "첨부 예정 파일 · " + job.output_files.join(", ")));
  if (job.stage === "setup") body.append(node("p", "", "패키지 다운로드용 네트워크를 사용합니다."));
  body.append(node("strong", "", "파일 변경 여부 · " + preview.file_impact));
  const raw = node("details");
  raw.open = !preview.purpose;
  const command = node("pre", "", job.command);
  command.tabIndex = 0;
  raw.append(node("summary", "", "실제 실행 명령어 보기"), command);
  body.append(raw);
  return body;
}

function approvalCard(path, approval) {
  const card = node("section", "tool-approval");
  card.setAttribute("aria-label", "도구 실행 승인");
  card.append(node("h3", "", approval.title));
  const details = approvalDetails(approval);
  const actions = node("div", "tool-approval-actions");
  const feedback = node("p", "muted");
  feedback.setAttribute("role", "status");
  const choices = [["deny", "거부"], ["allow", "이번만 허용"]];
  const canAllowTurn = !approval.single_use && !["general", "general_other", "general_terminal", "codex_general"].includes(approval.scope);
  const runner = approval.scope === "service_terminal" && approval.runner_service;
  if (runner) choices.push(["allow_service", "이 서비스에서 자동 승인"]);
  if (canAllowTurn) choices.push(["allow_turn", "항상 허용"]);
  const hint = node("small", "muted", runner
    ? runner.name + "의 러너 파일 수정과 셸 실행을 모두 자동 승인으로 저장하고 이번 작업을 실행합니다."
    : approval.scope === "service_terminal"
    ? "항상 허용은 이번 서비스 요청에만 적용됩니다."
    : "항상 허용은 이번 답변에만 적용됩니다.");
  hint.id = "approval-scope-" + newRequestId();
  for (const [decision, label] of choices) {
    const button = node("button", "approval-action", label);
    if (decision === "allow_turn" || decision === "allow_service") button.setAttribute("aria-describedby", hint.id);
    button.type = "button";
    button.addEventListener("click", async () => {
      for (const control of actions.children) control.disabled = true;
      try {
        await api(path + "/approvals/" + encodeURIComponent(approval.id), "POST", { decision });
      } catch (error) {
        feedback.textContent = describe(error);
        if (error.status !== 409) for (const control of actions.children) control.disabled = false;
      }
    });
    actions.append(button);
  }
  card.append(details, actions);
  if (canAllowTurn || runner) card.append(hint);
  card.append(feedback);
  return card;
}

const progressStages = {
  model_wait: "모델 응답 대기 중",
  web: "웹 자료 확인 중",
  tool: "도구 실행 중",
  terminal: "터미널 명령 실행 중",
  file_read: "파일 내용 확인 중",
  file_edit: "파일 변경 처리 중",
  memory: "관련 기억 확인 중",
  tool_returned: "도구 호출 후 모델 응답 대기 중",
  writing: "답변 작성 중",
  retry: "모델 재시도 대기 중",
  error: "모델 오류 발생",
};

function reportLines(reports, fallback) {
  const active = reports.filter(report => report.active);
  if (!active.length || /승인 대기|중지 중|재시도|오류 발생/.test(fallback)) return fallback;
  const lines = active.slice(0, 2).map(report => {
    const count = report.total ? " (" + report.completed + "/" + report.total + ")" : "";
    return (report.label ? report.label + " · " : "") + report.current + count;
  });
  if (active.length === 1) {
    const stale = Date.now() - active[0].updated_at * 1000 > 30000;
    if (stale && fallback) {
      lines[0] = "최근 보고 · " + lines[0];
      lines.push(fallback.split("\n")[0]);
    } else if (active[0].next) lines.push(active[0].next);
  }
  return lines.join("\n");
}

function createProgress(textEl, startTime) {
  const progress = node("div", "turn-progress");
  const dots = node("span", "turn-progress-dots");
  dots.setAttribute("aria-hidden", "true");
  dots.append(node("span"), node("span"), node("span"));
  const elapsed = node("span", "turn-elapsed");
  elapsed.setAttribute("aria-hidden", "true");
  const lines = node("div", "work-lines");
  lines.setAttribute("role", "status");
  lines.setAttribute("aria-atomic", "true");
  const detail = node("div", "provider-message", "");
  detail.hidden = true;
  const heading = node("strong", "", "실행 중");
  progress.append(heading, dots, elapsed, lines, detail);
  let fallback = "";
  let reports = [];
  let stream;
  function render() {
    const message = reportLines(reports, fallback);
    if (lines.textContent === message) return;
    lines.textContent = message;
    lines.title = message;
  }
  const tick = () => {
    if (reports.length) render();
    const seconds = Math.max(0, Math.floor((Date.now() - startTime) / 1000));
    elapsed.textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
  };
  tick();
  const timer = setInterval(tick, 1000);
  textEl.before(progress);
  function update(snapshot) {
    if (!snapshot || (snapshot[0]?.updated_at || 0) < (reports[0]?.updated_at || 0)) return;
    reports = snapshot;
    render();
  }
  return {
    progress, detail, update, heading,
    show(message) {
      progress.hidden = !message;
      fallback = message;
      render();
    },
    follow(path, snapshot) {
      update(snapshot);
      if (stream || !path || !textEl.isConnected) return;
      stream = new AbortController();
      const signal = stream.signal;
      // Normal status polling also carries snapshots when the stream disconnects.
      void request(path + "/progress", { signal, headers: { Accept: "text/event-stream" } })
        .then(res => readEvents(res, (_, type, rows) => {
          if (signal.aborted || !textEl.isConnected) return true;
          if (type === "work.reports") update(rows);
        })).catch(() => {}).finally(() => { stream = null; });
    },
    remove() {
      stream?.abort();
      clearInterval(timer);
      progress.remove();
    },
  };
}

function showWorkResult(text, turn) {
  const plan = turn.plan;
  const service = turn.service_forward || turn.marui_forward;
  const batch = turn.service_batch;
  if (forwardPending(turn) || forwardPending(service) || forwardPending(batch) ||
      (plan && !["done", "summary_failed", "cancelled"].includes(plan.phase))) return;
  const reports = turn.reports || service?.reports || [];
  const end = Date.parse(responseTime(turn) || turn.completed_at);
  const seconds = Math.round((end - Date.parse(turn.created_at || service?.created_at)) / 1000);
  if (!plan && !service && !batch && !reports.length && turn.status === "completed" && !(seconds >= 10) && !turn.notices?.includes("service_document_failed") && !turn.message?.clarification) return;
  const entries = plan?.deliveries || batch?.parts || (service ? [service] : []);
  const statuses = plan?.step_statuses || entries.map(item => item.status);
  const failures = statuses.filter(status => ["failed", "timed_out", "unknown", "cancelled"].includes(status));
  const cancelled = plan?.phase === "cancelled" || (service || turn).status === "cancelled";
  const failed = turn.notices?.includes("service_document_failed") || failures.length || plan?.phase === "summary_failed" || retryable.has(turn.status);
  const waiting = turn.message?.clarification || turn.notices?.includes("service_document_waiting") || statuses.includes("awaiting_confirmation");
  const name = service?.display_name || service?.service_id || "";
  const title = reports.find(r => service ? r.task_id === service.task_id : !r.task_id)?.title;
  const subject = plan ? "계획" : batch ? "서비스" : [name, title].filter(Boolean).join(" · ") || "작업";
  const reason = service?.result?.reason || service?.result?.error || turn.error;
  const failure = plan?.phase === "summary_failed" ? "결과 정리 실패" :
    ["timeout", "turn_timeout"].includes(reason) || failures.includes("timed_out") ? "시간 초과" :
    reason === "service_inactive" ? "서비스 비활성화" : errors[reason] || "처리 실패";
  const outcome = cancelled ? "취소" : failed ? failure : waiting ? "확인 대기" : "완료";
  const count = statuses.length > 1 ? " " + statuses.length + "건 중 " +
    statuses.filter(s => s === "completed").length + "건 완료" : "";
  const duration = seconds > 0 ? " (" + seconds + "초)" : "";
  const label = (cancelled ? "• " : failed ? "⚠ " : waiting ? "• " : "✓ ") + subject +
    (count && outcome === "완료" ? count : count + " · " + outcome) + duration;
  const article = text.parentElement;
  const summary = article.querySelector(".service-deliveries summary") ||
    article.querySelector(".work-result") || node("div");
  if (!summary.parentElement) text.before(summary);
  summary.classList.add("work-result");
  summary.classList.toggle("work-failed", Boolean(failed && !cancelled));
  summary.textContent = label;
  summary.title = label;
}

function serviceStage(entry) {
  const name = entry.display_name || entry.service_id || "서비스";
  const stage = entry.status === "queued" ? "전달 대기 중" : progressStages[entry.stage] || "처리 중";
  return name + " · " + stage;
}

function deliveryProgress(entries, fallback) {
  return entries.filter(forwardPending).slice(0, 2).map(serviceStage).join("\n") || fallback;
}

function attachTurn(state, textEl, userEl = null) {
  state.textEl = textEl;
  state.userEl = userEl;
  textEl.parentElement.dataset.turnId = state.turnId;
  if (userEl) userEl.dataset.turnId = state.turnId;
  const indicator = createProgress(textEl, state.startTime);
  const { progress, detail } = indicator;
  state.indicator = indicator;
  if (state.report) indicator.update([state.report]);
  if (!state.hideProgress) indicator.show(state.updateStatus || state.progressLabel);
  detail.textContent = state.backendMessage;
  detail.hidden = !state.backendMessage;
  const approvals = node("div", "turn-approvals");
  textEl.after(approvals);
  state.progressEl = progress;
  state.approvalsEl = approvals;
  state.approvalCards.clear();
  for (const [id, approval] of state.approvals) {
    const card = approvalCard(state.path, approval);
    state.approvalCards.set(id, card);
    approvals.append(card);
  }
  if (state.raw) {
    if (state.raw.length <= 65536) renderMessage(textEl, state.raw);
    else {
      messageSources.set(textEl, state.raw);
      textEl.textContent = state.raw;
    }
  }
  if (state.hideProgress) progress.hidden = true;
}

function detachTurn(state) {
  state.indicator?.remove();
  state.indicator = null;
  clearTimeout(state.renderTimer);
  state.renderTimer = undefined;
  state.approvalsEl?.remove();
  state.textEl = null;
  state.userEl = null;
  state.progressEl = null;
  state.approvalsEl = null;
  state.approvalCards.clear();
}

async function startBackgroundTurn(sessionId, turnId, status, input, { userEl = null, textEl = null, createdAt = null } = {}) {
  const path = sessionPath(sessionId) + "/turns/" + encodeURIComponent(turnId);
  const updateLabels = {
    "settings.instructions_updating": "마루이 일반 대화 지침 업데이트 중…",
    "settings.memory_preparing": "마루이 장기기억에 저장할 내용 확인 중…",
    "settings.memory_updating": "마루이 장기기억 업데이트 중…",
  };
  const waitingDefault = status === "queued" ? "대기열에서 기다리는 중…" : "서버에서 요청을 준비하는 중…";
  const state = {
    sessionId,
    turnId,
    status,
    path,
    input,
    createdAt,
    startTime: Date.parse(createdAt) || Date.now(),
    backendMessage: "",
    cancellable: true,
    superseded: false,
    merging: false,
    hideProgress: false,
    waiting: waitingDefault,
    progressLabel: waitingDefault,
    updateStatus: "",
    raw: "",
    approvals: new Map(),
    approvalCards: new Map(),
    textEl: null,
    userEl: null,
    progressEl: null,
    approvalsEl: null,
    renderTimer: undefined,
  };

  addActiveTurn(sessionId, state);
  if (textEl) attachTurn(state, textEl, userEl);
  if (selected?.session_id === sessionId) {
    updateControls();
    renderQueuedTurns();
  }
  renderSessions();

  const ensureBubble = () => {
    if (state.superseded || selected?.session_id !== sessionId || state.textEl?.isConnected) return;
    let bubbleUser = null;
    if (state.input?.content) {
      bubbleUser = appendMessage("user", state.input.content, state.input.attachments, state.createdAt).parentElement;
    }
    const bubbleText = appendMessage("assistant", "");
    attachTurn(state, bubbleText, bubbleUser);
  };
  const isViewing = () => !state.superseded && selected?.session_id === sessionId && Boolean(state.textEl?.isConnected);

  try {
    let cursor = "";
    let result;
    let eventError;
    while (!result || forwardPending(result)) {
      let arrived = false;
      try {
        const headers = { Accept: "text/event-stream" };
        if (cursor) headers["Last-Event-ID"] = cursor;
        const stream = await request(path + "/events", { headers });
        await readEvents(stream, (id, event, payload) => {
          if (id) cursor = id;
          if (event === "turn.started") {
            state.status = "running";
            state.waiting = "서버에서 요청을 준비하는 중…";
            if (!state.approvals.size) {
              state.progressLabel = state.waiting;
            }
            ensureBubble();
            if (isViewing()) state.indicator.show(state.progressLabel);
            if (selected?.session_id === sessionId) {
              updateControls();
              renderQueuedTurns();
            }
            renderSessions();
          }
          if (event === "turn.report") {
            state.report = { ...payload.report, active: true, updated_at: Date.parse(payload.timestamp) / 1000 };
            if (isViewing()) state.indicator.update([state.report]);
          }
          if (event === "turn.progress") {
            state.waiting = progressStages[payload.stage] || "처리 중";
            state.backendMessage = payload.backend_message || "";
            if (!state.approvals.size) state.progressLabel = state.waiting;
            if (isViewing() && state.progressEl) {
              state.indicator.show(state.progressLabel);
              const detail = state.progressEl.querySelector(".provider-message");
              detail.textContent = state.backendMessage;
              detail.hidden = !state.backendMessage;
              state.progressEl.hidden = false;
            }
          }
          if (event === "instant.context" && isViewing()) contextMarker(state.userEl, payload.detail);
          if (event === "plan.preparing") {
            state.progressLabel = "계획 중…";
            if (isViewing()) state.indicator.show(state.progressLabel);
          }
          if (Object.hasOwn(updateLabels, event)) {
            state.updateStatus = updateLabels[event];
            if (isViewing()) state.indicator.show(state.updateStatus);
          }
          if (["settings.instructions_updated", "settings.memory_updated", "markdown.updated"].includes(event)
              && state.updateStatus) {
            state.updateStatus = "";
            if (isViewing()) state.indicator.show(state.progressLabel);
          }
          if (event === "approval.requested" && !state.approvals.has(payload.approval.id)) {
            state.approvals.set(payload.approval.id, payload.approval);
            state.progressLabel = "권한 승인 대기 중…";
            if (isViewing() && state.approvalsEl) {
              const card = approvalCard(path, payload.approval);
              state.approvalCards.set(payload.approval.id, card);
              state.approvalsEl.append(card);
              state.indicator.show(state.progressLabel);
            }
          }
          if (event === "approval.resolved") {
            state.approvals.delete(payload.approval_id);
            state.approvalCards.get(payload.approval_id)?.remove();
            state.approvalCards.delete(payload.approval_id);
            if (!state.approvals.size) {
              state.progressLabel = state.waiting;
              if (isViewing()) state.indicator.show(state.progressLabel);
            }
          }
          if (event === "message.delta") {
            if (state.waiting !== progressStages.writing) {
              state.waiting = progressStages.writing;
              if (!state.approvals.size) state.progressLabel = state.waiting;
              if (isViewing() && state.indicator) {
                state.indicator.show(state.progressLabel);
                state.indicator.detail.hidden = true;
              }
            }
            state.backendMessage = "";
            state.raw += payload.delta;
            if (isViewing() && !state.renderTimer) {
              state.renderTimer = setTimeout(() => {
                state.renderTimer = undefined;
                if (!isViewing()) return;
                if (state.raw.length <= 65536) renderMessage(state.textEl, state.raw);
                else {
                  messageSources.set(state.textEl, state.raw);
                  state.textEl.textContent = state.raw;
                }
              }, 90);
            }
          }
          arrived = finished.has(event);
          return arrived;
        });
      } catch (error) {
        eventError = error;
      }
      result = await readChatStatus(path, isViewing);
      if (isViewing() && forwardPending(result)) state.indicator.update(result.reports);
      if (result.superseded_by_turn_id) {
        state.superseded = true;
        markTurnRetried(turnId);
        if (selected?.session_id === sessionId) removeTurnMessages(turnId);
        return;
      }
      if (!arrived && forwardPending(result)) await waitForStatusCheck(statusCheckInterval);
    }
    if (result.status === "completed") recordSessionMessage(sessionId, responseTime(result) || result.completed_at);
    clearTimeout(state.renderTimer);
    state.renderTimer = undefined;
    if (state.superseded) {
      state.userEl?.remove();
      state.textEl?.parentElement?.remove();
    } else {
      ensureBubble();
      if (isViewing() && state.raw) {
        renderMessage(state.textEl, state.raw);
      }
      if (isViewing()) {
        setMessageTime(state.textEl, responseTime(result));
        if (result.message?.content && result.message.content !== state.raw) renderMessage(state.textEl, result.message.content);
        appendImages(state.textEl.parentElement, result.message?.images || [], true);
        appendDownloads(state.textEl.parentElement, result.message?.attachments);
        if (result.usage) usage = result.usage;
        contextMarker(state.userEl, result.context_event);
        showTurnOutcome(state.textEl, result, input, state.userEl);
      }
    }
    if (isViewing() && result.plan) {
      if (state.progressEl) state.progressEl.hidden = true;
      void watchPlan(path, result, state.textEl, sessionId).catch(error => showFeedback(describe(error), true));
    } else if (isViewing() && forwardPending(result.service_batch)) {
      state.cancellable = false;
      state.hideProgress = true;
      if (isViewing()) {
        if (state.progressEl) state.progressEl.hidden = true;
        updateControls();
      }
      await watchServiceBatch(path, result, state.textEl, sessionId);
    } else if (isViewing() && forwardPending(result.marui_forward)) {
      state.cancellable = false;
      state.hideProgress = true;
      if (isViewing()) {
        if (state.progressEl) state.progressEl.hidden = true;
        updateControls();
      }
      await watchForward(path, result.marui_forward, state.textEl, sessionId);
    } else if (isViewing() && forwardPending(result.service_forward)) {
      state.cancellable = false;
      state.hideProgress = true;
      if (isViewing()) {
        if (state.progressEl) state.progressEl.hidden = true;
        updateControls();
      }
      await watchServiceForward(result.service_forward, state.textEl, sessionId);
    }
    if (isViewing() && eventError && !result.message && result.status === "completed") {
      showFeedback(describe(eventError), true);
    }
  } catch (error) {
    if (error.status === 401) window.location.reload();
    else if (isViewing()) showFeedback(describe(error), true);
  } finally {
    const stillViewing = isViewing();
    detachTurn(state);
    removeActiveTurn(sessionId, state);
    if (selected?.session_id === sessionId) renderQueuedTurns();
    if (stillViewing) {
      renderDetails();
    } else if (!state.superseded && !activeTurnsFor(sessionId).length) {
      unreadSessions.add(sessionId);
    }
    renderSessions();
  }
}

async function sendMessage(message, { keepOpen = false, clarificationTurn = null } = {}) {
  if (sending) return;
  const files = clarificationTurn ? [] : attachments;
  const planMode = planEnabled();
  if (!clarificationTurn && useMaruiExecution()) {
    if (isCurrentBusy()) return;
    if (files.length) throw new Error("마루이에서 실행하려면 첨부를 지우고 텍스트로 요청하세요.");
    await sendToMarui(message);
    return;
  }
  if (files.some((file) => file.kind !== "text") && !allowsImages()) {
    throw new Error(errors.model_image_input_unsupported);
  }
  const model = selectedModel();
  const reasoning = el("reasoning").value;
  const token = viewToken;
  sending = true;
  updateControls();
  try {
    const autoTitle = !selected;
    let targetSession = selected;
    if (!targetSession) {
      if (!model) throw new Error("사용 가능한 모델을 선택하세요.");
      const spec = { model: model.id, backend: model.backend };
      if (reasoning) spec.reasoning_effort = reasoning;
      targetSession = await api(sessionsAPI, "POST", spec, { "Idempotency-Key": newRequestId() });
      localStorage.setItem("plan-mode:" + targetSession.session_id, planMode ? "1" : "0");
      draftPlan = false;
      if (token === viewToken) {
        selected = targetSession;
        sessionLink(targetSession.session_id);
        renderDetails();
      }
      remember(targetSession);
    } else if (targetSession.backend === "antigravity" && model && !activeTurnsFor(targetSession.session_id).length) {
      const settings = {};
      if (model.id !== targetSession.model) settings.model = model.id;
      const currentReason = agentOptions.find((item) => item.category === "reasoning")?.current_value || targetSession.reasoning_effort;
      const preferred = reasoning || agentReasoning?.current_value;
      if (preferred && preferred !== currentReason) settings.reasoning = preferred;
      if (Object.keys(settings).length) {
        const updatedOptions = (await api(sessionPath(targetSession.session_id) + "/options", "PATCH", settings)).data;
        targetSession = await api(sessionPath(targetSession.session_id));
        if (token === viewToken && selected?.session_id === targetSession.session_id) {
          agentOptions = updatedOptions;
          selected = targetSession;
        }
        remember(targetSession);
      }
    }
    if (token === viewToken) setModelControls();
    const payload = { message, async: true, plan_mode: planMode };
    if (clarificationTurn) payload.reply_to_clarification = clarificationTurn;
    if (autoTitle) payload.auto_title = true;
    if (files.length) payload.attachments = files;
    const turn = await api(sessionPath(targetSession.session_id) + "/chat", "POST", payload, { "Idempotency-Key": newRequestId() });
    if (autoTitle) void watchTitle(targetSession.session_id);
    if (!clarificationTurn) {
      el("prompt").value = "";
      if (!keepOpen) el("prompt").blur();
      refreshPromptPlaceholder();
      attachments = [];
      drawAttachments();
    }
    let userEl = null;
    let textEl = null;
    const isFollowupQueued = activeTurnsFor(targetSession.session_id).some((item) => !item.superseded);
    if (token === viewToken && selected?.session_id === targetSession.session_id) {
      if (!isFollowupQueued) {
        userEl = appendMessage("user", message, files, turn.created_at).parentElement;
        textEl = appendMessage("assistant", "");
        scrollToEnd();
      }
      if (!keepOpen && !clarificationTurn) setPromptCollapsed(true);
    }
    sending = false;
    void startBackgroundTurn(targetSession.session_id, turn.turn_id, turn.status,
      { content: message, attachments: files }, { userEl, textEl, createdAt: turn.created_at });
  } finally {
    sending = false;
    updateControls();
    if (keepOpen && !el("prompt").disabled) {
      el("prompt").focus({ preventScroll: true });
      requestAnimationFrame(syncVisualViewport);
    }
  }
}

async function sendToMarui(message) {
  const sid = selected.session_id;
  const endpoint = sessionPath(sid) + "/marui/requests";
  sending = true;
  updateControls();
  try {
    const result = await api(endpoint, "POST", { request_id: newRequestId(), message });
    el("prompt").value = "";
    el("prompt").blur();
    refreshPromptPlaceholder();

    renderSessions();
    const response = appendMessage("user", message, [], result.created_at) && appendMessage("assistant", "");
    setPromptCollapsed(true);
    scrollToEnd();
    sending = false;
    updateControls();
    void showMaruiResult(endpoint, result, response, sid).catch(() => {});
  } finally {
    sending = false;
    updateControls();
  }
}

function forwardPending(route) {
  return route && ["queued", "running"].includes(route.status);
}

function watchForward(path, route, response, sid = selected?.session_id) {
  return pollMaruiResult(path, route, response, sid, (turn) => {
    const forward = turn.marui_forward;
    if (!forward) throw new Error("마루이 요청의 처리 상태를 확인할 수 없습니다.");
    return { ...forward, reply: turn.message?.content };
  });
}

function showTerminalActivity(details, entries) {
  const tasks = entries.filter(entry => entry.service_id === "terminal" && entry.task_id);
  if (!tasks.length) return;
  const records = details.activityRecords ||= new Map();
  const streams = details.activityStreams ||= new Map();
  function render() {
    if (!records.size) return;
    const ordered = [...records.values()].sort((a, b) => a.id - b.id);
    const summary = details.querySelector("summary");
    let latest = summary.querySelector(".terminal-latest");
    if (!summary.classList.contains("work-result")) {
      if (!latest) { latest = node("span", "terminal-latest"); summary.append(latest); }
      latest.textContent = " · " + ordered.at(-1).text;
    }
    let list = details.querySelector(".terminal-history");
    if (!list) { list = node("ol", "terminal-history"); details.append(list); }
    list.replaceChildren(...ordered.map(row => node("li", "",
      new Date(row.at * 1000).toLocaleTimeString() + " · " + row.text)));
  }
  for (const task of tasks) {
    for (const row of task.activity || []) records.set(row.id, row);
    if (!forwardPending(task) || streams.has(task.task_id)) continue;
    const controller = new AbortController();
    streams.set(task.task_id, controller);
    const observer = new MutationObserver(() => {
      if (!details.isConnected) controller.abort();
    });
    observer.observe(document.body, {childList: true, subtree: true});
    const after = (task.activity || []).at(-1)?.id || 0;
    const path = "/v1/services/tasks/" + encodeURIComponent(task.task_id) + "/activity?after=" + after;
    void request(path, {signal: controller.signal}).then(res => readEvents(res, (_, type, row) => {
      if (type === "terminal.activity") { records.set(row.id, row); render(); }
    })).catch(() => {}).finally(() => { observer.disconnect(); streams.delete(task.task_id); });
  }
  render();
}

function showServiceDeliveries(response, entries) {
  if (!entries?.length) return;
  const article = response.parentElement;
  let details = article.querySelector(".service-deliveries");
  if (!details) {
    details = node("details", "service-deliveries");
    response.before(details);
  }
  const states = {queued: "전달됨", running: "처리 중", completed: "완료", failed: "실패",
    cancelled: "취소", awaiting_confirmation: "확인 대기", timed_out: "시간 초과"};
  const label = entry => entry.display_name || entry.service_id || "서비스";
  const summary = [...new Set(entries.map(entry => label(entry) + " · " + (states[entry.status] || entry.status)))];
  const title = "서비스 전달 " + entries.length + "건 · " + summary.join(", ");
  const signature = JSON.stringify(entries.map(entry => [label(entry), entry.status, entry.request]));
  if (details.deliverySignature === signature) {
    showTerminalActivity(details, entries);
    return;
  }
  details.deliverySignature = signature;
  const list = node("ol");
  for (const entry of entries) {
    const item = node("li");
    item.append(node("strong", "", label(entry) + " · " + (states[entry.status] || entry.status)),
      node("p", "", entry.request || "요청문 기록이 없습니다."));
    list.append(item);
  }
  details.replaceChildren(node("summary", "", title), list);
  showTerminalActivity(details, entries);
}

function showTurnDeliveries(text, turn) {
  if (turn.plan) showServiceDeliveries(text, turn.plan.deliveries);
  else if (turn.service_batch) showServiceDeliveries(text, turn.service_batch.parts.filter(p => p.task_id || p.request_id));
  else if (turn.service_forward || turn.marui_forward) showServiceDeliveries(text, [turn.service_forward || turn.marui_forward]);
}

function updateServiceApprovalCards(results, cards, approvals) {
  const active = new Set();
  for (const result of results) {
    if (!result.approval_turn) continue;
    const { session_id, turn_id } = result.approval_turn;
    const path = sessionsAPI + "/" + encodeURIComponent(session_id) + "/turns/" + encodeURIComponent(turn_id);
    for (const approval of result.approvals || []) {
      active.add(approval.id);
      if (cards.has(approval.id)) continue;
      const card = approvalCard(path, approval);
      cards.set(approval.id, card);
      approvals.append(card);
    }
  }
  for (const [id, card] of cards) {
    if (active.has(id)) continue;
    card.remove();
    cards.delete(id);
  }
}

async function watchPlan(path, turn, response, sid) {
  const visible = () => selected?.session_id === sid && response.isConnected;
  const controls = node("div", "plan-actions");
  const approvals = node("div", "turn-approvals");
  response.after(controls, approvals);
  const cards = new Map();
  let revision = 0;
  const indicator = createProgress(response, Date.parse(turn.created_at) || Date.now());
  try {
    while (visible() && turn) {
      const content = turn.message?.content || (turn.error ? describe(new Error(turn.error)) : "계획 중…");
      if (messageSources.get(response) !== content) renderMessage(response, content);
      showTurnDeliveries(response, turn);
      const plan = turn.plan;
      if (["executing", "summarizing"].includes(plan?.phase)) indicator.follow(path, turn.reports);
      response.hidden = ["planning", "executing", "summarizing"].includes(plan?.phase);
      const done = plan?.step_statuses?.filter(s => !["running", "queued"].includes(s)).length || 0;
      indicator.heading.textContent = plan?.total_steps ? "실행 중 (" + done + "/" + plan.total_steps + ")" : "실행 중";
      if (!plan || ["done", "summary_failed", "cancelled"].includes(plan.phase)) {
        showWorkResult(response, turn);
        showClarification(response, turn);
        const article = response.parentElement;
        article.querySelector(".message-downloads")?.remove();
        appendDownloads(article, turn.message?.attachments);
        if (responseTime(turn)) {
          recordSessionMessage(sid, responseTime(turn));
          renderSessions();
        }
        setMessageTime(response, responseTime(turn));
        break;
      }
      updateServiceApprovalCards(plan.approvals, cards, approvals);
      indicator.show(plan.phase === "approval" ? "" : cards.size ? "승인 대기 중" :
        plan.phase === "summarizing" ? "결과 정리 중" : plan.phase === "planning" ? "계획 중" :
        deliveryProgress(plan.deliveries, plan.active_titles?.slice(0, 2).join("\n") || "계획 실행 중"));
      if (plan.phase === "approval" && revision !== plan.revision) {
        controls.replaceChildren();
        revision = plan.revision;
        for (const [action, label] of [["approve", "계획대로 실행"], ["revise", "계획 수정"], ["cancel", "취소"]]) {
          const btn = node("button", "approval-action", label);
          if (action === "approve") btn.classList.add("plan-execute");
          btn.onclick = async () => {
            const note = action === "revise" ? window.prompt("어떤 부분을 수정할까요?") : "";
            if (action === "revise" && !note?.trim()) return;
            for (const button of controls.children) button.disabled = true;
            try {
              await api(path + "/plan", "POST", {action, revision: plan.revision, note});
              controls.replaceChildren();
            } catch (error) {
              showFeedback(describe(error), true);
              for (const button of controls.children) button.disabled = false;
            }
          };
          controls.append(btn);
        }
      } else if (plan.phase !== "approval") controls.replaceChildren();
      turn = await readChatStatus(path, visible, {
        delay: statusCheckInterval, shouldPoll: visible,
      });
    }
  } finally {
    indicator.remove();
    response.hidden = false;
    controls.remove();
    approvals.remove();
  }
}

async function watchServiceBatch(path, turn, response, sid = selected?.session_id) {
  const cards = new Map();
  const approvals = node("div", "turn-approvals");
  if (response?.isConnected) response.after(approvals);
  const visible = () => selected?.session_id === sid && Boolean(response?.isConnected);
  const indicator = createProgress(response, Date.parse(turn.created_at) || Date.now());
  try {
    while (visible() && forwardPending(turn.service_batch)) {
      indicator.follow(path, turn.reports);
      const pending = turn.service_batch.parts.filter((part) => forwardPending(part));
      const approvalsByTask = await Promise.all(pending.filter((part) => part.task_id && part.status === "running")
        .map((part) => fetchChatStatus("/v1/services/tasks/" + encodeURIComponent(part.task_id)).catch(() => null)));
      if (visible()) {
        if (approvalsByTask.every(Boolean)) updateServiceApprovalCards(approvalsByTask, cards, approvals);
        indicator.show(cards.size ? "코드 실행 승인 대기 중" : deliveryProgress(pending, "서비스 결과 취합 중"));
      }
      turn = await readChatStatus(path, visible, { delay: statusCheckInterval, shouldPoll: visible });
      if (turn && visible()) {
        showTurnDeliveries(response, turn);
        showWorkResult(response, turn);
        const content = turn.message?.content;
        if (content && content !== messageSources.get(response)) renderMessage(response, content);
        const article = response.parentElement;
        const files = turn.message?.attachments || [];
        article.querySelector(".message-downloads")?.remove();
        appendDownloads(article, files);
        if (responseTime(turn)) {
          recordSessionMessage(sid, responseTime(turn));
          renderSessions();
        }
        setMessageTime(response, responseTime(turn));
      }
    }
  } finally {
    indicator.remove();
    approvals.remove();
  }
}

async function watchServiceForward(route, response, sid = selected?.session_id) {
  const path = "/v1/services/tasks/" + encodeURIComponent(route.task_id);
  let result = route;
  const serviceLabel = (entry) => {
    const raw = (entry.display_name || route.display_name || entry.service_id || route.service_id || "").trim();
    if (!raw) return "서비스";
    return raw.endsWith("서비스") ? raw : raw + " 서비스";
  };
  const cards = new Map();
  const approvals = node("div", "turn-approvals");
  if (response?.isConnected) response.after(approvals);
  const visible = () => selected?.session_id === sid && Boolean(response?.isConnected);
  const indicator = createProgress(response, Date.parse(route.created_at) || Date.now());
  response.hidden = true;
  try {
    while (visible() && forwardPending(result)) {
      const turnId = response.parentElement.dataset.turnId;
      indicator.follow(turnId && sessionPath(sid) + "/turns/" + encodeURIComponent(turnId), result.reports);
      showServiceDeliveries(response, [result]);
      updateServiceApprovalCards([result], cards, approvals);
      indicator.show(cards.size ? "코드 실행 승인 대기 중" : serviceStage(result));
      result = await readChatStatus(path, visible, { delay: statusCheckInterval, shouldPoll: visible });
    }
  } finally {
    response.hidden = false;
    indicator.remove();
    approvals.remove();
  }
  if (result && visible()) {
    showServiceDeliveries(response, [result]);
    showWorkResult(response, {service_forward: result, created_at: route.created_at});
    renderMessage(response, result.reply || serviceLabel(result) + "에서 응답을 받지 못했습니다.");
    appendDownloads(response.parentElement, result.attachments);
    recordSessionMessage(sid, result.completed_at);
    renderSessions();
    setMessageTime(response, result.completed_at);
  }
}

function showMaruiResult(endpoint, result, response, sid = selected?.session_id) {
  const path = endpoint + "/" + encodeURIComponent(result.request_id);
  return pollMaruiResult(path, result, response, sid);
}

async function pollMaruiResult(path, result, response, sid = selected?.session_id, selectResult = (value) => value) {
  const visible = () => selected?.session_id === sid && Boolean(response?.isConnected);
  const indicator = createProgress(response, Date.parse(result.created_at) || Date.now());
  try {
    while (visible() && forwardPending(result)) {
      const status = result.status === "queued" ? "마루이 앱에 요청 전달 중…" : "마루이 앱에서 처리 중…";
      indicator.show(status);
      const value = await readChatStatus(path, visible, { delay: statusCheckInterval, shouldPoll: visible });
      if (!value) return;
      result = selectResult(value);
      if (visible() && result?.request) showServiceDeliveries(response, [result]);
    }
  } finally {
    indicator.remove();
  }
  if (visible()) {
    showWorkResult(response, {marui_forward: result});
    renderMessage(response, result.reply || "마루이에서 응답을 받지 못했습니다.");
    recordSessionMessage(sid, result.completed_at);
    renderSessions();
    setMessageTime(response, result.completed_at);
  }
}

function drawAttachments() {
  const list = el("attachments");
  const compact = attachments.length > 3;
  list.replaceChildren();
  attachments.forEach((file, index) => {
    const item = node("li");
    const name = node("bdi", "draft-file-name", file.name);
    name.title = file.name;
    item.append(paperclipIcon(), name);
    item.hidden = compact && index > 0;
    if (compact && index === 0) {
      const toggle = node("button", "plain-button draft-files-toggle");
      toggle.type = "button";
      const extra = attachments.length - 1;
      function showAll(expanded) {
        toggle.textContent = expanded ? "접기" : "+" + extra;
        toggle.setAttribute("aria-expanded", String(expanded));
        toggle.setAttribute("aria-label", expanded ? "첨부 파일 접기" : "첨부 파일 " + extra + "개 더 보기");
        for (const row of list.children) row.hidden = !expanded && row !== item;
      }
      showAll(false);
      toggle.addEventListener("click", () => showAll(toggle.getAttribute("aria-expanded") !== "true"));
      item.append(toggle);
    }
    const remove = window.actionIcon(node("button"), "close", file.name + " 제거");
    remove.type = "button";
    remove.addEventListener("click", () => {
      if (sending) return;
      attachments = attachments.filter((other) => other !== file);
      drawAttachments();
    });
    item.append(remove);
    list.prepend(item);
  });
  el("prompt").required = !attachments.length;
  updateControls();
}

function whenMediaLoads(media, event, start) {
  return new Promise((resolve, reject) => {
    const done = (error) => {
      clearTimeout(timeout);
      media.removeEventListener(event, ready);
      media.removeEventListener("error", failed);
      if (error) reject(error);
      else resolve();
    };
    const ready = () => done();
    const failed = () => done(new Error("이 브라우저에서 사진이나 동영상 형식을 읽을 수 없습니다."));
    const timeout = setTimeout(failed, 9000);
    media.addEventListener(event, ready);
    media.addEventListener("error", failed);
    try {
      start();
    } catch (error) {
      done(error);
    }
  });
}

function jpegFrame(media, width, height) {
  const canvas = document.createElement("canvas");
  const context = canvas.getContext("2d", { alpha: false });
  if (!width || !height || !context) throw new Error("이미지를 읽을 수 없습니다.");
  for (const maxSide of [1152, 800, 500]) {
    const ratio = Math.min(1, maxSide / Math.max(width, height));
    canvas.width = Math.max(1, Math.round(width * ratio));
    canvas.height = Math.max(1, Math.round(height * ratio));
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(media, 0, 0, canvas.width, canvas.height);
    const data = canvas.toDataURL("image/jpeg", 0.75).split(",")[1];
    if (data && data.length <= 240000) return data;
  }
  throw new Error("사진 또는 동영상 프레임을 처리할 수 없습니다.");
}

async function prepareAttachment(file, type) {
  const name = Array.from(file.name.replace(/[\x00-\x1f\x7f]/g, "_")).slice(0, 180).join("") || "첨부";
  if (type === "text") {
    if (!/\.(txt|md|csv|tsv|json|log|ya?ml|xml)$/i.test(name) || file.size > 96000) {
      throw new Error("TXT·Markdown·CSV·JSON 등 96KB 이하의 텍스트 파일을 선택하세요.");
    }
    let text;
    try {
      text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    } catch {
      throw new Error("UTF-8 텍스트 파일을 선택하세요.");
    }
    if (!text.trim() || text.includes("\0") || Array.from(text).length > 32000) {
      throw new Error("내용이 있는 32,000자 이하의 텍스트 파일을 선택하세요.");
    }
    return { kind: "text", name, text };
  }

  const video = file.type.startsWith("video/") || (!file.type && /\.(mp4|mov|m4v|webm)$/i.test(name));
  const image = file.type.startsWith("image/") || (!file.type && /\.(jpe?g|png|webp|heic|heif|avif|gif)$/i.test(name));
  if ((!video && !image) || file.size > (video ? 100 : 20) * 1024 * 1024) {
    throw new Error("사진은 20MB, 동영상은 100MB 이하의 파일을 선택하세요.");
  }
  const media = document.createElement(video ? "video" : "img");
  const href = URL.createObjectURL(file);
  try {
    if (!video) {
      await whenMediaLoads(media, "load", () => { media.src = href; });
      return { kind: "image", name, frames: [jpegFrame(media, media.naturalWidth, media.naturalHeight)] };
    }
    media.muted = true;
    media.playsInline = true;
    media.preload = "auto";
    await whenMediaLoads(media, "loadeddata", () => { media.src = href; });
    if (!Number.isFinite(media.duration) || media.duration <= 0 || media.duration > 120) {
      throw new Error("재생할 수 있는 2분 이하의 동영상을 선택하세요.");
    }
    const frames = [];
    for (const position of [0.1, 0.35, 0.65, 0.9]) {
      const timestamp = media.duration * position;
      if (Math.abs(media.currentTime - timestamp) > 0.001) {
        await whenMediaLoads(media, "seeked", () => { media.currentTime = timestamp; });
      }
      frames.push(jpegFrame(media, media.videoWidth, media.videoHeight));
    }
    return { kind: "video", name, frames };
  } finally {
    media.removeAttribute("src");
    if (video) media.load();
    URL.revokeObjectURL(href);
  }
}

function bindAttachments() {
  const button = el("attach-picker");
  const menu = el("attach-menu");
  button.addEventListener("click", () => {
    if (openPicker === "attach") {
      closePicker(true);
      return;
    }
    closePicker();
    openPicker = "attach";
    menu.hidden = false;
    button.setAttribute("aria-expanded", "true");
    menu.querySelector("button:not(:disabled)")?.focus();
  });
  for (const [choice, input, type] of [["attach-media", "media-input", "media"], ["attach-file", "file-input", "text"]]) {
    el(choice).addEventListener("click", () => {
      closePicker(true);
      el(input).click();
    });
    el(input).addEventListener("change", () => {
      const files = Array.from(el(input).files);
      el(input).value = "";
      if (!files.length) return;
      void run(async () => {
        if (attachments.length + files.length > 4) throw new Error("한 메시지에 최대 4개 파일을 첨부할 수 있습니다.");
        const prepared = [];
        for (const file of files) prepared.push(await prepareAttachment(file, type));
        const pending = attachments.concat(prepared);
        if (pending.reduce((total, file) => total + (file.frames?.length || 0), 0) > 4) {
          throw new Error(errors.too_many_attachment_images);
        }
        attachments = pending;
        setPromptCollapsed(false);
        drawAttachments();
        if (prepared.some((file) => file.kind === "video")) showFeedback("동영상의 대표 장면 4장을 보냅니다. 소리는 포함되지 않습니다.");
      });
    });
  }
}

el("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (loginButton.disabled) return;
  const input = el("gateway-key");
  const key = input.value.trim();
  if (!/^[A-Za-z0-9._~-]{1,256}$/.test(key)) {
    notice("login-status", "Gateway 키를 입력하세요.", true);
    return;
  }
  loginButton.disabled = true;
  notice("login-status", "연결 중…");
  try {
    await api("/v1/browser/login", "POST", undefined, { Authorization: "Bearer " + key });
    input.value = "";
    await connect();
    notice("login-status");
  } catch (error) {
    notice("login-status", describe(error), true);
  } finally {
    loginButton.disabled = false;
  }
});

el("logout").addEventListener("click", async () => {
  const button = el("logout");
  if (button.disabled) return;
  button.disabled = true;
  try {
    await api("/v1/browser/logout", "POST");
    window.location.reload();
  } catch (error) {
    if (error.status === 401) window.location.reload();
    else showFeedback(describe(error), true);
  } finally {
    button.disabled = false;
  }
});
el("more-sessions").addEventListener("click", () => run(() => loadSessions(nextOffset)));
el("model").addEventListener("change", () => {
  setReasons();
  updateControls();
});
el("reasoning").addEventListener("change", updateControls);
el("marui-execution-enabled").addEventListener("change", updateControls);
function submitComposer({ keepOpen = false } = {}) {
  if (isServiceChannel() || el("send").disabled || el("send").hidden) return;
  const message = el("prompt").value.trim();
  if (message || attachments.length) void run(() => sendMessage(message || "첨부한 내용을 설명해 주세요.", { keepOpen }));
}
el("send").addEventListener("click", (event) => {
  event.preventDefault();
  if (isPromptCollapsed()) {
    expandAndFocusPrompt();
    return;
  }
  submitComposer({ keepOpen: false });
});
el("composer").addEventListener("click", (event) => {
  if (!isPromptCollapsed()) return;
  if (event.target.closest("button, a, input, label, select, .setting-menu")) return;
  expandAndFocusPrompt();
});
el("prompt").addEventListener("focus", () => {
  if (isPromptCollapsed()) setPromptCollapsed(false);
  requestAnimationFrame(syncVisualViewport);
  setTimeout(syncVisualViewport, 240);
});
el("prompt").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey
      || event.isComposing || event.keyCode === 229 || event.defaultPrevented) return;
  event.preventDefault();
  if (!event.repeat) submitComposer({ keepOpen: true });
});
el("prompt").addEventListener("input", updateControls);
el("stop").addEventListener("click", async () => {
  const active = activeTurnFor();
  if (!active?.cancellable) return;
  el("stop").disabled = true;
  try {
    await api(active.path + "/cancel", "POST");
    if (activeTurnFor() === active) active.indicator?.show("응답 중지 중…");
  } catch (error) {
    showFeedback(describe(error), true);
  } finally {
    el("stop").disabled = false;
  }
});
el("resume").addEventListener("click", () => run(async () => {
  const session = await api(sessionPath() + "/resume", "POST");
  await openSession(session.session_id);
}));
el("fork").addEventListener("click", () => {
  if (el("details").open) el("details").close();
  void run(async () => {
    const session = await api(sessionPath() + "/fork", "POST", { name: (selected.name || "대화").slice(0, 109) + " (분기)" });
    await openSession(session.session_id);
  });
});
function openRename(session) {
  editingSession = session;
  el("session-name").value = session.name || "";
  el("rename-dialog").showModal();
}
el("rename").addEventListener("click", () => {
  if (el("details").open) el("details").close();
  openRename(selected);
});
el("cancel-rename").addEventListener("click", () => el("rename-dialog").close());
el("rename-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const name = el("session-name").value.trim();
  if (!name) return;
  const id = editingSession.session_id;
  el("rename-dialog").close();
  void run(async () => {
    const session = await api(sessionsAPI + "/" + encodeURIComponent(id), "PATCH", { name });
    if (selected?.session_id === id) {
      selected = { ...selected, ...session };
      renderDetails();
    }
    remember(session);
  });
});
el("cancel-delete").addEventListener("click", () => el("delete-dialog").close());
el("delete-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const id = editingSession.session_id;
  el("delete-dialog").close();
  void run(async () => {
    const result = await api(sessionsAPI + "/" + encodeURIComponent(id), "DELETE");
    sessions = sessions.filter((session) => session.session_id !== id);
    if (Object.hasOwn(tagStore.bindings, id)) {
      delete tagStore.bindings[id];
      saveTagStore();
    }
    if (nextOffset !== null) nextOffset = sessions.length;
    if (selected?.session_id === id) newSession();
    else renderSessions();
    showFeedback(result.antigravity_history_deleted === false
      ? "Gateway 대화를 삭제했습니다. Antigravity 원본 삭제는 확인되지 않았습니다."
      : "대화를 삭제했습니다.");
  });
});
el("brand-home").addEventListener("click", () => {
  if (!el("signin").hidden) return;
  closePicker();
  for (const id of ["fullscreen-editor", "service-editor", "details", "model-dialog", "tag-dialog", "chat-settings"]) {
    if (el(id).open) el(id).close();
  }
  showFeedback();
  if (el("instant-guide").open) el("instant-guide").close();
  if (selected?.instant) newSession();
  else void run(openInstant);
  el("prompt").blur();
});
el("show-sessions").addEventListener("click", () => {
  const sidebar = el("sidebar");
  const open = !sidebar.classList.contains("open");
  setSidebar(open);
});
function hideSchedules() {
  el("show-schedules").setAttribute("aria-expanded", "false");
  el("session-schedules").hidden = true;
  el("schedule-results").replaceChildren();
  el("schedule-answer").textContent = "";
  el("schedule-command").reset();
}

async function showSchedules() {
  const sid = selected?.session_id;
  const results = el("schedule-results");
  el("schedule-command").hidden = el("new-schedule").hidden = !sid;
  const pending = node("p", "muted", "예약을 불러오는 중…");
  results.replaceChildren(pending);
  el("show-schedules").setAttribute("aria-expanded", "true");
  el("session-schedules").hidden = false;
  try {
    el("schedule-channel").hidden = true;
    const {data:items, channel} = sid ? await api(sessionPath(sid) + "/schedules") : {data:[]};
    if (!pending.isConnected || sid !== selected?.session_id) return;
    if (channel) {
      el("channel-enabled").checked = channel.enabled;
      el("channel-push").checked = channel.push;
      el("schedule-channel").hidden = false;
    }
    if (!items.length) {
      pending.textContent = "이 세션에 등록된 예약이 없습니다.";
      return;
    }
    const list = node("ol");
    const format = new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Seoul" });
    for (const item of items) {
      const when = item.status === "paused" ? "일시정지" : format.format(new Date(item.next_run_at)) + " (한국 시간)";
      const row = node("li");
      row.append(node("small", "", when + " · " + (item.repeat_label || "한 번")), node("div", "", item.content));
      window.scheduleUI?.actions(row, item);
      list.append(row);
    }
    results.replaceChildren(list);
  } catch {
    if (!pending.isConnected || sid !== selected?.session_id) return;
    pending.textContent = "예약을 불러오지 못했습니다.";
    const retry = node("button", "button quiet", "다시 시도");
    retry.type = "button";
    retry.addEventListener("click", showSchedules);
    results.append(retry);
  }
}

el("show-schedules").addEventListener("click", () => {
  if (el("session-schedules").hidden) void showSchedules();
  else hideSchedules();
});
el("show-details").addEventListener("click", () => {
  const dialog = el("details");
  if (dialog.open) return;
  dialog.showModal();
  replaceSidebarOrPush("details");
});
el("close-details").addEventListener("click", () => el("details").close());
el("details").addEventListener("click", (event) => {
  if (event.target === el("details")) el("details").close();
});
el("details").addEventListener("close", () => {
  hideSchedules();
  if (!closingFromPopstate) popModalHistoryFor(["details"]);
});

let tagDialogSession = null;
let draftTagIds = new Set();
let editingTagId = null;
let selectedTagColor = tagColors[0].hex;

function renderTagColorSwatches() {
  const container = el("tag-color-swatches");
  container.replaceChildren(...tagColors.map((color) => {
    const swatch = node("button", "tag-color-swatch");
    swatch.type = "button";
    swatch.style.backgroundColor = color.hex;
    swatch.setAttribute("role", "radio");
    swatch.setAttribute("aria-label", color.name);
    swatch.title = color.name;
    swatch.setAttribute("aria-checked", String(selectedTagColor === color.hex));
    swatch.addEventListener("click", () => {
      selectedTagColor = color.hex;
      renderTagColorSwatches();
    });
    return swatch;
  }));
}

function resetTagForm() {
  editingTagId = null;
  el("tag-form-heading").textContent = "새 태그 만들기";
  el("tag-name-input").value = "";
  window.actionIcon(el("tag-create-submit"), "add", "태그 추가");
  el("tag-edit-cancel").hidden = true;
  selectedTagColor = tagColors[tagStore.tags.length % tagColors.length].hex;
  renderTagColorSwatches();
}

function renderTagPickerList() {
  const list = el("tag-picker-list");
  el("tag-picker-empty").hidden = tagStore.tags.length > 0;
  list.replaceChildren(...tagStore.tags.map((tag) => {
    const row = node("div", "tag-picker-row");
    const label = node("label", "tag-picker-label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = draftTagIds.has(tag.id);
    checkbox.addEventListener("change", () => {
      if (checkbox.checked) draftTagIds.add(tag.id);
      else draftTagIds.delete(tag.id);
    });
    label.append(checkbox, tagSvgIcon(tag.color, 15, true), node("span", "tag-picker-name", tag.name));
    const actions = node("div", "tag-picker-actions");
    const editBtn = node("button", "plain-icon edit-icon-btn");
    editBtn.type = "button";
    editBtn.setAttribute("aria-label", tag.name + " 태그 편집");
    editBtn.title = "태그 편집";
    editBtn.append(svgIcon(["M12 20h9", "M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"], 14));
    editBtn.addEventListener("click", () => {
      editingTagId = tag.id;
      el("tag-form-heading").textContent = "태그 수정";
      el("tag-name-input").value = tag.name;
      selectedTagColor = tag.color;
      window.actionIcon(el("tag-create-submit"), "check", "수정 저장");
      el("tag-edit-cancel").hidden = false;
      renderTagColorSwatches();
      el("tag-name-input").focus();
    });
    const deleteBtn = node("button", "plain-icon edit-icon-btn danger-text");
    deleteBtn.type = "button";
    deleteBtn.setAttribute("aria-label", tag.name + " 태그 삭제");
    deleteBtn.title = "태그 삭제";
    deleteBtn.append(svgIcon(["M3.75 6.75h16.5", "M9 6.75V4.5h6v2.25", "M6 6.75l1 13h10l1-13", "M10 10.5v5.75", "M14 10.5v5.75"], 14));
    deleteBtn.addEventListener("click", () => {
      if (!window.confirm(tag.name + " 태그를 삭제할까요?")) return;
      tagStore.tags = tagStore.tags.filter((entry) => entry.id !== tag.id);
      draftTagIds.delete(tag.id);
      for (const sid of Object.keys(tagStore.bindings)) {
        tagStore.bindings[sid] = (tagStore.bindings[sid] || []).filter((id) => id !== tag.id);
        if (!tagStore.bindings[sid].length) delete tagStore.bindings[sid];
      }
      openTagFolders.delete(tag.id);
      saveTagStore();
      if (editingTagId === tag.id) resetTagForm();
      renderTagPickerList();
      renderSessions();
    });
    actions.append(editBtn, deleteBtn);
    row.append(label, actions);
    return row;
  }));
}

function openTagDialog(session) {
  const dialog = el("tag-dialog");
  if (dialog.open) return;
  tagDialogSession = session;
  draftTagIds = new Set(getSessionTagIds(session.session_id));
  el("tag-dialog-session").textContent = session.name || "이름 없는 대화";
  resetTagForm();
  renderTagPickerList();
  dialog.showModal();
  pushModalHistory("tag-dialog");
}

el("tag-edit-cancel").addEventListener("click", resetTagForm);
el("tag-create-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const name = el("tag-name-input").value.trim();
  if (!name) return;
  if (editingTagId) {
    const existing = tagStore.tags.find((entry) => entry.id === editingTagId);
    if (existing) {
      existing.name = name;
      existing.color = selectedTagColor;
    }
  } else {
    const id = "tag_" + newRequestId().slice(0, 8);
    tagStore.tags.push({ id, name, color: selectedTagColor });
    draftTagIds.add(id);
  }
  saveTagStore();
  resetTagForm();
  renderTagPickerList();
  renderSessions();
});
el("cancel-tag-dialog").addEventListener("click", () => el("tag-dialog").close());
el("apply-tag-dialog").addEventListener("click", () => {
  if (tagDialogSession) {
    const selectedIds = [...draftTagIds].filter((id) => tagStore.tags.some((t) => t.id === id));
    if (selectedIds.length) tagStore.bindings[tagDialogSession.session_id] = selectedIds;
    else delete tagStore.bindings[tagDialogSession.session_id];
    saveTagStore();
    renderSessions();
  }
  el("tag-dialog").close();
});
el("tag-dialog").addEventListener("click", (event) => {
  if (event.target === el("tag-dialog")) el("tag-dialog").close();
});
el("tag-dialog").addEventListener("close", () => {
  tagDialogSession = null;
  if (!closingFromPopstate) popModalHistoryFor(["tag-dialog"]);
});

const managedServicesAPI = "/v1/managed-services";
const serviceReadinessLabels = {
  ready: "실행 준비 완료",
  mcp_connection_unconfigured: "MCP 연결 미설정",
  codex_access_required: "Codex 권한 필요",
  service_paused: "일시중지됨",
  session_missing: "세션 재생성 필요",
};
let serviceEditorRecord = null;
let serviceEditorCatalog = { skills: [], mcp_bindings: [] };
let serviceEditorSkills = [];
let serviceEditorMcps = [];
let serviceMemoryRevision = null;

const settingsTitles = {
  common: "일반 설정",
  general: "일반 & Instant 대화 세션",
  service: "서비스 세션",
  skill: "스킬 관리",
  theme: "테마",
  schedule: "예약 및 자동 메시지",
};
let currentSettingsPanel = "general";

function themeSwatch(themeId) {
  const swatch = node("span", "theme-swatch");
  window.chatTheme.paint(swatch, themeId);
  const side = node("span");
  const main = node("span");
  main.append(node("i"), node("i"));
  swatch.append(side, main);
  return swatch;
}

function renderThemeOptions() {
  const container = el("theme-options");
  if (!container) return;
  const { presets, systemThemes, current } = window.chatTheme;
  const entries = [{ id: "auto", name: "시스템 설정", split: Object.values(systemThemes) }, ...presets];
  container.replaceChildren();
  let group;
  for (const entry of entries) {
    if (entry.mode !== group) {
      group = entry.mode;
      container.append(node("strong", "theme-group-title", group === "dark" ? "다크" : "라이트"));
    }
    const button = node("button", "theme-option");
    button.type = "button";
    button.setAttribute("role", "radio");
    button.setAttribute("aria-checked", String(current() === entry.id));
    if (entry.split) {
      const split = node("span", "theme-swatch-split");
      for (const part of entry.split) split.append(themeSwatch(part));
      button.append(split);
    } else {
      button.append(themeSwatch(entry.id));
    }
    button.append(node("span", "", entry.name));
    button.dataset.choice = entry.id;
    button.addEventListener("click", () => window.chatTheme.set(entry.id));
    container.append(button);
  }
}

window.addEventListener("marui-theme-change", () => {
  for (const option of document.querySelectorAll("#theme-options [data-choice]")) {
    option.setAttribute("aria-checked", String(option.dataset.choice === window.chatTheme.current()));
  }
});

function syncSettingsHeader() {
  const dialog = el("chat-settings");
  if (dialog.dataset.scheduleView) return window.scheduleUI.syncHeader();
  if (compactSettings.matches && dialog.dataset.view === "panel") {
    el("chat-settings-title").textContent = settingsTitles[currentSettingsPanel] || "설정";
  } else {
    el("chat-settings-title").textContent = "설정";
  }
}

const runnerSettingsPath = "/v1/settings/general/runner/";

async function loadRunnerChannels() {
  const channels = ["general", "instant"];
  for (const channel of channels) el(channel + "-runner").disabled = true;
  try {
    const settings = await api(runnerSettingsPath + "channels");
    for (const channel of channels) {
      const toggle = el(channel + "-runner");
      toggle.checked = settings.channels[channel];
      toggle.disabled = !settings.enabled;
      notice(channel + "-runner-status", settings.enabled ? "" : "키 설정에서 Ubuntu runner 사용을 허용하세요.");
    }
  } catch (error) {
    for (const channel of channels) notice(channel + "-runner-status", describe(error), true);
  }
}

for (const channel of ["general", "instant"]) {
  const toggle = el(channel + "-runner");
  toggle.addEventListener("change", async () => {
    const connected = toggle.checked;
    toggle.disabled = true;
    try {
      await api(runnerSettingsPath + channel, "PUT", { connected });
      notice(channel + "-runner-status", connected ? "러너 연결을 켰습니다." : "러너 연결을 껐습니다.");
    } catch (error) {
      toggle.checked = !connected;
      notice(channel + "-runner-status", describe(error), true);
    } finally {
      toggle.disabled = false;
    }
  });
}

async function showChatSettingsPanel(panel) {
  if (currentSettingsPanel === "skill" && panel !== "skill" && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) {
    return;
  }
  currentSettingsPanel = panel;
  const dialog = el("chat-settings");
  const enteringMobilePanel = compactSettings.matches && dialog.open && dialog.dataset.view === "menu";
  dialog.dataset.view = "panel";
  if (enteringMobilePanel || panel === "schedule") pushModalHistory("chat-settings-panel");
  dialog.classList.toggle("wide", panel === "skill");
  for (const kind of ["common", "general", "service", "skill", "theme", "schedule"]) {
    el(kind + "-settings-panel").hidden = kind !== panel;
    const button = el(kind + "-settings-nav");
    if (kind === panel) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  syncSettingsHeader();
  if (panel === "schedule") return window.scheduleUI.enter();
  if (panel === "common") {
    await loadCommonSettings();
    return;
  }
  if (panel === "theme") {
    renderThemeOptions();
    return;
  }
  if (panel === "skill") {
    if (window.chatSkillsPanel) await window.chatSkillsPanel.load();
    return;
  }
  if (panel === "general") {
    notice("general-settings-status");
    void loadRunnerChannels();
    void loadGeneralMemoryTree();
    return;
  }
  const list = el("managed-service-list");
  list.replaceChildren();
  notice("managed-service-status");
  try {
    const catalog = await api(managedServicesAPI);
    for (const service of catalog.data) {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "button quiet service-list-button";
      const stateLabel = !service.enabled ? "일시중지" : (service.ready ? "준비 완료" : "준비 필요");
      button.append(node("span", "", service.display_name), node("small", "muted", stateLabel));
      button.addEventListener("click", () => void openServiceEditor(service.session_id));
      item.append(button);
      list.append(item);
    }
    const connected = catalog.connected_services || [];
    for (const service of connected) {
      const item = node("li");
      const button = node("button", "button quiet service-list-button");
      button.type = "button";
      const status = service.service_online ? "온라인" : "오프라인";
      button.append(node("span", "", service.display_name), node("small", "muted", "앱 연결 · " + status));
      button.addEventListener("click", () => void openServiceEditor(service.session_id));
      item.append(button);
      list.append(item);
    }
    if (!catalog.data.length && !connected.length) notice("managed-service-status", "등록된 서비스 세션이 없습니다.");
  } catch (error) {
    notice("managed-service-status", describe(error), true);
  }
}

function populateServiceModels(currentModel) {
  const select = el("service-editor-model");
  select.replaceChildren(new Option("기본 모델 (codex)", "codex"));
  const codexModels = models.filter((entry) => entry.backend === "codex");
  for (const item of codexModels) {
    select.add(new Option(item.name || item.id, item.id));
  }
  const value = currentModel || "codex";
  if (!Array.from(select.options).some((opt) => opt.value === value)) {
    select.add(new Option(value, value));
  }
  select.value = value;
}

function addServiceEditorSheetRow({ spreadsheet_id = "", title = "" } = {}) {
  const row = node("div", "service-sheet-row");
  const titleInput = document.createElement("input");
  titleInput.type = "text";
  titleInput.name = "sheet-title";
  titleInput.maxLength = 120;
  titleInput.placeholder = "시트 이름 (예: 생활비)";
  titleInput.value = title || "";
  const idInput = document.createElement("input");
  idInput.type = "text";
  idInput.name = "sheet-id";
  idInput.maxLength = 200;
  idInput.placeholder = "Google Sheets ID";
  idInput.value = spreadsheet_id || "";
  const removeBtn = window.actionIcon(node("button", "danger-text service-binding-action"), "remove", "시트 제거");
  removeBtn.type = "button";
  removeBtn.addEventListener("click", () => row.remove());
  row.append(titleInput, idInput, removeBtn);
  el("service-editor-sheets").append(row);
  return titleInput;
}

function updateServiceSheetsVisibility() {
  const hasSheetsMcp = serviceEditorMcps.some((item) => item.id === "google-sheets");
  const hasRows = el("service-editor-sheets").childElementCount > 0;
  el("service-editor-sheets-box").hidden = !hasSheetsMcp && !hasRows;
}

function renderServiceSkillBindings() {
  const list = el("service-editor-skills");
  list.replaceChildren();
  const byId = new Map((serviceEditorCatalog.skills || []).map((item) => [item.id, item.name]));
  for (const skillId of serviceEditorSkills) {
    const item = node("li", "service-binding-item");
    item.append(node("span", "service-binding-label", byId.get(skillId) || skillId));
    const remove = window.actionIcon(node("button", "danger-text service-binding-action"), "remove", (byId.get(skillId) || skillId) + " 스킬 제거");
    remove.type = "button";
    remove.addEventListener("click", () => {
      serviceEditorSkills = serviceEditorSkills.filter((id) => id !== skillId);
      renderServiceSkillBindings();
    });
    item.append(remove);
    list.append(item);
  }
  el("service-editor-skills-empty").hidden = serviceEditorSkills.length > 0;
}

function renderServiceMcpBindings() {
  const list = el("service-editor-connectors");
  list.replaceChildren();
  const byId = new Map((serviceEditorCatalog.mcp_bindings || []).map((item) => [item.id, item.name || item.id]));
  for (const binding of serviceEditorMcps) {
    const item = node("li", "service-binding-item");
    const info = node("div", "service-binding-info");
    info.append(node("strong", "", byId.get(binding.id) || binding.id));
    info.append(node("small", "muted", binding.connection_ref ? "연결 참조 ID · " + binding.connection_ref : "연결 참조 ID 미설정"));
    const actions = node("div", "service-binding-actions");
    const editBtn = window.actionIcon(node("button", "service-binding-action"), "edit", (byId.get(binding.id) || binding.id) + " MCP 수정");
    editBtn.type = "button";
    editBtn.addEventListener("click", () => void openMcpPicker());
    const removeBtn = window.actionIcon(node("button", "danger-text service-binding-action"), "remove", (byId.get(binding.id) || binding.id) + " MCP 제거");
    removeBtn.type = "button";
    removeBtn.addEventListener("click", () => {
      serviceEditorMcps = serviceEditorMcps.filter((entry) => entry.id !== binding.id);
      renderServiceMcpBindings();
    });
    actions.append(editBtn, removeBtn);
    item.append(info, actions);
    list.append(item);
  }
  el("service-editor-connectors-empty").hidden = serviceEditorMcps.length > 0;
  updateServiceSheetsVisibility();
}

async function refreshServiceCatalog() {
  const catalog = await api(managedServicesAPI);
  serviceEditorCatalog = {
    skills: catalog.skills || [],
    mcp_bindings: (catalog.mcp_bindings || []).map((item) => (typeof item === "string" ? { id: item, name: item } : item)),
  };
  return catalog;
}

function applyServiceRecordToEditor(entry) {
  serviceEditorRecord = entry;
  const create = entry === null;
  const connected = entry?.channel_type === "service_channel";
  el("service-editor-title").textContent = create ? "서비스 세션 만들기" : (entry.display_name + " · 편집");
  el("service-editor-meta").hidden = create;
  if (connected) {
    el("service-editor-badges").replaceChildren(
      node("span", entry.service_online ? "badge active" : "badge", entry.service_online ? "앱 연결 · 온라인" : "앱 연결 · 오프라인"),
    );
  } else if (!create) {
    el("service-editor-badges").replaceChildren(
      node("span", entry.enabled ? "badge active" : "badge", entry.enabled ? "활성화됨" : "일시중지됨"),
      node("span", entry.ready ? "badge active" : "badge warn", serviceReadinessLabels[entry.readiness_reason] || entry.readiness_state),
    );
  }
  el("service-editor-identity").hidden = !create;
  el("service-editor-name").required = create;
  el("service-editor-id").required = create;
  if (create) {
    el("service-editor-name").value = "";
    el("service-editor-id").value = "";
  }
  populateServiceModels(entry?.model || "codex");
  el("service-editor-model").disabled = connected;
  el("service-editor-model-label").textContent = connected && entry.backend === "antigravity" ? "모델 (Antigravity)" : "모델 (Codex)";
  el("service-editor-model-note").hidden = !connected;
  el("service-chat-memory").checked = create || Boolean(entry?.chat_memory);
  el("service-chat-instructions").checked = Boolean(entry?.chat_instructions);
  el("service-editor-runner-row").hidden = connected;
  el("service-editor-runner").checked = Boolean(entry?.ubuntu_runner);
  el("service-editor-skills-box").hidden = connected;
  el("service-editor-connectors-box").hidden = connected;
  el("service-editor-instructions").value = entry?.instructions || "";
  renderMarkdownPreview(el("service-editor-instructions-preview"), el("service-editor-instructions").value, "작성된 업무 지침이 없습니다.");
  serviceEditorSkills = [...(entry?.skill_ids || [])];
  serviceEditorMcps = (entry?.mcp_bindings || []).map((item) => (
    typeof item === "string"
      ? { id: item, connection_ref: entry?.mcp_connection_ref || null }
      : { id: item.id, connection_ref: item.connection_ref || null }
  ));
  el("service-editor-sheets").replaceChildren();
  const sheets = entry?.ledger_ref?.spreadsheets || (entry?.ledger_ref?.spreadsheet_id ? [entry.ledger_ref] : []);
  sheets.forEach(addServiceEditorSheetRow);
  el("service-editor-sheets-box").open = sheets.length > 0;
  renderServiceSkillBindings();
  renderServiceMcpBindings();
  el("service-editor-history").hidden = !connected;
  el("service-editor-restart").hidden = create || connected;
  el("service-editor-toggle").hidden = create || connected;
  el("service-editor-toggle").textContent = entry?.enabled ? "일시중지" : "다시 활성화";
  el("service-memory-section").hidden = create;
  el("service-editor-delete").hidden = create || connected;
  el("save-service-editor").textContent = create ? "생성" : "저장";
}

async function openSkillPicker() {
  const dialog = el("service-skill-picker");
  if (dialog.open) return;
  const list = el("service-skill-picker-list");
  list.replaceChildren();
  el("service-skill-picker-empty").hidden = true;
  dialog.showModal();
  try {
    await refreshServiceCatalog();
    const available = serviceEditorCatalog.skills;
    el("service-skill-picker-empty").hidden = available.length > 0;
    for (const entry of available) {
      const label = node("label", "picker-row");
      const input = document.createElement("input");
      input.type = "checkbox";
      input.value = entry.id;
      input.checked = serviceEditorSkills.includes(entry.id);
      label.append(input, node("span", "", entry.name));
      list.append(label);
    }
  } catch (error) {
    dialog.close();
    notice("service-editor-status", describe(error), true);
  }
}

async function openMcpPicker() {
  const dialog = el("service-mcp-picker");
  if (dialog.open) return;
  const list = el("service-mcp-picker-list");
  list.replaceChildren();
  el("service-mcp-picker-empty").hidden = true;
  notice("service-mcp-picker-status");
  dialog.showModal();
  try {
    await refreshServiceCatalog();
    const available = serviceEditorCatalog.mcp_bindings;
    const currentById = new Map(serviceEditorMcps.map((entry) => [entry.id, entry.connection_ref || ""]));
    el("service-mcp-picker-empty").hidden = available.length > 0;
    for (const entry of available) {
      const row = node("div", "picker-mcp-row");
      const header = node("label", "picker-row");
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = entry.id;
      checkbox.checked = currentById.has(entry.id);
      header.append(checkbox, node("span", "", entry.name || entry.id));

      const refInput = document.createElement("input");
      refInput.type = "text";
      refInput.maxLength = 128;
      refInput.placeholder = "연결 참조 ID (예: mcpconn_...)";
      refInput.value = currentById.get(entry.id) || "";
      refInput.disabled = !checkbox.checked;
      refInput.dataset.connectorId = entry.id;
      checkbox.addEventListener("change", () => {
        refInput.disabled = !checkbox.checked;
        if (checkbox.checked) refInput.focus();
      });
      row.append(header, refInput);
      list.append(row);
    }
  } catch (error) {
    dialog.close();
    notice("service-editor-status", describe(error), true);
  }
}

let serviceMemoryFiles = [];
let selectedServiceMemoryTopic = null;

async function openServiceEditor(sessionId = null) {
  const dialog = el("service-editor");
  if (dialog.open) return;
  dialog.showModal();
  pushModalHistory("service-editor");
  const save = el("save-service-editor");
  save.disabled = true;
  el("service-editor-form").hidden = true;
  el("service-memory-section").hidden = true;
  el("service-memory-viewer").hidden = true;
  serviceMemoryFiles = [];
  selectedServiceMemoryTopic = null;
  notice("service-editor-status");
  notice("service-memory-status");
  try {
    const catalog = await refreshServiceCatalog();
    const entries = [...catalog.data, ...(catalog.connected_services || [])];
    const entry = sessionId === null ? null : entries.find((item) => item.session_id === sessionId);
    if (sessionId !== null && !entry) throw new Error("편집할 서비스 세션을 찾을 수 없습니다.");
    applyServiceRecordToEditor(entry);
    el("developer-preset").hidden = Boolean(entry) || entries.some(item => item.service_id === "terminal");
    save.disabled = false;
    if (entry) void loadServiceEditorMemory();
  } catch (error) {
    notice("service-editor-status", describe(error), true);
  } finally {
    el("service-editor-form").hidden = false;
  }
}

function selectServiceMemoryTopic(topic) {
  selectedServiceMemoryTopic = topic;
  const item = serviceMemoryFiles.find((entry) => entry.topic === topic) || null;
  renderMemoryTree(
    el("service-memory-tree"),
    serviceMemoryFiles.map((entry) => entry.topic),
    selectedServiceMemoryTopic,
    (chosen) => selectServiceMemoryTopic(chosen),
  );
  if (!item) {
    el("service-memory-viewer").hidden = true;
    return;
  }
  el("service-memory-file-name").textContent = item.topic;
  renderMarkdownPreview(el("service-memory-preview"), item.content, "저장된 내용이 없습니다.");
  el("service-memory-viewer").hidden = false;
}

async function loadServiceEditorMemory(preferredTopic = selectedServiceMemoryTopic) {
  if (!serviceEditorRecord) return;
  const targetSessionId = serviceEditorRecord.session_id;
  notice("service-memory-status", "장기기억을 불러오는 중…");
  try {
    const result = await api(sessionsAPI + "/" + encodeURIComponent(targetSessionId) + "/service-memory");
    if (serviceEditorRecord?.session_id !== targetSessionId) return;
    serviceMemoryRevision = result.revision;
    serviceMemoryFiles = result.files || [];
    notice("service-memory-status", serviceMemoryFiles.length ? "" : "저장된 장기기억 파일이 없습니다.");
    const nextTopic = serviceMemoryFiles.find((entry) => entry.topic.toLowerCase() === preferredTopic?.toLowerCase())?.topic;
    selectServiceMemoryTopic(nextTopic);
  } catch (error) {
    if (serviceEditorRecord?.session_id === targetSessionId) {
      notice("service-memory-status", describe(error), true);
    }
  }
}

let modalHistoryStack = [];
let ignoringPopstate = 0;
let closingFromPopstate = false;

function pushModalHistory(tag) {
  modalHistoryStack.push(tag);
  window.history.pushState({ ...window.history.state, modal: tag, depth: modalHistoryStack.length }, "");
}

function replaceSidebarOrPush(tag) {
  if (modalHistoryStack.at(-1) !== "sidebar") return pushModalHistory(tag);
  setSidebar(false, true);
  modalHistoryStack[modalHistoryStack.length - 1] = tag;
  window.history.replaceState({ ...window.history.state, modal: tag }, "");
}

function popModalHistoryFor(tags) {
  let count = 0;
  while (modalHistoryStack.length && tags.includes(modalHistoryStack.at(-1))) {
    modalHistoryStack.pop();
    count++;
  }
  if (count > 0) {
    ignoringPopstate++;
    window.history.go(-count);
  }
}

function settingHelpButton(title, description) {
  const button = node("button", "plain-icon setting-help", "?");
  button.type = "button";
  button.setAttribute("aria-label", title + " 도움말");
  button.setAttribute("aria-haspopup", "dialog");
  button.dataset.settingHelp = description;
  return button;
}

document.addEventListener("click", event => {
  const button = event.target.closest("[data-setting-help]");
  if (!button) return;
  const dialog = el("setting-help-dialog");
  el("setting-help-title").textContent = button.getAttribute("aria-label");
  el("setting-help-extra").replaceChildren();
  el("setting-help-description").textContent = button.dataset.settingHelp;
  dialog.showModal();
  pushModalHistory("setting-help-dialog");
});
function outsideHelp(event) {
  const bounds = event.currentTarget.getBoundingClientRect();
  return event.target === event.currentTarget && (event.clientX < bounds.left || event.clientX > bounds.right ||
    event.clientY < bounds.top || event.clientY > bounds.bottom);
}
let helpBackdropPressed = false;
el("setting-help-dialog").addEventListener("pointerdown", event => { helpBackdropPressed = outsideHelp(event); });
el("setting-help-dialog").addEventListener("click", event => {
  if (helpBackdropPressed && outsideHelp(event)) event.currentTarget.close();
  helpBackdropPressed = false;
});
el("setting-help-dialog").addEventListener("close", () => popModalHistoryFor(["setting-help-dialog"]));

window.addEventListener("popstate", () => {
  if (ignoringPopstate > 0) {
    ignoringPopstate--;
    sessionLink(selected?.session_id);
    return;
  }
  if (!modalHistoryStack.length) return;
  if (modalHistoryStack.pop() === "sidebar") {
    setSidebar(false, true);
    el("show-sessions").focus();
    return;
  }
  if (el("setting-help-dialog").open) {
    el("setting-help-dialog").close();
    return;
  }
  if (el("fullscreen-editor").open) {
    if (fullscreenSaving) {
      pushModalHistory("fullscreen-editor");
      return;
    }
    closingFromPopstate = true;
    el("fullscreen-editor").close();
    closingFromPopstate = false;
    return;
  }
  if (el("service-editor").open) {
    closingFromPopstate = true;
    el("service-editor").close();
    closingFromPopstate = false;
    return;
  }
  if (el("tag-dialog").open) {
    closingFromPopstate = true;
    el("tag-dialog").close();
    closingFromPopstate = false;
    return;
  }
  if (el("model-dialog").open) {
    closingFromPopstate = true;
    el("model-dialog").close();
    closingFromPopstate = false;
    return;
  }
  if (el("details").open) {
    closingFromPopstate = true;
    el("details").close();
    closingFromPopstate = false;
    return;
  }
  const settingsDialog = el("chat-settings");
  if (settingsDialog.open) {
    if (settingsDialog.dataset.scheduleView) {
      window.scheduleUI.back(true);
      return;
    }
    if (compactSettings.matches && settingsDialog.dataset.view === "panel") {
      if (currentSettingsPanel === "skill" && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) {
        pushModalHistory("chat-settings-panel");
        return;
      }
      settingsDialog.dataset.view = "menu";
      settingsDialog.classList.remove("wide");
      el("chat-settings-title").textContent = "설정";
      return;
    }
    if (currentSettingsPanel === "skill" && settingsDialog.dataset.view === "panel"
        && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) {
      pushModalHistory("chat-settings");
      return;
    }
    closingFromPopstate = true;
    settingsDialog.close();
    closingFromPopstate = false;
  }
});

el("service-editor").addEventListener("close", () => {
  if (!closingFromPopstate) popModalHistoryFor(["service-editor"]);
});

el("show-chat-settings").addEventListener("click", () => {
  const dialog = el("chat-settings");
  if (dialog.open) return;
  dialog.showModal();
  replaceSidebarOrPush("chat-settings");
  if (compactSettings.matches) {
    dialog.dataset.view = "menu";
    dialog.classList.remove("wide");
    el("chat-settings-title").textContent = "설정";
  } else {
    dialog.dataset.view = "panel";
    void showChatSettingsPanel("general");
  }
});
el("chat-settings-back").addEventListener("click", () => {
  if (el("chat-settings").dataset.scheduleView) return window.scheduleUI.back(false);
  if (currentSettingsPanel === "skill" && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) return;
  const dialog = el("chat-settings");
  dialog.dataset.view = "menu";
  dialog.classList.remove("wide");
  el("chat-settings-title").textContent = "설정";
  popModalHistoryFor(["chat-settings-panel"]);
});
compactSettings.addEventListener("change", () => {
  const dialog = el("chat-settings");
  if (!dialog.open) return;
  if (!compactSettings.matches && dialog.dataset.view === "menu") {
    void showChatSettingsPanel(currentSettingsPanel || "general");
  } else {
    syncSettingsHeader();
  }
});
el("close-chat-settings").addEventListener("click", () => {
  if (currentSettingsPanel === "skill" && el("chat-settings").dataset.view === "panel"
      && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) return;
  el("chat-settings").close();
});
el("chat-settings").addEventListener("cancel", (event) => {
  if (currentSettingsPanel === "skill" && el("chat-settings").dataset.view === "panel"
      && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) {
    event.preventDefault();
  }
});
el("chat-settings").addEventListener("close", () => {
  const dialog = el("chat-settings");
  dialog.classList.remove("wide");
  dialog.dataset.view = "menu";
  el("chat-settings-title").textContent = "설정";
  currentSettingsPanel = "general";
  if (window.chatSkillsPanel) window.chatSkillsPanel.reset();
  if (!closingFromPopstate) popModalHistoryFor(["schedule-detail", "chat-settings-panel", "chat-settings"]);
});
el("common-settings-nav").addEventListener("click", () => void showChatSettingsPanel("common"));
el("general-settings-nav").addEventListener("click", () => void showChatSettingsPanel("general"));
el("theme-settings-nav").addEventListener("click", () => void showChatSettingsPanel("theme"));
let commonSettingsState = {
  service_cache_enabled: true,
  service_session_cache_enabled: true,
  disabled_service_ids: [],
  default_backend: null,
  default_model: null,
  default_reasoning_effort: null,
  services: [],
  total_cached_count: 0,
};

// System select popups can ignore the chat font size. Keep the select as the value source.
function bindDropdown(select, signal) {
  const label = select.labels[0];
  const trigger = node("button", "dropdown-trigger");
  trigger.type = "button";
  trigger.id = select.id + "-trigger";
  trigger.setAttribute("aria-haspopup", "listbox");
  trigger.setAttribute("aria-expanded", "false");
  const list = node("div", "dropdown-list");
  list.id = select.id + "-list";
  list.hidden = true;
  list.setAttribute("role", "listbox");
  const accessibleName = select.getAttribute("aria-label");
  if (label) {
    label.id ||= select.id + "-label";
    list.setAttribute("aria-labelledby", label.id);
    trigger.setAttribute("aria-labelledby", label.id + " " + trigger.id);
    label.htmlFor = trigger.id;
  } else if (accessibleName) {
    list.setAttribute("aria-label", accessibleName);
  }
  if (select.hasAttribute("aria-describedby")) {
    trigger.setAttribute("aria-describedby", select.getAttribute("aria-describedby"));
  }
  trigger.setAttribute("aria-controls", list.id);
  const field = node("div", "dropdown-field");
  field.append(trigger, list);
  select.after(field);
  select.hidden = true;

  function sync() {
    trigger.replaceChildren(node("span", "", select.selectedOptions[0]?.text || "선택"));
    if (!label && accessibleName) trigger.setAttribute("aria-label", accessibleName + ", " + trigger.textContent);
    trigger.disabled = select.disabled || !Array.from(select.options).some(option => !option.disabled && !option.hidden);
    closeList();
  }
  const observer = new MutationObserver(sync);
  observer.observe(select, { childList: true, attributeFilter: ["disabled"] });
  signal?.addEventListener("abort", () => observer.disconnect(), { once: true });
  select.addEventListener("change", sync, { signal });
  sync();

  function closeList() {
    list.hidden = true;
    trigger.setAttribute("aria-expanded", "false");
  }
  function focusOption(index) {
    const item = list.children[index];
    item.focus({ preventScroll: true });
    item.scrollIntoView({ block: "nearest" });
  }
  const dialog = select.closest("dialog");
  function openList() {
    if (trigger.disabled || !list.hidden) return;
    const options = Array.from(select.options).filter(option => !option.disabled && !option.hidden);
    list.replaceChildren(...options.map(option => {
      const item = node("button", "dropdown-item", option.text);
      item.type = "button";
      item.tabIndex = -1;
      item.setAttribute("role", "option");
      item.setAttribute("aria-selected", String(option.selected));
      item.onclick = () => {
        closeList();
        trigger.focus({ preventScroll: true });
        if (option.selected || option.disabled || select.disabled) return;
        select.selectedIndex = option.index;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      };
      return item;
    }));
    list.hidden = false;
    trigger.setAttribute("aria-expanded", "true");
    // Keep the list anchored below the field even near the bottom of the dialog.
    const layout = select.closest("#schedule-body, .decision-body")
      || select.closest(compactSettings.matches ? ".session-settings-layout" : ".settings-panel")
      || dialog;
    const bounds = layout.getBoundingClientRect();
    list.style.maxHeight = "min(19rem, " + Math.max(0, layout.clientHeight - trigger.offsetHeight - 12) + "px)";
    const overflow = list.getBoundingClientRect().bottom - bounds.bottom + 4;
    if (overflow > 0) layout.scrollTop += overflow;
    focusOption(Math.max(0, options.findIndex(option => option.selected)));
  }
  trigger.addEventListener("click", () => list.hidden ? openList() : closeList());
  dialog.addEventListener("pointerdown", event => {
    if (!field.contains(event.target)) closeList();
  }, { signal });
  dialog.addEventListener("focusin", event => {
    if (!field.contains(event.target)) closeList();
  }, { signal });
  dialog.addEventListener("close", closeList, { signal });
  window.addEventListener("resize", closeList, { signal });
  trigger.addEventListener("keydown", event => {
    if (!["ArrowDown", "ArrowUp"].includes(event.key)) return;
    event.preventDefault();
    openList();
  });
  list.addEventListener("keydown", event => {
    const index = Array.prototype.indexOf.call(list.children, event.target);
    const last = list.children.length - 1;
    const next = { ArrowDown: Math.min(last, index + 1), ArrowUp: Math.max(0, index - 1), Home: 0, End: last };
    if (Object.hasOwn(next, event.key)) {
      event.preventDefault();
      focusOption(next[event.key]);
    } else if (event.key === "Tab" || event.key === "Escape") {
      if (event.key === "Escape") event.preventDefault();
      closeList();
      trigger.focus({ preventScroll: true });
    }
  });
  return sync;
}

// The composer keeps two hidden selects as state for its separate model dialog.
const dropdowns = new Map(Array.from(document.querySelectorAll("dialog select"), select => [select, bindDropdown(select)]));

let instantConfig = null;
const instantModel = el("instant-session-model");
const instantSlider = el("instant-session-reasoning");
const minutes = el("instant-minutes");
const limitSelect = el("instant-limit");
let instantChoices = [];
for (const n of [5,10,15,30,60,180,360,720,1440,0]) {
  minutes.add(new Option(!n ? "제한 없음" : n < 60 ? n + "분" : n / 60 + "시간", n));
}
for (const n of [8,16,32,64,128,0]) limitSelect.add(new Option(n ? n + "K" : "자동", n * 1024));

function contextMarker(article, text) {
  if (!article || !text) return;
  const previous = article.previousElementSibling;
  if (previous?.classList.contains("context-marker")) previous.textContent = text;
  else article.before(node("div", "context-marker", text));
}

async function openInstant() {
  instantConfig = await api(sessionsAPI + "/instant", "POST");
  renderInstantSettings();
  await openSession(instantConfig.session_id);
}
el("instant-clear").onclick = () => run(async () => {
  if (!selected?.instant || !confirm("모든 기기에서 이 키의 Instant 대화 기록과 현재 맥락을 삭제할까요? 장기기억은 유지됩니다. 이 작업은 되돌릴 수 없습니다.")) return;
  await api(sessionsAPI + "/instant/history", "DELETE");
  el("details").close();
  await openInstant();
});
el("open-instant").onclick = () => run(openInstant);
el("open-general").onclick = () => newSession();
el("instant-help").onclick = () => run(async () => {
  instantConfig = await api(sessionsAPI + "/instant", "POST");
  if (!selected?.instant) return;
  renderInstantSettings();
  el("instant-time-info").textContent = instantConfig.context_minutes
    ? "마지막 응답 후 " + minutes.selectedOptions[0].text + " 경과 시 다음 질문부터 새 맥락으로 시작합니다."
    : "시간에 따른 자동 초기화가 꺼져 있습니다.";
  el("instant-limit-info").textContent = (instantConfig.context_limit
    ? limitSelect.selectedOptions[0].text + " 토큰에 도달하면" : "자동 관리 중 맥락이 길어지면")
    + " 다음 요청 전에 핵심 내용과 진행 중인 작업을 요약해 이어갑니다. 사용량 정보가 없으면 추정치를 사용합니다.";
  el("instant-guide").showModal();
});

function renderInstantSettings() {
  if (!instantConfig) return;
  const config = instantConfig;
  minutes.value = config.context_minutes;
  limitSelect.value = config.context_limit;
  // Assigning select.value directly does not emit a change event.
  dropdowns.get(minutes)();
  dropdowns.get(limitSelect)();
  instantModel.replaceChildren(...models.map(m => new Option(names[m.backend] + " · " + m.name, m.backend + ":" + m.id)));
  instantModel.value = config.backend + ":" + config.model;
  if (!instantModel.value) instantModel.add(new Option(config.model, config.backend + ":" + config.model, true, true));
  setInstantChoices(config.reasoning_effort);
}

function setInstantChoices(effort) {
  const model = models.find(m => m.backend + ":" + m.id === instantModel.value);
  instantChoices = buildReasoningChoices(model, agentReasoning, "자동");
  instantChoices[0].shortLabel = "자동";
  const index = Math.max(0, instantChoices.findIndex(c => c.value === effort));
  renderReasoningSlider(instantSlider, instantChoices, index, !model, i => {
    updateReasoningSliderValue(instantSlider, instantChoices, i);
    void saveInstant("model");
  });
}
async function saveInstant(section) {
  const status = "instant-" + section + "-status";
  const model = models.find(m => m.backend + ":" + m.id === instantModel.value);
  if (!instantConfig) return;
  minutes.disabled = limitSelect.disabled = instantModel.disabled = true;
  setReasoningSliderDisabled(instantSlider, true);
  try {
    instantConfig = await api(sessionsAPI + "/instant", "PUT", {
      backend: model?.backend || instantConfig.backend, model: model?.id || instantConfig.model,
      reasoning_effort: section === "model" ? instantChoices[instantSlider.value]?.value || null : instantConfig.reasoning_effort,
      context_minutes: Number(minutes.value), context_limit: Number(limitSelect.value)
    });
    if (selected?.instant) {
      Object.assign(selected, instantConfig);
      setModelControls();
      renderDetails();
    }
    notice(status, "저장했습니다.");
  } catch (error) {
    notice(status, describe(error), true);
  } finally {
    minutes.disabled = limitSelect.disabled = instantModel.disabled = false;
    renderInstantSettings();
  }
}
instantModel.onchange = () => {
  setInstantChoices(instantConfig?.reasoning_effort);
  void saveInstant("model");
};
instantSlider.oninput = () => updateReasoningSliderValue(instantSlider, instantChoices, +instantSlider.value);
instantSlider.onchange = () => void saveInstant("model");
minutes.onchange = limitSelect.onchange = () => void saveInstant("context");

const fontSize = el("font-size");
function applyFontSize(value) {
  const size = Math.min(22, Math.max(14, Number(value) || 16));
  fontSize.value = size;
  el("font-value").textContent = size + " px";
  document.documentElement.style.fontSize = size + "px";
  syncCardThemes();
  document.documentElement.style.setProperty("--reading-height", String(1.65 - (size - 16) * .012));
  syncVisualViewport();
}
fontSize.oninput = () => {
  applyFontSize(fontSize.value);
  try { localStorage.setItem("marui-font", fontSize.value); } catch {}
};
try { applyFontSize(localStorage.getItem("marui-font")); } catch {}

const defaultReasoningSlider = el("default-session-reasoning");
let defaultReasoningChoices = [];

function populateDefaultReasoningSlider(modelValue, chosenReason) {
  const entry = models.find((item) => item.backend + ":" + item.id === modelValue);
  defaultReasoningChoices = buildReasoningChoices(entry, agentReasoning, "자동 기본값");
  defaultReasoningChoices[0].shortLabel = "자동";
  const selectedIndex = Math.max(0, defaultReasoningChoices.findIndex((option) => option.value === chosenReason));
  renderReasoningSlider(defaultReasoningSlider, defaultReasoningChoices, selectedIndex, !entry, (index) => {
    updateReasoningSliderValue(defaultReasoningSlider, defaultReasoningChoices, index);
    void saveDefaultReasoning();
  });
  return defaultReasoningChoices[selectedIndex].value || null;
}

function populateDefaultModelSelect(backend, modelId, reasoningEffort) {
  const select = el("default-session-model");
  select.replaceChildren(new Option("자동 기본값", ""));
  for (const item of models) {
    select.add(new Option(names[item.backend] + " · " + item.name, item.backend + ":" + item.id));
  }
  const value = backend && modelId ? backend + ":" + modelId : "";
  if (value && !models.some((item) => item.backend + ":" + item.id === value)) {
    select.add(new Option((names[backend] || backend) + " · " + modelId, value));
  }
  select.value = value;
  select.disabled = !models.length;
  populateDefaultReasoningSlider(select.value, reasoningEffort);
}

function renderCommonSettings(data) {
  commonSettingsState = {
    service_cache_enabled: data.service_cache_enabled !== false,
    service_session_cache_enabled: data.service_session_cache_enabled !== false,
    disabled_service_ids: Array.isArray(data.disabled_service_ids) ? [...data.disabled_service_ids] : [],
    default_backend: data.default_backend || null,
    default_model: data.default_model || null,
    default_reasoning_effort: data.default_reasoning_effort || null,
    services: Array.isArray(data.services) ? data.services : [],
    total_cached_count: Number(data.total_cached_count || 0),
  };
  populateDefaultModelSelect(
    commonSettingsState.default_backend,
    commonSettingsState.default_model,
    commonSettingsState.default_reasoning_effort,
  );
  const master = el("service-cache-enabled");
  master.checked = commonSettingsState.service_cache_enabled;
  master.disabled = false;
  const serviceToggle = el("service-session-cache-enabled");
  serviceToggle.checked = commonSettingsState.service_session_cache_enabled;
  serviceToggle.disabled = !commonSettingsState.service_cache_enabled;
  const canPickServices = commonSettingsState.service_cache_enabled && commonSettingsState.service_session_cache_enabled;
  const total = commonSettingsState.total_cached_count;
  el("service-cache-summary").textContent = total > 0 ? `유효 캐시 ${total}건` : "캐시 없음";
  el("clear-service-cache").disabled = total === 0;

  const list = el("service-cache-list");
  list.replaceChildren();
  list.classList.toggle("is-disabled", !canPickServices);
  const services = commonSettingsState.services;
  el("service-cache-empty").hidden = services.length > 0;
  for (const svc of services) {
    const item = node("li", "service-cache-item");
    const label = node("label", "picker-row service-cache-row");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = svc.cache_enabled !== false;
    checkbox.disabled = !canPickServices;
    checkbox.dataset.serviceId = svc.service_id;
    checkbox.addEventListener("change", () => {
      const nextDisabled = new Set(commonSettingsState.disabled_service_ids);
      if (checkbox.checked) nextDisabled.delete(svc.service_id);
      else nextDisabled.add(svc.service_id);
      void saveCommonSettings({
        service_cache_enabled: commonSettingsState.service_cache_enabled,
        service_session_cache_enabled: commonSettingsState.service_session_cache_enabled,
        disabled_service_ids: Array.from(nextDisabled),
      });
    });
    const meta = node("span", "service-cache-meta");
    const kindText = svc.kind === "managed" ? "관리형" : "앱 연결";
    const statusParts = [kindText];
    if (!svc.service_enabled) statusParts.push("일시중지");
    if (svc.cached_count > 0) statusParts.push(`캐시 ${svc.cached_count}건`);
    meta.append(node("span", "", svc.display_name || svc.service_id), node("small", "muted", statusParts.join(" · ")));
    label.append(checkbox, meta);
    item.append(label);
    list.append(item);
  }
}

async function loadCommonSettings() {
  renderPwaInstallSection();
  el("default-session-model").disabled = true;
  setReasoningSliderDisabled(defaultReasoningSlider, true);
  el("service-cache-enabled").disabled = true;
  el("service-session-cache-enabled").disabled = true;
  el("clear-service-cache").disabled = true;
  el("service-cache-list").replaceChildren();
  el("service-cache-empty").hidden = true;
  notice("common-settings-status", "설정을 불러오는 중…");
  try {
    const data = await api("/v1/settings/general");
    notice("common-settings-status");
    renderCommonSettings(data);
  } catch (error) {
    notice("common-settings-status", describe(error), true);
  }
}

async function saveCommonSettings(patch) {
  el("default-session-model").disabled = true;
  setReasoningSliderDisabled(defaultReasoningSlider, true);
  el("service-cache-enabled").disabled = true;
  el("service-session-cache-enabled").disabled = true;
  notice("common-settings-status", "설정을 저장하는 중…");
  const payload = {
    service_cache_enabled: Boolean(
      patch.service_cache_enabled !== undefined ? patch.service_cache_enabled : commonSettingsState.service_cache_enabled,
    ),
    service_session_cache_enabled: Boolean(
      patch.service_session_cache_enabled !== undefined
        ? patch.service_session_cache_enabled : commonSettingsState.service_session_cache_enabled,
    ),
    disabled_service_ids: patch.disabled_service_ids !== undefined
      ? patch.disabled_service_ids : commonSettingsState.disabled_service_ids,
    default_backend: patch.default_backend !== undefined ? patch.default_backend : commonSettingsState.default_backend,
    default_model: patch.default_model !== undefined ? patch.default_model : commonSettingsState.default_model,
    default_reasoning_effort: patch.default_reasoning_effort !== undefined
      ? patch.default_reasoning_effort : commonSettingsState.default_reasoning_effort,
  };
  try {
    const data = await api("/v1/settings/general", "PUT", payload);
    renderCommonSettings(data);
    if (!selected) setModelControls();
    notice("common-settings-status", "설정을 저장했습니다.");
  } catch (error) {
    renderCommonSettings(commonSettingsState);
    notice("common-settings-status", describe(error), true);
  }
}

el("default-session-model").addEventListener("change", (event) => {
  const raw = event.target.value;
  if (!raw) {
    void saveCommonSettings({ default_backend: null, default_model: null, default_reasoning_effort: null });
    return;
  }
  const sep = raw.indexOf(":");
  const backend = raw.slice(0, sep);
  const modelId = raw.slice(sep + 1);
  const reasoning = populateDefaultReasoningSlider(raw, commonSettingsState.default_reasoning_effort);
  void saveCommonSettings({ default_backend: backend, default_model: modelId, default_reasoning_effort: reasoning });
});

async function saveDefaultReasoning() {
  if (defaultReasoningSlider.disabled) return;
  const reason = defaultReasoningChoices[Number(defaultReasoningSlider.value)]?.value || null;
  if (reason === commonSettingsState.default_reasoning_effort) return;
  const restoreFocus = document.activeElement === defaultReasoningSlider;
  await saveCommonSettings({ default_reasoning_effort: reason });
  if (restoreFocus && document.activeElement === document.body) defaultReasoningSlider.focus({ preventScroll: true });
}

defaultReasoningSlider.addEventListener("input", () => {
  updateReasoningSliderValue(defaultReasoningSlider, defaultReasoningChoices, Number(defaultReasoningSlider.value));
});
defaultReasoningSlider.addEventListener("change", () => void saveDefaultReasoning());

el("service-cache-enabled").addEventListener("change", (event) => {
  void saveCommonSettings({
    service_cache_enabled: event.target.checked,
    service_session_cache_enabled: commonSettingsState.service_session_cache_enabled,
    disabled_service_ids: commonSettingsState.disabled_service_ids,
  });
});

el("service-session-cache-enabled").addEventListener("change", (event) => {
  void saveCommonSettings({
    service_cache_enabled: commonSettingsState.service_cache_enabled,
    service_session_cache_enabled: event.target.checked,
    disabled_service_ids: commonSettingsState.disabled_service_ids,
  });
});

el("clear-service-cache").addEventListener("click", () => void run(async () => {
  el("clear-service-cache").disabled = true;
  notice("common-settings-status", "캐시를 비우는 중…");
  try {
    const data = await api("/v1/settings/general/cache", "DELETE");
    renderCommonSettings(data);
    notice("common-settings-status", "서비스 임시 캐시를 비웠습니다.");
  } catch (error) {
    el("clear-service-cache").disabled = commonSettingsState.total_cached_count === 0;
    notice("common-settings-status", describe(error), true);
  }
}));

function renderPwaInstallSection() {
  const section = el("pwa-install-section");
  if (!section || !window.maruiPwa) return;
  const badge = el("pwa-mode-badge");
  const help = el("pwa-install-help");
  const btn = el("pwa-install-btn");
  if (window.maruiPwa.isStandalone()) {
    badge.textContent = "앱 실행 중";
    help.textContent = "이미 설치된 PWA 앱 환경에서 실행 중입니다.";
    btn.hidden = true;
    return;
  }
  badge.textContent = "브라우저 실행";
  if (window.maruiPwa.canPromptInstall()) {
    help.textContent = "홈 화면에 설치하면 브라우저 주소창 없이 독립적인 앱처럼 사용할 수 있습니다.";
    btn.hidden = false;
    return;
  }
  btn.hidden = true;
  if (window.maruiPwa.isIos()) {
    help.textContent = "Safari 공유 버튼(□↑) → '홈 화면에 추가'를 누르고 '웹 앱으로 열기'가 켜져 있는지 확인한 뒤 추가하세요.";
  } else if (window.maruiPwa.isAndroid()) {
    help.textContent = "브라우저 메뉴(⋮)에서 '앱 설치' 또는 '홈 화면에 추가'를 선택하면 앱으로 설치할 수 있습니다.";
  } else {
    help.textContent = "브라우저 주소창의 앱 설치 아이콘 또는 메뉴에서 '앱 설치'를 선택해 설치할 수 있습니다.";
  }
}

el("pwa-install-btn").addEventListener("click", () => void run(async () => {
  if (!window.maruiPwa) return;
  const result = await window.maruiPwa.promptInstall();
  renderPwaInstallSection();
  if (result && result.outcome === "accepted") {
    notice("common-settings-status", "앱 설치 요청을 수락했습니다.");
  }
}));
window.addEventListener("marui-pwa-change", renderPwaInstallSection);
window.addEventListener("marui-pwa-resume", () => {
  if (el("signin").hidden && !activeTurn && !streamController) {
    void loadSessions().catch(() => undefined);
  }
});
renderPwaInstallSection();
let generalMemorySelection = 0;
let documentView = null;

function setDocumentEditing(editing) {
  const {file, isIndex} = documentView;
  el("fullscreen-editor-text").hidden = !editing;
  el("fullscreen-editor-text").value = file.content;
  el("general-memory-preview").hidden = editing;
  const preview = el("general-memory-preview");
  if (documentView.plainText) preview.replaceChildren(node("pre", "", file.content));
  else renderMarkdownPreview(preview, file.content, "작성된 내용이 없습니다.");
  el("edit-general-memory").hidden = editing || isIndex;
  el("fullscreen-editor-cancel").textContent = editing ? "취소" : "닫기";
  el("fullscreen-editor-done").hidden = !editing;
  if (editing) el("fullscreen-editor-text").focus();
}
el("edit-general-memory").addEventListener("click", () => setDocumentEditing(true));

async function selectGeneralMemoryFile(filePath, button) {
  const sequence = ++generalMemorySelection;
  const isIndex = filePath === "memory.md";
  const topic = filePath.startsWith("topics/");
  const path = "/v1/settings/memory/" + (isIndex ? "index/content" : topic
    ? encodeURIComponent(filePath.slice(7)) : "documents/" + encodeURIComponent(filePath));
  notice("general-memory-status", "파일을 불러오는 중…");
  try {
    const file = await api(path);
    if (sequence !== generalMemorySelection || !el("chat-settings").open || currentSettingsPanel !== "general") return;
    notice("general-memory-status");
    documentView = {file, isIndex};
    showFullscreenEditor({
      title: filePath, text: file.content, mono: true, maxLength: topic ? 16000 : 6000, trigger: button,
      onSave: async (content) => {
        documentView.file = await api(path, "PUT", {content, expected_revision: documentView.file.revision});
      },
    });
    setDocumentEditing(false);
  } catch (error) {
    if (sequence === generalMemorySelection) notice("general-memory-status", describe(error), true);
  }
}

async function loadGeneralMemoryTree() {
  const sequence = ++generalMemorySelection;
  el("general-memory-topics").replaceChildren();
  notice("general-memory-status", "문서 목록을 불러오는 중…");
  try {
    const {paths} = await api("/v1/settings/memory/documents");
    if (sequence !== generalMemorySelection || !el("chat-settings").open || currentSettingsPanel !== "general") return;
    renderMemoryTree(el("general-memory-topics"), paths, null,
      (filePath, button) => void selectGeneralMemoryFile(filePath, button));
    notice("general-memory-status");
  } catch (error) {
    if (sequence === generalMemorySelection) notice("general-memory-status", describe(error), true);
  }
}

el("service-settings-nav").addEventListener("click", () => void showChatSettingsPanel("service"));
el("skill-settings-nav").addEventListener("click", () => void showChatSettingsPanel("skill"));
el("developer-preset").addEventListener("click", () => {
  el("service-editor-name").value = "개발 에이전트";
  el("service-editor-id").value = "terminal";
  if (serviceEditorCatalog.skills.some(item => item.id === "terminal") && !serviceEditorSkills.includes("terminal")) {
    serviceEditorSkills.push("terminal");
    renderServiceSkillBindings();
  }
  el("service-editor-runner").checked = true;
  notice("service-editor-status", "코드 실행에는 키 관리의 Runner 사용 허용과 서비스 실행 승인 권한이 필요합니다. 업무 지침을 비워 두면 기본 개발 지침을 사용합니다.");
});
el("create-service").addEventListener("click", () => void openServiceEditor());
el("edit-service").addEventListener("click", () => {
  if (isServiceChannel()) void openServiceEditor(selected.session_id);
});
el("service-editor-history").addEventListener("click", () => void run(async () => {
  const sessionId = serviceEditorRecord.session_id;
  el("service-editor").close();
  if (el("chat-settings").open) el("chat-settings").close();
  await loadSessions();
  await openSession(sessionId);
}));
el("close-service-editor").addEventListener("click", () => el("service-editor").close());
el("add-service-editor-sheet").addEventListener("click", () => addServiceEditorSheetRow().focus());
el("add-service-skill").addEventListener("click", () => void openSkillPicker());
el("close-skill-picker").addEventListener("click", () => el("service-skill-picker").close());
el("cancel-skill-picker").addEventListener("click", () => el("service-skill-picker").close());
el("service-skill-picker-form").addEventListener("submit", (event) => {
  event.preventDefault();
  serviceEditorSkills = Array.from(
    el("service-skill-picker-list").querySelectorAll('input[type="checkbox"]:checked'),
    (input) => input.value,
  );
  renderServiceSkillBindings();
  el("service-skill-picker").close();
});
el("add-service-mcp").addEventListener("click", () => void openMcpPicker());
el("close-mcp-picker").addEventListener("click", () => el("service-mcp-picker").close());
el("cancel-mcp-picker").addEventListener("click", () => el("service-mcp-picker").close());
el("service-mcp-picker-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const next = [];
  for (const row of el("service-mcp-picker-list").querySelectorAll(".picker-mcp-row")) {
    const checkbox = row.querySelector('input[type="checkbox"]');
    const refInput = row.querySelector('input[type="text"]');
    if (checkbox.checked) {
      next.push({ id: checkbox.value, connection_ref: refInput.value.trim() || null });
    }
  }
  serviceEditorMcps = next;
  renderServiceMcpBindings();
  el("service-mcp-picker").close();
});
function serviceRunnerChoice() {
  return { ubuntu_runner: el("service-editor-runner").checked, expected_revision: serviceEditorRecord.revision };
}

el("service-editor-restart").addEventListener("click", async () => {
  if (!serviceEditorRecord) return;
  const button = el("service-editor-restart");
  button.disabled = true;
  notice("service-editor-status");
  try {
    const oldSessionId = serviceEditorRecord.session_id;
    const updated = await api(sessionsAPI + "/" + encodeURIComponent(oldSessionId) + "/service-restart", "POST", serviceRunnerChoice());
    applyServiceRecordToEditor(updated);
    if (selected?.session_id === oldSessionId) await openSession(updated.session_id);
    else await loadSessions();
    if (el("chat-settings").open) void showChatSettingsPanel("service");
    notice("service-editor-status", "서비스 세션을 재시작했습니다. 설정과 장기기억은 유지됩니다.");
  } catch (error) {
    notice("service-editor-status", describe(error), true);
  } finally {
    button.disabled = false;
  }
});
el("service-editor-toggle").addEventListener("click", async () => {
  if (!serviceEditorRecord) return;
  const button = el("service-editor-toggle");
  button.disabled = true;
  notice("service-editor-status");
  try {
    const action = serviceEditorRecord.enabled ? "/service-pause" : "/service-resume";
    const updated = await api(sessionsAPI + "/" + encodeURIComponent(serviceEditorRecord.session_id) + action, "POST",
      serviceEditorRecord.enabled ? undefined : serviceRunnerChoice());
    applyServiceRecordToEditor(updated);
    if (selected?.session_id === updated.session_id) await openSession(updated.session_id);
    else await loadSessions();
    if (el("chat-settings").open) void showChatSettingsPanel("service");
    notice("service-editor-status", updated.enabled ? "서비스를 다시 활성화했습니다." : "서비스를 일시중지했습니다.");
  } catch (error) {
    notice("service-editor-status", describe(error), true);
  } finally {
    button.disabled = false;
  }
});
el("service-editor-delete").addEventListener("click", async () => {
  if (!serviceEditorRecord) return;
  if (!window.confirm(serviceEditorRecord.display_name + " 서비스를 삭제할까요? 연결된 장기기억과 세션 예약도 함께 삭제됩니다.")) return;
  const button = el("service-editor-delete");
  button.disabled = true;
  notice("service-editor-status");
  try {
    const deletedSessionId = serviceEditorRecord.session_id;
    await api(sessionsAPI + "/" + encodeURIComponent(deletedSessionId) + "/service", "DELETE");
    el("service-editor").close();
    if (selected?.session_id === deletedSessionId) newSession();
    await loadSessions();
    if (el("chat-settings").open) void showChatSettingsPanel("service");
  } catch (error) {
    notice("service-editor-status", describe(error), true);
  } finally {
    button.disabled = false;
  }
});
el("service-editor-instructions").addEventListener("input", () => {
  renderMarkdownPreview(el("service-editor-instructions-preview"), el("service-editor-instructions").value, "작성된 업무 지침이 없습니다.");
});
el("edit-service-memory").addEventListener("click", () => {
  if (!serviceEditorRecord || !selectedServiceMemoryTopic) return;
  const item = serviceMemoryFiles.find((entry) => entry.topic === selectedServiceMemoryTopic);
  if (!item) return;
  const sessionId = serviceEditorRecord.session_id;
  showFullscreenEditor({
    title: item.topic,
    text: item.content,
    mono: true,
    maxLength: 16000,
    trigger: el("edit-service-memory"),
    onSave: async (content) => {
      await api(
        sessionsAPI + "/" + encodeURIComponent(sessionId) + "/service-memory/" + encodeURIComponent(item.topic),
        "PUT",
        { content, expected_revision: serviceMemoryRevision },
      );
      await loadServiceEditorMemory(item.topic);
      notice("service-memory-status", item.topic + " 기억을 저장했습니다.");
    },
  });
});
el("add-service-memory").addEventListener("click", () => {
  if (!serviceEditorRecord) return;
  const defaultName = serviceMemoryFiles.some((entry) => entry.topic === "memory.md") ? "" : "memory.md";
  const topic = (window.prompt("새 장기기억 파일 이름 (예: memory.md)", defaultName) || "").trim();
  if (!topic) return;
  const sessionId = serviceEditorRecord.session_id;
  const filename = topic.toLowerCase().endsWith(".md") ? topic : topic + ".md";
  const existing = serviceMemoryFiles.find((entry) => entry.topic.toLowerCase() === filename.toLowerCase());
  showFullscreenEditor({
    title: topic,
    text: existing ? existing.content : "",
    mono: true,
    maxLength: 16000,
    trigger: el("add-service-memory"),
    onSave: async (content) => {
      const saved = await api(
        sessionsAPI + "/" + encodeURIComponent(sessionId) + "/service-memory/" + encodeURIComponent(topic),
        "PUT",
        { content, expected_revision: serviceMemoryRevision },
      );
      await loadServiceEditorMemory(saved.topic);
      notice("service-memory-status", saved.topic + " 기억을 저장했습니다.");
    },
  });
});
el("delete-service-memory").addEventListener("click", async () => {
  if (!serviceEditorRecord || !selectedServiceMemoryTopic) return;
  const topic = selectedServiceMemoryTopic;
  if (!window.confirm(topic + " 장기기억 파일을 삭제할까요?")) return;
  const button = el("delete-service-memory");
  button.disabled = true;
  notice("service-memory-status");
  try {
    await api(
      sessionsAPI + "/" + encodeURIComponent(serviceEditorRecord.session_id) + "/service-memory/" + encodeURIComponent(topic),
      "DELETE",
    );
    await loadServiceEditorMemory(null);
    notice("service-memory-status", topic + " 기억을 삭제했습니다.");
  } catch (error) {
    notice("service-memory-status", describe(error), true);
  } finally {
    button.disabled = false;
  }
});
el("service-editor-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = el("save-service-editor");
  if (button.disabled) return;
  button.disabled = true;
  const entry = serviceEditorRecord;
  const instructions = el("service-editor-instructions").value.trim() || null;
  if (entry?.channel_type === "service_channel") {
    try {
      const saved = await api(sessionsAPI + "/" + encodeURIComponent(entry.session_id) + "/service-settings", "PATCH",
        { instructions, expected_revision: entry.revision, chat_memory: el("service-chat-memory").checked,
          chat_instructions: el("service-chat-instructions").checked });
      applyServiceRecordToEditor(saved);
      notice("service-editor-status", "서비스 설정을 저장했습니다.");
    } catch (error) {
      notice("service-editor-status", describe(error), true);
    } finally {
      button.disabled = false;
    }
    return;
  }
  const sheets = [...el("service-editor-sheets").children]
    .map((row) => ({
      spreadsheet_id: row.querySelector('[name="sheet-id"]').value.trim(),
      title: row.querySelector('[name="sheet-title"]').value.trim() || null,
    }))
    .filter((item) => item.spreadsheet_id);
  const changes = {
    model: el("service-editor-model").value || "codex",
    instructions,
    ubuntu_runner: el("service-editor-runner").checked,
    chat_memory: el("service-chat-memory").checked,
    chat_instructions: el("service-chat-instructions").checked,
    skill_ids: [...serviceEditorSkills],
    mcp_bindings: serviceEditorMcps.map((item) => ({
      id: item.id,
      connection_ref: item.connection_ref || null,
    })),
    ledger_ref: sheets.length ? { spreadsheets: sheets } : null,
  };
  try {
    const saved = entry
      ? await api(sessionsAPI + "/" + encodeURIComponent(entry.session_id) + "/service-settings", "PATCH",
        { ...changes, expected_revision: entry.revision })
      : await api(managedServicesAPI, "POST", {
        ...changes, service_id: el("service-editor-id").value.trim(), display_name: el("service-editor-name").value.trim(),
      });
    el("service-editor").close();
    if (el("chat-settings").open) el("chat-settings").close();
    if (!entry || selected?.session_id === saved.session_id) await openSession(saved.session_id);
    else await loadSessions();
  } catch (error) {
    notice("service-editor-status", describe(error), true);
  } finally {
    button.disabled = false;
  }
});
el("drawer-backdrop").addEventListener("click", dismissDrawer);
document.addEventListener("click", (event) => {
  if (!event.composedPath().some((target) => target instanceof Element && target.matches(".setting-picker"))) closePicker();
  if (!event.target.closest("#sidebar, #show-sessions, dialog")) dismissDrawer();
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || document.querySelector("dialog[open]")) return;
  if (openPicker) {
    event.preventDefault();
    closePicker(true);
  } else dismissDrawer();
});

dismissOnSwipe(el("sidebar"), -1);
followHistoryGestures();
bindSettingsPicker();
bindAttachments();
el("image-close").addEventListener("click", () => el("image-viewer").close());
for (const action of ["save", "share"]) {
  el("image-" + action).addEventListener("click", () => void imageAction(action));
}
el("image-viewer").addEventListener("close", () => {
  if (viewedImage?.file.kind === "file") viewedImage.controller.abort();
  viewedImage = undefined;
  el("full-image").removeAttribute("src");
});

let fullscreenTarget = null;
let fullscreenSave = null;
let fullscreenTrigger = null;
let fullscreenSaving = false;

function showFullscreenEditor({ title, text, readOnly = false, spellcheck = false, maxLength, mono, target, trigger, onSave }) {
  const dialog = el("fullscreen-editor");
  if (dialog.open) return;
  fullscreenTarget = target || null;
  fullscreenTrigger = trigger || target || null;
  fullscreenSave = onSave || null;
  el("fullscreen-editor-title").textContent = title;
  const editor = el("fullscreen-editor-text");
  editor.value = text;
  editor.readOnly = readOnly;
  editor.spellcheck = spellcheck;
  if (maxLength > 0) editor.maxLength = maxLength;
  else editor.removeAttribute("maxlength");
  editor.classList.toggle("mono", Boolean(mono));
  const done = el("fullscreen-editor-done");
  done.textContent = onSave ? "저장" : "완료";
  done.hidden = readOnly;
  el("fullscreen-editor-cancel").textContent = readOnly ? "닫기" : "취소";
  notice("fullscreen-editor-status");
  dialog.showModal();
  pushModalHistory("fullscreen-editor");
  el("fullscreen-editor-title").focus({ preventScroll: true });
}

function openFullscreenEditor(button) {
  const target = el(button.dataset.expandTarget);
  if (!target || target.disabled) return;
  const topicInput = button.dataset.expandTopic ? el(button.dataset.expandTopic) : null;
  const labelEl = button.dataset.expandLabel
    ? el(button.dataset.expandLabel)
    : document.querySelector(`label[for="${target.id}"]`);
  const title = (topicInput?.value.trim()) || (labelEl?.textContent.trim()) || "편집";
  showFullscreenEditor({
    title, text: target.value, readOnly: target.readOnly, spellcheck: target.spellcheck,
    maxLength: target.maxLength, mono: button.dataset.expandMono === "1", target, trigger: button,
  });
}

for (const button of document.querySelectorAll("[data-expand-target]")) {
  button.addEventListener("click", () => openFullscreenEditor(button));
}
el("fullscreen-editor-cancel").addEventListener("click", () => {
  if (fullscreenSaving) return;
  if (documentView && !el("fullscreen-editor-text").hidden) {
    notice("fullscreen-editor-status");
    setDocumentEditing(false);
  } else el("fullscreen-editor").close();
});
el("fullscreen-editor").addEventListener("cancel", (event) => {
  if (fullscreenSaving) event.preventDefault();
});
el("fullscreen-editor-done").addEventListener("click", async () => {
  if (fullscreenSaving) return;
  const editor = el("fullscreen-editor-text");
  if (fullscreenSave) {
    const done = el("fullscreen-editor-done");
    const cancel = el("fullscreen-editor-cancel");
    fullscreenSaving = true;
    done.disabled = cancel.disabled = editor.readOnly = true;
    notice("fullscreen-editor-status", "저장 중…");
    try {
      await fullscreenSave(editor.value);
      if (documentView) {
        setDocumentEditing(false);
        notice("fullscreen-editor-status", documentView.draft ? "초안에 적용했습니다. 스킬 저장을 눌러 반영하세요." : "저장했습니다.");
      } else el("fullscreen-editor").close();
    } catch (error) {
      const message = error.code === "memory_version_conflict"
        ? "파일이 다른 곳에서 변경됐습니다. 편집 내용을 복사한 뒤 파일을 다시 열어 주세요."
        : describe(error);
      notice("fullscreen-editor-status", message, true);
    } finally {
      fullscreenSaving = false;
      done.disabled = cancel.disabled = editor.readOnly = false;
    }
    return;
  }
  if (fullscreenTarget && !fullscreenTarget.readOnly && !fullscreenTarget.disabled) {
    fullscreenTarget.value = editor.value;
    fullscreenTarget.dispatchEvent(new Event("input", { bubbles: true }));
  }
  el("fullscreen-editor").close();
});
el("fullscreen-editor").addEventListener("close", () => {
  documentView = null;
  el("fullscreen-editor-text").hidden = false;
  el("general-memory-preview").hidden = true;
  el("edit-general-memory").hidden = true;
  const trigger = fullscreenTrigger;
  fullscreenTarget = null;
  fullscreenSave = null;
  fullscreenTrigger = null;
  if (!closingFromPopstate) popModalHistoryFor(["fullscreen-editor"]);
  if (trigger && !trigger.disabled) trigger.focus();
});

function setAutoLoginLoading(active, text) {
  el("signin-loading").hidden = !active;
  el("login-form").hidden = active;
  el("signin-key-link").hidden = active;
  if (text) el("signin-loading-text").textContent = text;
}

loginButton.disabled = true;
setAutoLoginLoading(true, "자동 로그인 확인 중…");
void connect().catch((error) => {
  if (error.status !== 401) notice("login-status", describe(error), true);
}).finally(() => {
  setAutoLoginLoading(false);
  loginButton.disabled = false;
});
