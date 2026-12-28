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
const names = { codex: "Codex", antigravity: "Antigravity", claude: "Claude Code" };
const statuses = { active: "활성", idle: "대기", closed: "닫힘", expired: "만료", unavailable: "사용 불가" };
const levels = { none: "없음", minimal: "최소", low: "낮음", medium: "보통", high: "높음", xhigh: "매우 높음", max: "최대" };
const effortNames = { none: "None", minimal: "Minimal", low: "Low", medium: "Medium", high: "High", xhigh: "Extra High", max: "Max", ultra: "Ultra" };
const errors = {
  invalid_document_metadata: "문서 첫 줄부터 --- 사이에 description을 한 줄로 1~150자 입력하세요.",
  preview_generation_failed: "시각화 카드 생성 실패",
  invalid_output_files: "첨부파일을 만들지 못했습니다. 파일명과 인코딩을 확인하세요.",
  invalid_tool_rule:"현재 연결에 적용할 수 없는 설정입니다.",
  unsupported_tool_schema:"지원하지 않는 입력 또는 출력 규격이 있습니다.",
  settings_login_required:"채팅에 다시 로그인한 뒤 승인해 주세요.",
  vault_changed:"연결이나 예약이 변경됐습니다. 보관함을 다시 열고 확인하세요.",
  vault_invalid:"연결 대상과 필수 항목을 확인하세요.",
  vault_link_exists:"같은 도구와 대상, 범위에 이미 연결이 있습니다. 기존 연결을 수정하세요.",
  vault_duplicate:"이미 사용 중인 계정 별칭입니다.",
  vault_fields_missing:"계정의 필드가 이 도구와 맞지 않습니다.",
  vault_review_required:"대화의 비밀값 재승인을 확인하세요. 연결을 변경하려면 설정 → Tool 및 Secret → Secret 및 Key → 도구 연결 관리를 여세요.",
  vault_settings_required:"기존 계정은 설정 → Tool 및 Secret → Secret 및 Key → 비밀값 목록에서 변경하세요.",
  temporary_secret_required:"이 대화의 대상에 맞는 임시 비밀값을 보안 입력에서 등록하세요.",
  temporary_secret_expired:"임시 비밀값이 교체됐거나 원래 요청이 만료됐습니다.",
  temporary_secret_unavailable:"임시 비밀값은 원래 일반 대화 또는 Instant에서만 사용할 수 있습니다.",
  attachment_reference_required:"사용할 첨부파일 하나를 지정하세요.",
  attachment_ambiguous:"이 파일에 연결된 도구와 대상을 확인하세요.",
  secure_input_expired:"사용했거나 만료된 입력입니다. 보안 입력을 다시 여세요.",
  retired_transport:"이전 중계 방식입니다. 직접 통신 도구로 전환하세요.",
  private_output:"도구 출력에서 비밀값이 감지되어 전달을 중단했습니다.",
  skill_export_blocked:"보안상 제외할 파일, 인증정보 또는 패키지 크기를 확인하세요.",
  tool_sdk_repair_ready:"SDK 도구 수정본 검증 완료 · 실제 작업은 재실행하지 않았습니다.",
  tool_repair_ready:"수정본 검증 완료 · 새 버전으로 실행해 주세요.",
  tool_rollback_ready:"정상 버전으로 복구했습니다. 새 버전으로 실행해 주세요.",
  gateway_capability_pending:"Gateway 기능 추가가 필요해 실행을 보류했습니다.",
  script_exception:"도구 실행 중 코드 오류가 발생했습니다.",
  tool_test_failed:"예제 실행에 실패했습니다. 코드와 tests의 예상 결과를 확인하세요.",
  test_example_required:"tests 예제의 input과 expected가 각각 입력과 출력 규격에 맞는지 확인하세요.",
  reserved_output_error:"최상위 error는 실행 실패를 뜻합니다. 예상된 거절은 코드와 출력 규격, 예제에 ok=false와 reason으로 표시하세요.",
  invalid_tool_tests:"예제와 모의 응답 설정을 확인하세요.",
  invalid_tool_dependencies:"패키지 파일의 SHA-256 해시 목록을 확인하세요.",
  tool_not_linked:"현재 채널에 도구가 연결되지 않았습니다.",
  tool_disabled:"사용이 중지된 도구입니다. 도구 설정을 확인하세요.",
  tool_catalog_stale:"도구 목록이 변경됐습니다. 다음 요청에서 최신 목록을 확인하세요.",
  tool_action_unsupported:"이 채널에서 지원하지 않는 관리 작업입니다.",
  tool_approval_denied:"도구 실행 승인을 받지 못했습니다. 승인 기록을 확인하세요.",
  use_tool_call:"필요할 때 불러오는 도구는 tool_call로 호출하세요.",
  tool_not_allowed:"도구 연결과 실행 권한을 확인하세요.",
  tool_binding_changed:"서비스 연결이 바뀌었습니다. 목록을 다시 확인하세요.",
  tool_version_changed:"도구가 변경됐습니다. 사용할 버전을 다시 확인하세요.",
  invalid_skill_arguments:"입력이 도구의 규격과 맞지 않습니다.",
  package_not_approved:"승인된 패키지 파일이 없습니다.",
  isolation_unavailable:"격리 실행 제어기에 연결할 수 없습니다.",
  runner_disconnected:"선택한 채널의 Ubuntu Runner 연결을 확인하세요.",
  runner_disabled:"키 설정에서 Ubuntu Runner 사용을 허용하세요.",
  runner_path_unavailable:"폴더를 열 수 없습니다. 러너 연결과 경로를 확인하세요.",
  approval_expired:"실행 승인 기한이 지났습니다.",
  execution_unknown:"실행 여부를 확인할 수 없어 자동 재시도하지 않았습니다.",
  duplicate_skill_tool:"이미 등록된 스킬입니다. 다른 이름을 사용하세요.",
  session_tool_not_found:"세션 도구가 없거나 접근할 수 없습니다. 대화 상태와 권한을 확인하세요.",
  tool_library_changed: "스킬이나 연결 설정이 바뀌었습니다. 도구 목록을 새로고침하세요.",
  tool_history_not_found: "이 키에서 해당 도구를 찾을 수 없습니다.",
  tool_restore_contract_changed: "권한 또는 호출 규격이 달라 복원할 수 없습니다.",
  tool_restore_shared_source: "다른 도구에도 영향을 주는 파일입니다.",
  tool_restore_incompatible: "현재 스킬이나 서비스와 호환되지 않습니다.",
  tool_restore_snapshot_invalid: "보관 파일 무결성 검사를 통과하지 못했습니다.",
  tool_restore_not_found: "복원할 버전을 찾을 수 없습니다.",
  tool_restore_current: "이미 사용 중인 버전입니다.",
  clarification_outdated: "이미 이어진 대화입니다. 최신 메시지를 확인해 주세요.",
  invalid_api_key: "Gateway 키를 확인하세요.",
  claude_access_required: "이 키에 Claude Code 권한이 없습니다.",
  claude_login_required: "Claude Code 로그인이 필요합니다. 키 관리 → 키 수정에서 로그인 명령을 확인하세요.",
  claude_request_failed: "Claude 요청에 실패했습니다. Claude 로그인 상태와 사용 한도, 모델 접근 권한을 확인하세요.",
  claude_unavailable: "Claude Code 컨테이너에 연결할 수 없습니다.",
  claude_timeout: "Claude 응답 시간이 초과되었습니다.",
  claude_busy: "Claude가 다른 요청을 처리 중입니다. 잠시 후 다시 시도하세요.",
  claude_interrupted: "Claude 요청이 중단되었습니다. 작업 기록을 확인하세요.",
  claude_context_failed: "이전 대화를 요약할 수 없습니다. 잠시 후 다시 시도하세요.",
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
  body_too_large: "전송 용량을 초과했습니다. 첨부 파일을 나누어 보내세요.",
  chat_file_too_large: "이 파일은 미리보기 용량을 초과했습니다.",
  chat_file_invalid: "첨부 파일을 읽지 못했습니다. 다시 선택하세요.",
  chat_text_invalid: "내용이 있는 UTF-8 텍스트 파일을 선택하세요.",
  chat_audio_invalid: "MP3, WAV 또는 M4A 형식과 파일 손상 여부를 확인하세요.",
  chat_document_invalid: "문서 형식과 손상 여부를 확인하세요. 열기 암호가 있는 문서는 엑셀(.xls, .xlsx)만 원본으로 첨부할 수 있습니다.",
  chat_archive_invalid: "압축 파일을 읽지 못했습니다. 손상 여부를 확인하고 암호나 분할 압축을 해제하세요.",
  chat_reader_limit: "파일 처리 한도를 초과했습니다. 파일을 작게 나눠 다시 보내세요.",
  chat_zip_invalid: "ZIP 파일을 읽지 못했습니다. 손상 여부를 확인하세요.",
  chat_zip_limit: "압축 파일은 항목 4,096개, 압축 해제 후 합계 256MiB까지 지원합니다.",
  chat_zip_unsafe: "압축 파일 내부에 허용되지 않는 경로나 링크가 있습니다.",
  chat_zip_unsupported: "암호가 없는 일반 ZIP(저장 또는 Deflate)을 선택하세요.",
  chat_attachment_total: "첨부 총용량을 초과했습니다. 첨부를 줄이거나 설정 → 일반 옵션에서 한도를 확인하세요.",
  rate_limit: "요청이 많습니다. 잠시 후 다시 시도하세요.",
  cancelled: "응답을 중지했습니다.",
  approval_closed: "이미 처리됐거나 만료된 권한 요청입니다.",
  operator_required: "운영 Gateway 키로 접속해야 권한을 승인할 수 있습니다.",
  shell_approval_required: "셸 명령 승인 권한이 있는 Gateway 키로 접속하세요.",
  general_tool_access_required: "현재 키의 세션 상태를 확인하세요.",
  workspace_setup_failed: "첫 설정을 저장하지 못했습니다. 미정인 항목을 다시 알려 주세요.",
  workspace_instructions_too_large: "필수 지침이 모델 적용 범위를 초과했습니다. 설정에서 지침을 줄여 주세요. 원문은 그대로 보관됩니다.",
  invalid_workspace_permissions: "허용 규칙의 형식과 코드 블록 개수를 확인하세요.",
  invalid_execution_plan: "모델이 실행 가능한 계획을 작성하지 못했습니다. 다시 시도해 주세요.",
  plan_decision_stale: "계획 상태가 바뀌었습니다. 최신 계획을 확인해 주세요.",
  empty_response: "모델이 답변을 반환하지 않았습니다.",
  turn_timeout: "모델이 제한 시간 안에 답변을 마치지 못했습니다.",
  queue_timeout: "서버 대기 시간이 초과됐습니다.",
  turn_retry_unavailable: "이 응답은 다시 시도할 수 없습니다.",
};
const toolNotices = {
  time_extension_stopped: "실행 시간이 끝나 작업을 종료했습니다. 이미 수행한 작업은 결과를 확인하세요.",
  approval_policy_denied: "서버 권한 정책에 따라 도구 실행이 차단됐습니다.",
  approval_operator_required: "이 도구를 승인할 권한이 현재 Gateway 키에 없습니다.",
  approval_user_denied: "도구 실행 요청을 거부했습니다.",
  approval_timed_out: "승인 시간이 지나 도구 실행 요청이 만료됐습니다.",
  approval_unavailable: "이 도구의 권한 요청을 처리할 수 없습니다.",
  general_agent_updated: "AGENTS.md의 공통 지침을 갱신했습니다.",
  general_profile_updated: "USER.md의 사용자 정보를 갱신했습니다.",
  general_instruction_remembered: "Markdown 문서를 저장했습니다.",
  general_memory_invalid_format: "장기기억 저장 요청의 형식을 확인하지 못했습니다.",
  general_memory_unverified: "장기기억에 저장할 내용의 근거를 확인하지 못했습니다.",
  general_memory_target_unverified: "수정할 기존 장기기억 항목을 확인하지 못했습니다.",
  general_memory_write_failed: "Markdown 문서를 저장하지 못했습니다.",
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
function readTagStore() {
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
}
let tagStore = readTagStore();
window.addEventListener("storage", event => {
  if (event.key !== tagsStorageKey) return;
  tagStore = readTagStore();
  renderSessions();
});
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
const jobLabels = {queued:"대기 중",preparing:"환경 준비 중",ready:"실행 준비 완료",running:"실행 중",
  completed:"완료",cancelled:"취소됨",failed:"실패",interrupted:"중단됨",timeout:"시간 초과"};
let jobEpoch = 0;
let jobSession = null;
let jobTimer;
const jobCards = new Map();

function clearJobCards() {
  for (const {card} of jobCards.values()) card.remove();
  jobCards.clear();
}

// Keep cards as siblings of messages so replacing a streamed reply never resets a card.
function placeJobCards() {
  if (!jobCards.size || selected?.session_id !== jobSession) return;
  const messages = el("messages");
  const turns = new Map();
  const timeline = [];
  for (const article of messages.querySelectorAll(":scope > .message, :scope > .failed-row > .message, .intent-group .message")) {
    const row = article.closest(".intent-group:not(.intent-follow)") || article.closest(".failed-row") || article;
    const {turnId, turnCreated} = article.dataset;
    if (turnId) turns.set(turnId, row); // The reply follows the user message.
    if (turnCreated) timeline.push({row, time: Date.parse(turnCreated)});
  }
  // Direct library runs have no turn. Order them by submission, never by finish time.
  const tails = new Map();
  const ordered = Array.from(jobCards.values()).sort((a,b) => a.time-b.time || a.card.dataset.job.localeCompare(b.card.dataset.job));
  for (const {card, turnId, time, finished} of ordered) {
    let anchor = turns.get(turnId);
    if (!anchor) {
      if (finished && selected.instant && instantPaging?.before && time < timeline[0]?.time) {
        card.remove(); // Restore with the corresponding page of Instant history.
        continue;
      }
      for (let i=timeline.length-1; i>=0; i--) {
        if (timeline[i].time <= time) {
          anchor = timeline[i].row;
          break;
        }
      }
    }
    const previous = tails.get(anchor) || anchor;
    const next = previous ? previous.nextElementSibling : messages.firstElementChild;
    if (card !== next) messages.insertBefore(card, next);
    tails.set(anchor, card);
  }
}

function changeJobSession(sid) {
  if (sid===jobSession) return;
  jobEpoch++;
  clearTimeout(jobTimer);
  jobSession = sid;
  clearJobCards();
  if (sid) void refreshToolJobs();
}
async function refreshToolJobs(scrollJobId=null) {
  const sid = selected?.session_id;
  if (!sid || sid!==jobSession) return;
  const epoch = ++jobEpoch;
  clearTimeout(jobTimer);
  let wait=30000;
  try {
    const snapshot = await api(sessionPath(sid)+"/tool-jobs");
    if (epoch!==jobEpoch || selected?.session_id!==sid) return;
    // Live foreground work belongs to the turn. Keep questions and independent jobs actionable.
    const live = new Set((activeTurns.get(sid) || []).filter(t => t.liveJobs).map(t => t.turnId));
    const jobs = snapshot.jobs.filter(j => j.background !== false || j.question || !live.has(j.turn_id));
    const keep=new Set(jobs.map(j=>j.job_id));
    for (const [id, {card}] of jobCards) {
      if (keep.has(id)) continue;
      card.remove();
      jobCards.delete(id);
    }
    for (const job of jobs) {
      let card = jobCards.get(job.job_id)?.card;
      if (!card) {
        card=node("section","tool-card");
        card.dataset.job=job.job_id;
        const label=node("strong");
        const state=node("span","muted");
        state.setAttribute("role","status");
        const body=node("details");
        body.append(node("summary","","결과 보기"),node("pre"));
        const cancel=node("button","","실행 취소");
        cancel.type="button";
        cancel.onclick=async ()=>{
          cancel.disabled=true;
          try {
            await api(sessionPath(sid)+"/tool-jobs/"+job.job_id+"/cancel","POST");
            if (selected?.session_id===sid) void refreshToolJobs();
          } catch (error) {state.textContent=describe(error);cancel.disabled=false;}
        };
        card.append(label,state,body,cancel);
        card.setAttribute("aria-label", job.name + " 도구 실행");
      }
      jobCards.set(job.job_id, {card, turnId:job.turn_id, time:Date.parse(job.created), finished:job.finished});
      const [label,state,body,cancel]=card.children;
      const current=job.cancel && !job.finished?"취소 요청 중":job.waiting||
        (job.progress?.current ? workText(job.progress) : jobLabels[job.status] || job.status);
      let prompt=card.querySelector(".sdk-question");
      if(prompt && prompt.dataset.id!==job.question?.id) {prompt.remove();prompt=null;}
      if(job.question && !prompt) {
        const q=job.question;
        prompt=node("div","sdk-question");
        prompt.dataset.id=q.id;
        prompt.append(node("p","",q.question));
        const fields=new Map();
        for(const field of q.fields||[]){
          const label=node("label","",field.label);
          const input=node("input");
          input.autocomplete="off";
          label.append(input);
          prompt.append(label);
          fields.set(field.id,input);
        }
        for(const choice of q.choices) {
          const button=node("button","plain-icon",choice);
          button.type="button";
          button.onclick=async()=>{
            prompt.inert=true;
            try {
              await api(sessionPath(sid)+"/tool-jobs/"+job.job_id+"/answer","POST",{id:q.id,choice,inputs:Object.fromEntries(Array.from(fields,([k,v])=>[k,v.value]))});
              prompt.remove();
            }catch(e){state.textContent=describe(e);prompt.inert=false;}
            if(selected?.session_id===sid)void refreshToolJobs();
          };
          prompt.append(button);
        }
        card.append(prompt);
      }
      if (!job.finished) wait=2500;
      label.textContent=job.name+" · "+new Date(job.created).toLocaleString("ko-KR");
      const text=current+(job.error && job.status==="failed"?" · "+(errors[job.error]||job.error):"");
      if (state.textContent!==text) state.textContent=text;
      cancel.hidden=Boolean(job.finished);
      cancel.disabled=Boolean(job.cancel);
      body.hidden=job.result===undefined;
      if (!body.hidden && !body.dataset.filled) {
        body.querySelector("pre").textContent=JSON.stringify(job.result,null,2);
        body.dataset.filled="yes";
        appendDownloads(card,job.files || []);
      }
    }
    placeJobCards();
    jobCards.get(scrollJobId)?.card.scrollIntoView({block:"nearest"});
  } catch (error) {
    if (epoch!==jobEpoch) return;
    if ([401,403,404].includes(error.status)) {clearJobCards();return;}
    wait=Math.max(5000, (error.retryAfter || 0) * 1000);
  }
  if (epoch===jobEpoch) jobTimer=setTimeout(()=>{if (!document.hidden) void refreshToolJobs();},wait);
}
document.addEventListener("visibilitychange",()=>{if (!document.hidden) void refreshToolJobs();});


let agentOptions = [];
let agentReasoning = null;
let agentImages = false;
let attachments = [];
// A pane owns its transcript, composer, dialogs and pending turns. Only the top
// document coordinates placement and the single browser/WebView history stack.
const embeddedChat = window.frameElement?.id === "split-chat";
const panes = embeddedChat ? parent.chatPanes : createChatPanes();
if (!embeddedChat) window.chatPanes = panes;

function createChatPanes() {
  const swap = el("swap-chats");
  const layout = document.body;
  const wide = matchMedia("(orientation: landscape), (min-width: 600px) and (min-aspect-ratio: 3/4)");
  let frame = null;
  const state = {
    primary: window, secondary: null, modalOwner: null, loading: false, skipping: 0, drafts: new Map(),
    other(view) { return state.secondary && (view === state.primary ? state.secondary : state.primary); },
    open, close, update,
  };

  function update() {
    const split = Boolean(state.secondary);
    layout.classList.toggle("split", split);
    layout.classList.toggle("chat-in-frame", state.primary !== window && !split);
    swap.hidden = !split;
    for (const view of [window, frame?.contentWindow]) {
      if (!view?.document.getElementById("app")) continue;
      const doc = view.document;
      doc.body.classList.toggle("paired", split);
      doc.body.classList.toggle("can-split", !split && wide.matches);
      const blocked = !!state.modalOwner && state.modalOwner !== view;
      doc.querySelector(".chat-topbar").inert = blocked;
      const app = doc.getElementById("app");
      app.inert = blocked || app.hasAttribute("aria-busy");
    }
    swap.disabled = !!state.modalOwner;
    // Let a tap on the disabled swap control reach the outside-click handler.
    swap.inert = swap.disabled;
    if (split && !wide.matches && !state.modalOwner && !state.skipping) close(state.secondary);
  }

  async function open(id) {
    if (!wide.matches || state.secondary || state.loading) return;
    const source = state.primary;
    const sidebar = source.document.getElementById("sidebar");
    const requested = () => wide.matches && sidebar.classList.contains("open") &&
      !source.document.querySelector("dialog[open]:not(.preview-viewer)");
    state.loading = true;
    sidebar.setAttribute("aria-busy", "true");
    try {
      if (source === window) {
        // Only load the server's static, same-origin chat shell. Never copy the
        // live DOM (which can contain messages, cards and private form data).
        const response = await fetch("/conversions", { mode: "same-origin", redirect: "error", cache: "no-store" });
        if (!response.ok) throw new Error("대화 화면을 불러오지 못했습니다.");
        const html = await response.text();
        if (!requested()) return;
        frame = node("iframe");
        frame.id = "split-chat";
        frame.title = "분할 대화";
        frame.srcdoc = html;
        const loaded = new Promise(resolve => frame.addEventListener("load", resolve, { once: true }));
        layout.append(frame);
        await loaded;
        if (!requested()) return;
        if (!frame.contentWindow.connect) throw new Error("대화 화면을 불러오지 못했습니다.");
        await frame.contentWindow.connect(id);
      } else {
        await openSession(id);
      }
      if (!requested()) return;
      state.secondary = source === window ? frame.contentWindow : window;
      source.replaceSidebarOrPush("split");
      state.modalOwner = null;
      layout.classList.toggle("chat-left", source !== window);
      update();
      state.secondary.document.getElementById("show-sessions").focus({ preventScroll: true });
    } catch (error) {
      if (!requested()) return;
      source.closeSidebar();
      throw error;
    } finally {
      state.loading = false;
      sidebar.removeAttribute("aria-busy");
      if (!state.secondary) {
        const unused = source === window ? frame?.contentWindow : window;
        if (unused?.visibleSessionId?.()) unused.parkChat();
        if (source === window) {
          frame?.remove();
          frame = null;
        }
      }
    }
  }

  function close(view, fromBack = false) {
    const kept = state.other(view);
    if (!kept) return;
    const source = state.primary;
    state.primary = kept;
    state.secondary = null;
    if (!fromBack) {
      // A drawer on the second pane shares the same browser history. Unwind
      // both entries in one traversal, before disposing the closing document.
      const drawer = state.modalOwner;
      if (drawer) drawer.setSidebar(false, true);
      const extra = drawer && drawer !== source ? drawer.takeModalEntries(["sidebar"]) : 0;
      source.popModalHistoryFor(["split", "sidebar"], extra);
    }
    view.parkChat();
    if (view !== window) {
      frame.remove();
      frame = null;
    }
    layout.classList.remove("chat-left");
    update();
    if (fromBack) kept.syncSessionHistory();
    kept.document.getElementById("show-sessions").focus({ preventScroll: true });
  }

  for (const name of ["marui-skill-folder", "marui-pwa-change", "marui-pwa-resume"]) {
    window.addEventListener(name, event => {
      frame?.contentWindow?.dispatchEvent(new CustomEvent(name, {detail: event.detail}));
    });
  }
  wide.addEventListener("change", update);
  swap.addEventListener("click", () => layout.classList.toggle("chat-left"));
  window.addEventListener("popstate", ({state: entry}) => {
    if (state.skipping) {
      state.skipping--;
      state.primary.syncSessionHistory();
      if (state.secondary) update();
    } else {
      (state.modalOwner || state.primary).handleChatBack(entry);
    }
  });
  update();
  return state;
}

function parkChat() {
  viewToken++;
  detachActiveView();
  savePromptDraft();
  selected = null;
  el("prompt").value = "";
  hideCommands();
  attachments = [];
  clearTranscript();
  changeJobSession(null);
}

el("close-chat").addEventListener("click", () => panes.close(window));
if (embeddedChat) {
  // The shell remains the navigation target for guides and Android actions.
  document.addEventListener("click", event => {
    const link = event.target.closest("a[href]");
    if (link && !link.target && !link.hasAttribute("download")) link.target = "_top";
  }, true);
}

const sessionDrafts = panes.drafts;
function savePromptDraft() {
  const id=selected?.session_id || "";
  const prompt=el("prompt");
  if (prompt.value || attachments.length) sessionDrafts.set(id,{text:prompt.value,files:attachments});
  else if (id) sessionDrafts.delete(id);
}
function switchPromptDraft(next) {
  if ((selected?.session_id || "") === next) return;
  savePromptDraft();
  const prompt=el("prompt");
  const draft=sessionDrafts.get(next);
  sessionDrafts.delete(next);
  prompt.value=draft?.text || "";
  attachments=draft?.files || [];
  drawAttachments();
  prompt.dispatchEvent(new Event("input"));
}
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

Object.assign(errors,{
  runner_changed:"원본이 바뀌었습니다. 새로고침하고 다시 선택하세요.",
  runner_schedule_linked:"예약에서 사용하는 파일입니다. 예약을 변경하거나 삭제한 뒤 다시 시도하세요.",
  runner_file_busy:"프로젝트 작업이 끝난 뒤 다시 시도하세요.",
  runner_conflict:"같은 이름이 있습니다. 다른 이름이나 위치를 지정하세요.",
  runner_size_limit:"파일 크기 또는 항목 수가 한도를 초과했습니다.",
  runner_no_space:"Runner의 여유 공간이 부족합니다.",
  invalid_runner_request:"요청이나 ZIP 내용을 확인하세요.",
  runner_file_access_required:"키 관리에서 Runner 파일 관리 권한을 허용하세요.",
  runner_link_blocked:"링크와 특수 파일은 처리할 수 없습니다.",
  invalid_runner_path:"/workspace 아래의 상대 경로를 입력하세요. 상위 경로와 링크는 사용할 수 없습니다.",
  runner_attachment_denied:"첨부 가능한 일반 대화나 Instant를 선택하세요.",
  environment_in_use:"도구가 사용 중이거나 연결된 환경은 제거할 수 없습니다.",
  share_unavailable:"공유한 버전이 변경됐거나 사용할 수 없습니다."
});
function describe(error) {
  if (error.code === "rate_limit" && error.retryAfter) {
    return `요청이 많습니다. ${error.retryAfter}초 후 다시 시도하세요.`;
  }
  return errors[error.code] || (error.code ? "Gateway 오류 · " + error.code : error.message);
}

async function request(path, options = {}) {
  const headers = new Headers(options.headers);
  headers.set("X-Chat-Client", "web");
  if (options.body) headers.set("Content-Type", options.body instanceof Blob ? options.body.type : "application/json");
  const response = await fetch(path, {
    ...options, headers, cache: "no-store", credentials: "same-origin", redirect: "error",
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const error = new Error("Gateway 응답 · HTTP " + response.status);
    error.status = response.status;
    error.code = data.error?.code;
    const seconds = Number(response.headers.get("Retry-After"));
    if (error.code === "rate_limit" && Number.isInteger(seconds) && seconds > 0 && seconds <= 60) {
      error.retryAfter = seconds;
    }
    error.detail = data.error?.message;
    throw error;
  }
  return response;
}

const approvalWaitMs = 5 * 60 * 1000;

async function api(path, method = "GET", body, headers) {
  const payload=body===undefined || body instanceof Blob ? body : JSON.stringify(body);
  try {
    return await (await request(path,{method,body:payload,headers})).json();
  } catch(error) {
    if(error.code!=="tool_first_use") throw error;
    const info=JSON.parse(error.detail);
    const choice=await new Promise(resolve=>{
      const dialog=node("dialog","decision-dialog");
      dialog.setAttribute("aria-label","도구 최초 실행 확인");
      const body=node("div","decision-body");
      dialog.append(node("h2","","도구 최초 실행 확인"),body);
      body.append(node("p","",info.name+" 도구를 계속 사용할까요?"),
        node("p","",approvalPermissions(info.operations)),
        node("p","muted","외부·LAN 통신이 가능합니다. "+
          (info.account?"연결 계정 · "+info.account:"")));
      let selected="deny";
      const buttons=node("div","tool-approval-actions decision-actions");
      for(const [value,label] of [["auto","자동 승인"],["deny","거절"],["once","이번만 허용"]]){
        buttons.append(cardButton(label,()=>{selected=value;dialog.close();}));
      }
      dialog.append(buttons);
      const timer=setTimeout(()=>dialog.close(), approvalWaitMs);
      dialog.onclose=()=>{clearTimeout(timer);dialog.remove();resolve(selected);};
      document.body.append(dialog);
      dialog.showModal();
    });
    if(choice==="deny")throw Object.assign(new Error("실행 취소"),{code:"approval_user_denied"});
    const replay=new Headers(headers);
    replay.set("X-Tool-Consent",info.nonce);
    replay.set("X-Tool-Decision",choice);
    return await (await request(path,{method,body:payload,headers:replay})).json();
  }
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

// One extra GET on foregrounding. Never replay a submission or cancel a turn.
function withResumeStatus(path, visible, original, syncApprovals = null) {
  let settled = false, checking = false, originalError, fallback;
  return new Promise((resolve, reject) => {
    function finish(callback, value) {
      if (settled) return;
      settled = true;
      detach();
      if (embeddedChat) window.removeEventListener("pagehide", detach);
      callback(value);
    }
    function resume() {
      if (checking || !visible() || document.hidden) return;
      clearTimeout(fallback);
      checking = true;
      fetchChatStatus(path).then(value => {
        if (settled || !visible()) return;
        if (!syncApprovals || !forwardPending(value)) finish(resolve, value);
        else syncApprovals(value);
      }, () => {}).finally(() => {
        checking = false;
        if (originalError) finish(reject, originalError);
        // Keep checking after a transient failure while the old stream is suspended.
        else if (!settled && syncApprovals && visible()) fallback = setTimeout(resume, statusCheckInterval);
      });
    }
    function detach() {
      clearTimeout(fallback);
      top.removeEventListener("marui-pwa-resume", resume);
    }
    if (embeddedChat) window.addEventListener("pagehide", detach);
    top.addEventListener("marui-pwa-resume", resume);
    original.then(value => finish(resolve, value), error => {
      if (checking && (error instanceof TypeError || error.name === "AbortError")) originalError = error;
      else finish(reject, error);
    });
  });
}

async function readChatStatus(path, visible, { delay = 0, shouldPoll = () => true } = {}) {
  const connection = Symbol("connection");
  let retryDelay = statusCheckInterval;
  try {
    while (shouldPoll()) {
      if (delay) await waitForStatusCheck(delay);
      if (!shouldPoll()) return null;
      try {
        return await withResumeStatus(path, visible, fetchChatStatus(path));
      } catch (error) {
        const temporary = error instanceof TypeError || error.name === "AbortError"
          || error.status === 408 || error.status === 429 || error.status >= 500;
        if (!temporary) throw error;
        if (visible()) {
          showProgressNotice(connection, reconnectingStatus);
        }
        delay = Math.max(retryDelay, (error.retryAfter || 0) * 1000);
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
  if (selected?.session_id === sessionId) void refreshToolJobs();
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
    const badge = node("span", "queued-turn-badge", `대기 ${index + 1}`);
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
    if (error.status === 401) top.location.reload();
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
  if (selected?.shared?.can_change_model) return models;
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
    const active = option.value === draftModelValue;
    const choice = node("button", "pill-tab" + (active ? " active" : ""), option.text);
    choice.type = "button";
    choice.disabled = select.disabled;
    choice.setAttribute("role", "radio");
    choice.setAttribute("aria-checked", String(active));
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
    requestAnimationFrame(() => {
      el("model-dialog-list")?.querySelector('[aria-checked="true"]')?.scrollIntoView({ block: "nearest", inline: "center" });
      el("reasoning-slider-ticks")?.querySelector('[aria-current="true"]')?.scrollIntoView({ block: "nearest", inline: "center" });
    });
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
  el("apply-model-dialog").addEventListener("click", async () => {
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
      if (selected?.shared?.can_change_model) {
        const picked = selectedModel();
        if (picked) {
          try {
            const updated = await api(
              "/v1/friends/sessions/" + encodeURIComponent(selected.session_id) + "/model",
              "PATCH",
              {
                backend: picked.backend,
                model: picked.id,
                reasoning_effort: targetReason || null,
              },
            );
            selected = { ...selected, ...updated };
            if (selected.backend !== "antigravity") agentOptions = [];
            setModelControls();
          } catch (error) {
            setModelControls();
            showFeedback(describe(error), true);
          }
        }
        dialog.close();
        return;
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
function claudeSelected() {
  return (selected?.backend || selectedModel()?.backend) === "claude";
}

function planEnabled() {
  return selected ? localStorage.getItem("plan-mode:" + selected.session_id) === "1" : draftPlan;
}
el("plan-toggle").addEventListener("click", () => {
  const on = !planEnabled();
  if (selected) localStorage.setItem("plan-mode:" + selected.session_id, on ? "1" : "0");
  else draftPlan = on;
  updateControls();
});

function silentEnabled() {
  return Boolean(selected?.shared) && localStorage.getItem("silent-mode:" + selected.session_id) === "1";
}
el("silent-toggle")?.addEventListener("click", () => {
  if (!selected?.shared) return;
  const on = !silentEnabled();
  localStorage.setItem("silent-mode:" + selected.session_id, on ? "1" : "0");
  updateControls();
});

function updateControls() {
  const serviceChannel = isServiceChannel();
  const showSilent = Boolean(selected?.shared) && !serviceChannel;
  const silentOn = showSilent && silentEnabled();
  const silentBtn = el("silent-toggle");
  if (silentBtn) {
    silentBtn.hidden = !showSilent;
    silentBtn.setAttribute("aria-pressed", String(silentOn));
    silentBtn.classList.toggle("sec-on", silentOn);
    silentBtn.textContent = "Silent";
    silentBtn.disabled = sending || useMaruiExecution();
  }
  const plan = planEnabled();
  const planBtn = el("plan-toggle");
  planBtn.hidden = silentOn;
  planBtn.setAttribute("aria-pressed", String(plan));
  planBtn.classList.toggle("sec-on", plan);
  planBtn.textContent = "✦ Plan";
  planBtn.disabled = sending || useMaruiExecution();
  const active = activeTurnFor();
  const busy = isCurrentBusy();
  const topBadge = el("topbar-session-badge");
  const modeBadge = el("sidebar-mode-badge");
  if (topBadge) {
    const backendName = selected?.backend ? (names[selected.backend] || selected.backend) : "";
    topBadge.textContent = serviceChannel ? "서비스" : selected?.instant ? "Instant" : (backendName || "온라인");
  }
  if (modeBadge) {
    modeBadge.textContent = selected?.instant ? "Instant" : serviceChannel ? "서비스" : "일반";
  }
  el("attachments").hidden = serviceChannel || !attachments.length;
  el("model-note").hidden = serviceChannel || intentTimeline.enabled(selected);
  el("service-channel-note").hidden = !serviceChannel;
  el("edit-service").hidden = !serviceChannel || selected.status === "closed";
  const locked = selected?.instant || selected?.backend === "codex" || selected?.backend === "claude";
  const closed = ["closed", "expired"].includes(selected?.status);
  const sharedCanChangeModel = Boolean(selected?.shared?.can_change_model);
  const provider = selected ? models.some((entry) => entry.backend === selected.backend) || agentOptions.length > 0 || sharedCanChangeModel : !!selectedModel();
  el("model").disabled = serviceChannel || busy || (locked && !sharedCanChangeModel) || closed || !provider;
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
  const commandsOnly = serviceChannel;
  const prompt = el("prompt");
  if (el("composer").classList.contains("commands-only") !== commandsOnly) {
    el("composer").classList.toggle("commands-only", commandsOnly);
    prompt.setAttribute("aria-label", commandsOnly ? "대화 명령어" : "메시지");
    if (!commandsOnly) refreshPromptPlaceholder();
  }
  if (commandsOnly) prompt.placeholder = "명령어 입력 (/)";
  el("marui-execution-enabled").disabled = busy;
  el("attach-picker").disabled = serviceChannel || sending || !provider || remote;
  el("attach-media").disabled = !allowsImages();
  if (openPicker && el(openPicker + "-picker").disabled) closePicker();
  prompt.disabled = Boolean(remote && busy);
  prompt.readOnly = sending;
  const command = matchingCommands().length > 0;
  el("send").disabled = prompt.disabled || sending ||
    (!command && (commandsOnly || selected?.status === "unavailable" || !provider));
  el("resume").hidden = true;
  el("resume").disabled = true;
  const canStop = !serviceChannel && Boolean(active?.cancellable) && !hasDraft;
  el("send").hidden = canStop;
  el("stop").hidden = !canStop;
  el("rename").disabled = false;
  el("fork").disabled = busy || closed || !provider;
  const modelLocked = locked && !sharedCanChangeModel;
  el("model-note").textContent = selected?.shared
    ? (sharedCanChangeModel ? "" : "대화 초기화 후 모델과 추론 수준을 변경할 수 있습니다.")
    : claudeSelected()
      ? (errors[selectedModel()?.unavailable] || (selected?.instant ? "일반 설정에서 Instant 모델을 변경할 수 있습니다." : modelLocked ? "Claude 모델과 추론 수준은 새 대화에서 선택할 수 있습니다." : ""))
      : selected?.instant ? "일반 설정에서 Instant 기본 모델을 변경할 수 있습니다." : modelLocked ? "Codex 모델과 추론 수준은 새 대화에서 선택할 수 있습니다." : "";
  intentTimeline.sync();
  for (const retryBtn of el("messages").querySelectorAll(".retry-turn")) retryBtn.disabled = busy;
}

async function run(task) {
  showFeedback();
  try {
    await task();
  } catch (error) {
    if (error.status === 401) top.location.reload();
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
      folder.setAttribute("aria-expanded", "false");
      folder.append(svgIcon(["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"], 14), node("span", "", dirName));
      const nested = node("ul");
      nested.hidden = true;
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
    for (const tagId of sessionTagIds.slice(0, 3)) {
      const tag = tagStore.tags.find((entry) => entry.id === tagId);
      if (!tag) continue;
      const dot = node("span", "session-tag-dot");
      dot.style.backgroundColor = tag.color;
      dot.title = tag.name;
      dots.append(dot);
    }
    if (dots.childElementCount) meta.append(dots);
  }
  const current = session.session_id === selected?.session_id;
  if (current) {
    meta.append(node("span", "badge-pri session-current-badge", "열림"));
  }
  const sessionTurns = activeTurnsFor(session.session_id);
  if (sessionTurns.length) {
    const queuedCount = sessionTurns.filter((state) => state.status === "queued").length;
    const label = sessionTurns.length > 1 && queuedCount ? `응답 중 · 대기 ${queuedCount}` : "응답 중";
    meta.append(node("span", "session-activity running", label));
  } else if (unreadSessions.has(session.session_id)) {
    meta.append(node("span", "session-activity", "답변 완료"));
  } else if (session.last_message_at) {
    const age = node("time", "session-age", sessionAge(session.last_message_at));
    age.dateTime = session.last_message_at;
    meta.append(age);
  }
  button.append(title, meta);
  button.addEventListener("click", () => run(() => openSession(session.session_id)));
  const item = node("li", "session-row");
  const service = isServiceChannel(session);
  if (current) {
    item.classList.add("is-current");
  }
  if (service && current) {
    item.append(button);
    return item;
  }
  const menu = node("details", "session-menu");
  const trigger = node("summary", "", "⋯");
  trigger.setAttribute("aria-label", (session.name || "이름 없는 대화") + " 편집");
  const actions = node("div", "list-actions");
  if (!current) {
    const split = window.actionIcon(node("button", "list-action-icon split-action"), "split", "화면 분할");
    split.type = "button";
    split.addEventListener("click", () => {
      menu.open = false;
      void run(() => panes.open(session.session_id));
    });
    actions.append(split);
  }
  if (service) {
    menu.classList.add("split-only");
    trigger.setAttribute("aria-label", (session.name || "서비스 세션") + " 더보기");
  } else {
    appendSessionActions(actions, menu, session, session._sharedFriend || null);
  }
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

window.renderSharedSessionRow = (friend) => renderSessionItem({
  session_id: friend.shared_session_id,
  name: friend.session_name || friend.friend_name,
  pinned_at: friend.pinned_at || null,
  last_message_at: friend.last_message_at || friend.accepted_at || friend.created_at,
  _sharedFriend: friend,
});

function appendSessionActions(actions, menu, session, sharedFriend = null) {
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
  pin.type = tagBtn.type = rename.type = "button";
  pin.addEventListener("click", () => {
    menu.open = false;
    void run(async () => {
      const updated = await api(sessionsAPI + "/" + encodeURIComponent(session.session_id), "PATCH", { pinned: !session.pinned_at });
      if (selected?.session_id === updated.session_id) selected.pinned_at = updated.pinned_at;
      if (sharedFriend) {
        await window.friendsUI?.refresh();
      } else {
        remember(updated);
        await loadSessions();
      }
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
  if (sharedFriend) {
    const reset = node("button", "plain-icon list-action-icon");
    reset.type = "button";
    reset.setAttribute("aria-label", "대화 초기화");
    reset.title = "대화 초기화";
    reset.append(svgIcon(["M3 12a9 9 0 1 0 3-6.7L3 8", "M3 3v5h5"], 15));
    reset.addEventListener("click", () => {
      menu.open = false;
      void window.friendsUI?.resetSharedSession(sharedFriend);
    });
    actions.append(pin, tagBtn, rename, reset);
    return;
  }
  const remove = node("button", "plain-icon list-action-icon delete-action");
  remove.type = "button";
  remove.setAttribute("aria-label", "삭제");
  remove.title = "삭제";
  remove.append(svgIcon(["M3.75 6.75h16.5", "M9 6.75V4.5h6v2.25", "M6 6.75l1 13h10l1-13", "M10 10.5v5.75", "M14 10.5v5.75"], 15));
  remove.addEventListener("click", () => {
    menu.open = false;
    editingSession = session;
    el("delete-caption").textContent = (session.name || "이름 없는 대화") + "의 대화와 첨부 파일을 삭제합니다. 예약과 예약 실행 내역은 유지됩니다.";
    el("delete-dialog").showModal();
  });
  actions.append(pin, tagBtn, rename, remove);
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
  const activeSession = activeId && !selected?.instant && !selected?.shared
    ? (sessions.find((session) => session.session_id === activeId) || selected)
    : null;
  const conversations = sessions.filter((session) => !session.instant && !session.shared && !isServiceChannel(session));
  const pinned = conversations
    .filter((session) => Boolean(session.pinned_at) && session.session_id !== activeId)
    .sort((first, second) => (Date.parse(second.pinned_at) || 0) - (Date.parse(first.pinned_at) || 0));
  const regular = conversations.filter((session) => !session.pinned_at && session.session_id !== activeId);
  const services = sessions.filter((session) => isServiceChannel(session) && session.session_id !== activeId);
  if (activeSession) {
    if (isServiceChannel(activeSession)) services.unshift(activeSession);
    else if (activeSession.pinned_at) pinned.unshift(activeSession);
    else regular.unshift(activeSession);
  }
  el("active-session-group").hidden = true;
  el("active-session-list").replaceChildren();
  el("pinned-sessions-group").hidden = pinned.length === 0;
  el("pinned-session-list").replaceChildren(...pinned.map(renderSessionItem));
  el("no-sessions").hidden = regular.length > 0;
  el("no-service-sessions").hidden = services.length > 0;
  const serviceCount = el("service-session-count");
  if (serviceCount) serviceCount.textContent = String(services.length);
  el("more-sessions").hidden = nextOffset === null;
  el("session-list").replaceChildren(...regular.map(renderSessionItem));
  renderTagFolders(conversations);
  el("service-session-list").replaceChildren(...services.map(renderSessionItem));
  updateControls();
}

function remember(session) {
  if (session?.shared) {
    renderSessions();
    return;
  }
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
  if (offset === 0) void window.friendsUI?.refresh();
}

function sessionUrl(id) {
  // Android's native file dialogs require this exact URL, even when switching sessions.
  if (nativeFileDownloads) return "/conversions";
  const url = new URL(top.location.href);
  if (id) url.searchParams.set("session", id);
  else url.searchParams.delete("session");
  return url;
}

function syncSessionHistory() {
  if (panes.primary !== window || panes.secondary) return;
  const history = top.history;
  // Closing a drawer/dialog traverses history asynchronously. Wait for its popstate.
  if (panes.skipping || modalHistoryStack.length) return;
  // Reloading with a dialog open restores its history entry, but not the dialog.
  if (history.state?.modal && history.state.depth > 0) {
    panes.skipping++;
    history.go(-history.state.depth);
    return;
  }
  const id = selected?.session_id || null;
  history.replaceState({ chatView: "session", session: id }, "", sessionUrl(id));
}

async function restoreSessionHistory(state) {
  const previous = selected;
  try {
    if (state.session) {
      await openSession(state.session);
    } else {
      newSession();
    }
  } catch (error) {
    // If the destination failed to load, keep the visible session navigable for retry.
    if (selected === previous) syncSessionHistory();
    throw error;
  }
}

function renderDetails() {
  changeJobSession(selected?.session_id || null);
  const serviceChannel = isServiceChannel();
  const instant = Boolean(selected?.instant);
  el("brand-home").title = "마루이";
  el("brand-home").setAttribute("aria-label", "마루이");
  el("instant-clear").hidden = !instant;
  el("info-channel-type").textContent = instant ? "Instant 대화" : serviceChannel ? "서비스 채널" : "일반 대화";
  el("marui-execution").hidden = serviceChannel || !selected?.marui_execution;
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
  } else if (Number.isFinite(usage?.total_tokens) || usage?.auxiliary) {
    const lines = [];
    if (Number.isFinite(usage.total_tokens)) {
      lines.push("최근 응답 " + number.format(usage.total_tokens) + " 토큰");
      lines.push("입력 " + number.format(usage.input_tokens || 0) + " · 출력 " + number.format(usage.output_tokens || 0));
      const cached = usage.cached_input_tokens;
      if (Number.isFinite(cached) && cached >= 0 && cached <= usage.input_tokens) {
        lines.push("캐시 재사용 " + number.format(cached) + " · 캐시 제외 입력 " + number.format(usage.input_tokens - cached));
      }
      if (Number.isFinite(usage.model_calls)) lines.push("모델 호출 " + number.format(usage.model_calls) + "회");
    }
    const aux = usage.auxiliary;
    if (aux) {
      let extra = "보조 요청 " + number.format(aux.requests) + "건";
      if (Number.isFinite(aux.total_tokens)) extra += " · 별도 " + number.format(aux.total_tokens) + " 토큰";
      if (aux.unreported) extra += " · 미집계 " + number.format(aux.unreported) + "건";
      lines.push(extra);
    }
    el("usage").textContent = lines.join("\n");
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

const IMAGE_MEM_CACHE_MAX = 48;
const imageMemCache = new Map();
const imageMemPending = new Map();

function appendUrlQuery(url, query) {
  return url + (url.includes("?") ? "&" : "?") + query;
}

function getCachedImage(key) {
  const entry = imageMemCache.get(key);
  if (!entry) return null;
  imageMemCache.delete(key);
  imageMemCache.set(key, entry);
  return entry;
}

function putCachedImage(key, blob) {
  const existing = imageMemCache.get(key);
  if (existing) {
    imageMemCache.delete(key);
    if (existing.src?.startsWith("blob:")) URL.revokeObjectURL(existing.src);
  }
  const entry = { blob, src: URL.createObjectURL(blob) };
  imageMemCache.set(key, entry);
  const activeSrc = el("full-image")?.src;
  while (imageMemCache.size > IMAGE_MEM_CACHE_MAX) {
    let evictedKey = null;
    for (const [k, v] of imageMemCache) {
      if (v.src !== activeSrc) { evictedKey = k; break; }
    }
    if (!evictedKey) break;
    const old = imageMemCache.get(evictedKey);
    imageMemCache.delete(evictedKey);
    if (old?.src?.startsWith("blob:")) URL.revokeObjectURL(old.src);
  }
  return entry;
}

function clearImageMemCache() {
  for (const entry of imageMemCache.values()) {
    if (entry.src?.startsWith("blob:")) URL.revokeObjectURL(entry.src);
  }
  imageMemCache.clear();
  imageMemPending.clear();
}

async function fetchCachedImage(cacheKey, url, signal) {
  const cached = getCachedImage(cacheKey);
  if (cached) return cached;
  let pending = imageMemPending.get(cacheKey);
  if (!pending) {
    pending = (async () => {
      const response = await request(url, { signal });
      const blob = await response.blob();
      return putCachedImage(cacheKey, blob);
    })().finally(() => {
      imageMemPending.delete(cacheKey);
    });
    imageMemPending.set(cacheKey, pending);
  }
  return pending;
}

async function loadImage(item) {
  if (!item) return;
  if (item.thumbSrc) return item.thumbSrc;
  if (item.pending) return item.pending;
  const thumbKey = "thumb:" + item.file.url;
  const cached = getCachedImage(thumbKey);
  if (cached) {
    item.thumbSrc = cached.src;
    item.preview.src = cached.src;
    item.preview.hidden = false;
    item.label.hidden = true;
    return cached.src;
  }
  item.pending = (async () => {
    try {
      item.label.textContent = "불러오는 중";
      const entry = await fetchCachedImage(thumbKey, appendUrlQuery(item.file.url, "thumb=true"), item.controller.signal);
      if (item.controller.signal.aborted) return;
      item.thumbSrc = entry.src;
      item.preview.src = entry.src;
      item.preview.hidden = false;
      item.label.hidden = true;
      return entry.src;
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
      item.blob = new Blob([bytes], { type: "image/jpeg" });
      item.inlineSrc = URL.createObjectURL(item.blob);
      item.thumbSrc = item.inlineSrc;
      item.src = item.inlineSrc;
      preview.src = item.inlineSrc;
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
      // The common card owns the border. The sandbox reports its content height.
      frame.style.height = height + "px";
      frame.fitLock?.(event.data.locked === true);
      if (event.data.ready === true) frame.dispatchEvent(new Event("previewready"));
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
    font: getComputedStyle(document.body).fontFamily,
    size: root.style.getPropertyValue("--chat-card-font") || style.fontSize,
    customSize: Boolean(root.style.getPropertyValue("--chat-card-font")),
  }, "*");
}

function syncCardThemes() {
  document.querySelectorAll("iframe.reply-preview").forEach(sendCardTheme);
}
window.addEventListener("marui-theme-change", syncCardThemes);

const interactiveErrors = {
  secure_target_unavailable:"이전 연결이거나 사용할 수 없는 카드입니다. 직접 통신 도구를 확인하고 새 카드를 요청하세요.",
  temporary_secret_required:"이 대화의 대상에 맞는 임시 비밀값을 보안 입력에서 등록하세요.",
  temporary_secret_expired:"임시 비밀값이 교체됐거나 원래 요청이 만료됐습니다.",
  temporary_secret_unavailable:"임시 비밀값은 원래 일반 대화 또는 Instant에서만 사용할 수 있습니다.",
  attachment_reference_required:"사용할 첨부파일 하나를 지정하세요.",
  attachment_ambiguous:"이 파일에 연결된 도구와 대상을 확인하세요.",
  secure_input_expired:"이미 사용했거나 만료된 입력입니다. 다시 열어 주세요.",
  invalid_secure_input:"입력 형식을 확인한 뒤 보안 입력을 다시 열어 주세요.",
  secure_transport_required:"HTTPS 연결이 필요합니다.",
  service_not_active: "가계부 서비스와 해당 서비스의 러너 연결을 확인하세요.",
  skill_operation_denied: "키 권한과 가계부 서비스에 연결된 스킬을 확인하세요.",
  sheet_capacity_unknown: "거래원장의 전체 행 수를 확인하지 못해 저장을 중단했습니다.",
  sheet_expansion_permission_denied: "행을 추가할 권한이 없습니다. Sheets 연결과 문서 편집 권한을 확인하세요.",
  sheet_expansion_failed: "거래원장에 빈 행을 확보하지 못했습니다. 시트 크기와 마지막 행을 확인하세요.",
  sheet_expansion_api_error: "Sheets 응답 오류로 행 추가 여부를 확인할 수 없습니다. 거래는 쓰지 않았습니다.",
  sheet_expansion_unavailable: "현재 Sheets 연결에서 행 추가를 사용할 수 없습니다. 연결과 지원 기능을 확인하세요.",
  sheet_write_permission_denied: "시트 쓰기 권한을 확인하세요. 같은 초안의 저장 상태를 먼저 확인하세요.",
  sheet_write_api_error: "Sheets 응답 오류로 저장 여부가 불확실합니다. 같은 초안에서 먼저 확인하세요.",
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

  function secureControl(dest) {
    const box = node("section", "secure-delivery vault-editor");
    const form = node("div");
    const begin = cardButton("보안 입력 열기", async () => {
      begin.disabled = true;
      try {
        const data = await api(file.url + "/secure/challenge", "POST");
        const bind=data.temporary?temporaryBind:vaultBind;
        bind(form, data, data.tool, async body => {
          begin.disabled = true;
          try {
            stored(await api(file.url + "/secure/deliver", "POST", {...body, nonce:data.nonce}));
          } catch (error) {
            // A missing response is not permission to repeat a submission.
            const latest = await api(file.url + "/controls").catch(() => null);
            if (latest?.secure?.stored) stored(latest.secure);
            else throw error;
          } finally { begin.disabled = false; }
        }, {card:true, target:data.target});
        begin.textContent = "입력 다시 열기";
      } catch (error) { form.textContent = describe(error); }
      finally { begin.disabled = false; }
    });

    function stored(receipt) {
      begin.remove();
      const temporary=receipt.temporary||dest.temporary;
      const status = node("p", "", temporary?"이 대화에 임시 비밀값을 연결했습니다.":"계정을 저장하고 연결했습니다.");
      status.setAttribute("role","status");
      form.replaceChildren(status);
      if (!receipt.resume_turn) {
        status.textContent += " 이어갈 요청이 없거나 이전 대화 맥락이 만료됐습니다.";
        return;
      }
      status.textContent += " 진행 상황과 결과는 대화에서 확인하세요.";
      if (dest.stored || !selected || !file.url.startsWith(sessionPath() + "/turns/")) return;
      if (form.closest(".preview-viewer.is-full")) activePreview?.restore(false);
      const sid = selected.session_id;
      if (activeTurnsFor(sid).some(t => t.turnId === receipt.resume_turn)) return;
      const textEl = appendMessage("assistant", "");
      void startBackgroundTurn(sid, receipt.resume_turn, "queued", null, {textEl});
    }
    const scope=dest.temporary;
    box.append(node("p","secure-destination",dest.name+" · "+dest.target));
    if(scope?.name)box.append(node("strong","","대상 파일 · "+scope.name));
    box.append(begin,form);
    if (dest.stored) stored(dest);
    return box;
  }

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
    if(action.last) output.textContent=JSON.stringify(action.last.result??action.last,null,2);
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

  function player(stream) {
    const box = node("section","tool-player");
    const image = node("img","reply-preview");
    image.alt = stream.label;
    image.hidden = true;
    const status = node("p","muted","소리 없이 재생합니다. 영상 닫기를 누르면 멈춥니다.");
    status.setAttribute("role","status");
    const review = node("div","player-review");
    const play = cardButton("실시간 보기", prepare);
    const close = cardButton("영상 닫기", () => stop());
    close.hidden = true;
    const turnPath = file.url.split("/artifacts/")[0];
    const jobsPath = turnPath.split("/turns/")[0] + "/tool-jobs/";
    const messages = {
      credential_required:"이 도구에 연결한 카메라 계정이 없습니다. 설정 → Tool 및 Secret → Secret 및 Key → 도구 연결 관리에서 도구와 대상 IP를 연결하세요.",
      vault_review_required:"도구나 계정이 변경됐습니다. 설정 → Tool 및 Secret → Secret 및 Key → 도구 연결 관리에서 연결을 확인하세요.",
      authentication_failed:"카메라가 인증을 거절했습니다. 카메라 전용 계정을 확인하세요.",
      approval_policy_denied:"실행 승인 규칙에서 이 도구를 차단했습니다.",
      tool_version_changed:"도구 버전이 변경됐습니다. 최신 도구로 새 카드를 요청하세요.",
      invalid_target:"카메라의 사설 IPv4 주소를 확인하세요.",
      player_context_expired:"이전 대화 맥락의 카드입니다. 현재 대화에서 새 영상 카드를 요청하세요.",
      no_frame:"카메라에서 영상이 도착하지 않았습니다.",
      decode_failed:"영상 신호를 해독하지 못했습니다. 스트림을 확인하세요.",
      stream_unavailable:"카메라에 연결하지 못했습니다. 주소, 스트림과 RTSP 설정을 확인하세요.",
      timeout:"영상 연결 시간이 지났습니다.",
      media_unavailable:"영상 전송이 중단됐습니다.",
      approval_expired:"재생 확인 시간이 지났습니다. 다시 시도하세요.",
      approval_changed:"권한이나 계정이 바뀌었습니다. 다시 확인하세요.",
    };
    function report(e) {
      status.textContent = messages[e.code] || interactiveErrors[e.code] || describe(e);
      play.textContent = "다시 시도";
    }
    async function prepare() {
      if(live || play.disabled) return;
      play.disabled = true;
      review.replaceChildren();
      const controller = live = new AbortController();
      const detached = new MutationObserver(() => { if (!box.isConnected) controller.abort(); });
      detached.observe(document.body,{childList:true,subtree:true});
      const hidden = () => { if(document.hidden) controller.abort(); };
      document.addEventListener("visibilitychange",hidden);
      window.addEventListener("pagehide",stop);
      let job, objectUrl, finished = false;
      try {
        status.textContent = "도구와 계정 연결 확인 중…";
        const info = await api(file.url+"/player/review","POST");
        if(controller.signal.aborted) return;
        play.hidden = true;
        status.textContent = "외부·LAN에 직접 연결합니다. 실행할 도구와 대상을 확인하세요.";
        const ok = !info.confirm || await new Promise(resolve => {
          const timer = setTimeout(() => end("expired"), approvalWaitMs);
          function end(value) { clearTimeout(timer); resolve(value); }
          controller.signal.addEventListener("abort",()=>end(false),{once:true});
          review.append(node("strong","",info.name),
            approvalFacts(approvalInputs(info.arguments)),
            approvalTechnical("도구 버전 · "+info.version+"\n"+JSON.stringify(info.arguments,null,2)),
            node("p","muted",(info.account?"계정 "+info.account+"의 인증 정보를 도구에 전달합니다. ":"")+"최대 "+info.seconds+"초"),
            cardButton("자동 승인",()=>end("auto")),cardButton("거절",()=>end(false)),cardButton("이번만 허용",()=>end(true)));
        });
        review.replaceChildren();
        if(ok==="expired") throw {code:"approval_expired"};
        if(!ok || controller.signal.aborted) {status.textContent="재생을 취소했습니다.";return;}
        close.hidden = false;
        status.textContent = "카메라 연결 중…";
        const receipt=await api(file.url+"/player/start","POST",{nonce:info.nonce,approve:true,remember:ok==="auto"});
        job=receipt.job_id;
        let previous, last=Date.now();
        while(!controller.signal.aborted) {
          const response=await request(turnPath+"/live-frame?job_id="+encodeURIComponent(job),{signal:controller.signal});
          const data=await response.json();
          if(controller.signal.aborted) break;
          if(data.status==="playing" && data.frame) {
            if(previous!==data.frame) {
              previous=data.frame;
              const bytes=Uint8Array.from(atob(data.frame),c=>c.charCodeAt(0));
              const next=URL.createObjectURL(new Blob([bytes],{type:"image/jpeg"}));
              image.src=next;
              if(objectUrl) URL.revokeObjectURL(objectUrl);
              objectUrl=next;
              image.hidden=false;
            }
            last=Date.now();
            status.textContent="실시간 재생 중 · 무음";
          } else if(data.status==="queued") status.textContent="도구 실행 대기 중…";
          else if(["running","preparing","ready"].includes(data.status)) status.textContent="카메라 연결 중…";
          else {
            finished=true;
            if(data.error && data.status!=="cancelled") throw {code:data.error};
            status.textContent=data.status==="completed"?"재생이 끝났습니다.":"재생이 중단됐습니다.";
            break;
          }
          if(Date.now()-last>30000) throw {code:"timeout"};
          await new Promise(resolve=>setTimeout(resolve,1000/60));
        }
      } catch(e) {
        if(!controller.signal.aborted) report(e);
      } finally {
        if(job && !finished) void request(jobsPath+encodeURIComponent(job)+"/cancel",{method:"POST",keepalive:true}).catch(()=>{});
        if(controller.signal.aborted) status.textContent="재생을 종료했습니다.";
        detached.disconnect();
        window.removeEventListener("pagehide",stop);
        document.removeEventListener("visibilitychange",hidden);
        image.hidden=true;
        image.removeAttribute("src");
        if(objectUrl) URL.revokeObjectURL(objectUrl);
        review.replaceChildren();
        live=null;
        close.hidden=true;
        play.hidden=play.disabled=false;
        if(job && play.textContent!=="다시 시도") play.textContent="다시 재생";
      }
    }
    box.append(node("strong","",stream.label),image,status,review,play,close);
    panel.append(box);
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

  const loading = node("div", "control-loading");
  loading.setAttribute("role", "status");
  details.insertBefore(loading, panel);
  const secureCard = file.name === "secure-input.marui.json";
  const autoOpen = secureCard || file.tool_stream;
  if (autoOpen) {
    loading.classList.add("preview-loading");
    if (secureCard) cardLoading(loading, "보안 입력 준비 중…");
    else loading.textContent = "시각화 카드를 불러오는 중…";
    details.open = true;
  }
  if(file.tool_stream) details.querySelector("summary").textContent="실시간 영상";
  async function loadControls() {
    if (loaded) return;
    loaded = true;
    if (secureCard) {
      if (!loading.classList.contains("card-loading")) cardLoading(loading, "보안 입력 준비 중…");
    } else loading.textContent = "불러오는 중…";
    try {
      const view = await (await request(file.url + "/controls", {signal:AbortSignal.timeout(15000)})).json();
      if(view.source_session && view.source_session!==selected?.session_id && !entry.closest(".has-schedule-result")) panel.append(cardButton("원래 대화로 이동",()=>openSession(view.source_session)));
      if (view.secure) {
        // Only the verified controls response identifies a credential form.
        const title = "보안 입력";
        const summary = details.querySelector("summary");
        const lock = svgIcon(["M7 10V7a5 5 0 0 1 10 0v3", "M6 10h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z", "M12 15v2"], 20);
        lock.classList.add("secure-lock");
        summary.className = "secure-title";
        summary.replaceChildren(lock, node("span", "", title));
        const viewer = details.closest(".preview-viewer");
        if (viewer) {
          viewer.setAttribute("aria-label", title);
          viewer.querySelector(".preview-top strong").textContent = title;
          const expand = entry.closest(".message-downloads")?.querySelectorAll(".preview-expand");
          if (expand?.length === 1) expand[0].title = title + " 전체 화면";
        }
        const caption = entry.closest("article.assistant")?.querySelector(":scope > .content");
        if (caption && messageSources.get(caption)?.trim() === title) caption.hidden = true;
        if (!view.secure.stored) intentTimeline.reveal(entry);
        panel.append(secureControl(view.secure));
      } else if (!view.inline) panel.append(...view.actions.map(actionControl));
      if (view.stream?.tool_id) player(view.stream);
      else if (view.stream) streamControl(view.stream);
      loading.remove();
    } catch (error) {
      loaded = false;
      const retry = cardButton("다시 불러오기", loadControls);
      retry.className = "preview-retry";
      loading.classList.remove("card-loading");
      loading.replaceChildren(describe(error) + " ", retry);
    }
  }
  details.addEventListener("toggle", () => details.open ? loadControls() : stop());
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
    box.append(node("strong", "", (action.service_id?"서비스 요청 · ":action.tool_id?"도구 실행 · ":"러너에서 Python 실행 · ") + action.label));
    for (const field of action.inputs) box.append(node("p", "", field.label + " · " + inputs[field.id]));
    box.append(cardButton("취소", () => end(false)), cardButton("실행 확인", () => end(true)));
    intentTimeline.reveal(target);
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
  if (!target.isConnected || (!action.tool_id && !await approveCard(target, action, inputs))) throw new Error("cancelled");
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

let activePreview = null;

const previewSize = new ResizeObserver(entries => {
  for (const {target} of entries) {
    if (target.fitPreview) target.fitPreview();
    else document.querySelectorAll(".bounded-preview").forEach(viewer => viewer.fitPreview?.());
  }
});
previewSize.observe(el("history"));
previewSize.observe(el("topic-sheet"));

function addPreviewViewer(entry, label, media, secure) {
  // Build before mounting. Moving a connected iframe loses its script and form state.
  const viewer = node("dialog", "preview-viewer");
  if (!secure) viewer.classList.add("bounded-preview");
  viewer.open = true;
  viewer.setAttribute("role", "group");
  viewer.setAttribute("aria-label", label);
  const bar = node("div", "preview-top");
  const back = window.actionIcon(cardButton("", () => restore(false)), "back", "대화로 돌아가기");
  bar.append(back, node("strong", "", label));
  const body = node("div", "preview-body");
  body.append(...entry.childNodes);
  viewer.append(bar, body);
  if (media) entry.classList.add("preview-media");
  const expand = cardButton("펼치기", show);
  expand.className = "preview-expand";
  expand.prepend(svgIcon(["M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"]));
  expand.setAttribute("aria-haspopup", "dialog");
  expand.title = label + " 전체 화면";
  entry.append(viewer, expand);

  const frame = body.querySelector("iframe.reply-preview");
  const historyPane = el("history");
  const pin = entry.closest(".intent-group:not(.intent-follow)")?.querySelector(".intent-pin");
  const lock = node("button","preview-lock","펼쳐서 조작");
  lock.type = "button";
  lock.hidden = true;
  lock.onclick = show;
  if (frame && !secure) {
    viewer.append(lock);
    frame.fitLock = value => {
      frame.inert = !viewer.classList.contains("is-full") && value;
      lock.hidden = !frame.inert;
    };
    frame.addEventListener("load", fit);
  }
  function fit() {
    if (secure || !viewer.isConnected) return;
    const full = viewer.classList.contains("is-full");
    const dock = el("topic-sheet");
    const inset = dock.dataset.phase !== "closed" && intentTimeline.enabled(selected) ? dock.offsetHeight : 0;
    const room = Math.max(96, Math.floor((historyPane.clientHeight - (pin?.offsetHeight||0) - inset)*.75));
    viewer.style.setProperty("--preview-room",room+"px");
    if (full) frame?.fitLock?.(false);
    const chrome = Math.max(0,viewer.offsetHeight - body.offsetHeight) + (body.offsetHeight - body.clientHeight);
    const padding = getComputedStyle(body);
    const cap = Math.max(48, room-chrome-parseFloat(padding.paddingTop)-parseFloat(padding.paddingBottom)-2);
    viewer.style.setProperty("--preview-content",cap+"px");
    frame?.contentWindow?.postMessage({type:"marui-fit",height:full?0:cap},"*");
  }
  viewer.fitPreview = fit;
  if (!secure) previewSize.observe(viewer);
  let inlineHeight;
  let chatScrollTop;
  let observer;
  function show() {
    if (activePreview || !viewer.isConnected) return;
    chatScrollTop = el("history").scrollTop;
    inlineHeight = frame?.style.height;
    // Keep the original slot in the message while the dialog is in the top layer.
    viewer.parentElement.style.height = entry.getBoundingClientRect().height + "px";
    viewer.open = false;
    viewer.removeAttribute("role");
    viewer.classList.add("is-full");
    viewer.showModal();
    fit();
    activePreview = { restore };
    pushModalHistory("card-preview");
    body.scrollTop = 0;
    back.focus({ preventScroll: true });
    observer = new MutationObserver(() => {
      if (!viewer.isConnected) restore(false);
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  function restore(fromHistory) {
    if (activePreview?.restore !== restore) return;
    observer.disconnect();
    activePreview = null;
    viewer.close();
    viewer.classList.remove("is-full");
    viewer.setAttribute("role", "group");
    viewer.open = true;
    // Restore the inline geometry before releasing the slot. Otherwise the browser
    // anchors the message using the frame's still-current full-screen height.
    if (frame) frame.style.height = inlineHeight;
    fit();
    entry.style.removeProperty("height");
    if (viewer.isConnected) {
      el("history").scrollTop = chatScrollTop;
      frame?.contentWindow?.postMessage("marui-measure-preview", "*");
      expand.focus({ preventScroll: true });
    }
    if (!fromHistory) popModalHistoryFor(["card-preview"]);
  }

  viewer.addEventListener("cancel", event => {
    event.preventDefault();
    restore(false);
  });
  for (const name of ["touchstart", "touchmove", "wheel", "keydown"]) {
    viewer.addEventListener(name, event => {
      if (viewer.classList.contains("is-full")) event.stopPropagation();
    });
  }
}

// Each mounted preview owns its own readiness and retry state. Removing the
// list also removes its gate, including when switching sessions during a load.
function cardLoading(host, label) {
  host.classList.add("card-loading");
  const light = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  light.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 3; i++) {
    const beam = document.createElementNS(light.namespaceURI, "rect");
    beam.setAttribute("pathLength", "100");
    light.append(beam);
  }
  host.replaceChildren(light, node("span", "", label));
}

function trackPreview(entry, preview, eager) {
  const notice = node("div", "preview-loading");
  notice.setAttribute("role", "status");
  entry.prepend(notice);
  const frame = preview.tagName === "IFRAME";
  let timer, observer, attempt = 0;
  function stop() {
    clearTimeout(timer);
    observer?.disconnect();
  }
  function fail() {
    stop();
    if (!notice.isConnected) return;
    const retry = cardButton("다시 불러오기", () => {
      if (cardFrames.get(preview)?.busy) return;
      preview.loading = "eager";
      start(true);
      preview.src = preview.src;
    });
    retry.className = "preview-retry";
    notice.classList.remove("card-loading");
    notice.replaceChildren("카드를 표시하지 못했습니다. ", retry);
  }
  function start(now) {
    stop();
    attempt++;
    if (frame) cardLoading(notice, "카드 생성 중…");
    else notice.textContent = "시각화 카드를 불러오는 중…";
    const arm = () => {
      observer?.disconnect();
      timer = setTimeout(fail, 15000);
    };
    if (now || !window.IntersectionObserver) arm();
    else {
      observer = new IntersectionObserver(items => {
        if (items.some(item => item.isIntersecting)) arm();
        else if (!preview.isConnected) observer.disconnect();
      });
      // On a short landscape viewport the card edge can be visible while the
      // padded iframe is just above the scroll port. Start its retry timer too.
      observer.observe(entry);
    }
  }
  function ready() {
    const current = attempt;
    // Allow a paint after the sandbox measurement or image load.
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (current !== attempt || !preview.isConnected) return;
      stop();
      notice.remove();
      preview.removeEventListener(frame ? "previewready" : "load", ready);
      preview.removeEventListener("error", fail);
    }));
  }
  preview.addEventListener(frame ? "previewready" : "load", ready);
  preview.addEventListener("error", fail);
  preview.loading = eager ? "eager" : "lazy";
  start(eager);
}

let attachmentListSequence = 0;

function appendDownloads(article, files = [], eager = true) {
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
    const purpose={temporary:"임시",cache:"캐시",delivery:"전달용",reusable:"재사용",permanent:"장기 보관용",unknown:"미분류"}[file.purpose];
    if(purpose) {
      const tag=node("small","muted"," · "+purpose);
      tag.title="도구가 제안한 용도입니다. 저장 위치나 보관 기간은 바뀌지 않습니다.";
      link.append(tag);
    }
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
      if (file.preview === "audio") entry.classList.add("audio-card");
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
        trackPreview(entry, preview, eager);
      } else if (file.preview === "image") {
        preview.alt = label;
        trackPreview(entry, preview, eager);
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
      if (file.preview === "image") {
        const thumbKey = "thumb:" + file.url;
        const cachedThumb = getCachedImage(thumbKey);
        if (cachedThumb) {
          preview.src = cachedThumb.src;
        } else {
          void fetchCachedImage(thumbKey, appendUrlQuery(file.url, "preview=true&thumb=true")).then((entry) => {
            if (entry) preview.src = entry.src;
          }).catch(() => {
            preview.src = file.url + "?preview=true";
          });
        }
        const button = node("button", "file-image-preview");
        button.type = "button";
        button.setAttribute("aria-label", label + " 전체화면 보기");
        button.append(preview);
        button.addEventListener("click", () => void openImage({ file, assistant: true, controller: new AbortController() }));
        entry.append(button);
      } else {
        preview.src = file.url + "?preview=true";
        entry.append(preview);
      }
      if (file.preview === "interactive" && file.inline) {
        const target = node("div", "card-status");
        target.setAttribute("role", "status");
        entry.append(target);
        cardFrames.set(preview, {file, target, revision:0});
        if (file.has_stream) appendInteractiveControls(entry, file, preview);
      } else if (file.preview === "interactive") appendInteractiveControls(entry, file, preview);
    }
    if (entry.dataset.previewWidth && file.preview !== "audio") {
      addPreviewViewer(entry, label, file.preview === "image" || file.preview === "video",
                       file.name === "secure-input.marui.json");
    }
    links.push(link);
    if (entry.childElementCount) list.append(entry);
  }
  // Only the links collapse. Keep the card mounted so input and media state survive.
  let destination = list;
  if (article.matches(".tool-card,.has-schedule-result") || article.querySelector(".direct-run") ||
      list.querySelector("[data-preview-width]") || (!isServiceChannel() && article.matches(".message.assistant"))) {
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
    group.append(toggle);
    const previews = list.querySelectorAll(".preview-expand");
    if (previews.length === 1) {
      group.append(previews[0]);
    }
    group.append(panel);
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
  const placeholderSrc = item.thumbSrc || (item.file.url ? getCachedImage("thumb:" + item.file.url)?.src : "");
  if (placeholderSrc) el("full-image").src = placeholderSrc;
  viewer.showModal();
  if (embeddedChat) pushModalHistory("image-viewer");
  try {
    const attachment = item.file.kind === "file";
    let fullEntry = null;
    if (attachment) {
      fullEntry = await fetchCachedImage("full:" + item.file.url, appendUrlQuery(item.file.url, "preview=true"), item.controller.signal);
    } else if (item.file.url) {
      fullEntry = await fetchCachedImage("full:" + item.file.url, item.file.url, item.controller.signal);
    } else if (item.src && item.blob) {
      fullEntry = { src: item.src, blob: item.blob };
    }
    if (!fullEntry?.src || viewedImage !== item || !viewer.open) return;
    el("full-image").src = fullEntry.src;
    item.src = fullEntry.src;
    item.blob = fullEntry.blob;
    if (attachment) {
      await el("full-image").decode();
      if (!maruiAndroid) {
        const origEntry = await fetchCachedImage(
          "orig:" + item.file.url,
          appendUrlQuery(item.file.url, "original_image=true"),
          item.controller.signal,
        );
        if (viewedImage !== item || !viewer.open) return;
        item.blob = origEntry.blob;
        item.origSrc = origEntry.src;
      }
      if (viewedImage !== item || !viewer.open) return;
    }
    el("image-save").hidden = el("image-share").hidden = false;
  } catch {
    if (viewedImage === item && viewer.open) notice("image-status", "사진을 불러오지 못했습니다. 닫은 뒤 다시 열어 주세요.");
  }
}

async function imageAction(action) {
  const item = viewedImage;
  if (!item) return;
  if (maruiAndroid) {
    if (item.file.kind === "file" && !navigator.userAgent.includes("MaruiAndroidArtifactImages")) {
      if (action === "save" && nativeFileDownloads) top.location.assign("/conversions/file-action?" + new URLSearchParams({ file: item.file.url }));
      else notice("image-status", "첨부 사진을 공유하려면 마루이 앱을 2.11 이상으로 업데이트하세요.");
      return;
    }
    top.location.assign("/conversions/image-action?" + new URLSearchParams({ action, image: item.file.url }));
    return;
  }
  if (!item.blob) return;
  if (action === "save") {
    const link = node("a");
    link.href = item.origSrc || item.src || item.file.url;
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

function appendMessage(role, content, files = [], timestamp, senderLabel = null) {
  const isHuman = role === "user" || role === "peer";
  const article = node("article", "message " + role);
  const header = node("header", "", role === "peer" ? (senderLabel || "친구") : role === "user" ? "나" : names[selected?.backend] || "응답");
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
    if (isHuman && content?.trim()) {
      const copy = window.actionIcon(node("button", "message-copy"), "copy", "보낸 내용 복사");
      bindMessageCopy(copy, text, "보낸 내용");
      header.append(copy);
    }
    article.append(header, text);
  }
  setMessageTime(text, timestamp);
  if (timestamp && isHuman) article.dataset.turnCreated = timestamp;
  if (isHuman && files.length) {
    const list = node("ul", "attachment-list");
    for (const file of files) {
      if (file.kind !== "image" || !(file.url || file.frames?.[0])) {
        const li = node("li");
        if (file.url) {
          const btn = node("button", "attachment-file-btn", "📎 " + file.name);
          btn.type = "button";
          btn.addEventListener("click", async () => {
            if (!confirm(`"${file.name}" 파일을 저장할까요?`)) return;
            try {
              const res = await request(file.url);
              const blob = await res.blob();
              const href = URL.createObjectURL(blob);
              const link = node("a");
              link.href = href;
              link.download = file.name;
              document.body.append(link);
              link.click();
              link.remove();
              setTimeout(() => URL.revokeObjectURL(href), 5000);
            } catch (err) {
              showFeedback(describe(err), true);
            }
          });
          li.append(btn);
        } else {
          li.textContent = "📎 " + file.name;
        }
        list.append(li);
      }
    }
    if (list.childElementCount) article.append(list);
  }
  el("messages").append(article);
  if (isHuman) {
    const holder = node("div", "human-below-images is-" + role);
    appendImages(holder, files, false);
    if (holder.childElementCount) {
      article._attachedMedia = holder;
      el("messages").append(holder);
    }
  } else {
    appendImages(article, files, true);
  }
  el("welcome").hidden = true;
  return text;
}

let instantPaging = null;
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
      { "Idempotency-Key": intentTimeline.enabled(selected) ? "retry-"+turn.turn_id : newRequestId() });
    const anchor = token === viewToken ? intentTimeline.replaceSlot(turn.turn_id) : null;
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
    if (anchor && userEl) {
      anchor.before(userEl);
      if (userEl._attachedMedia) anchor.before(userEl._attachedMedia);
      anchor.before(textEl.parentElement);
      anchor.remove();
      followLatest = false;
    }
    void startBackgroundTurn(sid, next.turn_id, next.status,
      { ...input, intent_parent: next.intent_parent || turn.intent_parent || input.intent_parent }, { userEl, textEl });
  } catch (error) {
    if (error.status === 401) top.location.reload();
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
    if (article !== Array.from(el("messages").querySelectorAll(".message")).at(-1) || el("send").disabled || sending || isCurrentBusy()) return;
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


function showScheduleResult(article, text, turn) {
  const card = node("section", "schedule-result");
  card.setAttribute("aria-label", "예약 실행");
  if (turn.tool_schedule) {
    card.dataset.runState = turn.tool_schedule.state;
    card.dataset.runDelivery = turn.tool_schedule.delivery;
  }
  const heading = node("h3", "schedule-result-title", "예약 실행");
  text.before(card);
  card.append(heading, text);
  const images = article.querySelector(".message-images");
  if (images) card.append(images);
}

// Only settle the final result. Streaming, approvals and pending routes use the original text node.
function presentFinalAnswer(text, turn) {
  const article = text.parentElement;
  if (isServiceChannel() || !article?.matches("article.message.assistant") ||
      turn.status !== "completed" || turn.schedule_result || turn.message?.clarification ||
      (turn.plan && turn.plan.phase !== "done") ||
      [turn.service_batch, turn.service_forward, turn.marui_forward].some(r => forwardPending(r) || r?.status === "awaiting_confirmation") ||
      article.querySelector(".answer-card,.clarification,.schedule-result,.schedule-card,.direct-run,.optimization-card")) return;

  const source = messageSources.get(text) || "";
  const progress = turn.message?.progress;
  if (progress && source.startsWith(progress) && source.slice(progress.length).trim()) {
    const note = node("div", "content answer-progress");
    renderMessage(note, progress.trimEnd());
    text.before(note);
    renderMessage(text, source.slice(progress.length));
  }
  // Keep the existing interactive surface mounted, including its inputs, media and caption.
  if (article.querySelector(".message-downloads [data-preview-width],.youtube-card")) return;
  const images = article.querySelector(":scope > .message-images");
  if (!source.trim() && !images) return;

  const entry = node("section", "answer-card");
  entry.setAttribute("aria-label", "답변");
  text.before(entry);
  entry.append(text);
  if (images) entry.append(images);
  for (const table of text.querySelectorAll("table")) {
    const headings = Array.from(table.tHead?.rows[0]?.cells || [], cell => cell.textContent.trim());
    if (!headings.length || headings.some(label => !label)) continue;
    const rows = Array.from(table.tBodies[0]?.rows || []);
    if (!rows.length || rows.some(row => row.cells.length !== headings.length)) continue;
    for (const row of rows) Array.from(row.cells).forEach((cell,i) => { cell.dataset.label = headings[i]; });
    table.classList.add("answer-table");
  }
}

function showExpiredReviews(article, turn) {
  for (const link of turn.expired_vault_reviews || []) {
    if ([...article.querySelectorAll("[data-expired-review]")].some(card => card.dataset.expiredReview === link.id)) continue;
    const path = sessionPath(link.session_id) + "/turns/" + encodeURIComponent(link.turn_id)
      + "/vault-reviews/" + encodeURIComponent(link.id);
    const card = node("section", "tool-approval");
    card.dataset.expiredReview = link.id;
    card.setAttribute("aria-label", "비밀값 재승인");
    const title = approvalHeading("계정 재승인", true);
    const target = node("p", "", link.name + " · " + link.target);
    const status = node("p", "muted");
    status.setAttribute("role", "status");
    const actions = node("div", "tool-approval-actions");
    card.append(title, target, status, actions);
    article.append(card);
    let nonce;
    function button(label, action) {
      const control = node("button", "approval-action", label);
      control.type = "button";
      if (action !== "cancel") control.classList.add("approval-primary");
      control.onclick = () => decide(action);
      actions.append(control);
    }
    function reset(message, done = false) {
      nonce = undefined;
      card.querySelector(".vault-review")?.remove();
      target.textContent = link.name + " · " + link.target;
      status.className = done ? "approval-effect" : "muted";
      status.textContent = message;
      actions.replaceChildren();
      if (!done) button("새 재승인 카드 열기", "open");
    }
    const success = "계정 연결만 갱신했습니다. 이전 작업은 실행하지 않았습니다. 기기 제어 등은 별도로 요청하세요.";
    async function decide(action) {
      for (const control of actions.children) control.disabled = true;
      try {
        const result = await api(path, "POST", {action, nonce});
        if (action === "open") {
          nonce = result.nonce;
          target.textContent = "이전 승인 요청이 만료됐습니다. 기존 계정 연결만 갱신할까요?";
          status.before(approvalDetails(result));
          status.className = "approval-effect";
          status.textContent = "5분 안에 승인하면 연결만 갱신합니다. 이전 작업은 실행하지 않습니다.";
          actions.replaceChildren();
          button("취소", "cancel");
          button("연결만 재승인", "renew");
        } else if (result.renewed && result.executed === false) reset(success, true);
        else reset("재승인을 취소했습니다. 연결을 변경하지 않았습니다.");
      } catch (error) {
        if (error.code === "vault_changed") reset("도구나 계정 연결이 변경됐습니다. 도구 연결 관리에서 최신 상태를 확인하세요.", true);
        else if (error.code === "approval_closed") reset("이미 처리됐거나 만료된 카드입니다. 대화를 다시 열어 확인하세요.", action === "open");
        else reset(action === "renew" ? "승인 결과를 확인하지 못했습니다. 대화를 다시 열어 확인하세요." : describe(error));
      }
    }
    reset(link.renewed ? success : "이전 재승인 요청이 만료됐습니다. 새 카드에서 연결만 갱신할 수 있습니다.", link.renewed);
  }
}

function showTurnOutcome(text, turn, input, userArticle = null) {
  if (turn.status === "completed" && !turn.schedule_result) showClarification(text, turn);
  showTurnDeliveries(text, turn);
  showWorkResult(text, turn);
  for (const item of turn.schedules || (turn.schedule ? [turn.schedule] : [])) window.scheduleUI?.card(text.parentElement, item);
  if (turn.tool_schedule && !turn.schedule_result) window.scheduleUI?.occurrence(text.parentElement, turn.tool_schedule);
  if (turn.optimization) optimizationCard(text.parentElement,turn.optimization);
  const canRetry = retryable.has(turn.status);
  const notices = (turn.notices || []).filter(code => code !== "approval_timed_out" ||
    !turn.expired_vault_reviews?.some(link => link.turn_id === turn.turn_id)).map((code) => code.startsWith("library_edit:") ? code.slice(13) : toolNotices[code]).filter(Boolean);
  const finishedBuilds = new Set(notices.map(line => line.match(/^(‘[a-z][a-z0-9_]{0,47}’) 개발 제출 \d+ ·/)?.[1]).filter(Boolean));
  const details = notices.filter(line => !finishedBuilds.has(line.match(/^(‘[a-z][a-z0-9_]{0,47}’) 스킬을 (?:개발|스킬 라이브러리에 등록)합니다\.$/)?.[1]));
  const assistantArticle = text.parentElement;
  if (details.length) {
    const noticeBox = node("div", "turn-notices");
    noticeBox.setAttribute("role", "status");
    for (const detail of details) noticeBox.append(node("p", "muted", detail));
    assistantArticle.append(noticeBox);
  }
  showExpiredReviews(assistantArticle, turn);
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
  if (turn.schedule_result) {
    if (turn.status === "cancelled") text.append(node("p", "muted", "예약 실행이 취소됐습니다."));
    return;
  }
  if (userArticle?._intent?.group && intentTimeline.enabled(selected)) return;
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
    retry.addEventListener("click", () => {
      if (turn.error === "preview_generation_failed" &&
          !window.confirm("원래 요청을 다시 보냅니다. 이미 실행된 작업이 있는지 먼저 확인하세요. 재전송할까요?")) return;
      void retryFailedTurn(turn, input, failedContainer, assistantArticle);
    });
    badge.append(retry);
  }
}

function removeTurnMessages(turnId) {
  intentTimeline.remove(turnId);
  for (const message of el("messages").querySelectorAll(`[data-turn-id="${CSS.escape(turnId)}"]`)) {
    (message.closest(".failed-row") || message).remove();
  }
}

function isPromptCollapsed() {
  return el("composer").classList.contains("is-collapsed");
}

function setPromptCollapsed(collapsed) {
  if (collapsed && !el("messages").firstElementChild && !intentTimeline.enabled(selected)) return;
  if (collapsed) {
    closePicker();
    hideCommands();
  }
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
  if (keyboardOpen) {
    el("welcome-suggestions")?.querySelectorAll(".suggestion-popover").forEach((p) => p.remove());
  }
  if (appOpen && window.scrollY !== 0) {
    window.scrollTo(0, 0);
  }
  if (Date.now() <= scrollHistoryAfterExpandUntil) {
    scrollToEnd();
  }
}

function expandAndFocusPrompt() {
  if (intentTimeline.enabled(selected)) {
    intentTimeline.openSheet(true,true);
    return;
  }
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
    if (history.scrollTop <= 1) void requestEarlier();
    if (history.scrollTop > 0) {
      followLatest = false;
      scrollHistoryAfterExpandUntil = 0;
    }
    if (!intentTimeline.enabled(selected)) setPromptCollapsed(true);
  }
  history.addEventListener("scroll", () => {
    const current = history.scrollTop;
    if (atBottom()) followLatest = true;
    else if (current <= 1 && instantPaging?.before) {
      followLatest = false;
      void requestEarlier();
    } else if (lastHeight === history.clientHeight && current < lastScrollTop) followLatest = false;
    history.classList.toggle("follow-latest", followLatest);
    if (!followLatest) scrollHistoryAfterExpandUntil = 0;
    if (!programmaticScroll && isPromptCollapsed() && current > lastScrollTop && atBottom()) {
      if (!intentTimeline.enabled(selected)) setPromptCollapsed(false);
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
      else if (atBottom() && !intentTimeline.enabled(selected)) setPromptCollapsed(false);
      start = null;
    }
  }, { passive: true });
  for (const event of ["touchend", "touchcancel"]) {
    history.addEventListener(event, () => { start = null; }, { passive: true });
  }
  history.addEventListener("wheel", (event) => {
    if (!event.ctrlKey && Math.abs(event.deltaY) >= 4 && Math.abs(event.deltaY) > Math.abs(event.deltaX)) {
      if (event.deltaY < 0) readEarlier();
      else if (atBottom() && !intentTimeline.enabled(selected)) setPromptCollapsed(false);
    }
  }, { passive: true });
  history.addEventListener("keydown", (event) => {
    if (event.target !== history) return;
    if (["ArrowUp", "PageUp", "Home"].includes(event.key)) readEarlier();
    if (event.key === "Home" && instantPaging?.before) {
      event.preventDefault();
      history.scrollTop = 0;
      void requestEarlier();
    }
    if (["ArrowDown", "PageDown", "End"].includes(event.key) && atBottom() && !intentTimeline.enabled(selected)) setPromptCollapsed(false);
  });
}

function clearTranscript() {
  followLatest = true;
  if (el("image-viewer").open) el("image-viewer").close();
  for (const [button, item] of previews) {
    lazyImages.unobserve(button);
    item.controller.abort();
    if (item.inlineSrc?.startsWith("blob:")) URL.revokeObjectURL(item.inlineSrc);
  }
  previews.clear();
  intentTimeline.clear();
  el("messages").replaceChildren();
  instantPaging = null;
  el("instant-retry").hidden = true;
  el("welcome").hidden = false;
  const serviceChannel = isServiceChannel();
  el("welcome").querySelector("h2").textContent = serviceChannel ? "서비스 실행 기록" : pickWelcomeHeading();
  el("welcome").querySelector("p").textContent = serviceChannel ? "스킬이 전달한 작업과 결과를 이곳에서 확인합니다."
    : selected?.instant ? "Instant · 간단한 질문이나 요청을 바로 보내세요." : "모델과 추론 수준을 고른 뒤 질문을 보내세요.";
  const suggestions = el("welcome-suggestions");
  if (suggestions) suggestions.hidden = serviceChannel;
  setPromptCollapsed(false);
  usage = null;
}

{
  const HOME_SUGGESTIONS_KEY = "marui-home-suggestions-v1";
  const DEFAULT_HOME_SUGGESTIONS = [
    { label: "📊 이번 달 가계부 요약", prompt: "이번 달 가계부 내역을 요약해 줘." },
    { label: "📅 오늘 일정 · 예약 확인", prompt: "오늘 예정된 일정과 예약 내역을 알려줘." },
    { label: "🖥️ Ubuntu Runner 상태", prompt: "현재 Ubuntu Runner 저장공간과 실행 상태를 확인해 줘." },
  ];
  let editingSuggestionIndex = -1;

  function loadHomeSuggestions() {
    try {
      const raw = localStorage.getItem(HOME_SUGGESTIONS_KEY);
      if (!raw) return DEFAULT_HOME_SUGGESTIONS.map((item) => ({ ...item }));
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length === 3) {
        return parsed.map((item) => (item && typeof item.label === "string" && item.label.trim()
          ? { label: item.label.trim(), prompt: (typeof item.prompt === "string" && item.prompt.trim()) ? item.prompt.trim() : item.label.trim() }
          : null));
      }
    } catch {}
    return DEFAULT_HOME_SUGGESTIONS.map((item) => ({ ...item }));
  }

  function saveHomeSuggestions(items) {
    try {
      localStorage.setItem(HOME_SUGGESTIONS_KEY, JSON.stringify(items));
    } catch {}
  }

  let homeSuggestions = loadHomeSuggestions();

  function openSuggestionEditor(index) {
    const dialog = el("suggestion-dialog");
    if (!dialog) return;
    editingSuggestionIndex = index;
    const current = homeSuggestions[index];
    el("suggestion-dialog-title").textContent = current ? "자주 쓰는 요청 편집" : "자주 쓰는 요청 추가";
    el("suggestion-label-input").value = current?.label || "";
    el("suggestion-prompt-input").value = current?.prompt || "";
    dialog.showModal();
    el("suggestion-label-input").focus();
  }

  let openSuggestionPopoverIndex = -1;
  let longPressTimer = null;
  let suppressNextChipClick = false;

  function dismissSuggestionPopover() {
    openSuggestionPopoverIndex = -1;
    el("welcome-suggestions")?.querySelectorAll(".suggestion-popover").forEach((p) => p.remove());
  }

  function showSuggestionPopover(row, index) {
    dismissSuggestionPopover();
    openSuggestionPopoverIndex = index;
    const popover = node("div", "suggestion-popover");
    popover.setAttribute("role", "toolbar");
    popover.setAttribute("aria-label", "자주 쓰는 요청 작업");

    const editBtn = node("button", "plain-icon suggestion-pop-btn");
    editBtn.type = "button";
    editBtn.dataset.slot = String(index);
    editBtn.dataset.action = "edit";
    editBtn.setAttribute("aria-label", "수정");
    editBtn.title = "수정";
    editBtn.innerHTML = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>';

    const deleteBtn = node("button", "plain-icon suggestion-pop-btn is-danger");
    deleteBtn.type = "button";
    deleteBtn.dataset.slot = String(index);
    deleteBtn.dataset.action = "delete";
    deleteBtn.setAttribute("aria-label", "삭제");
    deleteBtn.title = "삭제";
    deleteBtn.innerHTML = '<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/></svg>';

    popover.append(editBtn, deleteBtn);
    row.append(popover);
  }

  function renderHomeSuggestions() {
    dismissSuggestionPopover();
    const container = el("welcome-suggestions");
    if (!container) return;
    container.replaceChildren();
    homeSuggestions.forEach((item, index) => {
      const row = node("div", "suggestion-row");
      const chip = node("button", "pill-btn suggestion-chip" + (item ? "" : " is-empty"));
      chip.type = "button";
      chip.dataset.slot = String(index);
      if (item) {
        chip.textContent = item.label;
        chip.dataset.prompt = item.prompt;
        chip.title = item.prompt;
        row.append(chip);
      } else {
        chip.textContent = "＋ 자주 쓰는 요청 추가";
        chip.dataset.empty = "1";
        row.append(chip);
      }
      container.append(row);
    });
  }

  const suggestions = el("welcome-suggestions");
  if (suggestions) {
    renderHomeSuggestions();
    const clearLongPress = () => {
      if (longPressTimer) {
        clearTimeout(longPressTimer);
        longPressTimer = null;
      }
    };
    suggestions.addEventListener("pointerdown", (event) => {
      const chip = event.target.closest(".suggestion-chip");
      if (!chip || chip.dataset.empty === "1") return;
      const index = Number(chip.dataset.slot);
      if (!Number.isInteger(index)) return;
      clearLongPress();
      longPressTimer = setTimeout(() => {
        longPressTimer = null;
        suppressNextChipClick = true;
        showSuggestionPopover(chip.closest(".suggestion-row"), index);
      }, 450);
    });
    for (const ev of ["pointerup", "pointercancel", "pointerleave", "pointermove"]) {
      suggestions.addEventListener(ev, clearLongPress);
    }
    suggestions.addEventListener("click", (event) => {
      const popBtn = event.target.closest(".suggestion-pop-btn");
      if (popBtn) {
        const index = Number(popBtn.dataset.slot);
        dismissSuggestionPopover();
        if (!Number.isInteger(index) || index < 0 || index > 2) return;
        if (popBtn.dataset.action === "delete") {
          homeSuggestions[index] = null;
          saveHomeSuggestions(homeSuggestions);
          renderHomeSuggestions();
        } else if (popBtn.dataset.action === "edit") {
          openSuggestionEditor(index);
        }
        return;
      }
      const actionBtn = event.target.closest(".suggestion-action-btn");
      if (actionBtn) {
        const index = Number(actionBtn.dataset.slot);
        if (!Number.isInteger(index) || index < 0 || index > 2) return;
        openSuggestionEditor(index);
        return;
      }
      const chip = event.target.closest(".suggestion-chip");
      if (!chip || sending || isServiceChannel()) return;
      if (suppressNextChipClick) {
        suppressNextChipClick = false;
        return;
      }
      dismissSuggestionPopover();
      const index = Number(chip.dataset.slot);
      if (chip.dataset.empty === "1") {
        if (Number.isInteger(index)) openSuggestionEditor(index);
        return;
      }
      const text = chip.dataset.prompt || chip.textContent.trim();
      if (!text) return;
      const promptInput = el("prompt");
      promptInput.value = text;
      updateControls();
      void run(() => sendMessage(text));
    });
    suggestions.addEventListener("contextmenu", (event) => {
      const chip = event.target.closest(".suggestion-chip");
      if (!chip || chip.dataset.empty === "1") return;
      const index = Number(chip.dataset.slot);
      if (!Number.isInteger(index)) return;
      event.preventDefault();
      showSuggestionPopover(chip.closest(".suggestion-row"), index);
    });
    document.addEventListener("pointerdown", (event) => {
      if (openSuggestionPopoverIndex >= 0 && !event.target.closest(".suggestion-row")) {
        dismissSuggestionPopover();
      }
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && openSuggestionPopoverIndex >= 0) dismissSuggestionPopover();
    });
  }
  const suggestionDialog = el("suggestion-dialog");
  if (suggestionDialog) {
    el("cancel-suggestion")?.addEventListener("click", () => suggestionDialog.close());
    el("suggestion-form")?.addEventListener("submit", (event) => {
      event.preventDefault();
      const label = el("suggestion-label-input").value.trim();
      if (!label || editingSuggestionIndex < 0 || editingSuggestionIndex > 2) return;
      const prompt = el("suggestion-prompt-input").value.trim() || label;
      homeSuggestions[editingSuggestionIndex] = { label, prompt };
      saveHomeSuggestions(homeSuggestions);
      renderHomeSuggestions();
      suggestionDialog.close();
    });
  }
  const mascotBtn = el("welcome-mascot-btn");
  if (mascotBtn) {
    mascotBtn.addEventListener("click", () => {
      showFeedback("골골골... 🐾 오늘도 같이 정리해 볼까요?");
    });
  }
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

async function requestEarlier(retry = false) {
  const state = instantPaging;
  if (!state?.before || state.token !== viewToken || state.busy || (state.failed && !retry)) return;
  state.busy = true;
  const button = el("instant-retry");
  button.disabled = true;
  try {
    await loadInstantPage(state.token, state.before);
  } catch {
    if (state !== instantPaging || state.token !== viewToken) return;
    state.failed = true;
    button.hidden = false;
  } finally {
    state.busy = false;
    if (state === instantPaging) button.disabled = false;
  }
}

el("instant-retry").addEventListener("click", () => void requestEarlier(true));

async function loadInstantPage(token, before = null) {
  const sid = selected.session_id;
  const page = await api(sessionPath(sid) + "/history?include_incomplete=true&limit=30&before=" + (before || Number.MAX_SAFE_INTEGER));
  if (token !== viewToken || selected?.session_id !== sid) return null;
  if (!before) {
    clearTranscript();
    instantPaging = {token};
  }
  const history = el("history");
  const messages = el("messages");
  // Capture the reading position when the response arrives, not at request time.
  const anchor = before ? messages.querySelector("[data-turn-id]") || messages.firstElementChild : null;
  const top = anchor?.getBoundingClientRect().top;
  const fragment = document.createDocumentFragment();
  const info = renderHistoryPage(page.data, sid, fragment, Boolean(before));
  messages.prepend(fragment);
  intentTimeline.regroup();
  instantPaging.before = page.before && (!before || page.before < before) ? page.before : null;
  instantPaging.failed = false;
  el("instant-retry").hidden = true;
  placeJobCards();
  if (anchor) {
    const shift = anchor.getBoundingClientRect().top - top;
    history.scrollTop += shift;
  } else scrollToEnd();
  if (instantPaging.before) requestAnimationFrame(() => {
    // A short or fully filtered page may not allow a scroll gesture.
    if (token === viewToken && history.clientHeight &&
        (history.scrollHeight <= history.clientHeight || (before && history.scrollTop <= 1)))
      void requestEarlier();
  });
  return info;
}

function renderHistoryPage(history, sid, fragment = null, older = false) {
  const restoredRequests = new Set();
  const renderedTurnIds = new Set();
  for (const turn of intentTimeline.ordered(history)) {
    if (turn.turn_id && retriedTurns.has(turn.turn_id)) continue;
    if (turn.turn_id) renderedTurnIds.add(turn.turn_id);
    if (turn.external_request_id) restoredRequests.add(turn.external_request_id);
    let userArticle = null;
    if (turn.input?.content) {
      const msgRole = (turn.sender_owner_id && turn.is_self === false) ? "peer" : "user";
      userArticle = appendMessage(msgRole, turn.input.content, turn.input.attachments, turn.created_at, turn.sender_name).parentElement;
      if (turn.turn_id) {
        userArticle.dataset.turnId = turn.turn_id;
        if (userArticle._attachedMedia) userArticle._attachedMedia.dataset.turnId = turn.turn_id;
      }
      if (fragment) {
        fragment.append(userArticle);
        if (userArticle._attachedMedia) fragment.append(userArticle._attachedMedia);
      }
      contextMarker(userArticle, turn.context_event);
    }
    if (!turn.human_only && (turn.message?.content || turn.message?.images?.length || turn.message?.attachments?.length
        || retryable.has(turn.status) || turn.notices?.length || turn.work_history?.items?.length)) {
      const text = appendMessage("assistant", turn.message?.content || "", turn.message?.images, responseTime(turn));
      if (fragment) fragment.append(text.parentElement);
      if (turn.turn_id) text.parentElement.dataset.turnId = turn.turn_id;
      const article = text.parentElement;
      if (turn.created_at) article.dataset.turnCreated = turn.created_at;
      if (turn.schedule_result) article.classList.add("has-schedule-result");
      intentTimeline.bind(userArticle, article, turn, turn.input);
      if (!turn.tool_schedule) appendDownloads(article, turn.message?.attachments, false);
      showTurnOutcome(text, turn, turn.input, userArticle);
      if (turn.tool_schedule) appendDownloads(article, turn.message?.attachments, false);
      if (turn.schedule_result) showScheduleResult(article, text, turn);
      presentFinalAnswer(text, turn);
      if (turn.plan && turn.plan.phase !== "done") {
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
  if (!fragment) {
    placeJobCards();
    scrollToEnd();
  }
  return { restoredRequests, renderedTurnIds };
}

function closeSidebar() {
  setSidebar(false);
}
window.closeChatSidebar = closeSidebar;
window.openChatSession = (id) => openSession(id);
window.getActiveSessionId = () => selected?.session_id || null;
window.reloadActiveSession = (id, force = false) => {
  if (selected?.session_id === id && (force || !sending)) void openSession(id);
};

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

function dismissOnSwipe(panel, direction, dismiss = dismissDrawer) {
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
        dismiss();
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

function visibleSessionId() {
  return selected?.session_id;
}

const firstSetupPath = "/v1/settings/first-setup";

function renderFirstSetup(setup, sid) {
  if (setup?.reply) {
    const text = appendMessage("assistant", setup.reply);
    el("messages").prepend(text.closest("article"));
    return;
  }
  if (!setup?.defaults) return;
  const form = node("form", "first-setup");
  form.setAttribute("aria-label", "첫 설정");
  form.append(node("strong", "", "안녕하세요, 아래 내용을 알려주세요."),
    node("p", "muted", "빈칸은 기본값으로 저장해요. 다음에 하기를 누르면 모두 기본값으로 시작해요."));
  const fields = node("div", "setup-fields");
  for (const [key, title] of [["name","저의 이름"],["address","사용자의 이름"],["personality","저의 말투 및 성격"]]) {
    const label = node("label", "", title);
    const input = node("input");
    input.name = key;
    input.placeholder = setup.defaults[key];
    input.maxLength = 300;
    input.autocomplete = "off";
    label.append(input);
    fields.append(label);
  }
  const status = node("div", "setup-status");
  status.setAttribute("role", "status");
  const actions = node("div", "setup-actions");
  const later = cardButton("다음에 하기", () => save(true));
  const submit = node("button", "", "제출");
  submit.type = "submit";
  actions.append(later, submit);
  form.append(fields, status, actions);
  form.addEventListener("submit", event => { event.preventDefault(); void save(false); });
  async function save(useDefaults) {
    if (submit.disabled || !form.isConnected) return;
    const values = useDefaults ? {later:true} : Object.fromEntries(new FormData(form));
    for (const field of form.elements) field.disabled = true;
    status.textContent = "저장 중…";
    try {
      const result = await api(firstSetupPath, "POST", {...values, session_id:sid || selected?.session_id || null});
      for (const pane of [panes.primary, panes.secondary]) {
        const other = pane?.document.querySelector(".first-setup");
        if (other && other !== form) {
          other.remove();
          const doc = pane.document;
          doc.getElementById("welcome").hidden = !!doc.getElementById("messages").childElementCount;
        }
      }
      if (!form.isConnected) return;
      const text = appendMessage("assistant", result.reply || "다른 대화에서 이미 설정을 마쳤어요.");
      form.replaceWith(text.closest("article"));
    } catch (error) {
      for (const field of form.elements) field.disabled = false;
      status.textContent = "저장하지 못했어요. " + describe(error) + " 다시 시도해 주세요.";
    }
  }
  el("welcome").hidden = true;
  el("messages").append(form);
  scrollToEnd();
}

async function openSession(id) {
  const other = panes.other(window);
  if (other && other.visibleSessionId() === id) {
    closeSidebar();
    other.document.getElementById("show-sessions").focus();
    return;
  }
  const token = ++viewToken;
  detachActiveView();
  closeSidebar();
  const session = await api(sessionsAPI + "/" + encodeURIComponent(id));
  if (token !== viewToken) return;
  switchPromptDraft(id);
  selected = session;
  if (session.shared) window.friendsUI?.watchSharedSession(session.session_id);
  else window.friendsUI?.stopSharedWatch();
  changeJobSession(selected.session_id);
  if (session.title_pending) void watchTitle(id);
  unreadSessions.delete(session.session_id);
  syncSessionHistory();
  el("marui-execution-enabled").checked = Boolean(session.marui_execution);
  agentOptions = [];
  clearTranscript();
  refreshPromptPlaceholder();
  setModelControls();
  renderDetails();
  remember(selected);
  const historyInfo = await loadHistory(token);
  if (token !== viewToken || historyInfo === null) return;
  intentTimeline.enter();
  renderFirstSetup(session.first_setup, id);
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

function newSession({ keepSidebar = false } = {}) {
  const token = ++viewToken;
  void api(firstSetupPath).then(setup => {
    if (token === viewToken && !selected && setup.defaults) renderFirstSetup(setup, null);
  }).catch(error => { if (token === viewToken) showFeedback(describe(error), true); });
  detachActiveView();
  switchPromptDraft("");
  selected = null;
  changeJobSession(null);
  syncSessionHistory();
  agentOptions = [];
  clearTranscript();
  intentTimeline.enter();
  if (!keepSidebar) closeSidebar();
  refreshPromptPlaceholder();
  setModelControls();
  renderDetails();
  renderQueuedTurns();
  renderSessions();
}

async function connect(splitSession) {
  const capability = await api("/v1/capabilities");
  el("signin").hidden = true;
  el("signed-out-nav").hidden = true;
  el("signin-loading").hidden = true;
  el("app").inert = true;
  el("app").setAttribute("aria-busy", "true");
  el("app").hidden = false;
  syncVisualViewport();
  renderThemeOptions();
  const requestedResult = new URLSearchParams(location.search).get("result")||"";
  const requestedSession = splitSession || new URL(top.location.href).searchParams.get("session")
    || (nativeFileDownloads ? top.history.state?.session : null);
  const permitted = capability.agent_backends;
  usageAllowed = permitted.length > 0;
  const catalogs = Promise.allSettled(permitted.map(async (backend) => {
    if (backend === "claude") {
      const catalog = await api("/v1/claude/models");
      return catalog.data.map(entry => ({...entry, backend, reasoning: entry.reasoning_efforts || [], imageInput: entry.image_input === true,
        unavailable: catalog.ready ? null : catalog.reason}));
    }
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
  const initialRevision = limitRevision;
  const settings = api("/v1/settings/general").then(general => {
    if (initialRevision === limitRevision && !limitSaving) applyAttachmentLimit(general);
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
  }).catch(() => {});
  void loadSessions().catch(error => showFeedback(describe(error), true));
  let target = requestedSession;
  if (!embeddedChat && !/^sess_[a-f0-9]{32}$/.test(target)) {
    try {
      target = (await api(sessionsAPI + "/latest-general")).session_id;
    } catch (error) {
      target = null;
      showFeedback(describe(error), true);
    }
  }
  if (target) {
    try {
      await openSession(target);
    } catch (error) {
      if (embeddedChat) throw error;
      if (error.status === 401) return top.location.reload();
      newSession();
      showFeedback(describe(error), true);
    }
  } else {
    newSession();
  }
  const [outcomes] = await Promise.all([catalogs, settings]);
  models = outcomes.flatMap(item => item.status === "fulfilled" ? item.value : []);
  renderInstantSettings();
  setModelControls();
  renderDetails();
  el("app").removeAttribute("aria-busy");
  el("app").inert = Boolean(panes.modalOwner && panes.modalOwner !== window);
  el("show-calendar").hidden = false;
  el("show-results").hidden = false;
  resultCenter.notify(requestedResult);
  el("show-improvements").hidden = false;
  el("show-sessions").hidden = false;
  closeSidebar();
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
  const link = approval.vault_review;
  if (link) {
    const body = node("div","vault-review");
    const rule = link.conditions;
    const channels = {general:"일반 대화",instant:"Instant",service:"서비스",schedule:"예약"};
    const policy = link.mode==="conditional"
      ? (channels[rule.channel] || "모든 채널") + "에서 " + approvalField(rule.field) + " 값이 ‘" +
        approvalValue(rule.equals) + "’일 때 자동 승인"
      : link.mode==="auto" ? "자동 승인" : "사용할 때마다 확인";
    const rows = [
      ["사용 계정",link.alias],["대상",link.target],["도구",link.name],
      ["사용 범위",link.scope],["계정 사용",policy],
      ["전달 정보",link.fields.map(f=>f.label+" · "+f.purpose).join("\n")]
    ];
    const technical = [
      "도구 버전 · "+link.version, "대상 필드 · "+link.target_field,
      ...link.fields.map(f=>f.label+" · "+f.source+(f.source===f.id?"":" → "+f.id)),
    ];
    if (link.mode==="conditional") technical.push("승인 조건 · "+JSON.stringify(rule));
    body.append(approvalFacts(rows),
      node("p","muted","도구와 설치된 패키지가 위 인증 정보를 원문으로 받아 인터넷이나 내부 네트워크로 보낼 수 있습니다."),
      approvalTechnical(technical.join("\n")));
    return body;
  }
  const preview = approval.project_preview;
  if (approval.scope !== "service_terminal" || !preview) return requestDetails(approval);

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
  if (!preview.purpose) body.append(node("p","muted","작업 설명이 없습니다. 승인 전에 실제 실행 명령어를 확인하세요."));
  body.append(approvalTechnical(job.command,"실제 실행 명령어 보기"));
  return body;
}

function approvalHeading(title, locked) {
  const heading = node("h3");
  const paths = locked
    ? ["M7 10V7a5 5 0 0 1 10 0v3","M6 10h12a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z","M12 15v2"]
    : ["M12 3 4 6v6c0 4 3 7 8 9 5-2 8-5 8-9V6Z","m9 12 2 2 4-4"];
  heading.append(svgIcon(paths,20),node("span","",title));
  return heading;
}

function approvalFacts(rows) {
  const list = node("dl","approval-facts");
  for (const [label,value] of rows) {
    if (value !== undefined && value !== null && value !== "" && typeof value !== "object") {
      list.append(node("dt","muted",label),node("dd","",value));
    }
  }
  return list;
}

function approvalTechnical(text, label="기술 정보") {
  const box = node("div","approval-technical");
  const toggle = node("button","approval-action",label);
  const panel = node("pre","",text);
  panel.id = "approval-info-" + newRequestId();
  panel.tabIndex = 0;
  panel.hidden = true;
  toggle.type = "button";
  toggle.setAttribute("aria-controls",panel.id);
  toggle.setAttribute("aria-expanded","false");
  toggle.addEventListener("click",()=>{
    panel.hidden = !panel.hidden;
    toggle.setAttribute("aria-expanded",String(!panel.hidden));
  });
  box.append(toggle,panel);
  return box;
}

const approvalOperations = new Map(Object.entries({
  "gateway.network":"인터넷과 내부 네트워크에 직접 연결",
  "gateway.preview":"실시간 화면 표시", "gateway.runtime":"실행 환경 조회",
  "gateway.progress":"진행 상황 표시", "gateway.confirm":"사용자 확인 요청",
  "gateway.attachment":"결과 파일 첨부", "gateway.card":"시각화 카드 표시",
  "gateway.ai.infer":"AI에 텍스트 분석 요청", "gateway.file.input":"대화 첨부 파일 읽기",
  "gateway.file.list":"파일 목록 조회", "gateway.file.info":"파일 정보 조회",
  "gateway.file.read":"파일 읽기", "gateway.file.write":"파일 만들기 및 덮어쓰기",
  "gateway.file.copy":"파일 복사", "gateway.file.move":"파일 이동",
  "gateway.file.delete":"파일을 휴지통으로 이동", "gateway.file.attach":"작업 파일을 대화에 첨부",
  "gateway.state.get":"저장한 값 읽기", "gateway.state.put":"값 저장 및 수정",
  "gateway.state.delete":"저장한 값 삭제", "gateway.state.list":"저장 항목 조회",
  "gateway.state.search":"저장 항목 검색", "gateway.state.history":"변경 이력 조회",
  "gateway.sqlite.list":"공유 데이터베이스 목록 조회", "gateway.sqlite.create":"공유 데이터베이스 생성",
  "gateway.sqlite.execute":"데이터베이스 조회 및 변경", "gateway.sqlite.batch":"데이터베이스 일괄 조회 및 변경",
  "gateway.sqlite.delete":"공유 데이터베이스 영구 삭제"
}));
function approvalPermissions(operations) {
  return operations.map(op=>approvalOperations.get(op) || op).join(", ");
}
const approvalFields = new Map(Object.entries({
  action:"작업",operation:"동작",account:"입력 계정",device:"기기",device_id:"기기 ID",target:"대상",name:"이름",
  path:"경로",file:"파일",filename:"파일명",mode:"모드",temperature:"온도",power:"전원",
  document:"문서",value:"값",channel:"채널",method:"요청 방식"
}));
function approvalField(key) {
  return approvalFields.get(key) || key;
}
function approvalValue(value) {
  if (value === null) return "지정 안 함";
  if (typeof value === "boolean") return value ? "예" : "아니요";
  return String(value);
}

// Gateway execution details contain one JSON object per line plus plain-language warnings.
// Only read known envelope fields. Keep arguments separate from host permission metadata.
function requestDetails(approval) {
  const raw = approval.details || "";
  const body = node("div","approval-description");
  const facts = [];
  const notes = [];
  const execution = approval.execution;
  const parse = text => {
    try { return JSON.parse(text); } catch { return null; }
  };
  const data = approval.scheduled_operation ? null : parse(raw);
  let technical = raw;
  if (execution) {
    const [first,...extra] = raw.split("\n");
    const job = parse(first);
    const ops = execution.operations || [];
    if (job?.arguments && typeof job.arguments === "object") {
      let target;
      for (const line of extra) {
        const info = parse(line);
        if (info?.["대상"]) {
          target = info["대상"];
          facts.push(["대상",target],["사용 계정",info["계정 별칭"]],
            ["전달 정보",info["허용 필드"]?.join(", ")]);
        } else if (info?.["이전 첨부 파일"]) facts.push(["이전 첨부 파일",info["이전 첨부 파일"]]);
        else if (info?.["현재 대화에서 이번 실행만 허용"]?.name) {
          facts.push(["첨부 파일",info["현재 대화에서 이번 실행만 허용"].name]);
        } else if (!info && line) notes.push(line);
      }
      facts.unshift(...approvalInputs(job.arguments, target));
    } else if (!data && raw && !raw.trimStart().startsWith("{")) notes.push(raw);
    else if (raw) notes.push("기술 정보에서 실행할 입력을 확인하세요.");
    const offline = execution.direct === false;
    const other = ops.filter(op=>op!=="gateway.network");
    if (other.length) facts.push(["사용 권한",approvalPermissions(other)]);
    facts.push(["네트워크",offline ? "외부 및 내부 통신 차단" :
      "인터넷과 내부 네트워크에 직접 연결 가능"]);
    technical = [raw,ops.join(", ")].filter(Boolean).join("\n");
  } else if (data && typeof data==="object") {
    if (data.entry && data.source && Array.isArray(data.entry.operations || []) && Array.isArray(data.entry.secret_fields || [])) {
      facts.push(["도구 설명",data.entry.description],["사용 권한",approvalPermissions(data.entry.operations||[])],
        ["전달 정보",data.entry.secret_fields?.map(f=>f?.label).join(", ")]);
    } else if (data.action==="import") {
      facts.push(["설치할 패키지",data.package],["가져올 파일",data.name],["포함 파일",Array.isArray(data.files) ? data.files.join("\n") : ""]);
    } else if (data.action==="optimize") {
      facts.push(["요청 위치",data.channel==="instant"?"Instant":"일반 대화"]);
      notes.push("현재 키에 저장한 최적화 설정을 사용합니다. 적용할 조건은 기술 정보에서 확인하세요.");
    } else if (data.source && data.language) {
      facts.push(["실행 환경",data.language],["서비스",approval.runner_service?.name]);
      notes.push("명령이 파일을 변경할 수 있습니다. 승인 전에 기술 정보에서 실제 명령을 확인하세요.");
    } else {
      const input = data.rawInput && typeof data.rawInput==="object" ? data.rawInput : data;
      facts.push(...approvalInputs(input));
      notes.push("승인 전에 기술 정보에서 요청 원문을 확인하세요.");
    }
  } else {
    const readable = approval.skill_edit ? raw.replace(/gateway\.[a-z.]+/g,op=>approvalOperations.get(op)||op) : raw;
    if (readable) body.append(node("p","",readable));
    if (readable!==raw) body.append(approvalTechnical(raw));
    return body;
  }
  if (facts.length) body.append(approvalFacts(facts));
  for (const note of notes) body.append(node("p","muted",note));
  if (technical) body.append(approvalTechnical(technical));
  return body;
}

function approvalInputs(values, target) {
  const rows = [];
  let more = 0;
  for (const [key,value] of Object.entries(values)) {
    // Translate only the display. The original arguments stay intact in technical details.
    if ((key==="account" || key==="target") && value===target) continue;
    if (["mode","action","operation"].includes(key) && value==="list") {
      rows.push(["작업","목록 조회"]);
      continue;
    }
    if (["command","code","source","script","sql","content"].includes(key) ||
        (value!==null && typeof value==="object") || String(value).length>160 || rows.length>=8) {
      more++;
    } else rows.push([approvalField(key),value==="" ? "빈 값" : approvalValue(value)]);
  }
  if (more) rows.push(["추가 입력",more+"개 · 기술 정보에서 원문을 확인하세요."]);
  return rows;
}

async function watchToolMedia(path, host, grace=0) {
  if (!host || host.dataset.watching) return;
  host.dataset.watching="1";
  const until=Date.now()+grace, box=node("section","tool-approval"), img=node("img");
  img.alt="도구 실시간 미리보기";
  img.style.maxWidth="100%";
  let url="";
  try {
    while(host.isConnected) {
      const data=await api(path+"/live-frame");
      if(!data.active && Date.now()>=until)break;
      if(data.active && !box.isConnected){
        const stop=cardButton("미리보기 종료",async()=>{
          await api(path.split("/turns/")[0]+"/tool-jobs/"+encodeURIComponent(data.job)+"/cancel","POST");
        });
        box.append(node("p","muted","실시간 미리보기 · 최대 15초"),img,stop);
        host.append(box);
      }
      if(data.frame && host.isConnected){
        const bytes=Uint8Array.from(atob(data.frame),c=>c.charCodeAt(0));
        const next=URL.createObjectURL(new Blob([bytes],{type:"image/jpeg"}));
        img.src=next;
        if(url)URL.revokeObjectURL(url);
        url=next;
      }
      await new Promise(resolve=>setTimeout(resolve,300));
    }
  }catch{}finally{
    if(url)URL.revokeObjectURL(url);
    box.remove();
    delete host.dataset.watching;
  }
}

const executionLabels = {auto:"자동 승인",conditional:"조건부 승인",ask:"수동 승인"};
function approvalCard(path, approval) {
  const card = node("section", "tool-approval");
  card.setAttribute("aria-label", "도구 실행 승인");
  card.append(approvalHeading(approval.vault_review ? "계정 재승인" : approval.title,
    approval.vault_review || approval.vault_confirmation || approval.temporary_secret));
  const extension = approval.scope === "time_extension";
  const details = extension ? node("p", "", approval.details) : approvalDetails(approval);
  const actions = node("div", "tool-approval-actions");
  const feedback = node("p", "muted");
  feedback.setAttribute("role", "status");
  const choices = [["deny", "거부"], ["allow", "이번만 허용"]];
  if (extension) {
    card.setAttribute("aria-label", "작업 시간 연장");
    choices.splice(0, 2, ["deny", "종료"], ["extend_time", "10분 연장"]);
  }
  if (approval.vault_review) {
    card.setAttribute("aria-label","비밀값 재승인");
    choices.splice(0,2,["deny","거절"],["vault_renew","재승인하고 계속"]);
    card.append(node("p","","도구가 변경됐습니다. 기존 계정을 이 도구에 계속 연결할까요?"));
  }
  const skillChecks=[];
  if(approval.skill_edit){
    card.setAttribute("aria-label","스킬 수정 승인");
    choices.splice(0,2,["deny","거절"],approval.skill_choices?
      ["skill_choices","이 세션에서 선택한 스킬 수정 허용"]:["allow","이 세션에서 수정 허용"]);
    for(const item of approval.skill_choices||[]){
      const check=optionCheck(card,item.name,false);
      skillChecks.push([item.id,check]);
    }
  }
  let newName;
  if(approval.collision) {
    card.setAttribute("aria-label","중복 도구 이름 선택");
    newName=node("input","library-name");
    newName.type="text"; newName.placeholder="새 도구 이름"; newName.maxLength=48;
    newName.setAttribute("aria-label","새 도구 이름");
    card.append(newName);
    choices.splice(0,2,["rename","새 이름으로 설치"],["deny","취소"]);
    if(approval.collision.replace) choices.push(["replace","기존 스킬 교체 후 설치"]);
  }
  if(approval.packages) choices.splice(0,2,["allow","전체 설치 승인"],["deny","거절"]);
  const canAllowTurn = !extension && !approval.single_use && !["general", "general_other"].includes(approval.scope);
  const runner = approval.scope === "service_terminal" && approval.runner_service;
  const execution = approval.execution;
  if (execution) {
    if (approval.temporary_secret) card.append(node("p","","이번 실행에 임시 비밀값을 사용할까요?"));
    choices.length=0;
    if (!approval.temporary_secret && (!approval.vault_confirmation || execution.mode!=="auto")) choices.push(["tool_auto",approval.vault_auto_available?"도구 자동 승인":"자동 승인"]);
    if (approval.vault_auto_available && !approval.temporary_secret) choices.push(["vault_auto","비밀값 자동 승인"]);
    choices.push(["deny","거절"],["allow","이번만 허용"]);
  }
  if (approval.repeat_read) choices.push(["read_turn","이번 요청에서 같은 조회 계속 허용"]);
  if (runner) choices.push(["allow_service", "이 서비스에서 자동 승인"]);
  if (canAllowTurn) choices.push(["allow_turn", "항상 허용"]);
  const hint = node("small", "muted", runner
    ? runner.name + "의 러너 파일 수정과 셸 실행을 모두 자동 승인으로 저장하고 이번 작업을 실행합니다."
    : approval.scope === "service_terminal"
    ? "항상 허용은 이번 서비스 요청에만 적용됩니다."
    : "항상 허용은 이번 답변에만 적용됩니다.");
  hint.id = "approval-scope-" + newRequestId();
  if (approval.repeat_read) hint.textContent = "이번 요청에서만 같은 도구와 계정으로 같은 조회를 반복할 수 있습니다.";
  if (execution) {
    hint.textContent = approval.temporary_secret ? "임시 비밀값은 이번 실행에만 사용합니다."
      : choices.some(([id])=>id==="tool_auto")
        ? "자동 승인은 이 키의 일반 대화와 Instant에서 같은 도구에 적용됩니다. 계정 사용은 별도 설정을 따릅니다."
        : "계정 사용은 이번 실행에만 허용합니다.";
    if (approval.vault_auto_available) hint.textContent = "승인하면 이번 작업을 실행합니다. 비밀값 자동 승인은 이 도구와 대상에 연결된 계정에 계속 적용됩니다. 도구 실행 설정은 별도입니다.";
  }
  for (const [decision, label] of choices) {
    const button = node("button", "approval-action", label);
    if (["extend_time","allow","vault_renew","skill_choices","rename"].includes(decision)) button.classList.add("approval-primary");
    if (decision==="tool_auto" || decision==="vault_auto") button.classList.add("approval-auto");
    if (["vault_auto","tool_auto","allow_turn","allow_service","read_turn","vault_renew"].includes(decision)) button.setAttribute("aria-describedby", hint.id);
    button.type = "button";
    button.addEventListener("click", async () => {
      const selected=skillChecks.filter(([,check])=>check.checked).map(([id])=>id);
      if(decision==="skill_choices" && !selected.length){
        feedback.textContent="수정을 허용할 스킬을 선택하세요.";
        return;
      }
      for (const control of actions.children) control.disabled = true;
      try {
        const host=card.parentElement;
        const body={decision};
        if(decision==="skill_choices") body.skills=selected;
        if(decision==="rename"){
          body.name=newName.value.trim();
          if(!/^[a-z][a-z0-9_]{0,47}$/.test(body.name)){
            feedback.textContent="영문 소문자로 시작하는 소문자·숫자·밑줄 1~48자를 입력하세요.";
            return;
          }
        }
        await api(path + "/approvals/" + encodeURIComponent(approval.id), "POST", body);
        if(decision==="vault_renew") feedback.textContent="재승인했습니다. 작업을 이어갑니다.";
        if(decision==="allow" && approval.title.includes("도구 실행"))void watchToolMedia(path,host,4000);
      } catch (error) {
        feedback.textContent = approval.vault_review && error.code==="vault_changed"
          ? "도구나 계정이 변경되어 승인하지 않았습니다. 최신 연결을 확인하세요." : describe(error);
        if (error.status !== 409) for (const control of actions.children) control.disabled = false;
      }
    });
    actions.append(button);
  }
  card.append(details);
  if (approval.vault_review) hint.textContent="5분 안에 재승인하면 남은 작업을 이어갑니다. 도구 실행에는 기존 승인 설정이 적용됩니다.";
  if (approval.vault_review) hint.className="approval-effect";
  const technical = details.querySelector(".approval-technical");
  if (execution && technical) technical.before(hint);
  else if (canAllowTurn || runner || execution || approval.repeat_read || approval.vault_review) card.append(hint);
  if (execution) card.append(node("p","approval-effect","허용하면 지금 도구를 실행합니다."));
  if (extension) card.append(node("small","muted","5분 안에 선택하지 않으면 작업을 종료합니다. 연장한 10분이 지나면 다시 묻습니다."));
  else if (!approval.vault_review) card.append(node("small","muted","승인 요청 후 5분 안에 결정해 주세요."));
  card.append(actions,feedback);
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
  attachment: "첨부 파일을 만드는 중…",
  preview: "카드 생성 중…",
  securePreview: "보안 입력 준비 중…",
  retry: "모델 재시도 대기 중",
  error: "모델 오류 발생",
};

function workText(report) {
  return report.current + (report.total ? " (" + report.completed + "/" + report.total + ")" : "")
    + (report.next ? "\n" + report.next : "");
}

function preparingCard(label) {
  return label === progressStages.preview || label === progressStages.securePreview;
}

function reportLines(reports, fallback) {
  const active = reports.filter(report => report.active);
  if (preparingCard(fallback) || fallback === progressStages.attachment || !active.length || /승인 대기|중지 중|재시도|오류 발생|연결을 다시/.test(fallback)) return fallback;
  const lines = active.slice(0, 2).map(report => {
    const count = report.total ? " (" + report.completed + "/" + report.total + ")" : "";
    return (report.label ? report.label + " · " : "") + report.current + count;
  });
  if (active.length === 1) {
    const stale = Date.now() - active[0].updated_at * 1000 > 30000;
    if (stale && fallback) {
      lines[0] = "최근 보고 · " + lines[0];
      lines.push(fallback.split("\n")[0]);
    } else {
      if (active[0].next) lines.push(active[0].next);
      if (fallback === progressStages.tool_returned) lines.push(fallback);
    }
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
  const jobs = node("div", "work-jobs");
  jobs.hidden = true;
  progress.append(heading, dots, elapsed, lines, detail, jobs);
  let fallback = "";
  let reports = [];
  let stream;
  function render() {
    const message = reportLines(reports, fallback);
    if (lines.textContent === message) return;
    if (preparingCard(fallback)) cardLoading(lines, message);
    else {
      lines.classList.remove("card-loading");
      lines.textContent = message;
    }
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
    jobs(rows, sid) {
      const visible = rows.filter(job => !job.background && !job.question_pending);
      jobs.hidden = !visible.length;
      const contents = [];
      for (const job of visible) {
        const line = node("div", "work-job");
        const status = job.cancel ? "취소 요청 중" :
          job.progress?.current ? workText(job.progress) : jobLabels[job.status] || "처리 중";
        const label = node("span", "", job.name + " · " + status);
        const cancel = cardButton("실행 취소", async () => {
          cancel.disabled = true;
          try {
            await api(sessionPath(sid)+"/tool-jobs/"+encodeURIComponent(job.job_id)+"/cancel", "POST");
          } catch (error) {
            if (line.isConnected) { cancel.disabled = false; label.textContent = describe(error); }
          }
        });
        cancel.disabled = !!job.cancel;
        cancel.setAttribute("aria-label", job.name + " 실행 취소");
        line.append(label, cancel);
        contents.push(line);
      }
      jobs.replaceChildren(...contents);
    },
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
          if (type === "work.history") showWorkHistory(textEl, rows);
        })).catch(() => {}).finally(() => { stream = null; });
    },
    remove() {
      stream?.abort();
      clearInterval(timer);
      progress.remove();
    },
  };
}

function changeText(change) {
  const labels = {search:"웹 검색", retry:"재시도", revise:"계획 수정", stop:"진행 중단", ask:"추가 확인", continue:"기존 계획 유지"};
  return (labels[change.action] || "결과 검토") + (change.step ? " · " + change.step + "단계" : "") + " — " + change.reason;
}

// Keep this disclosure outside the streamed Markdown and the final answer card.
function showWorkHistory(text, snapshot) {
  if (!snapshot?.items?.length) return;
  let box = text.parentElement.querySelector(":scope > .work-history");
  if (!box) {
    box = node("div", "work-history");
    const toggle = node("button", "work-history-toggle");
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    const list = node("ol");
    list.hidden = true;
    toggle.addEventListener("click", () => {
      list.hidden = !list.hidden;
      toggle.setAttribute("aria-expanded", String(!list.hidden));
    });
    box.append(toggle, list);
    text.before(box);
  }
  if (box.revision >= snapshot.revision) return;
  box.revision = snapshot.revision;
  const [toggle, list] = box.children;
  toggle.textContent = "작업 내역 " + snapshot.items.length + "건";
  list.replaceChildren(...snapshot.items.map(entry => {
    const line = node("li", "", entry.label);
    if (entry.status) line.append(node("span", "work-history-status", " · " + entry.status));
    return line;
  }));
}

function tokenTotals(turn) {
  const explicit = turn?.token_totals || turn?.service_forward?.token_totals || turn?.marui_forward?.token_totals;
  if (explicit && Number.isFinite(explicit.input_tokens) && Number.isFinite(explicit.output_tokens)
      && explicit.input_tokens >= 0 && explicit.output_tokens >= 0) {
    return explicit;
  }
  const usage = turn?.usage;
  if (!usage || typeof usage !== "object") return null;
  let input = 0, output = 0, found = false;
  for (const part of [usage, usage.auxiliary]) {
    if (part && Number.isFinite(part.input_tokens) && Number.isFinite(part.output_tokens)
        && part.input_tokens >= 0 && part.output_tokens >= 0) {
      input += part.input_tokens;
      output += part.output_tokens;
      found = true;
    }
  }
  return found ? { input_tokens: input, output_tokens: output } : null;
}

function tokenDetails(turn) {
  return turn.token_details || turn.service_forward?.token_details || turn.marui_forward?.token_details;
}

function tokenCount(value) {
  return Number.isSafeInteger(value) && value >= 0 ? number.format(value) : "미집계";
}

function tokenSummary(turn) {
  const totals = tokenTotals(turn);
  if (!totals) return "";
  const cache = tokenDetails(turn)?.total?.cached_input_tokens;
  const known = Number.isSafeInteger(cache) && cache >= 0 && cache <= totals.input_tokens;
  const input = known ? totals.input_tokens - cache : totals.input_tokens;
  return " [↓ " + tokenCount(totals.output_tokens) + " / ↑ " + (known ? "" : "전체 ") + tokenCount(input)
    + (!known ? " / C 미집계" : cache ? " / C " + tokenCount(cache) : "") + "]";
}

function bindTokenDetails(article, text, summary, head, tokens, turn) {
  let box = article.querySelector(":scope > .token-breakdown");
  if (!tokens) { box?.remove(); summary.textContent = head; return; }
  if (!box) {
    box = node("div", "token-breakdown");
    box.hidden = true;
    text.before(box);
  }
  const button = node("button", "work-result-tokens", tokens.trimStart());
  button.type = "button";
  button.title = "토큰 사용량 상세";
  button.setAttribute("aria-expanded", String(!box.hidden));
  button.onclick = event => {
    event.preventDefault();
    event.stopPropagation();
    box.hidden = !box.hidden;
    button.setAttribute("aria-expanded", String(!box.hidden));
  };
  summary.replaceChildren(document.createTextNode(head + " "), button);
  const info = tokenDetails(turn);
  const totals = tokenTotals(turn);
  const columns = info ? [info.main, info.auxiliary] : [];
  const table = node("table");
  function row(values, tag = "td") {
    const tr = node("tr");
    tr.append(...values.map(v => node(tag, "", v)));
    table.append(tr);
  }
  const valid = n => Number.isSafeInteger(n) && n >= 0;
  const fresh = part => valid(part?.cached_input_tokens) && part.cached_input_tokens <= part.input_tokens
    ? part.input_tokens - part.cached_input_tokens : null;
  if (info) {
    row(["구분","주호출","보조호출"],"th");
    for (const [label,field] of [["호출 횟수","model_calls"],["일반 입력",null],["캐시 입력","cached_input_tokens"],
      ["출력","output_tokens"],["추론","reasoning_output_tokens"]]) {
      row([label,...columns.map((part,i) => i && !info.has_auxiliary ? "—" : tokenCount(field ? part?.[field] : fresh(part)))]);
    }
  }
  const cache = info?.total?.cached_input_tokens;
  const rate = valid(cache) && totals.input_tokens ? (100*cache/totals.input_tokens).toFixed(1)+"%" : "미집계";
  box.replaceChildren(node("strong","","토큰 사용량"),node("div","","모델  " + (info?.models?.join(", ") || selected?.model || "미집계")),table,
    node("div","","전체 입력 " + tokenCount(totals.input_tokens) + " · 캐시 적중률 " + rate),
    node("div","","전체 출력 " + tokenCount(totals.output_tokens) + " · 총 토큰 " + tokenCount(totals.input_tokens + totals.output_tokens)),
    node("small","","캐시는 입력에, 추론은 출력에 포함됩니다."));
}

function showWorkResult(text, turn) {
  showWorkHistory(text, turn.work_history || turn.service_forward?.work_history);
  const plan = turn.plan;
  const service = turn.service_forward || turn.marui_forward;
  const batch = turn.service_batch;
  if (forwardPending(turn) || forwardPending(service) || forwardPending(batch) ||
      (plan && !["done", "summary_failed", "cancelled"].includes(plan.phase))) return;
  const reports = turn.reports || service?.reports || [];
  const end = Date.parse(responseTime(turn) || turn.completed_at);
  const seconds = Math.round((end - Date.parse(turn.created_at || service?.created_at)) / 1000);
  const tokens = tokenSummary(turn);
  if (!plan && !service && !batch && !reports.length && !tokens && turn.status === "completed" && !(seconds >= 10) && !turn.notices?.includes("service_document_failed") && !turn.message?.clarification) return;
  const entries = plan?.deliveries || batch?.parts || (service ? [service] : []);
  const statuses = plan?.step_statuses || entries.map(item => item.status);
  const stopped = plan?.changes?.some(change => change.action === "stop");
  const questioned = plan?.changes?.some(change => change.action === "ask");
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
  const outcome = cancelled ? "취소" : stopped ? "진행 중단" : questioned ? "확인 대기" :
    failed ? failure : waiting ? "확인 대기" : "완료";
  const count = statuses.length > 1 ? " " + statuses.length + "건 중 " +
    statuses.filter(s => s === "completed").length + "건 완료" : "";
  const duration = seconds > 0 ? " (" + seconds + "초)" : "";
  const head = (cancelled || questioned ? "• " : failed || stopped ? "⚠ " : waiting ? "• " : "✓ ") + subject +
    (count && outcome === "완료" ? count : count + " · " + outcome) + duration;
  const label = head + tokens;
  const article = text.parentElement;
  const summary = article.querySelector(".service-deliveries summary") ||
    article.querySelector(".work-result") || node("div");
  if (!summary.parentElement) text.before(summary);
  summary.classList.add("work-result");
  summary.classList.toggle("work-failed", Boolean(failed && !cancelled));
  bindTokenDetails(article, text, summary, head, tokens, turn);
  summary.title = label;
  if (plan?.changes?.length) {
    let history = article.querySelector(".plan-changes");
    if (!history) {
      history = node("details", "plan-changes");
      text.before(history);
    }
    history.replaceChildren(node("summary", "", "계획 검토 기록 · " + plan.changes.length),
      ...plan.changes.map(change => node("div", "", changeText(change))));
  }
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
  intentTimeline.bind(userEl, textEl.parentElement, {turn_id:state.turnId,status:state.status,
    intent_parent:state.input?.intent_parent,intent_chip:state.intentChip},state.input);
  const created = state.createdAt || userEl?.dataset.turnCreated;
  if (created) textEl.parentElement.dataset.turnCreated = created;
  placeJobCards();
  const indicator = createProgress(textEl, state.startTime);
  const { progress, detail } = indicator;
  state.indicator = indicator;
  if (state.report) indicator.update([state.report]);
  showWorkHistory(textEl, state.history);
  if (state.liveJobs) indicator.jobs(state.liveJobs, state.sessionId);
  if (!state.hideProgress) indicator.show(state.updateStatus || state.progressLabel);
  detail.textContent = state.backendMessage;
  detail.hidden = !state.backendMessage;
  const approvals = node("div", "turn-approvals");
  textEl.after(approvals);
  state.progressEl = progress;
  state.approvalsEl = approvals;
  if(state.path && state.startTime<Date.now()-1000)void watchToolMedia(state.path,approvals);
  state.approvalCards.clear();
  for (const [id, approval] of state.approvals) {
    const card = approvalCard(state.path, approval);
    state.approvalCards.set(id, card);
    intentTimeline.reveal(approvals);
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

  let approvalSequence = 0;
  function addApproval(approval) {
    if (state.approvals.has(approval.id)) return;
    state.approvals.set(approval.id, approval);
    if (isViewing() && state.approvalsEl) {
      const card = approvalCard(path, approval);
      state.approvalCards.set(approval.id, card);
      intentTimeline.reveal(state.approvalsEl);
      state.approvalsEl.append(card);
    }
  }
  function removeApproval(id) {
    state.approvals.delete(id);
    state.approvalCards.get(id)?.remove();
    state.approvalCards.delete(id);
  }
  function updateApprovalLabel() {
    state.progressLabel = [...state.approvals.values()].some(item => item.scope === "time_extension")
      ? "작업 시간 연장 대기 중…" : [...state.approvals.values()].some(item => item.vault_review)
      ? "비밀값 재승인 대기 중…" : state.approvals.size ? "권한 승인 대기 중…" : state.waiting;
    if (isViewing()) state.indicator.show(state.progressLabel);
  }
  function historyUpdate(snapshot) {
    if (!snapshot || state.history?.revision >= snapshot.revision) return;
    state.history = snapshot;
    if (isViewing()) showWorkHistory(state.textEl, snapshot);
  }
  function syncApprovals(snapshot) {
    historyUpdate(snapshot.work_history);
    if (!Array.isArray(snapshot.approvals) || !Number.isInteger(snapshot.approval_sequence)
        || snapshot.approval_sequence < approvalSequence) return;
    // Ignore delayed approval events only. Message deltas must still use the stream cursor.
    approvalSequence = snapshot.approval_sequence;
    const pending = new Set(snapshot.approvals.map(item => item.id));
    for (const id of state.approvals.keys()) if (!pending.has(id)) removeApproval(id);
    for (const approval of snapshot.approvals) addApproval(approval);
    updateApprovalLabel();
  }

  try {
    let cursor = "";
    let result;
    let eventError;
    while (!result || forwardPending(result)) {
      let arrived = false;
      try {
        const headers = { Accept: "text/event-stream" };
        if (cursor) headers["Last-Event-ID"] = cursor;
        let detached = false;
        const onFrame = (id, event, payload) => {
          if (detached) return true;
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
          if (event === "work.history") {
            historyUpdate(payload);
            return false;
          }
          if (event === "work.jobs") {
            const before = state.liveJobs || [];
            state.liveJobs = payload.jobs;
            if (isViewing()) {
              state.indicator.jobs(state.liveJobs, sessionId);
              const prompt = jobs => jobs.filter(j => j.question_pending || j.background).map(j => j.job_id).join(",");
              if (prompt(before) !== prompt(state.liveJobs) ||
                  state.liveJobs.some(j => !j.background && jobCards.has(j.job_id))) void refreshToolJobs();
            }
            return false;
          }
          if (event === "turn.report") {
            state.report = { ...payload.report, active: true, updated_at: Date.parse(payload.timestamp) / 1000 };
            if (isViewing()) state.indicator.update([state.report]);
          }
          if (event === "turn.progress") {
            state.waiting = payload.stage === "preview" && payload.secure_input
              ? progressStages.securePreview : progressStages[payload.stage] || "처리 중";
            if (["preview", "attachment"].includes(payload.stage)) {
              clearTimeout(state.renderTimer);
              state.renderTimer = undefined;
              state.raw = "";
              if (isViewing()) renderMessage(state.textEl, "");
            }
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
          if (event === "turn.intent") {
            state.intentChip = payload.intent_chip;
            if (isViewing()) intentTimeline.bind(state.userEl, state.textEl.parentElement,
              {...payload,status:"running"},state.input);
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
          if (["settings.instructions_updated", "settings.memory_updated", "settings.memory_deleted", "markdown.updated"].includes(event)
              && state.updateStatus) {
            state.updateStatus = "";
            if (isViewing()) state.indicator.show(state.progressLabel);
          }
          if (event === "tool.library_notice" && isViewing() && state.approvalsEl) {
            state.approvalsEl.append(node("p","muted",payload.message));
          }
          if (event === "approval.requested" || event === "approval.resolved") {
            const sequence = Number(id || payload.sequence);
            if (sequence > approvalSequence) {
              approvalSequence = sequence;
              if (event === "approval.requested") addApproval(payload.approval);
              else removeApproval(payload.approval_id);
              updateApprovalLabel();
            }
          }
          if (event === "message.delta") {
            if (!preparingCard(state.waiting) && state.waiting !== progressStages.writing) {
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
        };
        const events = request(path + "/events?work=true", { headers }).then(stream => readEvents(stream, onFrame));
        result = await withResumeStatus(path, isViewing, events, syncApprovals);
        detached = true;
      } catch (error) {
        eventError = error;
        if (isViewing() && !state.approvals.size) state.indicator.show("연결을 다시 확인하는 중…");
        result = null;
      }
      if (!result) result = await readChatStatus(path, isViewing);
      if (isViewing() && forwardPending(result) && !state.approvals.size) state.indicator.show(state.progressLabel);
      if (forwardPending(result)) syncApprovals(result);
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
      intentTimeline.remove(state.turnId);
      state.userEl?.remove();
      state.textEl?.parentElement?.remove();
    } else if (result.human_only) {
      state.textEl?.parentElement?.remove();
      state.indicator?.hide?.();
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
        intentTimeline.bind(state.userEl,state.textEl.parentElement,result,input);
        contextMarker(state.userEl, result.context_event);
        showTurnOutcome(state.textEl, result, input, state.userEl);
        presentFinalAnswer(state.textEl, result);
      }
    }
    if (isViewing() && result.plan && result.plan.phase !== "done") {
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
    if (error.status === 401) top.location.reload();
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

// Keep one receipt per unsent draft when a network error leaves delivery uncertain.
const uncertainDrafts = new Map();
async function sendMessage(message, { keepOpen = false, clarificationTurn = null, topicParent = null } = {}) {
  if (sending) return;
  const files = clarificationTurn || topicParent ? [] : attachments;
  const planMode = !topicParent && planEnabled();
  if (!topicParent && !clarificationTurn && useMaruiExecution()) {
    if (isCurrentBusy()) return;
    if (files.length) throw new Error("마루이에서 실행하려면 첨부를 지우고 텍스트로 요청하세요.");
    await sendToMarui(message);
    return;
  }
  checkChatDraft(files);
  if (files.some((file) => file.kind === "image" || file.kind === "video") && !allowsImages()) {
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
        syncSessionHistory();
        renderDetails();
      }
      remember(targetSession);
    } else {
      if (!targetSession.instant && !isServiceChannel() && ["closed", "expired"].includes(targetSession.status)) {
        const resumed = await api(sessionPath(targetSession.session_id) + "/resume", "POST");
        targetSession = { ...targetSession, ...resumed };
        if (token === viewToken && selected?.session_id === targetSession.session_id) {
          selected = targetSession;
          renderDetails();
        }
        remember(targetSession);
      }
      if (targetSession.backend === "antigravity" && model && !activeTurnsFor(targetSession.session_id).length) {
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
    }
    if (token === viewToken) setModelControls();
    const silentMode = Boolean(targetSession?.shared) && silentEnabled() && !clarificationTurn;
    const payload = { message, async: true, plan_mode: silentMode ? false : planMode };
    if (silentMode) payload.silent = true;
    if (clarificationTurn) payload.reply_to_clarification = clarificationTurn;
    intentTimeline.prepare(payload,targetSession,topicParent);
    if (autoTitle) payload.auto_title = true;
    if (files.length) payload.attachments = files;
    const slot = targetSession.session_id+":"+(topicParent||"new");
    const previous = payload.show_intent && uncertainDrafts.get(slot);
    const same = previous && previous.message===message && previous.planMode===planMode &&
      previous.files.length===files.length && files.every((file,i)=>file===previous.files[i]);
    const receipt = same ? previous.receipt : newRequestId();
    if (same && previous.autoTitle) payload.auto_title=true;
    let turn;
    try {
      turn = await api(sessionPath(targetSession.session_id) + "/chat", "POST", chatPayload(payload),
        { "Idempotency-Key": receipt });
      uncertainDrafts.delete(slot);
    } catch (error) {
      if (!payload.show_intent || error.status===401) throw error;
      const unknown = !error.status || error.status>=500;
      if (unknown) uncertainDrafts.set(slot,{message,planMode,files:files.slice(),receipt,autoTitle:payload.auto_title});
      if (token===viewToken) {
        const label = unknown ? "전송 결과 확인 필요" : "전송 실패";
        showFeedback(label+" · 초안 유지 · "+describe(error),true);
      }
      return false;
    }
    if (autoTitle) void watchTitle(targetSession.session_id);
    if (!clarificationTurn && !topicParent && token === viewToken) {
      if (intentTimeline.enabled(targetSession)) {
        keepOpen=false;
        intentTimeline.closeSheet();
      }
      el("prompt").value = "";
      if (!keepOpen) el("prompt").blur();
      refreshPromptPlaceholder();
      attachments = [];
      drawAttachments();
    }
    const sentFiles = turn.input?.attachments?.length ? turn.input.attachments : files;
    if (turn.human_only) {
      if (token === viewToken && selected?.session_id === targetSession.session_id) {
        const userEl = appendMessage("user", message, sentFiles, turn.created_at).parentElement;
        if (turn.turn_id) userEl.dataset.turnId = turn.turn_id;
        scrollToEnd();
        if (!keepOpen && !clarificationTurn && !topicParent && !intentTimeline.enabled(selected)) setPromptCollapsed(true);
      }
      recordSessionMessage(targetSession.session_id, turn.created_at);
      sending = false;
      return;
    }
    let userEl = null;
    let textEl = null;
    const isFollowupQueued = activeTurnsFor(targetSession.session_id).some((item) => !item.superseded);
    if (token === viewToken && selected?.session_id === targetSession.session_id) {
      if (!isFollowupQueued) {
        userEl = appendMessage("user", message, sentFiles, turn.created_at).parentElement;
        textEl = appendMessage("assistant", "");
        if (!topicParent) scrollToEnd();
        else followLatest = false;
      }
      if (!keepOpen && !clarificationTurn && !topicParent && !intentTimeline.enabled(selected)) setPromptCollapsed(true);
    }
    sending = false;
    void startBackgroundTurn(targetSession.session_id, turn.turn_id, turn.status,
      { content: message, attachments: files, intent_parent:payload.intent_parent }, { userEl, textEl, createdAt: turn.created_at });
    return true;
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
    if (intentTimeline.enabled(selected)) intentTimeline.closeSheet();
    else setPromptCollapsed(true);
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
    return { ...forward, reply: turn.message?.content, token_totals: turn.token_totals, token_details: turn.token_details, usage: turn.usage };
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
      intentTimeline.reveal(approvals);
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
  // Instant history inserts its DocumentFragment after renderHistoryPage returns.
  if (!response.isConnected) await Promise.resolve();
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
      showWorkHistory(response, turn.work_history);
      const plan = turn.plan;
      if (["executing", "summarizing"].includes(plan?.phase)) indicator.follow(path, turn.reports);
      response.hidden = ["planning", "executing", "summarizing"].includes(plan?.phase);
      const done = plan?.step_statuses?.filter(s => !["running", "queued"].includes(s)).length || 0;
      indicator.heading.textContent = plan?.total_steps ? "실행 중 (" + done + "/" + plan.total_steps + ")" : "실행 중";
      if (!plan || ["done", "summary_failed", "cancelled"].includes(plan.phase)) {
        showWorkResult(response, turn);
        showClarification(response, turn);
        const article = response.parentElement;
        showExpiredReviews(article, turn);
        article.querySelector(".message-downloads")?.remove();
        appendDownloads(article, turn.message?.attachments);
        if (responseTime(turn)) {
          recordSessionMessage(sid, responseTime(turn));
          renderSessions();
        }
        setMessageTime(response, responseTime(turn));
        presentFinalAnswer(response, turn);
        break;
      }
      updateServiceApprovalCards(plan.approvals, cards, approvals);
      const extending = plan.approvals?.some(group => group.approvals?.some(item => item.scope === "time_extension"));
      if (cards.size) indicator.heading.textContent = (extending ? "시간 연장 대기 중" : "승인 대기 중") + " (" + cards.size + ")";
      const latest = plan.changes?.at(-1);
      indicator.show(plan.phase === "approval" ? "" : extending ? "작업을 10분 더 진행할지 선택해 주세요." : cards.size ? "승인 대기 · 요청 후 5분 안에 결정해 주세요." :
        plan.reviewing ? "실행 결과 검토 중" :
        latest && plan.phase === "executing" ? changeText(latest) :
        plan.phase === "summarizing" ? "결과 정리 중" : plan.phase === "planning" ? "계획 중" :
        deliveryProgress(plan.deliveries, plan.active_titles?.slice(0, 2).join("\n") || "계획 실행 중"));
      if (plan.phase === "approval" && revision !== plan.revision) {
        controls.replaceChildren();
        revision = plan.revision;
        for (const [action, label] of [["approve", "계획대로 실행"], ["revise", "계획 수정"], ["cancel", "취소"]]) {
          if (plan.amendment && action === "revise") continue;
          const btn = node("button", "approval-action", plan.amendment && action === "approve" ? "변경 승인" : label);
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
        indicator.show(cards.size ? "승인 대기 중" : deliveryProgress(pending, "서비스 결과 취합 중"));
      }
      turn = await readChatStatus(path, visible, { delay: statusCheckInterval, shouldPoll: visible });
      if (turn && visible()) {
        showTurnDeliveries(response, turn);
        showWorkResult(response, turn);
        if (!forwardPending(turn.service_batch)) showExpiredReviews(response.parentElement, turn);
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
        presentFinalAnswer(response, turn);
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
      showWorkHistory(response, result.work_history);
      showServiceDeliveries(response, [result]);
      updateServiceApprovalCards([result], cards, approvals);
      indicator.show(cards.size ? "승인 대기 중" : serviceStage(result));
      result = await readChatStatus(path, visible, { delay: statusCheckInterval, shouldPoll: visible });
    }
  } finally {
    response.hidden = false;
    indicator.remove();
    approvals.remove();
  }
  if (result && visible()) {
    showServiceDeliveries(response, [result]);
    showExpiredReviews(response.parentElement, result);
    showWorkResult(response, {service_forward: result, created_at: route.created_at});
    renderMessage(response, result.reply || serviceLabel(result) + "에서 응답을 받지 못했습니다.");
    appendDownloads(response.parentElement, result.attachments);
    recordSessionMessage(sid, result.completed_at);
    renderSessions();
    setMessageTime(response, result.completed_at);
    presentFinalAnswer(response, result);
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
    showWorkResult(response, {marui_forward: result, token_totals: result.token_totals, token_details: result.token_details, usage: result.usage});
    renderMessage(response, result.reply || "마루이에서 응답을 받지 못했습니다.");
    recordSessionMessage(sid, result.completed_at);
    renderSessions();
    setMessageTime(response, result.completed_at);
    presentFinalAnswer(response, result);
  }
}

function drawAttachments() {
  showAttachmentUsage();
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

const mib = 1024 * 1024;
let attachmentLimit = 500;
const limitSlider = el("attachment-limit");
let limitSaving = false;
let limitRevision = 0;

function attachmentBytes(files) {
  return files.reduce((sum, file) => sum + (file.size ?? file.binary?.size ?? file.source_size ?? 0), 0);
}
function showAttachmentUsage() {
  const usage = el("attachment-usage");
  usage.hidden = !attachments.length;
  const bytes = attachmentBytes(attachments);
  const over = bytes > attachmentLimit * mib;
  const size = bytes && bytes < mib / 100 ? "0.01 MB 미만" : (bytes / mib).toFixed(2) + " MB";
  usage.textContent = attachments.length + "개 · " + size + " / " + attachmentLimit + " MB" + (over ? " · 용량 초과" : "");
  usage.classList.toggle("error", over);
}
function checkChatDraft(files) {
  if (attachmentBytes(files) > attachmentLimit * mib)
    throw new Error("첨부 총용량은 메시지당 " + attachmentLimit + " MB까지입니다. 설정 → 일반 옵션에서 변경할 수 있습니다.");
  return files;
}
function renderAttachmentLimit() {
  el("attachment-limit-value").value = limitSlider.value + " MB";
  limitSlider.setAttribute("aria-valuetext", limitSlider.value + " MB");
}
function applyAttachmentLimit(data) {
  const value = data.attachment_limit_mib;
  if (!Number.isInteger(value) || value < 1 || value > 500) return;
  attachmentLimit = value;
  limitSlider.value = value;
  renderAttachmentLimit();
  showAttachmentUsage();
}
async function refreshAttachmentLimit() {
  if (limitSaving) return;
  const revision = ++limitRevision;
  try {
    const data = await api("/v1/settings/general");
    if (revision === limitRevision && !limitSlider.matches(":active")) {
      applyAttachmentLimit(data);
      notice("attachment-limit-status");
    }
  } catch {
    if (revision === limitRevision) notice("attachment-limit-status", "한도를 불러오지 못했습니다. 일반 옵션을 다시 열어 주세요.", true);
  }
}
limitSlider.addEventListener("input", renderAttachmentLimit);
limitSlider.addEventListener("change", async () => {
  ++limitRevision;
  limitSaving = limitSlider.disabled = true;
  try {
    const data = await api("/v1/settings/general/attachment-limit", "PUT", {attachment_limit_mib: Number(limitSlider.value)});
    if (data.attachment_limit_mib !== Number(limitSlider.value)) throw new Error();
    applyAttachmentLimit(data);
    notice("attachment-limit-status", "저장했습니다.");
    try { localStorage.setItem("marui-attachment-refresh", String(Date.now())); } catch {}
  } catch {
    applyAttachmentLimit({attachment_limit_mib: attachmentLimit});
    notice("attachment-limit-status", "저장하지 못했습니다. 다시 조절해 주세요.", true);
  } finally {
    limitSaving = limitSlider.disabled = false;
  }
});
window.addEventListener("storage", event => {
  if (event.key === "marui-attachment-refresh" && selected) void refreshAttachmentLimit();
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && (selected || attachments.length)) void refreshAttachmentLimit();
});

function chatPayload(payload) {
  if (!payload.attachments?.length) return payload;
  const parts = [];
  // Keep JPEGs and large batches of inline data out of the JSON header.
  const streamSmall = attachmentBytes(payload.attachments) > mib;
  const attachments = payload.attachments.map(({binary, size, ...meta}) => {
    if (meta.frames) {
      meta.frame_sizes = meta.frames.map(frame => {
        const bytes = Uint8Array.from(atob(frame), c => c.charCodeAt(0));
        parts.push(bytes);
        return bytes.length;
      });
      delete meta.frames;
    } else {
      if (!binary && streamSmall) {
        binary = meta.data ? new Blob([Uint8Array.from(atob(meta.data), c => c.charCodeAt(0))]) : new Blob([meta.text]);
        delete meta.text;
        delete meta.data;
      }
      if (binary) {
        parts.push(binary);
        meta.binary_size = binary.size;
      }
    }
    return meta;
  });
  const body = {...payload, attachments, keep_original:true};
  return parts.length ? new Blob([JSON.stringify(body)+"\n", ...parts], {type:"application/vnd.marui.chat"}) : body;
}

function chatFileData(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",", 2)[1]);
    reader.onerror = reader.onabort = () => reject(new Error(errors.chat_file_invalid));
    reader.readAsDataURL(file);
  });
}

async function prepareAttachment(file, type) {
  const prepared = await readAttachment(file, type);
  const frameBytes = (prepared.frames || []).reduce((n, frame) =>
    n + frame.length / 4 * 3 - (frame.endsWith("==") ? 2 : frame.endsWith("=") ? 1 : 0), 0);
  prepared.size = Math.max(file.size, frameBytes);
  return prepared;
}

async function readAttachment(file, type) {
  const name = Array.from(file.name.replace(/[\x00-\x1f\x7f]/g, "_")).slice(0, 180).join("") || "첨부";
  if (type === "text") {
    const original = {kind:"file", name, binary:file};
    if (!file.size || file.size > 50 * mib) return original;
    const kind = /\.zip$/i.test(name) ? "zip"
      : /\.(7z|rar|tar\.gz)$/i.test(name) ? "archive"
      : /\.(pdf|docx?|hwpx?|xlsx?|pptx?)$/i.test(name) ? "document"
      : /\.(mp3|wav|m4a)$/i.test(name) ? "audio" : null;
    if (kind) {
      if (file.size > 128*1024) return {kind, name, binary:file};
      return { kind, name, data: await chatFileData(file) };
    }
    if (!/\.(txt|md|csv|tsv|json|log|ya?ml|xml|py|js|html|css|java|kt)$/i.test(name)) {
      return original;
    }
    if (file.size > 128*1024) return {kind:"text",name,binary:file};
    let text;
    try {
      text = new TextDecoder("utf-8", { fatal:true, ignoreBOM:true }).decode(await file.arrayBuffer());
    } catch {
      return original;
    }
    if (!text.trim() || text.includes("\0")) return original;
    if (text.length > 32000 || text.startsWith("\uFEFF")) return {kind:"text", name, binary:file};
    return { kind: "text", name, text };
  }

  const video = file.type.startsWith("video/") || (!file.type && /\.(mp4|mov|m4v|webm)$/i.test(name));
  const image = file.type.startsWith("image/") || (!file.type && /\.(jpe?g|png|webp|heic|heif|avif|gif)$/i.test(name));
  if (!video && !image) {
    throw new Error("사진 또는 동영상을 선택하세요.");
  }
  const media = document.createElement(video ? "video" : "img");
  const href = URL.createObjectURL(file);
  try {
    if (!video) {
      await whenMediaLoads(media, "load", () => { media.src = href; });
      return { kind: "image", name, source_size:file.size, frames: [jpegFrame(media, media.naturalWidth, media.naturalHeight)] };
    }
    media.muted = true;
    media.playsInline = true;
    media.preload = "auto";
    await whenMediaLoads(media, "loadeddata", () => { media.src = href; });
    if (!Number.isFinite(media.duration) || media.duration <= 0) {
      throw new Error("영상을 읽을 수 없습니다. 원본은 모든 파일에서 첨부하세요.");
    }
    const frames = [];
    for (const position of [0.1, 0.35, 0.65, 0.9]) {
      const timestamp = media.duration * position;
      if (Math.abs(media.currentTime - timestamp) > 0.001) {
        await whenMediaLoads(media, "seeked", () => { media.currentTime = timestamp; });
      }
      frames.push(jpegFrame(media, media.videoWidth, media.videoHeight));
    }
    return { kind: "video", name, source_size:file.size, frames };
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
        const draft = attachments;
        const token = viewToken;
        await refreshAttachmentLimit();
        if (token !== viewToken || draft !== attachments) return;
        checkChatDraft(attachments.concat(files));
        const prepared = [];
        for (const file of files) prepared.push(await prepareAttachment(file, type));
        if (token !== viewToken || draft !== attachments || sending) return;
        attachments = checkChatDraft(attachments.concat(prepared));
        if (intentTimeline.enabled(selected)) intentTimeline.openSheet(true);
        else setPromptCollapsed(false);
        drawAttachments();
        if (prepared.some(file => file.kind === "file")) showFeedback("원본 파일을 첨부했습니다. 형식이나 크기에 따라 내용을 자동으로 읽지 못할 수 있습니다.");
        if (prepared.some((file) => file.kind === "audio")) showFeedback("오디오는 길이·형식 등 파일 정보만 확인합니다. 음성은 전사하지 않습니다.");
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

const logoutButtons = [el("logout"), el("settings-logout")].filter(Boolean);
async function logout() {
  if (logoutButtons.some(button => button.disabled)) return;
  for (const button of logoutButtons) button.disabled = true;
  try {
    clearImageMemCache();
    await api("/v1/browser/logout", "POST");
    top.location.reload();
  } catch (error) {
    if (error.status === 401) top.location.reload();
    else showFeedback(describe(error), true);
  } finally {
    for (const button of logoutButtons) button.disabled = false;
  }
}
for (const button of logoutButtons) button.addEventListener("click", logout);
el("more-sessions").addEventListener("click", () => run(() => loadSessions(nextOffset)));
el("model").addEventListener("change", () => {
  setReasons();
  updateControls();
});
el("reasoning").addEventListener("change", updateControls);
el("marui-execution-enabled").addEventListener("change", updateControls);
// Commands belong to this pane. Never enqueue them or send draft attachments.
let usageAllowed = false;
const commandList = el("chat-commands");
const chatCommands = [
  { name: "/status", label: "세션 정보", open: openDetails },
  { name: "/usage", label: "모델 사용량", open: bindUsageDialog(), allowed: () => usageAllowed },
];
let suggestions = [];
let commandIndex = 0;

function matchingCommands() {
  const query = el("prompt").value.trim().toLowerCase();
  return query.startsWith("/") ? chatCommands.filter(item => item.name.startsWith(query)) : [];
}

function hideCommands() {
  suggestions = [];
  commandList.hidden = true;
  el("prompt").removeAttribute("aria-activedescendant");
}

function highlightCommand(index) {
  commandIndex = (index + suggestions.length) % suggestions.length;
  const current = commandList.children[commandIndex];
  for (const option of commandList.children) {
    option.setAttribute("aria-selected", String(option === current));
  }
  el("prompt").setAttribute("aria-activedescendant", current.id);
  current.scrollIntoView({ block: "nearest" });
}

function suggestCommands() {
  const prompt = el("prompt");
  const matches = matchingCommands().filter(item => !item.allowed || item.allowed());
  if (!matches.length || document.activeElement !== prompt || prompt.readOnly || isPromptCollapsed()) {
    hideCommands();
    return;
  }
  suggestions = matches;
  commandList.replaceChildren();
  for (const item of matches) {
    const option = node("button", "dropdown-item");
    option.type = "button";
    option.tabIndex = -1;
    option.id = "command-" + item.name.slice(1);
    option.value = item.name;
    option.setAttribute("role", "option");
    option.append(node("strong", "", item.name), node("span", "", item.label));
    option.addEventListener("click", () => runCommand(item));
    commandList.append(option);
  }
  commandList.hidden = false;
  highlightCommand(0);
}

function runCommand(item) {
  const prompt = el("prompt");
  if (prompt.disabled || prompt.readOnly || !matchingCommands().includes(item)) return;
  if (item.allowed && !item.allowed()) {
    showFeedback("현재 키로 모델 사용량을 조회할 수 없습니다.", true);
    return;
  }
  prompt.value = "";
  hideCommands();
  updateControls();
  item.open();
}

function submitComposer({ keepOpen = false } = {}) {
  if (el("send").disabled || el("send").hidden) return;
  const message = el("prompt").value.trim();
  const command = suggestions[commandIndex] || matchingCommands()[0];
  if (command) {
    runCommand(command);
    return;
  }
  if (isServiceChannel() || el("composer").classList.contains("commands-only")) return;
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
  suggestCommands();
  requestAnimationFrame(syncVisualViewport);
  setTimeout(syncVisualViewport, 240);
});
// Keep focus on the textarea through pointer selection, including touch keyboards.
commandList.addEventListener("pointerdown", event => event.preventDefault());
el("send").addEventListener("pointerdown", event => {
  if (suggestions.length) event.preventDefault();
});
el("prompt").addEventListener("blur", hideCommands);
el("prompt").addEventListener("keydown", (event) => {
  if (event.shiftKey || event.altKey || event.ctrlKey || event.metaKey
      || event.isComposing || event.keyCode === 229 || event.defaultPrevented) return;
  if (suggestions.length && ["ArrowUp", "ArrowDown", "Escape", "Tab"].includes(event.key)) {
    event.preventDefault();
    if (event.key === "Escape") {
      event.stopPropagation();
      hideCommands();
    } else if (event.key === "Tab") {
      event.target.value = suggestions[commandIndex].name;
      hideCommands();
      updateControls();
    } else {
      highlightCommand(commandIndex + (event.key === "ArrowDown" ? 1 : -1));
    }
    return;
  }
  if (event.key !== "Enter") return;
  event.preventDefault();
  if (!event.repeat) submitComposer({ keepOpen: true });
});
el("prompt").addEventListener("input", event => {
  updateControls();
  if (event.isComposing) hideCommands();
  else suggestCommands();
});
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
  const target = editingSession;
  const id = target.session_id;
  el("rename-dialog").close();
  void run(async () => {
    const session = await api(sessionsAPI + "/" + encodeURIComponent(id), "PATCH", { name });
    if (selected?.session_id === id) {
      selected = { ...selected, ...session };
      renderDetails();
    }
    if (target._sharedFriend || selected?.shared_chat) {
      await window.friendsUI?.refresh();
    } else {
      remember(session);
    }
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
    if (selected?.session_id === id) newSession({ keepSidebar: true });
    else renderSessions();
    showFeedback(result.antigravity_history_deleted === false
      ? "Gateway 대화를 삭제했습니다. Antigravity 원본 삭제는 확인되지 않았습니다."
      : "대화를 삭제했습니다.");
  });
});
(() => {
  const url = "/v1/improvements";
  const list = el("improvement-list"), page = el("improvements"), editor = el("improvement-editor");
  const status = el("improvement-status"), more = el("improvement-more"), reload = el("improvement-reload");
  const field = el("improvement-input"), result = el("improvement-result");
  const save = el("improvement-save"), cancel = el("improvement-cancel");
  let generation = 0, cursor = null, submission;

  async function load(before = null) {
    const ticket = ++generation;
    reload.disabled = more.disabled = true;
    status.textContent = "불러오는 중…";
    try {
      const data = await api(before ? url + "?before=" + before : url);
      if (ticket !== generation || !page.open) return;
      if (!before) {
        list.replaceChildren();
        el("improvement-scroll").scrollTop = 0;
      }
      for (const item of data.items) {
        const row = node("li");
        const meta = "#" + item.id + "  ·  " + messageTime.format(item.created_at * 1000);
        row.append(node("p", "", item.content), node("small", "", meta));
        list.append(row);
      }
      cursor = data.next_before;
      more.hidden = !cursor;
      status.textContent = list.childElementCount ? "" : "아직 등록된 개선 요구사항이 없습니다.";
    } catch (error) {
      if (ticket === generation) status.textContent = describe(error) + " · 다시 불러오세요.";
    } finally {
      if (ticket === generation) reload.disabled = more.disabled = false;
    }
  }

  function openImprovements() {
    if (el("app").hidden || el("app").inert) return;
    closePicker();
    if (el("chat-settings").open) el("chat-settings").close();
    page.showModal();
    pushModalHistory(page.id);
    void load();
  }
  el("show-improvements").onclick = openImprovements;
  el("improvement-back").onclick = () => page.close();
  page.onclose = () => {
    generation++;
    list.replaceChildren();
    more.hidden = true;
    popModalHistoryFor([page.id]);
  };
  reload.onclick = () => load();
  more.onclick = () => load(cursor);
  el("improvement-new").onclick = () => {
    submission = null;
    field.value = "";
    updateCount();
    editor.showModal();
    pushModalHistory(editor.id);
  };
  field.oninput = updateCount;
  function updateCount() {
    result.textContent = "";
    el("improvement-count").textContent = field.value.length + " / 1,000";
  }
  cancel.onclick = () => editor.close();
  editor.oncancel = event => { if (save.disabled) event.preventDefault(); };
  editor.onclose = () => popModalHistoryFor([editor.id]);
  el("improvement-form").onsubmit = async event => {
    event.preventDefault();
    if (save.disabled) return;
    const content = field.value.trim();
    if (!content) {
      result.textContent = "개선할 점을 입력하세요.";
      field.focus();
      return;
    }
    if (submission?.content !== content) submission = {content, request_id: newRequestId()};
    save.disabled = cancel.disabled = field.readOnly = true;
    result.textContent = "등록 중…";
    try {
      const saved = await api(url, "POST", submission);
      if (!saved.id) throw new Error("등록 결과를 확인하지 못했습니다.");
      editor.close();
      void load();
    } catch (error) {
      result.textContent = describe(error);
    } finally {
      save.disabled = cancel.disabled = field.readOnly = false;
    }
  };

  // Long-pressing the cat mascot opens Improvements (DESIGN_GUIDE.md §3.1).
  let longPressTimer = null;
  let suppressBrandClick = false;
  const brandBtn = el("brand-home");
  const clearLongPress = () => {
    if (longPressTimer) { clearTimeout(longPressTimer); longPressTimer = null; }
  };
  brandBtn.addEventListener("pointerdown", event => {
    if (event.button && event.button !== 0) return;
    clearLongPress();
    longPressTimer = setTimeout(() => {
      longPressTimer = null;
      suppressBrandClick = true;
      openImprovements();
    }, 550);
  });
  brandBtn.addEventListener("pointerup", clearLongPress);
  brandBtn.addEventListener("pointerleave", clearLongPress);
  brandBtn.addEventListener("pointercancel", clearLongPress);
  brandBtn.addEventListener("click", event => {
    if (suppressBrandClick) {
      suppressBrandClick = false;
      event.stopImmediatePropagation();
      event.preventDefault();
    }
  }, true);
})();

// Topbar cat icon click is intentionally a no-op (use drawer "+ 새 대화 시작" for new chat).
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
    const list = node("div","schedule-list");
    for (const item of items) window.scheduleUI.card(list,item);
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
function bindUsageDialog() {
  const dialog = el("usage-dialog"), mode = el("usage-mode"), results = el("usage-results");
  const refresh = el("usage-refresh"), stamp = el("usage-time");
  let generation = 0, data = null;
  const resetTime = new Intl.DateTimeFormat("ko-KR", {
    month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  function renderUsage() {
    if (!data) return;
    const used = mode.getAttribute("aria-checked") === "true";
    results.replaceChildren();
    if (!data.length) results.append(node("p", "muted", "연결된 백엔드가 없습니다."));
    for (const provider of data) {
      const section = node("section", "usage-provider");
      section.append(node("h3", "", names[provider.provider] || provider.provider));
      if (!provider.rows.length) section.append(node("p", "muted", provider.provider === "claude"
        ? "Claude가 응답에 한도 정보를 제공하면 표시됩니다." : "현재 한도를 조회할 수 없습니다."));
      let group;
      for (const row of provider.rows) {
        if (group !== row.group) {
          group = row.group;
          section.append(node("h4", "", group));
        }
        const value = Math.round((used ? 100 - row.remaining : row.remaining) * 10) / 10;
        const line = node("div", "usage-label");
        line.append(node("span", "", row.window));
        if (row.reset) line.append(node("small", "", resetTime.format(row.reset * 1000) + " 초기화"));
        line.append(node("strong", "", value + "%"));
        const bar = node("progress");
        bar.max = 100;
        bar.value = value;
        bar.setAttribute("aria-label", [provider.provider, group, row.window, used ? "사용량" : "잔여량"].join(" "));
        section.append(line, bar);
      }
      results.append(section);
    }
  }
  async function loadUsage() {
    const requestId = ++generation;
    refresh.disabled = true;
    stamp.textContent = "";
    data = null;
    results.replaceChildren(node("p", "muted", "한도를 조회하고 있습니다…"));
    try {
      const response = await api("/v1/backend-usage");
      if (generation !== requestId || !dialog.open) return;
      data = response.data;
      renderUsage();
      const times = data.filter(item => item.rows.length).map(item => item.checked_at);
      if (times.length) stamp.textContent = new Date(Math.min(...times) * 1000)
        .toLocaleTimeString("ko-KR", {hourCycle: "h23"}) + " 기준";
    } catch {
      if (generation === requestId) results.textContent = "한도 조회에 실패했습니다. 다시 시도해 주세요.";
    } finally {
      if (generation === requestId) refresh.disabled = false;
    }
  }
  mode.addEventListener("click", () => {
    mode.setAttribute("aria-checked", String(mode.getAttribute("aria-checked") !== "true"));
    renderUsage();
  });
  refresh.addEventListener("click", loadUsage);
  el("usage-close").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => {
    generation++;
    data = null;
    results.replaceChildren();
    if (!closingFromPopstate) popModalHistoryFor(["usage-dialog"]);
  });
  return function openUsage() {
    if (dialog.open) return;
    mode.setAttribute("aria-checked", "false");
    dialog.showModal();
    pushModalHistory("usage-dialog");
    void loadUsage();
  };
}

function openDetails() {
  const dialog = el("details");
  if (dialog.open) return;
  dialog.showModal();
  pushModalHistory("details");
}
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
    void window.friendsUI?.refresh();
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
  claude_access_required: "Claude Code 권한 필요",
  service_paused: "일시중지됨",
  session_missing: "세션 재생성 필요",
};
let serviceEditorRecord = null;
let serviceEditorCatalog = { skills: [], mcp_bindings: [] };
let serviceEditorSkills = [];
let serviceEditorMcps = [];
let serviceDrafts = {};

const settingsTitles = {
  common: "일반 설정",
  general: "대화 세션",
  service: "서비스 세션",
  skill: "스킬 라이브러리",
  library: "스킬 라이브러리",
  vault: "Secret 및 Key",
  sdk: "Gateway SDK",
  "task-runner": "Task Runner",
  "tool-runner": "Tool Runner",
  display: "일반 옵션",
  theme: "테마",
  conversation: "채팅창",
  schedule: "예약 및 자동 메시지",
  notifications: "알림 설정",
  friends: "친구 관리",
  lab: "실험실",
};
const defaultSettingsPanel = "common";
let currentSettingsPanel = null;

let themeFilter = "all";

function updateThemeDescription() {
  const desc = el("theme-description");
  if (!desc || !window.chatTheme) return;
  const active = window.chatTheme.getTheme(window.chatTheme.current());
  const prefix = window.chatTheme.current() === "auto" ? "시스템 설정 · " : "";
  desc.textContent = active ? `${prefix}${active.name} — ${active.description}` : "";
}

function themeSwatch(themeId) {
  const swatch = node("span", "theme-swatch");
  window.chatTheme.paint(swatch, themeId);
  const side = node("span");
  const main = node("span");
  const subtle = node("i", "swatch-subtle");
  const primary = node("i", "swatch-primary");
  const secondary = node("i", "swatch-secondary");
  main.append(subtle, primary, secondary);
  swatch.append(side, main);
  return swatch;
}

function renderThemeOptions() {
  const container = el("theme-options");
  if (!container) return;
  const { presets, systemThemes, current } = window.chatTheme;
  container.replaceChildren();
  if (themeFilter === "all") {
    addOption({ id: "auto", name: "시스템 설정", split: Object.values(systemThemes) });
  }
  const lightCount = presets.filter((entry) => entry.mode === "light").length;
  const darkCount = presets.filter((entry) => entry.mode === "dark").length;
  const groups = themeFilter === "light"
    ? [["light", `라이트 (${lightCount})`]]
    : themeFilter === "dark"
      ? [["dark", `다크 (${darkCount})`]]
      : [["light", `라이트 (${lightCount})`], ["dark", `다크 (${darkCount})`]];
  for (const [group, title] of groups) {
    container.append(node("strong", "theme-group-title", title));
    for (const entry of presets) {
      if (entry.mode === group) addOption(entry);
    }
  }
  if (current() === "pure-white" && window.chatTheme.pureWhitePresets) {
    const accentBox = node("div", "pure-white-accent-box");
    accentBox.style.cssText = "grid-column:1/-1;padding:12px;border:1px solid var(--border);border-radius:14px;background:var(--bg-surface);margin-bottom:4px;";
    const header = node("div");
    header.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:8px;";
    const titleEl = node("strong", "", "퓨어 화이트 포인트 색");
    const activeHex = window.chatTheme.pureWhiteAccent();
    const hexPill = node("span", "", activeHex);
    hexPill.style.cssText = "font-size:12px;font-weight:700;padding:3px 9px;border-radius:999px;background:var(--primary-soft);color:var(--primary);";
    header.append(titleEl, hexPill);

    const swatchRow = node("div");
    swatchRow.style.cssText = "display:flex;flex-wrap:wrap;align-items:center;gap:8px;";
    for (const preset of window.chatTheme.pureWhitePresets) {
      const btn = node("button");
      btn.type = "button";
      btn.title = `${preset.name} (${preset.hex})`;
      btn.setAttribute("aria-label", `포인트 색 ${preset.name}`);
      const isSelected = preset.hex.toUpperCase() === activeHex.toUpperCase();
      btn.style.cssText = `width:28px;height:28px;border-radius:999px;background:${preset.hex};border:${isSelected ? "2px solid var(--text-main)" : "1px solid var(--border)"};cursor:pointer;padding:0;`;
      btn.addEventListener("click", () => window.chatTheme.setPureWhiteAccent(preset.hex));
      swatchRow.append(btn);
    }

    const customWrap = node("label");
    customWrap.style.cssText = "display:inline-flex;align-items:center;gap:6px;margin-left:auto;font-size:12px;font-weight:600;color:var(--text-muted);cursor:pointer;";
    const colorInput = document.createElement("input");
    colorInput.type = "color";
    colorInput.value = activeHex;
    colorInput.setAttribute("aria-label", "포인트 색 직접 선택");
    colorInput.style.cssText = "width:28px;height:28px;border:none;background:transparent;cursor:pointer;padding:0;";
    colorInput.addEventListener("input", () => window.chatTheme.setPureWhiteAccent(colorInput.value));
    customWrap.append(colorInput, document.createTextNode("직접 선택"));
    swatchRow.append(customWrap);

    accentBox.append(header, swatchRow);
    container.append(accentBox);
  }
  updateThemeDescription();

  function addOption(entry) {
    const button = node("button", "theme-option");
    button.type = "button";
    button.setAttribute("role", "radio");
    button.setAttribute("aria-checked", String(current() === entry.id));
    if (entry.description) button.title = entry.description;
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

for (const tab of document.querySelectorAll("#theme-filter-tabs [data-theme-filter]")) {
  tab.addEventListener("click", () => {
    themeFilter = tab.dataset.themeFilter || "all";
    for (const btn of document.querySelectorAll("#theme-filter-tabs [data-theme-filter]")) {
      const active = btn === tab;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    }
    renderThemeOptions();
  });
}

window.addEventListener("marui-theme-change", () => {
  renderThemeOptions();
});

function syncSettingsHeader() {
  const dialog = el("chat-settings");
  if (dialog.dataset.vaultView) return vaultSettings.layout();
  if (dialog.dataset.sdkView) return sdkBrowser.layout();
  if (dialog.dataset.scheduleView) return window.scheduleUI.syncHeader();
  if (dialog.dataset.runnerView) return window.runnerFiles.syncLayout();
  if (compactSettings.matches && dialog.dataset.view === "panel") {
    el("chat-settings-title").textContent = settingsTitles[currentSettingsPanel] || "설정";
  } else {
    el("chat-settings-title").textContent = "설정";
  }
}

function setSettingsView(panel) {
  if(currentSettingsPanel==="library"&&panel!=="library")resetToolLibrary();
  if (currentSettingsPanel === "sdk" && panel !== "sdk") sdkBrowser.reset();
  if (currentSettingsPanel === "vault" && panel !== "vault") vaultSettings.reset();
  if (currentSettingsPanel === "notifications" && panel !== "notifications") window.scheduleUI.reset();
  currentSettingsPanel = panel;
  const dialog = el("chat-settings");
  dialog.dataset.view = panel ? "panel" : "menu";
  dialog.classList.toggle("wide", ["skill", "library", "sdk", "vault"].includes(panel));
  for (const kind of Object.keys(settingsTitles)) {
    el(kind + "-settings-panel").hidden = kind !== panel;
    const button = el(kind + "-settings-nav");
    if (kind === panel) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  if(panel==="skill" || panel==="library"){
    const tabs=el("library-tabs");
    const container=el(panel==="skill"?"skill-settings-panel":"library-scroll");
    if(tabs.parentElement!==container)container.prepend(tabs);
    el("library-settings-nav").setAttribute("aria-current","page");
    if(panel==="skill"){
      tabs.hidden=false;
      for(const t of tabs.children)if(t.dataset.library!=="skills")t.removeAttribute("aria-current");
    }
  }
  if (panel) syncSettingsHeader();
  else el("chat-settings-title").textContent = "설정";
}

async function showChatSettingsPanel(panel) {
  if (currentSettingsPanel === "skill" && panel !== "skill" && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) {
    return;
  }
  const dialog = el("chat-settings");
  const enteringMobilePanel = compactSettings.matches && dialog.open && dialog.dataset.view === "menu";
  const runner = panel === "task-runner" || panel === "tool-runner";
  if (panel === "vault" && currentSettingsPanel === panel) return;
  if (enteringMobilePanel || panel === "schedule" || panel === "sdk" || panel === "vault" || runner) pushModalHistory("chat-settings-panel");
  setSettingsView(panel);
  if (panel === "sdk") return sdkBrowser.enter();
  if (panel === "vault") return vaultSettings.enter();
  if (panel === "library") {
    if(catalog)return;
    el("library-search").value = "";
    return loadToolLibrary();
  }
  if (runner) return window.runnerFiles.enter(panel);
  if (panel === "schedule") return window.scheduleUI.enter();
  if (panel === "notifications") return window.scheduleUI.notifications();
  if (panel === "friends") return window.friendsUI?.refresh();
  if (panel === "lab") return window.friendsUI?.loadLabSettings();
  if (panel === "common") {
    await loadCommonSettings();
    return;
  }
  if (panel === "display") return refreshAttachmentLimit();
  if (panel === "conversation") return;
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
    void loadWorkspaceTree(false);
    void loadMemoryWriteLanguage();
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

function populateServiceModels(currentModel, backend) {
  const select = el("service-editor-model");
  select.replaceChildren();
  if (models.some(m => m.backend === "codex") || backend === "codex") {
    select.add(new Option("기본 모델 (Codex)", "codex"));
  }
  for (const item of models.filter(m => ["codex", "claude"].includes(m.backend))) {
    select.add(new Option(names[item.backend] + " · " + (item.name || item.id),
      item.backend === "claude" ? "claude:" + item.id : item.id));
  }
  if (!currentModel) return;
  const value = backend === "claude" ? "claude:" + currentModel : currentModel;
  if (!Array.from(select.options).some(opt => opt.value === value)) select.add(new Option(value, value));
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
  populateServiceModels(entry?.model, entry?.backend);
  el("service-editor-model").disabled = connected;
  el("service-editor-model-label").textContent = connected ? "모델 (" + names[entry.backend] + ")" : "서비스 모델";
  el("service-editor-model-note").hidden = !connected;
  el("service-editor-runner-row").hidden = connected;
  el("service-editor-runner").checked = Boolean(entry?.ubuntu_runner);
  el("service-editor-skills-box").hidden = connected;
  el("service-editor-connectors-box").hidden = connected;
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
  el("service-memory-section").hidden = false;
  void loadWorkspaceTree(true);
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

let serviceEditorGeneration = 0;

async function openServiceEditor(sessionId = null) {
  const dialog = el("service-editor");
  if (dialog.open) return;
  dialog.showModal();
  pushModalHistory("service-editor");
  const save = el("save-service-editor");
  save.disabled = true;
  el("service-editor-form").hidden = true;
  el("service-memory-section").hidden = true;
  const generation = ++serviceEditorGeneration;
  serviceDrafts = {};
  serviceEditorRecord = null;
  notice("service-editor-status");
  notice("service-memory-status");
  try {
    const catalog = await refreshServiceCatalog();
    if (generation !== serviceEditorGeneration || !dialog.open) return;
    const entries = [...catalog.data, ...(catalog.connected_services || [])];
    const entry = sessionId === null ? null : entries.find((item) => item.session_id === sessionId);
    if (sessionId !== null && !entry) throw new Error("편집할 서비스 세션을 찾을 수 없습니다.");
    applyServiceRecordToEditor(entry);
    el("developer-preset").hidden = Boolean(entry) || entries.some(item => item.service_id === "terminal");
    save.disabled = false;

  } catch (error) {
    notice("service-editor-status", describe(error), true);
  } finally {
    el("service-editor-form").hidden = false;
  }
}

let modalHistoryStack = [];
let closingFromPopstate = false;

function pushModalHistory(tag) {
  modalHistoryStack.push(tag);
  panes.modalOwner = window;
  if (panes.secondary) panes.update();
  const depth = modalHistoryStack.length + (panes.secondary === window ? 1 : 0);
  top.history.pushState({ ...top.history.state, modal: tag, depth }, "");
}

function replaceSidebarOrPush(tag) {
  if (modalHistoryStack.at(-1) !== "sidebar") return pushModalHistory(tag);
  setSidebar(false, true);
  modalHistoryStack[modalHistoryStack.length - 1] = tag;
  top.history.replaceState({ ...top.history.state, modal: tag }, "");
}

function takeModalEntries(tags) {
  let count = 0;
  while (modalHistoryStack.length && tags.includes(modalHistoryStack.at(-1))) {
    modalHistoryStack.pop();
    count++;
  }
  return count;
}

function popModalHistoryFor(tags, extra = 0) {
  const count = takeModalEntries(tags) + extra;
  if (count > 0) {
    panes.skipping++;
    releaseModalOwner();
    top.history.go(-count);
  }
}

function releaseModalOwner() {
  if (modalHistoryStack.length && modalHistoryStack.at(-1) !== "split") return;
  panes.modalOwner = null;
  if (panes.secondary) queueMicrotask(panes.update);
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

function handleChatBack(state) {
  if (!modalHistoryStack.length) {
    if (state?.chatView && !state.modal) void run(() => restoreSessionHistory(state));
    return;
  }
  const modal = modalHistoryStack.pop();
  for(const id of ["library-source","library-menu"])if(el(id).open){
    if(!el(id+"-close").disabled)el(id).close();
    pushModalHistory(modal);
    return;
  }
  if(modal==="library-detail"&&catalog?.detail){closeToolDetail(true);return;}
  if (el("runner-menu").open) {
    el("runner-menu").close();
    pushModalHistory(modal);
    return;
  }
  if (modal === "split") {
    panes.close(panes.secondary, true);
    return;
  }
  releaseModalOwner();
  if (modal === "intent-input") { intentTimeline.back(); return; }
  if (modal === "improvements" || modal === "improvement-editor") {
    if (modal === "improvement-editor" && el("improvement-save").disabled) pushModalHistory(modal);
    else el(modal).close();
    return;
  }
  if (modal === "vault-dialog") {
    vaultSettings.dismiss(true);
    return;
  }
  if (modal === "image-viewer") {
    el("image-viewer").close();
    return;
  }
  if (modal === "card-preview") {
    activePreview?.restore(true);
    return;
  }
  if (modal === "calendar" || modal === "cal-editor" || modal === "cal-tool-editor") {
    window.calendarUI.back(modal);
    return;
  }
  if (modal === "sidebar") {
    setSidebar(false, true);
    el("show-sessions").focus();
    return;
  }
  for (const id of ["runner-decision","runner-manager"]) {
    if (el(id).open && !el("fullscreen-editor").open) {
      el(id).close();
      return;
    }
  }
  if (el("tool-restore").open) {
    if (libraryPending) pushModalHistory("tool-restore");
    else el("tool-restore").close();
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
  if (el("usage-dialog").open) {
    closingFromPopstate = true;
    el("usage-dialog").close();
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
    if (settingsDialog.dataset.vaultView) return vaultSettings.back(true);
    if (settingsDialog.dataset.sdkView) return sdkBrowser.back(true);
    if (settingsDialog.dataset.runnerView) return window.runnerFiles.back(true);
    if (settingsDialog.dataset.scheduleView) {
      window.scheduleUI.back(true);
      return;
    }
    if (compactSettings.matches && settingsDialog.dataset.view === "panel") {
      if (currentSettingsPanel === "skill" && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) {
        pushModalHistory("chat-settings-panel");
        return;
      }
      setSettingsView(null);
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
}

el("service-editor").addEventListener("close", () => {
  serviceEditorGeneration++;
  documentSelection.service++;
  if (!closingFromPopstate) popModalHistoryFor(["service-editor"]);
});

el("show-chat-settings").addEventListener("click", () => {
  const dialog = el("chat-settings");
  if (dialog.open) return;
  dialog.showModal();
  pushModalHistory("chat-settings");
  if (!compactSettings.matches) {
    void showChatSettingsPanel(defaultSettingsPanel);
    el(defaultSettingsPanel + "-settings-panel").scrollTop = 0;
  }
  dialog.querySelector(".settings-menu-scroll").scrollTop = 0;
  dialog.querySelector(".session-settings-layout").scrollTop = 0;
});
el("chat-settings-back").addEventListener("click", () => {
  if(catalog?.detail)return closeToolDetail();
  if (el("chat-settings").dataset.vaultView) return vaultSettings.back(false);
  if (el("chat-settings").dataset.sdkView) return sdkBrowser.back(false);
  if (el("chat-settings").dataset.runnerView) return window.runnerFiles.back(false);
  if (el("chat-settings").dataset.scheduleView) return window.scheduleUI.back(false);
  if (currentSettingsPanel === "skill" && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) return;
  setSettingsView(null);
  popModalHistoryFor(["chat-settings-panel"]);
});
compactSettings.addEventListener("change", () => {
  const dialog = el("chat-settings");
  if (!dialog.open) return;
  if (!compactSettings.matches && dialog.dataset.view === "menu") {
    void showChatSettingsPanel(defaultSettingsPanel);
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
  if(catalog?.detail){event.preventDefault();closeToolDetail();return;}
  if (currentSettingsPanel === "skill" && el("chat-settings").dataset.view === "panel"
      && window.chatSkillsPanel && !window.chatSkillsPanel.canLeave()) {
    event.preventDefault();
  }
});
el("chat-settings").addEventListener("close", () => {
  setSettingsView(null);
  resetToolLibrary();
  if (window.chatSkillsPanel) window.chatSkillsPanel.reset();
  if (!closingFromPopstate) popModalHistoryFor(["library-detail", "schedule-detail", "runner-detail", "sdk-detail", "vault-detail", "chat-settings-panel", "chat-settings"]);
});
el("common-settings-nav").addEventListener("click", () => void showChatSettingsPanel("common"));
el("general-settings-nav").addEventListener("click", () => void showChatSettingsPanel("general"));
el("display-settings-nav").addEventListener("click", () => void showChatSettingsPanel("display"));
el("theme-settings-nav").addEventListener("click", () => void showChatSettingsPanel("theme"));
el("conversation-settings-nav").addEventListener("click", () => void showChatSettingsPanel("conversation"));
el("friends-settings-nav")?.addEventListener("click", () => void showChatSettingsPanel("friends"));
el("lab-settings-nav")?.addEventListener("click", () => void showChatSettingsPanel("lab"));
el("open-friends-manage")?.addEventListener("click", () => {
  closeSidebar();
  const dlg = el("chat-settings");
  if (dlg && !dlg.open) {
    pushModalHistory("chat-settings");
    dlg.showModal();
  }
  void showChatSettingsPanel("friends");
});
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
function bindDropdown(select, signal, icon) {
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
    const value = select.selectedOptions[0]?.text || "선택";
    if (icon) {
      window.actionIcon(trigger, icon, accessibleName + " · " + value);
    } else {
      trigger.replaceChildren(node("span", "", value));
      if (!label && accessibleName) trigger.setAttribute("aria-label", accessibleName + ", " + value);
    }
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
  const dialog = select.closest("dialog") || document;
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
      || (dialog===document ? document.documentElement : dialog);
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
intentTimeline.init();
const dropdowns = new Map(Array.from(document.querySelectorAll("dialog select"), select => [select, bindDropdown(select)]));

const memoryLanguageSelect = el("memory-write-language");
const memoryLanguageStatus = "memory-write-language-status";
const memoryLanguageURL = "/v1/settings/general";
let savedMemoryLanguage = "";
let memoryLanguagePending = false;

function showMemoryWriteLanguage(language) {
  savedMemoryLanguage = ["english", "conversation"].includes(language) ? language : "";
  memoryLanguageSelect.value = savedMemoryLanguage;
  memoryLanguageSelect.disabled = !savedMemoryLanguage;
  dropdowns.get(memoryLanguageSelect)();
}

async function loadMemoryWriteLanguage() {
  if (memoryLanguagePending) return;
  memoryLanguagePending = true;
  showMemoryWriteLanguage("");
  notice(memoryLanguageStatus, "설정을 불러오는 중…");
  try {
    const data = await api(memoryLanguageURL);
    showMemoryWriteLanguage(data.memory_write_language);
    notice(memoryLanguageStatus, savedMemoryLanguage ? "" : "현재 서버에서 이 설정을 지원하지 않습니다.");
  } catch (error) {
    notice(memoryLanguageStatus, describe(error), true);
  } finally {
    memoryLanguagePending = false;
  }
}

memoryLanguageSelect.addEventListener("change", async () => {
  if (memoryLanguagePending || !savedMemoryLanguage) return;
  memoryLanguagePending = true;
  memoryLanguageSelect.disabled = true;
  dropdowns.get(memoryLanguageSelect)();
  notice(memoryLanguageStatus, "설정을 저장하는 중…");
  try {
    const data = await api(memoryLanguageURL + "/memory-language", "PUT", {
      memory_write_language: memoryLanguageSelect.value,
    });
    showMemoryWriteLanguage(data.memory_write_language);
    notice(memoryLanguageStatus, "저장했습니다.");
  } catch (error) {
    showMemoryWriteLanguage(savedMemoryLanguage);
    notice(memoryLanguageStatus, describe(error), true);
  } finally {
    memoryLanguagePending = false;
  }
});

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
  article = article.closest(".intent-group") || article;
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
  void refreshToolJobs();
  el("details").close();
  await openInstant();
});
el("open-general").onclick = () => {
  window.friendsUI?.leaveSharedView();
  newSession();
};
function renderInstantPills(select, hostId) {
  const host = el(hostId);
  if (!host) return;
  host.replaceChildren(...Array.from(select.options, (opt) => {
    const active = opt.value === select.value;
    const pill = node("button", "pill-tab" + (active ? " active" : ""), opt.text);
    pill.type = "button";
    pill.disabled = select.disabled;
    pill.setAttribute("role", "radio");
    pill.setAttribute("aria-checked", String(active));
    pill.addEventListener("click", () => {
      if (select.disabled || select.value === opt.value) return;
      select.value = opt.value;
      dropdowns.get(select)?.();
      renderInstantPills(select, hostId);
      void saveInstant("context");
    });
    return pill;
  }));
}
function renderInstantSettings() {
  if (!instantConfig) return;
  const config = instantConfig;
  minutes.value = config.context_minutes;
  limitSelect.value = config.context_limit;
  // Assigning select.value directly does not emit a change event.
  dropdowns.get(minutes)();
  dropdowns.get(limitSelect)();
  renderInstantPills(minutes, "instant-minutes-pills");
  renderInstantPills(limitSelect, "instant-limit-pills");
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

// Display preferences belong to this browser/WebView, independent of the active session.
{
  const key = "marui-chat-card-width";
  const slider = el("chat-card-width");
  const error = el("chat-card-width-error");
  function apply(value) {
    const percent = Number(value);
    slider.value = Number.isInteger(percent) && percent >= +slider.min && percent <= +slider.max
      ? String(percent) : slider.defaultValue;
    const label = slider.value + "%";
    el("chat-card-width-value").value = label;
    slider.setAttribute("aria-valuetext", label);
    document.documentElement.style.setProperty("--chat-card-width", label);
  }
  let saved;
  try { saved = localStorage.getItem(key); } catch { /* Use the default. */ }
  apply(saved);
  slider.addEventListener("input", () => {
    apply(slider.value);
    try {
      localStorage.setItem(key, slider.value);
      error.hidden = true;
    } catch { error.hidden = false; }
  });
  window.addEventListener("storage", event => {
    if (event.key === key || event.key === null) apply(event.newValue);
  });
}

{
  const slider = el("font-size");
  const error = el("font-size-error");
  const cardKey = "marui-chat-card-font";
  const cardSlider = el("chat-card-font");
  const reset = el("chat-card-font-reset");
  const cardError = el("chat-card-font-error");
  const root = document.documentElement;
  function applyCardFont(value) {
    const px = Number(value);
    const custom = Number.isInteger(px) && px >= +cardSlider.min && px <= +cardSlider.max;
    if (custom) root.style.setProperty("--chat-card-font", px + "px");
    else root.style.removeProperty("--chat-card-font");
    cardSlider.value = custom ? String(px) : String(parseInt(root.style.fontSize, 10) || 16);
    const label = cardSlider.value + " px";
    el("chat-card-font-value").value = label;
    cardSlider.setAttribute("aria-valuetext", custom ? label : label + " (화면 글자 크기)");
    reset.disabled = !custom;
    reset.textContent = custom ? "화면 글자 크기 따르기" : "화면 글자 크기 사용 중";
    syncCardThemes();
  }
  function saveCardFont(value) {
    applyCardFont(value);
    try {
      if (value === null) localStorage.removeItem(cardKey);
      else localStorage.setItem(cardKey, value);
      cardError.hidden = true;
    } catch { cardError.hidden = false; }
  }
  cardSlider.addEventListener("input", () => saveCardFont(cardSlider.value));
  reset.addEventListener("click", () => saveCardFont(null));
  function showSize() {
    const label = slider.value + " px";
    el("font-value").value = label;
    slider.setAttribute("aria-valuetext", label);
    const preview = el("font-size-preview");
    if (preview) preview.style.fontSize = slider.value + "px";
  }
  function applyFontSize() {
    const size = Number(slider.value);
    showSize();
    document.documentElement.style.fontSize = size + "px";
    document.documentElement.style.setProperty("--reading-height", String(1.65 - (size - 16) * .012));
    if (!root.style.getPropertyValue("--chat-card-font")) applyCardFont(null);
    syncVisualViewport();
  }
  try { slider.value = Number(localStorage.getItem("marui-font")) || slider.defaultValue; } catch {}
  applyFontSize();
  let savedCardFont;
  try { savedCardFont = localStorage.getItem(cardKey); } catch {}
  if (savedCardFont) applyCardFont(savedCardFont);
  slider.addEventListener("input", showSize);
  window.addEventListener("storage", event => {
    if (event.key === cardKey || event.key === null) applyCardFont(event.newValue);
    if (event.key !== "marui-font" && event.key !== null) return;
    slider.value = Number(event.newValue) || slider.defaultValue;
    applyFontSize();
  });
  slider.addEventListener("change", () => {
    applyFontSize();
    try {
      localStorage.setItem("marui-font", slider.value);
      error.hidden = true;
    } catch { error.hidden = false; }
  });
}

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
  if (!el("app").hidden && !el("app").inert && !activeTurnFor()) {
    void loadSessions().catch(() => undefined);
  }
});
renderPwaInstallSection();
const documentSelection = {general: 0, service: 0};
let documentView = null;

function setDocumentEditing(editing) {
  const {file} = documentView;
  el("fullscreen-editor-text").hidden = !editing;
  el("fullscreen-editor-text").value = file.content;
  el("general-memory-preview").hidden = editing;
  const preview = el("general-memory-preview");
  if (documentView.plainText) preview.replaceChildren(node("pre", "", file.content));
  else renderMarkdownPreview(preview, file.content, "작성된 내용이 없습니다.");
  el("edit-general-memory").hidden = editing;
  el("fullscreen-editor-cancel").textContent = editing ? "취소" : "닫기";
  el("fullscreen-editor-done").hidden = !editing;
  if (editing) el("fullscreen-editor-text").focus();
}
el("edit-general-memory").addEventListener("click", () => setDocumentEditing(true));

el("workspace-permissions").addEventListener("click", async (event) => {
  const path = "/v1/settings/workspace-permissions";
  const trigger = event.currentTarget;
  try {
    const file = await api(path);
    showFullscreenEditor({
      title: "도구 승인과 외부 기억 권한", text: file.content, mono: true, trigger,
      onSave: content => api(path, "PUT", {content, expected_revision: file.revision}),
    });
    el("fullscreen-editor-text").placeholder = "일반 도구의 조건부 승인은 marui-approval, 외부 조회 결과 저장은 marui-memory 코드 블록으로 작성하세요. 비워 두면 조건부 실행은 매번 묻고 외부 도구 결과는 기억하지 않습니다.";
  } catch (error) {
    notice("general-memory-status", describe(error), true);
  }
});

async function saveWorkspaceDocument(path, content, expected_revision) {
  const encoder = new TextEncoder();
  const body = {content, expected_revision};
  if (encoder.encode(JSON.stringify(body)).length < 120000) return api(path, "PUT", body);
  const bytes = encoder.encode(content);
  const sha256 = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
    n => n.toString(16).padStart(2, "0")).join("");
  const upload = crypto.randomUUID();
  for (let offset = 0; offset < bytes.length; offset += 48000) {
    const part = bytes.subarray(offset, offset + 48000);
    const chunk = btoa(String.fromCharCode(...part));
    const result = await api(path.replace("/documents/", "/uploads/"), "PUT",
      {upload, expected_revision, sha256, offset, chunk, final: offset + part.length === bytes.length});
    if (result.revision) return result;
  }
  throw new Error("문서 저장 결과를 확인할 수 없습니다.");
}

async function loadWorkspaceTree(service) {
  const kind = service ? "service" : "general";
  const status = kind + "-memory-status";
  const tree = el(service ? "service-memory-tree" : "general-memory-topics");
  const entry = service ? serviceEditorRecord : null;
  const draft = service && !entry;
  const base = service
    ? sessionsAPI + "/" + encodeURIComponent(entry?.session_id || "") + "/service-workspace"
    : "/v1/settings/memory";
  const active = seq => seq === documentSelection[kind] && (service
    ? el("service-editor").open && entry === serviceEditorRecord
    : el("chat-settings").open && currentSettingsPanel === "general");
  const template = async () => (await api(managedServicesAPI + "/workspace-template?" +
    new URLSearchParams({service_id: el("service-editor-id").value.trim()}))).documents;

  async function select(filePath, button) {
    const seq = ++documentSelection[kind];
    const path = base + "/documents/" + filePath.split("/").map(encodeURIComponent).join("/");
    notice(status, "파일을 불러오는 중…");
    try {
      const file = draft ? {name: filePath, content: serviceDrafts[filePath] ??
        (await template())[filePath].replace("{{name}}", () => el("service-editor-name").value.trim() || "새 서비스")}
        : await api(path);
      if (!active(seq)) return;
      notice(status);
      documentView = {file, draft};
      showFullscreenEditor({
        title: filePath, text: file.content, mono: true, trigger: button,
        onSave: async content => {
          if (!active(seq)) throw new Error("문서를 다시 열어 주세요.");
          if (draft) {
            serviceDrafts[filePath] = content;
            documentView.file.content = content;
            return;
          }
          const saved = await saveWorkspaceDocument(path, content, documentView.file.revision);
          if (!active(seq)) return;
          documentView.file = saved;
          if (entry && filePath === "AGENTS.md" && saved.service_revision === entry.revision + Number(saved.changed)) {
            entry.revision = saved.service_revision;
            entry.instructions = saved.content;
          }
        },
      });
      setDocumentEditing(false);
    } catch (error) {
      if (active(seq)) notice(status, describe(error), true);
    }
  }
  const seq = ++documentSelection[kind];
  if (!service) {
    const help = el("general-memory-heading").querySelector("[data-setting-help]");
    help.dataset.originalHelp ??= help.dataset.settingHelp;
    help.dataset.settingHelp = "목록에서 문서를 선택해 내용을 보고 편집할 수 있습니다.";
  }
  tree.replaceChildren();
  notice(status, "문서 목록을 불러오는 중…");
  try {
    const info = draft ? {paths: [...Object.keys(await template()), "memory/"]} : await api(base + "/documents");
    if (!active(seq)) return;
    const paths = info.paths;
    if (!service) {
      const help = el("general-memory-heading").querySelector("[data-setting-help]");
      help.dataset.settingHelp = info.memory_layout === "knowledge" ? help.dataset.topicHelp : help.dataset.originalHelp;
    }
    renderMemoryTree(tree, paths, null, (filePath, button) => void select(filePath, button));
    notice(status, draft ? "편집한 초안은 서비스 생성 시 저장됩니다." : "");
  } catch (error) {
    if (active(seq)) notice(status, describe(error), true);
  }
}

el("service-settings-nav").addEventListener("click", () => void showChatSettingsPanel("service"));
const managementNames = {
  tool_search: "현재 대화에서 사용할 수 있는 도구를 찾습니다.",
  tool_describe: "입력과 출력 형식, 버전, 실행 조건을 확인합니다.",
  tool_call: "필요할 때 불러오는 도구를 지정한 버전으로 실행합니다.",
  tool_develop: "도구 검색·개발·검증·수정·실행, 설치 제안 조회·제출과 Gateway 기능 요청을 처리합니다.",
};
const libraryNames = {
  tool_search: "도구 검색", tool_describe: "도구 상세 조회", tool_call: "도구 호출", tool_develop: "도구 개발 및 설치",
  tool_secure_input: "비밀값 입력 및 전달", general_fact_lookup: "서비스 정보 조회",
  markdown_document: "Markdown 문서 관리", ubuntu_runner_shell: "Ubuntu 셸",
  report_progress: "작업 진행 상황", marui_terminal: "터미널 명령 실행",
};
let libraryGeneration = 0;
let libraryListeners = null;
let librarySettings = null;
let libraryPending = false;

function resetToolLibrary() {
  if(catalog?.detail&&el("chat-settings").open)popModalHistoryFor(["library-detail"]);
  catalog=null;
  el("library-back").hidden=el("library-batch").hidden=el("library-select").hidden=true;
  for(const id of ["library-tabs","library-searchbar","library-state","diagnosis-status","diagnose-all"])el(id).hidden=false;
  for(const id of ["library-options","library-shares"])el(id).open=false;
  for(const id of ["library-filters","library-sessions","library-review","library-installs","library-defaults","library-shares","library-count"])el(id).replaceChildren();
  el("library-heading").textContent="실행 도구";
  if (el("tool-restore").open) el("tool-restore").close();
  libraryGeneration++;
  libraryListeners?.abort();
  librarySettings = null;
  libraryPending = false;
  el("library-refresh").disabled = false;
  el("library-body").hidden = true;
  el("library-search").value = "";
  el("library-tree").replaceChildren();
  el("library-batch").replaceChildren();
  el("library-optimization").open=false;
  el("library-optimization").replaceChildren();
  el("library-warnings").replaceChildren();
  el("library-state").textContent = "";
}

function libraryHistory(container, tool, generation) {
  const details = node("details", "library-history");
  const list = node("div");
  const status = node("p", "muted");
  status.setAttribute("role", "status");
  const more = node("button", "button quiet", "이전 기록 더 보기");
  more.type = "button";
  more.hidden = true;
  details.append(node("summary", "", "버전 이력"), list, status, more);
  container.append(details);
  let page, pending = false;
  async function read(before) {
    if (pending) return;
    pending = true;
    more.disabled = true;
    status.textContent = "이력을 확인하고 있습니다…";
    try {
      const query = new URLSearchParams({tool_id: tool.id});
      if (before) query.set("before", before);
      const data = await api("/v1/tool-library/history?" + query);
      if (generation !== libraryGeneration) return;
      if (data.current !== tool.version || (page && data.state !== page.state)) {
        list.replaceChildren();
        more.hidden = true;
        status.textContent = errors.tool_library_changed;
        return;
      }
      page = data;
      const reasons = {ai_build:"AI 개발",repair:"검증 후 수정",rollback:"자동 복구",edit: "스킬 저장", baseline: "최초 확인", restore: "직접 복원"};
      const blocked = {current: "현재 버전", shared_source: "다른 도구가 사용하는 파일이 달라 복원할 수 없습니다.",
        contract_changed: "입력 형식, 권한 또는 파일 구성이 달라 복원할 수 없습니다.",
        snapshot_invalid: "보관 파일을 확인할 수 없습니다."};
      for (const row of data.items) {
        const line = node("div", "library-version");
        const text = node("div");
        text.append(node("strong", "", row.version.slice(0, 12)),
          node("small", "muted", reasons[row.reason] + " · " + new Date(row.changed_at).toLocaleString("ko-KR")));
        if (row.recent) text.append(node("small", "muted", row.verified?"최근 정상 보관본 · 실행 검증 완료":"최근 보관본 · 기본 검사 통과"));
        if (row.changed_files.length) text.append(node("small", "", "현재와 다른 파일 · " + row.changed_files.join(", ")));
        line.append(text);
        if (row.blocked) text.append(node("small", "muted", blocked[row.blocked]));
        else {
          const button = window.actionIcon(node("button"), "reload", row.version.slice(0, 12) + " 버전으로 복원");
          button.type = "button";
          button.addEventListener("click", () => confirmToolRestore(tool, data, row, generation));
          line.append(button);
        }
        list.append(line);
      }
      status.textContent = "복원 시 Python 문법과 도구 선언을 검사합니다. 실행 검증은 진행하지 않습니다.";
      more.hidden = !data.before;
    } catch (error) {
      status.textContent = describe(error);
    } finally {
      pending = false;
      more.disabled = false;
    }
  }
  details.addEventListener("toggle", () => { if (details.open && !page) void read(); });
  more.addEventListener("click", () => void read(page.before));
}

function confirmToolRestore(tool, data, row, generation) {
  const dialog = el("tool-restore");
  if (generation !== libraryGeneration || dialog.open || libraryPending) return;
  const apply = el("tool-restore-apply");
  const cancel = el("tool-restore-cancel");
  const message = el("tool-restore-status");
  message.textContent = "";
  el("tool-restore-preview").replaceChildren(
    node("strong", "", tool.source + " · " + tool.name),
    node("p", "", data.current.slice(0, 12) + " → " + row.version.slice(0, 12)),
    node("p", "", "변경 파일 · " + row.changed_files.join(", ")),
    node("p", "", "연결된 서비스 · " + (data.services.join(", ") || "없음")),
    node("p", "muted", "스킬 지침과 다른 도구는 유지됩니다. 현재 버전은 이력에 남으며, 복원할 때 도구를 실행하지 않습니다."));
  apply.disabled = cancel.disabled = false;
  apply.onclick = async () => {
    if (generation !== libraryGeneration || libraryPending || !dialog.open) return;
    libraryPending = true;
    apply.disabled = cancel.disabled = true;
    message.textContent = "복원 중…";
    try {
      await api("/v1/tool-library/restore", "POST", {tool_id: tool.id, version: row.version, state: data.state});
      if (generation !== libraryGeneration) return;
      libraryPending = false;
      dialog.close();
      await loadToolLibrary();
      if (!el("library-body").hidden && el("chat-settings").open) {
        el("library-state").textContent = tool.name + " 복원 완료 · " + el("library-state").textContent;
        const restored=catalog?.rows.get(tool.id);
        if(restored)openToolDetail(restored,"기록");
      }
    } catch (error) {
      if (generation !== libraryGeneration) return;
      message.textContent = describe(error) + " 목록을 새로고침해 현재 버전을 확인하세요.";
      libraryPending = false;
      cancel.disabled = false;
    }
  };
  dialog.showModal();
  pushModalHistory("tool-restore");
}
el("tool-restore-cancel").addEventListener("click", () => el("tool-restore").close());
el("tool-restore").addEventListener("cancel", event => { if (libraryPending) event.preventDefault(); });
el("tool-restore").addEventListener("close", () => {
  el("tool-restore-apply").onclick = null;
  el("tool-restore-preview").replaceChildren();
  el("tool-restore-status").textContent = "";
  popModalHistoryFor(["tool-restore"]);
});

const libraryModesText = {inherit:"키 기본값 사용",always:"항상 로드",on_demand:"필요시 사용",disabled:"비활성화"};
function libraryRule(tool) {
  return {key:"always",general:"inherit",instant:"inherit",services:{},links:[],protected:false,timeout:300,
    ...librarySettings.rules?.[tool.id]};
}
function settingChoice(host,id,title,options,value,signal=libraryListeners.signal) {
  const field = node("div");
  const select = node("select");
  select.id = id;
  const label = node("label","",title);
  label.htmlFor = id;
  for (const [key,text] of Object.entries(options)) select.add(new Option(text,key));
  select.value = value;
  field.append(label,select);
  host.append(field);
  const sync = bindDropdown(select,signal);
  return {select,sync};
}
function optionCheck(host,text,checked) {
  const label = node("label","library-option");
  const input = node("input");
  input.type = "checkbox";
  input.checked = checked;
  label.append(input,document.createTextNode(text));
  host.append(label);
  return input;
}
async function saveLibraryRules(edits,status,generation,enabled,options={}) {
  if (libraryPending || generation !== libraryGeneration) return false;
  libraryPending = true;
  status.textContent = "저장 중…";
  el("library-refresh").disabled = true;
  const fields = [...el("library-settings-panel").querySelectorAll("select,input,button")].filter(f=>!f.disabled);
  for (const field of fields) field.disabled = true;
  try {
    const {revision} = librarySettings;
    const result = await api("/v1/tool-library/rules","PUT",{revision,edits,...options});
    if (generation !== libraryGeneration) return false;
    librarySettings = result;
    updateLibrarySummary();
    status.textContent = "저장했습니다. 다음 요청부터 목록에 반영됩니다.";
    return true;
  } catch (error) {
    status.textContent = error.status === 409 ? errors.tool_library_changed : describe(error);
    return false;
  } finally {
    if (generation === libraryGeneration) {
      libraryPending = false;
      el("library-refresh").disabled = false;
      for (const field of fields) field.disabled = false;
      catalog?.syncBatch();
    }
  }
}
function executionSettings(group,tool,prefix,generation,status) {
  const current=tool.execution;
  const inherited="최초 확인 설정 · "+executionLabels[current.inherited];
  const options={inherit:inherited,...executionLabels};
  if(current.review) options.review="변경됨 · 재승인 필요";
  const field=settingChoice(group,prefix+"execution","도구 실행 승인",options,current.review?"review":current.selected);
  const note=node("small","muted");
  group.append(note);
  const refresh=()=>{
    const state=tool.execution;
    note.textContent="현재 "+executionLabels[state.mode]+" · 일반·Instant · "+tool.version.slice(0,8)+
      (state.direct?" · 외부·LAN 직접 통신 가능, 목적지 제한과 개별 전송 확인 없음":tool.local_file?" · 실행 중 외부·LAN 통신 차단":tool.operations.length?" · 외부 작업은 별도 승인":"")+
      (state.mode==="conditional"?" · 권한 설정의 isolated_tool 규칙이 없으면 확인합니다.":"");
  };
  refresh();
  field.select.onchange=async()=>{
    if (generation!==libraryGeneration) return;
    const {stamp,revision,activation,default:base}=tool.execution;
    const mode=field.select.value;
    if(mode==="review") return;
    group.inert=true;
    try {
      const value=await api("/v1/tool-library/approval","PUT",{tool_id:tool.id,stamp,revision,activation,default:base,mode});
      if(generation!==libraryGeneration) return;
      tool.execution=value;
      updateLibrarySummary();
      refresh();
      status.textContent="이 도구의 실행 승인 설정을 저장했습니다.";
      if(current.review) await loadToolLibrary();
    } catch(e) {
      status.textContent=describe(e)+" 새로고침 후 확인하세요.";
      field.select.value=tool.execution.review?"review":tool.execution.selected;
      field.sync();
    } finally { group.inert=false; }
  };
}

function libraryModes(container,generation,tool,services,index,history,runPanel,status) {
  const script = tool.kind === "script";
  const prefix = "library-tool-"+index+"-";
  const auto=librarySettings.automatic?.[tool.id]||[];
  if(auto.length) container.append(node("p","muted","자동으로 항상 로드 · "+auto.map(channel=>
    ({general:"일반 대화",instant:"Instant"})[channel]||services.find(s=>s.registration_id===channel.slice(8))?.name||"서비스").join(", ")));
  const stats = tool.stats;
  for(const r of stats.recent||[]) {
    const channel=({general:"일반 대화",instant:"Instant"})[r.channel] ||
      services.find(s=>s.registration_id===r.channel.slice(8))?.name || "서비스";
    history.append(node("small","muted",channel+" · 최근 30일 중 "+r.days+"일 · 성공 요청 "+r.requests+"건"));
  }
  history.append(node("p","muted","정의 약 "+tool.tokens+" 토큰 · 호출 "+stats.calls+"회 · 성공 "+stats.successes+
    "회 · 평균 "+stats.average_ms+"ms"+(stats.last?" · 최근 "+new Date(stats.last).toLocaleString("ko-KR"):"")));
  const group = node("div","library-modes");
  const controls = node("div","library-checks");
  const scopes = [["key","키 기본값"]];
  if (tool.kind==="native" || (script && tool.general_allowed)) scopes.push(["general","일반 대화"],["instant","Instant"]);
  const linked = tool.kind!=="native" ? tool.bindings : ["ubuntu_runner_shell","report_progress"].includes(tool.name) ? services : [];
  for (const svc of linked) scopes.push(["service:"+svc.registration_id,svc.name]);
  const flags = [];
  const fields = [];
  const hint = node("p","muted");
  container.append(hint,group,controls);
  if (script && tool.execution) executionSettings(group,tool,prefix,generation,status);
  const value = (item,scope)=>scope.startsWith("service:") ? item.services[scope.slice(8)]||"inherit" : item[scope];
  for (const [scope,label] of scopes) {
    const options = {...libraryModesText};
    if (scope==="key") delete options.inherit;
    const {select,sync} = settingChoice(group,prefix+scope.replace(":","-"),label,options,value(libraryRule(tool),scope));
    fields.push({select,sync,scope});
    select.addEventListener("change",()=>{
      const next = libraryRule(tool);
      if (scope.startsWith("service:")) next.services = {...next.services,[scope.slice(8)]:select.value};
      else next[scope] = select.value;
      void save(next);
    });
  }
  const protect = optionCheck(controls,"자동 최적화에서 제외",false);
  protect.title="자동 복구와 세션 도구 수정도 제한합니다. 스킬 수정 승인은 별도입니다.";
  protect.onchange = ()=>save({...libraryRule(tool),protected:protect.checked});
  let limit, run;
  if (script) {
    const label = node("label","library-option","제한 시간(초)");
    limit = node("input");
    Object.assign(limit,{type:"number",min:"1",max:"1800",step:"1"});
    label.append(limit);
    controls.append(label);
    limit.onchange = ()=>{
      if (!limit.checkValidity() || !limit.value) {
        status.textContent="1~1800초 사이의 정수를 입력하세요.";
        return refresh();
      }
      void save({...libraryRule(tool),timeout:Number(limit.value)});
    };
    if (tool.general_allowed) {
      controls.append(node("small","muted","연결한 채널에서 이 도구를 사용할 수 있습니다. 로드 방식과 실행 승인은 별도 설정입니다."));
      for (const [scope,label] of [["general","일반 대화에 연결"],["instant","Instant에 연결"]]) {
        const input = optionCheck(controls,label,false);
        flags.push({input,scope});
        input.onchange = ()=>save({...libraryRule(tool),links:flags.filter(f=>f.input.checked).map(f=>f.scope)});
      }
      run = node("details","library-manual");
      const args = node("textarea");
      args.setAttribute("aria-label","실행 입력 JSON");
      args.value="{}";
      const submit = window.actionIcon(node("button"),"run","현재 대화에서 이 입력으로 실행");
      submit.type="button";
      run.append(node("summary","","현재 대화에서 실행"),node("small","muted","입력을 확인한 뒤 실행하면 현재 대화에 결과 카드가 표시됩니다."),args,submit);
      runPanel.append(run);
      let attempt,source;
      const sourceButton=node("button","settings-nav-item","Runner 파일을 입력값으로 선택");
      sourceButton.type="button";
      sourceButton.onclick=()=>{
        if (source) {
          source=null;attempt=null;
          sourceButton.textContent="Runner 파일을 입력값으로 선택";
        } else if (selected) {
          window.runnerFiles.open(selected.instant?"instant":"general",input=>{
            source=input;attempt=null;
            sourceButton.textContent=input.field+" ← "+input.item.path+" · 선택 해제";
          });
        }
      };
      run.insertBefore(sourceButton,submit);
      submit.onclick = async ()=>{
        if (!selected || submit.disabled) return;
        const sid=selected.session_id;
        let inputs;
        try {
          inputs=JSON.parse(args.value);
          if (!inputs || Array.isArray(inputs) || typeof inputs!=="object") throw Error();
        } catch { status.textContent="JSON 객체를 입력하세요."; return; }
        if (!attempt || attempt.value!==args.value || attempt.sid!==sid) attempt={value:args.value,sid,id:newRequestId()};
        submit.disabled = true;
        try {
          const receipt = await api(sessionPath(sid)+"/tool-jobs","POST",{tool_id:tool.id,version:tool.version,arguments:inputs,runner_input:source,request_id:attempt.id});
          attempt=null;
          if (generation===libraryGeneration && selected?.session_id===sid) {
            el("chat-settings").close();
            void refreshToolJobs(receipt.job_id);
          }
        } catch (error) { status.textContent=describe(error); }
        finally { submit.disabled=false; }
      };
    }
  }
  async function save(next) {
    await saveLibraryRules({[tool.id]:next},status,generation);
    if (generation===libraryGeneration) refresh();
  }
  function refresh() {
    const item = libraryRule(tool);
    for (const f of fields) {
      f.select.value = value(item,f.scope);
      f.sync();
    }
    protect.checked = item.protected;
    if (limit) limit.value = item.timeout;
    for (const f of flags) f.input.checked=item.links.includes(f.scope);
    const channel = selected?.instant?"instant":"general";
    if (run) run.hidden = !selected || selected.service_id || !item.links.includes(channel) ||
      (item[channel]==="inherit"?item.key:item[channel])==="disabled";
    hint.textContent = tool.kind==="mcp" ? "서비스에서 확인한 연결에만 적용합니다." : script ? (!tool.general_allowed?"연결된 서비스에서만 사용합니다.":"대화 연결, 로드 방식과 실행 승인은 각각 적용됩니다.")
      : "사용 가능한 채널에만 적용됩니다. 로드 설정은 접근 권한을 변경하지 않습니다.";
  }
  refresh();
  return refresh;
}

const optimizationPath="/v1/tool-library/optimization";
function optimizationCard(host,result,refresh) {
  const box=node("section","optimization-card");
  box.dataset.optimization=result.id;
  box.dataset.updated=result.updated;
  const statuses={queued:"대기 중",running:"진행 중",done:"완료",failed:"중단됨"};
  box.append(node("strong","",(result.weekly?"정기":"수동")+" 최적화 · "+statuses[result.state]),
    node("small","muted",new Date(result.created).toLocaleString("ko-KR",{timeZone:"Asia/Seoul"})+" (한국 시간)"));
  if(result.changes) {
    const count=result.changes.length;
    box.append(node("p","","자동 로드 변경 "+count+"건 · 정리 "+result.removed+"건 · 확보 공간 "+formatRunnerSize(result.freed)));
    if(result.diagnostics) {
      const d=result.diagnostics;
      box.append(node("p","muted",d.skipped==="diagnostic_busy"?"이미 검증 중입니다.":
        d.skipped?"검증을 시작하지 못했습니다.":d.total?"검증 요청 "+d.total+"건 · 스킬 라이브러리에서 결과를 확인하세요.":"검증 대상 없음"));
    }
    if(result.busy) box.append(node("p","muted","실행 중인 대화가 있어 이번 로드 조정은 건너뛰었습니다."));
    if(result.issues) box.append(node("p","muted","도구 연결 "+result.issues+"건을 확인하세요. 로드 변경과 정리는 보류했습니다."));
    if(result.no_access) box.append(node("p","muted","Runner 파일 관리 권한이 없어 저장공간 정리를 건너뛰었습니다."));
    if(result.low_space) box.append(node("p","danger-text","Gateway 여유 공간이 512 MiB 미만입니다. 스킬 최적화에서 정리할 항목을 확인하세요."));
    if(result.skipped) box.append(node("p","muted","사용 중이거나 상태가 바뀐 항목 "+result.skipped+"건을 보존했습니다."));
    const changes=result.changes.map(c=>c.name+" · "+({instant:"Instant",general:"일반 대화"}[c.channel]||"서비스")+" · "+
      (c.action==="promote"?"항상 로드로 변경":"자동 지정 해제"));
    for(const [title,items] of [["로드 변경",changes],["90일 미사용 · 보관 검토",result.archive],
                                 ["동일 버전 · 중복 검토",result.duplicates.map(x=>x.join(" / "))]]) {
      if(!items.length) continue;
      const details=node("details");
      details.append(node("summary","",title+" "+items.length+"건"));
      for(const item of items) details.append(node("p","",item));
      box.append(details);
    }
    box.append(node("small","muted","작업·예약 참조 "+result.references+"개 · 도구 소스는 유지합니다."));
  }
  if(result.state==="failed") {
    const status=node("p","danger-text",result.error);
    const id=newRequestId();
    const retry=cardButton("다시 시도",async()=>{
      retry.disabled=true;
      try {
        const next=await api(optimizationPath,"POST",{request_id:id,retry:result.id});
        if(refresh) refresh(next);
        else if(next.id===result.id) {box.remove();optimizationCard(host,next);}
        else status.textContent="다른 최적화가 진행 중입니다. 완료 후 다시 시도하세요.";
      } catch(e) {status.textContent=describe(e);}
      finally {retry.disabled=false;}
    });
    box.append(status,retry);
  }
  host.append(box);
}

function optimizationPanel(initial,generation) {
  const panel=el("library-optimization");
  panel.replaceChildren(node("summary","","스킬 최적화"));
  const controls=node("div","optimization-options"), status=node("p","muted");
  const result=node("div");
  const run=cardButton("지금 최적화",start);
  run.id="optimize-now";
  status.setAttribute("role","status");
  const info=node("small","muted");
  const labels={weekly:"매주 일요일 오전 4시 실행 (한국 시간)",load:"채널별 자동 로드 조정",
    diagnostics:"최적화 후 격리 검증 시작 (보호·사용 중인 도구 제외)",
    review:"미사용·중복 도구 검토",environments:"재생성 가능한 미사용 환경 정리",versions:"이전 도구 버전 정리",trash:"휴지통 7일 후 영구 삭제"};
  const checks={};
  let request, timer;
  const signal=libraryListeners.signal;
  const valid=()=>!signal.aborted && generation===libraryGeneration;
  signal.addEventListener("abort",()=>clearTimeout(timer),{once:true});
  for(const [key,title] of Object.entries(labels)) {
    const check=optionCheck(controls,title,initial.policy[key]);
    checks[key]=check;
    check.onchange=async()=>{
      if(key==="trash" && check.checked && !confirm("지금부터 휴지통에 넣는 항목은 7일이 지난 뒤 최적화 시 영구 삭제됩니다. 프로젝트와 보호 파일은 유지합니다. 사용할까요?")) {
        check.checked=false; return;
      }
      controls.inert=true;
      run.disabled=true;
      try {
        const policy=Object.fromEntries(Object.entries(checks).map(([k,input])=>[k,input.checked]));
        const saved=await api(optimizationPath,"PUT",policy);
        if(valid()) {render(saved); status.textContent="저장했습니다.";}
      } catch(e) {check.checked=!check.checked;status.textContent=describe(e);}
      finally {controls.inert=false;run.disabled=Boolean(timer);}
    };
  }
  function show(item) {
    clearTimeout(timer);
    timer=null;
    result.replaceChildren();
    if(item) optimizationCard(result,item,show);
    run.disabled=["queued","running"].includes(item?.state);
    if(run.disabled) timer=setTimeout(async()=>{
      if(!valid()) return;
      try {
        const latest=await api(optimizationPath);
        if(valid()) render(latest);
      } catch(e) {
        if(valid()) {status.textContent=describe(e);run.disabled=false;}
      }
    },1300);
  }
  function render(data) {
    info.textContent=data.next_run?"다음 실행 "+new Date(data.next_run).toLocaleString("ko-KR",{timeZone:"Asia/Seoul"})+" (한국 시간)":
      "정기 실행이 꺼져 있습니다. 지금 최적화에도 선택한 항목과 제외 설정이 적용됩니다.";
    const storage=data.storage || initial.storage;
    if(storage) info.textContent+=" 조회 시점 실행 소스 · 보존 "+storage.kept+"개 ("+storage.kept_bytes.toLocaleString()+" B) · 정리 가능 "+storage.candidates+"개 ("+storage.candidate_bytes.toLocaleString()+" B) · 삭제된 실행 기능의 정리 후보 "+storage.retired_candidates+"개. 공유 소스는 한 번만 계산합니다.";
    show(data.last);
  }
  async function start(){
    run.disabled=true;
    status.textContent="";
    request ||= newRequestId();
    try {
      const item=await api(optimizationPath,"POST",{request_id:request});
      request=null;
      if(valid()) show(item);
    } catch(e) {status.textContent=describe(e);run.disabled=false;}
  }
  panel.append(controls,info,
    node("p","muted","연결된 AI 개발 스킬의 실행 도구는 SDK 사용 여부와 관계없이 자동 로드 대상입니다. 실행·계정 승인은 별도입니다. 최근 30일 중 3일 이상, 서로 다른 요청 10건 이상에서 성공한 도구를 항상 로드합니다. 30일 미사용 시 자동 지정만 해제합니다. 채널별 직접 지정과 최적화 제외 설정을 유지합니다."),
    node("p","muted","실행 환경은 7일 이상 미사용·참조 없음일 때 정리합니다. 이전 버전 정리는 이전 5개와 검증된 이전 5개, 보호 항목과 카드·영상·예약·후속 단계·작업·검증에서 참조하는 버전을 모두 보존합니다. 마지막 활성화 후 30일이 지난 나머지 버전만 정리합니다. 삭제 시점과 AI 개발 출처가 확인된 비공유 기능은 삭제 후 30일이 지나면 참조·보호 중인 버전을 제외하고 실행본을 정리합니다. 스킬 전체 복원 이력은 유지합니다. 휴지통 정리는 켠 뒤에 넣은 항목부터 적용합니다. 프로젝트와 보호 파일은 보존합니다."),
    run,status,result);
  render(initial);
}

function libraryBatch(report,generation) {
  const area = el("library-defaults");
  area.replaceChildren();
  const status=node("small","muted");
  status.setAttribute("role","status");
  const retries=settingChoice(area,"library-attempts","자동 수정 횟수",
    {"0":"자동 수정 안 함","1":"1회","2":"2회","3":"3회","4":"4회","5":"5회"},String(librarySettings.retries));
  retries.select.onchange=async ()=>{
    await saveLibraryRules({},status,generation,undefined,{retries:Number(retries.select.value)});
    if (generation===libraryGeneration) {
      retries.select.value=String(librarySettings.retries);
      retries.sync();
    }
  };
  if(report.sdk_choices){
    const first=node("details","library-group");
    first.append(node("summary","","도구 최초 실행 승인"),node("p","muted","선택한 SDK를 선언한 도구만 첫 실행에서 확인합니다. 로컬 첨부 암호 도구는 실행 중 외부·LAN 통신을 차단합니다. 다른 일반·Instant 도구는 통신이 가능합니다. 이미 자동 승인한 도구의 기록은 유지됩니다."));
    const inputs=report.sdk_choices.map(op=>[op,optionCheck(first,op,report.first_use.includes(op))]);
    for(const [,input] of inputs) input.onchange=async()=>{
      first.inert=true;
      try{
        const value=await api("/v1/tool-library/first-use","PUT",inputs.filter(([,field])=>field.checked).map(([op])=>op));
        if(generation!==libraryGeneration)return;
        report.first_use=value.first_use;
        await loadToolLibrary();
        const box=el("library-defaults").querySelector("details");
        if(box)box.open=true;
      }catch(e){status.textContent=describe(e);input.checked=!input.checked;}
      finally{first.inert=false;}
    };
    area.append(first);
  }
  area.append(status);
  const bar=el("library-batch");
  bar.replaceChildren();
  const c=catalog;
  const all=c.all=optionCheck(bar,"검색 결과 선택",false);
  const choices={...libraryModesText};
  delete choices.inherit;
  const {select}=settingChoice(bar,"library-many","키 기본값",choices,"always");
  const batchStatus=node("small","muted");
  batchStatus.setAttribute("role","status");
  function visible(){return [...c.rows.values()].filter(r=>r.check&&!r.entry.hidden);}
  function picked(){return visible().filter(r=>r.check.checked);}
  const apply=cardButton("선택 적용",async()=>{
    const items=picked();
    const edits=Object.fromEntries(items.map(r=>[r.tool.id,{...libraryRule(r.tool),key:select.value}]));
    if(await saveLibraryRules(edits,batchStatus,generation)){
      for(const r of items){r.refresh();r.check.checked=false;}
      c.syncBatch();
    }
  });
  const verify=cardButton("검증",()=>c.verify({targets:picked().map(r=>({tool_id:r.tool.id,version:r.tool.version}))}));
  const disable=cardButton("모두 비활성화",()=>disableTools(picked(),batchStatus));
  disable.className="danger-text";
  const cancel=cardButton("취소",()=>{c.selecting=false;filterToolLibrary();});
  bar.append(verify,disable,cancel,apply,batchStatus);
  c.syncBatch=()=>{
    const n=picked().length;
    all.checked=!!n&&n===visible().length;
    all.indeterminate=!!n&&!all.checked;
    all.parentElement.lastChild.textContent="검색 결과 선택 · "+n+"개 선택";
    apply.disabled=disable.disabled=!n||n>512||libraryPending;
    verify.disabled=apply.disabled||el("diagnose-all").disabled;
    if(n>512)batchStatus.textContent="한 번에 512개까지 선택하세요.";
    else if(batchStatus.textContent.startsWith("한 번에"))batchStatus.textContent="";
  };
  all.onchange=()=>{
    for(const r of visible())r.check.checked=all.checked;
    c.syncBatch();
  };
}

function formatRunnerSize(size) {
  return size>=1073741824?(size/1073741824).toFixed(2)+" GiB":size>=1048576?(size/1048576).toFixed(1)+" MiB":Math.ceil(size/1024)+" KiB";
}
async function refreshShares() {
  const root=el("library-shares");
  const url="/v1/tool-library/shares";
  try {
    const generation=libraryGeneration;
    const data=await api(url);
    if(generation!==libraryGeneration)return;
    root.replaceChildren(node("summary","","서버 공용 도구 · "+data.items.length));
    root.append(node("p","muted","승인된 도구는 스킬 가져오기에서 검토 후 설치할 수 있습니다. 공유 해제 후에도 이미 설치한 복사본은 유지됩니다."));
    for (const row of data.items) {
      const box=node("div","settings-group");
      box.append(node("p","",row.name+" · "+row.version.slice(0,12)+(row.approved?" · 공개":" · 검토 대기")));
      const call=action=>api(url+"?"+new URLSearchParams({id:row.id,action}),"PUT");
      const button=(title,fn)=>{
        const b=node("button","settings-nav-item",title);
        b.type="button"; b.onclick=()=>fn().catch(e=>box.append(node("p","",describe(e))));box.append(b);
      };
      if(row.approved)button("가져오기 및 검토",async()=>{
        await showChatSettingsPanel("skill");
        if(currentSettingsPanel==="skill")await window.chatSkillsPanel.previewShared(row.id);
      });
      if (data.operator) button("코드와 예제 검토",async ()=>{
        const view=await call("review");
        box.append(node("pre","",JSON.stringify(view.manifest,null,2)+"\n"+view.files.map(f=>f.path+"\n"+f.source).join("\n")));
        if (!row.approved) button("검토한 버전 공개 승인",async ()=>{
          if (confirm("이 버전을 모든 키에 공개할까요?")) { await call("approve"); await refreshShares(); }
        });
      });
      if (row.mine || data.operator) button(row.approved?"공유 중단":"요청 취소·거절",async ()=>{
        if (confirm("공유 목록에서 제거할까요?")) { await call("remove"); await refreshShares(); }
      });
      root.append(box);
    }
  } catch (e) {
    root.replaceChildren(node("summary","","서버 공용 도구"),node("p","muted",describe(e)));
  }
}

// Settings state is local to this window and is released on close or key change.
let catalog=null;
function catalogButton(title,fn) {
  const b=cardButton(title,fn);
  b.className="settings-nav-item";
  return b;
}
function selectLibraryPage(page) {
  const c=catalog;
  if(!c||el("library-body").hidden)return;
  if(c.detail)closeToolDetail();
  c.page=page;
  c.selecting=false;
  for(const b of el("library-tabs").children){
    if(b.dataset.library===page){
      b.setAttribute("aria-current","page");
      el("library-heading").textContent=b.textContent;
    }else b.removeAttribute("aria-current");
  }
  for(const panel of el("library-body").querySelectorAll("[data-page]"))panel.hidden=panel.dataset.page!==page;
  el("library-select").hidden=page!=="list";
  el("diagnose-all").hidden=el("diagnosis-status").hidden=!["list","health"].includes(page);
  el("library-scroll").scrollTop=0;
  if(page==="sessions")void loadSessionTools(c);
  if(page==="shares"){
    if(el("library-shares").open)void refreshShares();
    else el("library-shares").open=true;
  }
  if(page==="installs")el("library-installs").firstElementChild.open=true;
  filterToolLibrary();
}
function channelLabel(channel) {
  return ({general:"일반",instant:"Instant"})[channel] ||
    catalog.report.services?.find(s=>"service:"+s.registration_id===channel)?.name || "서비스";
}
function toolChannels(t) {
  const r=libraryRule(t);
  const scopes=t.kind==="native"?["general","instant"]:t.kind==="script"&&t.general_allowed?r.links.slice():[];
  const services=t.kind==="native"&&["ubuntu_runner_shell","report_progress"].includes(t.name)?catalog.report.services:t.bindings;
  for(const b of services||[])scopes.push("service:"+b.registration_id);
  return scopes.map(scope=>{
    const service=scope.startsWith("service:");
    let mode=service?r.services[scope.slice(8)]||"inherit":r[scope];
    const automatic=mode==="inherit"&&r.key==="on_demand"&&librarySettings.automatic?.[t.id]?.includes(scope);
    if(mode==="inherit")mode=automatic?"always":r.key;
    if(service&&t.kind==="script"&&catalog.report.service_enabled===false)mode="disabled";
    return {scope,mode,label:channelLabel(scope),text:t.management?"자동 제공":libraryModesText[mode]+(automatic?" (자동)":"")};
  });
}
function toolSummary(row) {
  const {tool:t,flag,metadata,connections}=row;
  const channels=toolChannels(t), rule=libraryRule(t);
  const modes=[...new Set(channels.map(c=>c.text))];
  const mode=modes.length>1?"채널별 설정":modes[0]||libraryModesText[rule.key];
  const d=row.diagnostic;
  let state="normal",text=d?.status==="passed"?"모의 검증 통과":d?.status==="declared"?"등록 확인":"미검증";
  if(!d||d.status==="unchecked")state="pending";
  if(t.check?.status==="verified"&&!d){state="normal";text="모의 검증 완료";}
  if(t.check?.status==="pending"||d?.status==="running"){state="pending";text=d?.status==="running"?"검증 중":"검증 대기";}
  if(t.kind!=="native"&&!channels.length){state="attention";text="연결 없음";}
  if(d?.status==="blocked"||t.bindings.some(b=>b.matched===false||b.enabled===false||b.runner_configured===false)){
    state="attention";text="연결·권한 확인";
  }
  if(t.execution?.review||t.accounts?.review){state="attention";text="재승인 필요";}
  if(t.check?.status==="failed"||d?.status==="failed"){state="attention";text="검증 실패";}
  if((channels.length&&channels.every(ch=>ch.mode==="disabled"))||(!channels.length&&rule.key==="disabled")){
    state="disabled";text="비활성화";
  }
  row.state=state;
  row.scopes=channels.map(ch=>ch.scope);
  flag.textContent=text;
  flag.toggleAttribute("data-attention",state==="attention");
  metadata.textContent=[row.group,channels.map(ch=>ch.label).join(", "),mode].filter(Boolean).join(" · ");
  connections.replaceChildren(...channels.map(ch=>node("p","",ch.label+" · "+ch.text)));
  if(t.kind==="script"&&t.general_allowed)for(const ch of ["general","instant"]){
    if(!row.scopes.includes(ch))connections.append(node("p","muted",channelLabel(ch)+" · 미연결"));
  }
  if(t.execution)connections.append(node("p","","실행 승인 · "+executionLabels[t.execution.mode]));
  if(rule.protected)connections.append(node("p","muted","자동 최적화 제외"));
  if(t.referenced)connections.append(node("p","muted","작업·예약 또는 카드에서 참조 중"));
  if(t.installed)connections.append(node("p","muted","최초 등록 기록 · "+new Date(t.installed*1000).toLocaleString("ko-KR")));
}
function configureFilters(c) {
  const root=el("library-filters");
  root.replaceChildren();
  const services=Object.fromEntries((c.report.services||[]).map(s=>["service:"+s.registration_id,s.name]));
  for(const [key,title,choices] of [
    ["kind","분류",{all:"전체 분류",native:"Gateway 내장",script:"스킬",mcp:"MCP"}],
    ["scope","연결 채널",{all:"전체 채널",general:"일반 대화",instant:"Instant",...services}],
    ["state","상태",{all:"전체 상태",normal:"검증·등록 확인",attention:"확인 필요",pending:"미검증·대기",disabled:"비활성화"}],
    ["sort","정렬",{name:"이름순",recent:"최근 사용순",calls:"사용 빈도순",installed:"최근 설치순"}],
    ["group","보기",{flat:"전체 목록",source:"출처별 묶음"}]
  ]){
    const value=Object.hasOwn(choices,c.filters[key])?c.filters[key]:Object.keys(choices)[0];
    const {select}=settingChoice(root,"library-"+key,title,choices,value);
    c.filters[key]=value;
    select.onchange=()=>{c.filters[key]=select.value;filterToolLibrary();};
  }
  root.append(catalogButton("필터 및 정렬 초기화",()=>{
    for(const key of Object.keys(c.filters)){
      const select=el("library-"+key);
      select.selectedIndex=0;
      select.dispatchEvent(new Event("change"));
    }
    el("library-search").value="";
    filterToolLibrary();
  }));
}
function filterToolLibrary() {
  const c=catalog;
  if(!c||c.detail)return;
  const f=c.filters, query=el("library-search").value.trim().toLocaleLowerCase();
  const sorted=Array.from(c.rows.values());
  const score=t=>f.sort==="recent"?Date.parse(t.stats?.last)||0:f.sort==="calls"?t.stats?.calls||0:f.sort==="installed"?t.installed||0:0;
  sorted.sort((a,b)=>(f.group==="source"?a.group.localeCompare(b.group,"ko"):0)||
    score(b.tool)-score(a.tool)||a.title.localeCompare(b.title,"ko"));
  const tree=el("library-tree");
  const groups=new Set();
  tree.querySelectorAll("h4").forEach(e=>e.remove());
  let total=0,attention=0;
  for(const row of sorted){
    const {entry,tool,check}=row;
    const match=entry.dataset.search.includes(query)&&(f.kind==="all"||f.kind===tool.kind)&&
      (f.state==="all"||f.state===row.state)&&(f.scope==="all"||row.scopes.includes(f.scope));
    entry.hidden=!match;
    row.head.hidden=false;
    row.detail.hidden=true;
    if(check){
      check.parentElement.hidden=!c.selecting;
      if(!match||!c.selecting)check.checked=false;
    }
    row.more.hidden=c.selecting;
    if(!match)continue;
    total++;
    if(row.state==="attention")attention++;
    if(f.group==="source"&&!groups.has(row.group)){
      tree.append(node("h4","",row.group));
      groups.add(row.group);
    }
    tree.append(entry);
  }
  el("library-options").querySelector("summary").textContent="필터 및 정렬 · "+el("library-sort").selectedOptions[0].text+
    (f.kind!=="all"||f.scope!=="all"||f.state!=="all"?" · 필터 적용 중":"");
  el("library-empty").hidden=total!==0;
  el("library-count").replaceChildren(node("span","",total+"개 표시 · 스킬 "+c.report.skill_count+"개 · 확인 필요 "+attention+"개"));
  el("library-select").textContent=c.selecting?"선택 해제":"선택";
  el("library-batch").hidden=!c.selecting;
  if(c.selecting)el("library-count").append(c.all.parentElement);
  c.syncBatch();
}
function openToolDetail(row,tab="기본 정보",restore=false){
  const c=catalog;
  if(!c.detail){
    c.scroll=el("library-scroll").scrollTop;
    if(!restore)pushModalHistory("library-detail");
  }
  c.detail=row;
  el("library-back").hidden=false;
  for(const id of ["library-tabs","library-searchbar","library-state","diagnosis-status","library-select","diagnose-all","library-empty","library-batch"])
    el(id).hidden=true;
  el("library-heading").textContent=row.title;
  el("library-tree").querySelectorAll("h4").forEach(e=>e.remove());
  for(const r of c.rows.values())r.entry.hidden=r!==row;
  row.head.hidden=true;
  row.detail.hidden=false;
  for(const [name,panel] of row.panels){
    panel.hidden=name!==tab;
    const button=row.buttons.get(name);
    if(panel.hidden)button.removeAttribute("aria-current");
    if(!panel.hidden)button.setAttribute("aria-current","page");
  }
  c.tab=tab;
  el("library-scroll").scrollTop=0;
  if(tab==="기록"&&row.history)row.history.open=true;
}
function closeToolDetail(fromHistory=false){
  const c=catalog;
  if(!c?.detail)return;
  if(!fromHistory)popModalHistoryFor(["library-detail"]);
  const row=c.detail;
  c.detail=null;
  el("library-back").hidden=true;
  for(const id of ["library-tabs","library-searchbar","library-state","diagnosis-status","library-select","diagnose-all"])el(id).hidden=false;
  el("library-heading").textContent="실행 도구";
  filterToolLibrary();
  el("library-scroll").scrollTop=c.scroll;
  row.name.focus({preventScroll:true});
}
function updateLibrarySummary() {
  const c=catalog;
  for(const row of c.rows.values())toolSummary(row);
  const root=el("library-review");
  root.replaceChildren();
  const versions=new Map();
  const scripts=[...c.rows.values()].filter(r=>r.tool.kind==="script");
  for(const {tool:t} of scripts)versions.set(t.version,(versions.get(t.version)||0)+1);
  const rows=[...c.rows.values()];
  for(const [label,items] of [
    ["연결·권한 및 검증 확인",rows.filter(r=>r.state==="attention")],
    ["90일 미사용",scripts.filter(({tool:t})=>t.updated&&Math.max(t.updated*1000,Date.parse(t.stats?.last)||0)<Date.now()-90*86400000)],
    ["동일 버전 중복",scripts.filter(r=>versions.get(r.tool.version)>1)]
  ]){
    const box=node("details","library-group");
    box.append(node("summary","",label+" · "+items.length+"개"));
    for(const r of items)box.append(catalogButton(r.group+" / "+r.title+" · "+r.flag.textContent+
      (r.tool.referenced?" · 참조 중":"")+(libraryRule(r.tool).protected?" · 보호 중":""),()=>{
      selectLibraryPage("list");openToolDetail(r);
    }));
    root.append(box);
  }
  filterToolLibrary();
}
function disableTools(rows,status){
  const edits={};
  for(const {tool} of rows){
    const rule=libraryRule(tool);
    edits[tool.id]={...rule,key:"disabled",general:"disabled",instant:"disabled",
      services:Object.fromEntries(Object.keys(rule.services).map(k=>[k,"disabled"]))};
  }
  const affected=rows.filter(r=>r.tool.referenced).length;
  const services=[...new Set(rows.flatMap(r=>toolChannels(r.tool).filter(ch=>ch.scope.startsWith("service:")).map(ch=>ch.label)))];
  if(!confirm(rows.length+"개 도구의 키 기본값과 채널별 로드 설정을 모두 비활성화할까요?\n"+
      "작업·예약·카드에서 참조 중인 도구 "+affected+"개 · 서비스 "+(services.join(", ")||"없음")+
      "\n기존 채널별 예외도 변경됩니다. 다시 사용할 때 실행 승인이 필요할 수 있습니다."))return;
  const c=catalog;
  saveLibraryRules(edits,status,libraryGeneration).then(ok=>{
    if(!ok||catalog!==c)return;
    for(const r of rows){r.refresh();r.check.checked=false;}
    updateLibrarySummary();
  });
}
// The touch that opens a menu may end over a different action.
let pressedLibraryMenu=false;
el("library-menu").onpointerdown=()=>{pressedLibraryMenu=true;};
el("library-menu").addEventListener("click",event=>{
  if(event.detail&&!pressedLibraryMenu){
    event.preventDefault();
    event.stopImmediatePropagation();
  }
  pressedLibraryMenu=false;
},true);
el("library-menu").oncontextmenu=event=>event.preventDefault();
el("library-menu").onclick=event=>{if(outsideHelp(event))el("library-menu").close();};
function toolMenu(row){
  const menu=el("library-menu"), list=el("library-menu-list");
  if(menu.open||catalog.selecting)return;
  pressedLibraryMenu=false;
  el("library-menu-title").textContent=row.title;
  list.replaceChildren();
  const add=(label,fn)=>list.append(catalogButton(label,()=>{menu.close();fn();}));
  if(row.run&&!row.run.hidden)add("실행",()=>openToolDetail(row,"실행"));
  if(row.check)add("사용 설정",()=>openToolDetail(row,"사용 설정"));
  if(!row.verify.disabled)add("개별 검증",()=>row.verify.click());
  if(row.source)add("소스 보기",()=>row.source.click());
  if(row.history)add("버전 관리",()=>openToolDetail(row,"기록"));
  if(row.download)add("ZIP 내보내기",()=>row.download.click());
  if(row.share)add("공용 도구로 공유 요청",()=>row.share.click());
  if(row.check)add("모든 채널 비활성화",()=>disableTools([row],el("library-state")));
  menu.showModal();
  list.firstElementChild.focus();
}
function wireToolMenu(row){
  const head=row.head;
  let timer,x,y,held=false;
  const stop=()=>clearTimeout(timer);
  head.oncontextmenu=e=>{e.preventDefault();stop();toolMenu(row);};
  head.onkeydown=e=>{if(e.key==="ContextMenu"||e.shiftKey&&e.key==="F10"){e.preventDefault();toolMenu(row);}};
  head.onpointerdown=e=>{
    held=false;
    if(e.pointerType!=="touch"||catalog.selecting)return;
    x=e.clientX;y=e.clientY;
    timer=setTimeout(()=>{if(head.isConnected&&!head.closest("[hidden]")){held=true;toolMenu(row);}},500);
  };
  head.onpointermove=e=>{if(Math.hypot(e.clientX-x,e.clientY-y)>9)stop();};
  head.onpointerup=head.onpointercancel=head.onpointerleave=stop;
  head.addEventListener("click",e=>{if(held){held=false;e.preventDefault();e.stopImmediatePropagation();}},true);
}
async function loadSessionTools(c){
  const root=el("library-sessions");
  const box=node("div","","세션 스킬을 확인하고 있습니다…");
  root.replaceChildren(box);
  try{
    const {items}=await api("/v1/tool-library/sessions");
    if(c!==catalog||!box.isConnected)return;
    box.replaceChildren(node("p","muted",items.length?"원래 대화에서만 사용합니다. 등록하면 스킬 전체가 라이브러리로 이동합니다.":"조회할 수 있는 세션 스킬이 없습니다."));
    const groups=new Map();
    for(const t of items){
      const key=t.session_id+"/"+(t.skill_id||t.tool_id);
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push(t);
    }
    for(const group of groups.values()){
      const t=group[0];
      const info=node("div");
      const row=node("div","catalog-row");
      info.append(node("strong","",t.skill_name||t.name),node("p","",group.length>1?"실행 도구 · "+group.map(e=>e.name).join(", "):t.description),
        node("small","",channelLabel(t.channel)+" · "+t.title+" · "+libraryModesText[t.mode]+" · "+t.version.slice(0,12)),
        node("p","muted",t.last?"최근 사용 "+new Date(t.last).toLocaleString("ko-KR"):"사용 기록 없음"));
      if(t.duplicates.length)info.append(node("p","danger-text","동일 버전 · "+t.duplicates.join(", ")));
      if(t.instructions_only)info.append(catalogButton("지침 확인 및 라이브러리 등록",()=>reviewSource(t)));
      else if(group.every(e=>e.mode!=="disabled"))info.append(catalogButton("소스 확인 및 라이브러리 등록",()=>reviewSource(t)));
      else info.append(node("p","muted","원래 대화에서 활성화한 후 확인하세요."));
      row.append(info);box.append(row);
    }
  }catch(e){box.textContent=describe(e);}
}
async function reviewSource(tool){
  const c=catalog,dialog=el("library-source"),ok=el("library-promote"),close=el("library-source-close");
  const session=tool.session_id;
  const ref=tool.instructions_only?{skill_id:tool.skill_id,version:tool.version,session_id:session}:
    {tool_id:tool.id||tool.tool_id,version:tool.version,...(session?{session_id:session}:{})};
  const host=node("div"), note=node("p","muted","소스를 확인하고 있습니다…");
  note.setAttribute("role","status");
  el("library-source-body").replaceChildren(note,host);
  el("library-source-title").textContent=tool.name+" · "+tool.version.slice(0,12);
  ok.hidden=true;
  ok.onclick=null;
  dialog.showModal();
  try{
    const data=await api("/v1/tool-library/source?"+new URLSearchParams(ref));
    if(!host.isConnected||!dialog.open||catalog!==c)return;
    const dest=tool.channel?.startsWith("service:")?tool.title+" 서비스":"일반 대화와 Instant";
    note.textContent=tool.instructions_only?"지침 전용 스킬입니다. 등록하면 일반 대화와 Instant에서 지침을 함께 사용합니다.":session?dest+"에 연결합니다. 모의 검증을 통과하면 이동하며 실제 작업은 실행하지 않습니다.":"현재 버전에 선언된 파일입니다.";
    let name;
    if(session){
      if(data.entries?.length)host.append(node("p","","함께 등록할 실행 도구 · "+data.entries.join(", ")));
      if(data.operations?.length)host.append(node("p","","요청 기능 · "+data.operations.join(", ")));
      if(data.dependencies?.length)host.append(node("p","","패키지 · "+data.dependencies.join(", ")));
      if(data.direct)host.append(node("p","danger-text","이 도구는 외부·LAN에 목적지 제한과 개별 전송 확인 없이 직접 통신할 수 있습니다."));
      if(data.secrets)host.append(node("p","danger-text","계정 연결 시 도구와 패키지가 승인된 계정 원문을 받습니다. 등록 후 연결을 재확인하세요."));
      if(data.collision){
        name=node("input");name.maxLength=tool.instructions_only?80:48;name.placeholder="새 스킬 이름";
        const label=node("label","",tool.instructions_only?"기존 스킬을 유지합니다. 다른 표시 이름을 입력하세요.":"같은 이름의 스킬을 보존합니다. 영문 소문자로 시작하고 숫자와 밑줄을 사용할 수 있습니다.");
        label.append(name);host.append(label);
      }
    }
    for(const [i,file] of data.files.entries()){
      const panel=node("details");
      panel.append(node("summary","",file.path),node("pre","",file.content));
      panel.open=i===0;
      host.append(panel);
    }
    if(!session)return;
    ok.hidden=false;
    ok.onclick=async()=>{
      if(name&&(tool.instructions_only?!name.value.trim():!/^[a-z][a-z0-9_]{0,47}$/.test(name.value))){name.focus();return;}
      if(!confirm((tool.skill_name||tool.name)+" 스킬 전체를 "+dest+"에 등록하고 원래 세션에서 이동할까요?"))return;
      close.disabled=ok.disabled=true;
      note.textContent=tool.instructions_only?"지침 등록 중…":"모의 검증 중…";
      try{
        const result=await api("/v1/tool-library/sessions","POST",{...ref,confirm:true,state:data.state,...(name?{name:name.value}:{})});
        if(c!==catalog)return;
        if(result.status!=="installed"||(tool.instructions_only?result.source_version!==ref.version||result.skill_id!==ref.skill_id:result.version!==ref.version||result.tool_id!==ref.tool_id))throw Error("설치 기록을 확인하세요.");
        dialog.close();
        await loadToolLibrary();
        el("library-state").textContent="등록 완료 · "+result.linked_channels.map(channelLabel).join(", ")+(result.vault_review_required?" · 계정 재확인 필요":"")+" · 실제 실행 안 함";
      }catch(e){
        note.textContent=describe(e)+" 설치 기록을 확인하세요. 패키지 설치가 필요하면 원래 대화에서 승인을 진행하세요.";
        note.scrollIntoView({block:"nearest"});
      }finally{close.disabled=ok.disabled=false;}
    };
  }catch(e){note.textContent=describe(e);}
}
for(const id of ["library-source","library-menu"]){
  const dialog=el(id);
  el(id+"-close").onclick=()=>dialog.close();
  dialog.addEventListener("cancel",e=>{if(el(id+"-close").disabled)e.preventDefault();});
  dialog.onclose=()=>{
    if(dialog.open)return;
    if(id==="library-source"){
      el("library-source-body").replaceChildren();
      el("library-promote").onclick=null;
    }else el("library-menu-list").replaceChildren();
  };
}
async function goLibrary(page,toolId){
  if(page==="skills"){
    if(currentSettingsPanel!=="skill")await showChatSettingsPanel("skill");
    return;
  }
  if(currentSettingsPanel!=="library")await showChatSettingsPanel("library");
  if(currentSettingsPanel!=="library" || !catalog)return;
  selectLibraryPage(page);
  if(toolId){
    const row=catalog.rows.get(toolId);
    if(row)openToolDetail(row);
    else el("library-state").textContent="실행 도구가 변경되었습니다. 스킬을 다시 확인하세요.";
  }
}
for(const tab of el("library-tabs").children)tab.onclick=()=>void goLibrary(tab.dataset.library);
window.openSkillTool=id=>goLibrary("list",id);
el("library-back").onclick=()=>closeToolDetail();
el("library-select").onclick=()=>{
  catalog.selecting=!catalog.selecting;
  filterToolLibrary();
};
function buildToolRow(c,tool,generation){
  const title=(tool.kind==="native"&&libraryNames[tool.name])||tool.name;
  const group=tool.kind==="native"?"Gateway 내장":(tool.kind==="mcp"?"MCP · ":"스킬 · ")+tool.source;
  const entry=node("section","library-entry"),head=node("div","catalog-row"),detail=node("div","catalog-detail");
  entry.dataset.id=tool.id;
  entry.dataset.search=[title,tool.management,managementNames[tool.name],tool.name,tool.source,tool.description,tool.id,
    ...tool.bindings.flatMap(b=>[b.name,b.alias])].join(" ").toLocaleLowerCase();
  const tabs=node("nav","catalog-tabs"), info=node("div"),settings=node("div"),runPanel=node("div"),history=node("div");
  const connections=node("div"),metadata=node("small"),flag=node("small","catalog-flag");
  const panels=new Map(),buttons=new Map();
  const row={entry,head,detail,title,group,tool,info,connections,metadata,flag,panels,buttons};
  c.rows.set(tool.id,row);
  const name=row.name=cardButton("",()=>{
    if(c.selecting){row.check?.click();return;}
    openToolDetail(row);el("library-heading").focus();
  });
  name.className="catalog-name";
  name.append(node("strong","",title),metadata);
  const more=row.more=window.actionIcon(cardButton("",()=>toolMenu(row)),"more",title+" 작업");
  head.append(name,flag,more);
  entry.append(head,detail);
  el("library-tree").append(entry);
  detail.append(tabs);
  const status=node("p","muted");
  status.setAttribute("role","status");
  function add(label,panel){
    panels.set(label,panel);
    const b=cardButton(label,()=>openToolDetail(row,label));
    buttons.set(label,b);
    tabs.append(b);detail.append(panel);
  }
  add("기본 정보",info);
  info.append(node("p","muted",group+" · "+tool.name),node("p","",managementNames[tool.name]||tool.description),connections);
  if(tool.management)info.append(node("p","muted",tool.management),node("p","muted","관리용 · 자동 제공 · 개별 로드 설정과 자동 최적화에서 제외됩니다."));
  if(tool.configurable){
    const check=row.check=optionCheck(head,"",false);
    check.setAttribute("aria-label",title+" 선택");
    check.onchange=c.syncBatch;
    head.prepend(check.parentElement);
    add("사용 설정",settings);
    row.refresh=libraryModes(settings,generation,tool,c.report.services||[],c.rows.size,history,runPanel,status);
    row.run=runPanel.querySelector(".library-manual");
    if(row.run){
      row.run.open=true;
      add("실행",runPanel);
      const hint=node("p","muted","연결된 일반 대화 또는 Instant에서 사용할 수 있습니다. 채널 연결 및 로드 설정을 확인하세요.");
      runPanel.append(hint);
      const refresh=row.refresh;
      row.refresh=()=>{refresh();hint.hidden=!row.run.hidden;};
      row.refresh();
    }
  }
  if(tool.kind==="mcp")for(const b of tool.bindings)info.append(node("p","",b.name+" · "+b.alias+" · 최근 연결 확인"));
  if(tool.kind==="script"){
    row.source=catalogButton("소스 보기",()=>reviewSource(tool));
    info.append(row.source);
    if(tool.operations?.includes("gateway.network")||tool.accounts){
      if(tool.accounts)settings.append(node("p","", "계정 연결 "+tool.accounts.count+"개"+(tool.accounts.review?" · 재승인 필요":"")));
      settings.append(catalogButton("Secret 및 Key → 도구 연결 관리",async()=>{
        await showChatSettingsPanel("vault");
        el("vault-tabs").querySelector('[data-vault="links"]').click();
      }),vaultPanel(tool.id));
    }
    const check=tool.check;
    const flag=node("p","muted");
    const stateLabel={pending:"실행 검증 대기",verified:"모의 검증 완료",failed:"실행 검증 실패"};
    flag.textContent=check?(check.origin==="ai"?"AI 개발 · ":"")+stateLabel[check.status]+
      (check.error?" · "+(errors[check.error]||check.error):""):"기존 설치 버전";
    if(tool.verification?.environment)flag.textContent+=" · 실제 환경 검증 완료";
    if(tool.verification?.used)flag.textContent+=" · 실제 사용 확인";
    if(check?.status==="failed"){
      const retry=window.actionIcon(cardButton("",async()=>{
        try{
          await api("/v1/tool-library/retest?"+new URLSearchParams({tool_id:tool.id,version:tool.version}),"POST");
          check.status="pending";flag.textContent="실행 검증 대기";
          if(catalog===c)updateLibrarySummary();
        }catch(e){status.textContent=describe(e);}
      }),"reload","다음 실행 시 다시 검증");
      flag.append(retry);
    }
    const feedback=()=>c.detail===row?status:el("library-state");
    row.download=window.actionIcon(cardButton("",()=>downloadSkill(tool.skill_id,c.report.revision,tool).catch(e=>{feedback().textContent=describe(e);})),"save","이 도구를 스킬 ZIP으로 내보내기");
    info.append(flag,row.download);
    if(check?.status==="verified"&&!tool.operations.length){
      row.share=catalogButton("서버 공용 도구로 공유 요청",async()=>{
        if(!confirm("관리자가 코드와 예제를 검토한 뒤 모든 키에 공개합니다. 민감한 정보가 없는지 확인하셨나요?"))return;
        try{
          await api("/v1/tool-library/shares?"+new URLSearchParams({tool_id:tool.id,version:tool.version}),"POST");
          feedback().textContent="공유 검토를 요청했습니다.";
          await refreshShares();
        }catch(e){feedback().textContent=describe(e);}
      });
      info.append(row.share);
    }
    libraryHistory(history,tool,generation);
    row.history=history.querySelector(".library-history");
    if(tool.state_bytes)history.append(node("p","muted","암호화 상태 데이터 · "+formatRunnerSize(tool.state_bytes)));
    if(tool.operations.length)info.append(node("p","muted","요청 기능 · "+tool.operations.join(", ")));
    if(!tool.bindings.length)info.append(node("p","muted","연결된 서비스 없음"));
    for(const b of tool.bindings)info.append(node("p","",[b.name,b.alias,b.matched?"정의 일치":"확인 필요",b.enabled?"연결됨":"서비스 중지",
      b.runner_configured?"러너 설정 켜짐":"러너 설정 꺼짐"].join(" · ")));
  }
  if(history.childElementCount)add("기록",history);
  info.append(node("small","muted library-id","ID "+tool.id+" · 버전 "+tool.version.slice(0,12)));
  detail.append(status);
  wireToolMenu(row);
}

async function downloadSkill(sid,revision,tool,backup=false) {
  const query=new URLSearchParams({skill_id:sid,revision});
  if (backup) query.set("backup","true");
  if (tool) query.set("tool_id",tool.id);
  const note=tool?.operations?.length && !tool.general_allowed?"이 도구는 Marui 서비스 연결이 필요합니다. ":"";
  if (!window.confirm(note+(backup?"현재 스킬과 실행 설정을 저장합니다. 계정 연결과 승인, 과거 이력은 제외됩니다. 스킬 가져오기에서 복원할 수 있습니다. ":"표준 ZIP에는 마루이 실행 설정이 포함되지 않습니다. ")+"코드와 포함 파일에 민감한 정보가 없는지 확인하세요. ZIP을 내려받을까요?")) return;
  const response=await request("/v1/skills/export?"+query);
  const a=document.createElement("a");
  a.href=URL.createObjectURL(await response.blob());
  a.download=decodeURIComponent(response.headers.get("Content-Disposition")?.split("''").pop()||"skill.zip");
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}

function diagnosticPanel(report,generation) {
  const path="/v1/tool-library/diagnostics", all=el("diagnose-all"), status=el("diagnosis-status");
  const signal=libraryListeners.signal, rows=new Map();
  const labels={declared:"등록 확인",passed:"합성 검증 통과",unchecked:"미검증",blocked:"연결·권한 확인",
    running:"검증 중",failed:"오류",disabled:"비활성화"};
  const notes={native_contract_only:"실제 호출 없이 등록 규격만 확인했습니다.",external_not_called:"외부 연결은 직접 확인하세요.",
    synthetic_only:"외부 연결은 모의 응답으로 대체했습니다.",test_example_required:"문법 확인 완료. 테스트 예제와 필요한 모의 응답을 추가하세요.",
    interrupted:"검증이 중단되었습니다. 다시 시도하세요.",tool_not_linked:"실행 가능한 대화나 서비스에 연결하세요.",
    secure_target_unavailable:"기존 보안 입력 카드가 만료됐습니다.",
    vault_duplicate:"이미 사용 중인 계정 별칭입니다.",vault_invalid:"계정 입력과 필드 형식을 확인하세요.",
    vault_changed:"변경된 항목이 있습니다. 다시 열어 확인하세요.",vault_fields_missing:"이 계정에 필요한 입력 필드가 없습니다.",
    vault_review_required:"대화의 비밀값 재승인을 확인하세요. 연결을 변경하려면 설정 → Tool 및 Secret → Secret 및 Key → 도구 연결 관리를 여세요.",
    credential_required:"설정 → Secret 및 Key → 도구 연결 관리에서 대상 계정을 연결하세요.",vault_settings_required:"기존 계정은 설정 → Tool 및 Secret → Secret 및 Key → 비밀값 목록에서 변경하세요.",runner_disconnected:"Runner 설정과 연결을 확인하세요.",
    permission_required:"도구 승인 권한을 확인하세요.",isolation_unavailable:"격리 실행기 연결을 확인하세요.",
    gateway_capability_pending:"필요한 Gateway 기능의 배포를 확인하세요.",tool_disabled:"로드 설정을 확인하세요.",
    reserved_output_error:"예상된 거절은 최상위 error 대신 ok=false와 reason으로 시험하세요.",
    tool_test_failed:"예제·코드·모의 응답을 확인하세요.",diagnostic_error:"진단을 완료하지 못했습니다."};
  function current(){return !signal.aborted && generation===libraryGeneration;}
  function busy(value){all.disabled=value;for(const row of rows.values())row.button.disabled=value;catalog.syncBatch();}
  function failure(e){if(current()){busy(false);status.textContent=describe(e);if(catalog.detail)catalog.detail.info.append(node("p","danger-text",describe(e)));}}
  async function refresh(){
    if(!current())return;
    try{render(await api(path));}catch(e){failure(e);}
  }
  async function start(body){
    if(!current())return;
    busy(true);
    try{await api(path,"POST",body);await refresh();}catch(e){failure(e);}
  }
  function render(data){
    if(!current())return;
    const results=new Map(data.items.map(r=>[r.tool_id,r]));
    const counts=new Map();
    for(const [id,row] of rows){
      const r=results.get(id);
      const record=r?.version===row.version?r:null;
      catalog.rows.get(id).diagnostic=record;
      const label=labels[record?.status]||"미검증";
      counts.set(label,(counts.get(label)||0)+1);
      row.info.textContent=[label,record?.checked?new Date(record.checked*1000).toLocaleString():"",
        notes[record?.reason]||errors[record?.reason]||record?.reason].filter(Boolean).join(" · ");
    }
    status.textContent=Array.from(counts,([name,n])=>name+" "+n+"개").join(" · ");
    busy(data.running);
    updateLibrarySummary();
    if(data.running)setTimeout(refresh,1200);
  }
  for(const tool of report.tools){
    const entry=catalog.rows.get(tool.id).info;
    const info=node("p","muted"),button=node("button","button quiet","개별 검증");
    button.type="button";
    button.onclick=()=>start({tool_id:tool.id,version:tool.version});
    entry.append(info,button);
    catalog.rows.get(tool.id).verify=button;
    rows.set(tool.id,{info,button,version:tool.version});
  }
  catalog.verify=start;
  all.onclick=()=>start({});
  render(report.diagnostics||{items:[],running:false});
}

const vaultPath="/v1/tool-library/vault";
let vaultControlId=0;
const vaultControls=new Map();
const vaultObserver=new MutationObserver(()=>{
  for(const [control,handle] of vaultControls){
    if(!control.isConnected){handle.abort();vaultControls.delete(control);}
  }
  if(!vaultControls.size)vaultObserver.disconnect();
});
function vaultDropdowns(host){
  for(const select of host.querySelectorAll(".vault-field select:not([hidden])")){
    select.id="vault-choice-"+(++vaultControlId);
    const handle=new AbortController();
    vaultControls.set(select,handle);
    bindDropdown(select,handle.signal);
  }
  if(vaultControls.size)vaultObserver.observe(document.body,{childList:true,subtree:true});
}
const grantNames={ask:"수동 승인",conditional:"조건부 승인",auto:"자동 승인"};
function vaultField(host,label,value="",options=null) {
  const wrap=node("label","vault-field");
  const field=node(options?"select":"input");
  field.autocomplete="off";
  if(options)for(const [id,name] of options)field.add(new Option(name,id));
  field.value=value;
  wrap.append(node("span","",label),field);
  host.append(wrap);
  return field;
}
function vaultValues(host,fields,edit=false) {
  const inputs=fields.map(f=>{
    const multiline=["ssh_key","certificate","custom"].includes(f.kind);
    const el=node(multiline?"textarea":"input");
    el.autocomplete="new-password";
    el.spellcheck=false;
    if(multiline) el.rows=3;else el.type="password";
    el.required=!edit && f.required!==false;
    const wrap=node("label","vault-field");
    wrap.append(node("span","",f.label+(el.required?" (필수)":"")+" · "+f.purpose),el);
    host.append(wrap);
    return [f.id,el];
  });
  return ()=>{
    const result=Object.create(null);
    for(const [id,input] of inputs){
      if(input.value) result[id]=input.value;
      input.value="";
    }
    return result;
  };
}
function vaultMode(host,initial="ask",rule={}) {
  const mode=vaultField(host,"비밀값 사용",initial,Object.entries(grantNames));
  const row=node("div","vault-grid");
  const field=vaultField(row,"입력 필드",rule.field||"action");
  const value=vaultField(row,"허용할 값",rule.equals??"");
  const channel=vaultField(row,"허용 범위",rule.channel||"",[["","전체"],["general","일반"],["instant","Instant"],["schedule","예약"],["service","서비스"]]);
  host.append(row);
  mode.onchange=()=>{row.hidden=mode.value!=="conditional";};
  mode.onchange();
  return ()=>({mode:mode.value,conditions:mode.value==="conditional"?
    {field:field.value,equals:value.value,...(channel.value?{channel:channel.value}:{})}:{}});
}
function vaultWarning(host){
  host.append(node("p","muted","입력한 값은 이 키의 보관함에 암호화해 영구 저장합니다. 수정과 삭제는 설정에서만 가능합니다. 승인된 도구와 패키지는 원문을 받아 외부·LAN으로 전송할 수 있습니다. 접속 대상 제한은 없습니다."));
}
// A card receives only prefiltered aliases. Only settings may choose another field ID.
function vaultMapping(host,tool,item,previous) {
  host.replaceChildren();
  if (!item?.fields) return () => ({});
  const choices=[];
  for(const field of tool.fields){
    const candidates=item.fields.filter(f=>f.kind===field.kind);
    const exact=candidates.find(f=>f.id===field.id);
    if(exact && !previous?.[field.id])continue;
    if(!candidates.length){
      host.append(node("p","danger-text",field.label+"에 맞는 필드가 없습니다. 다른 계정을 선택하세요."));
      return null;
    }
    const input=vaultField(host,field.label+" ("+field.id+")에 사용할 필드",previous?.[field.id]||"",
      [["","필드 선택"],...candidates.map(f=>[f.id,f.label+" · "+f.id])]);
    choices.push([field.id,input]);
  }
  vaultDropdowns(host);
  return ()=>Object.fromEntries(choices.map(([id,input])=>[id,input.value]));
}

function temporaryBind(host,data,tool,save) {
  const form=node("form","vault-editor");
  form.autocomplete="off";
  form.append(node("strong","",tool.name));
  const take=vaultValues(form,tool.fields);
  const status=node("p","muted");
  status.setAttribute("role","status");
  const cancel=cardButton("취소",()=>host.replaceChildren());
  cancel.type="button";
  const submit=node("button","","임시 연결하고 계속");
  submit.type="submit";
  form.append(status,cancel,submit);
  form.onsubmit=async event=>{
    event.preventDefault();
    if(submit.disabled)return;
    submit.disabled=cancel.disabled=true;
    status.textContent="";
    try {
      await save({action:"temporary",tool_id:tool.id,version:tool.version,target:data.target,
        revision:data.revision,confirm:true,values:take()});
    } catch(error) {status.textContent=describe(error);}
    finally {submit.disabled=cancel.disabled=false;}
  };
  host.replaceChildren(form);
}

function vaultBind(host,data,tool,save,options={}) {
  const form=node("form","vault-editor");
  form.autocomplete="off";
  form.append(node("strong","",options.card?tool.name:tool.name+" · "+tool.version.slice(0,10)));
  if(!options.card){
    vaultWarning(form);
    for(const f of tool.fields)form.append(node("small","muted",f.label+" · "+f.purpose));
  }
  const area=options.card?null:vaultField(form,"사용 범위","chat",tool.scopes.map(s=>[s.id,s.name]));
  const target=vaultField(form,"대상 ID · "+tool.target,options.target||"");
  target.required=true;
  target.readOnly=!!options.card;
  const account=vaultField(form,"보관함 항목",options.item||"",[["","새 계정 등록"],...data.items.map(i=>[i.id,i.label])]);
  const fresh=node("div","vault-grid");
  const label=vaultField(fresh,"계정 별칭");
  const category=vaultField(fresh,"카테고리","일반");
  const take=vaultValues(fresh,tool.fields);
  const mapping=node("div");
  let readMapping;
  form.append(fresh,mapping);
  account.onchange=()=>{
    readMapping=vaultMapping(mapping,tool,data.items.find(i=>i.id===account.value),
      options.item===account.value?options.mapping:null);
    fresh.hidden=!!account.value;
    fresh.querySelectorAll("input,textarea").forEach(el=>{el.disabled=!!account.value;if(el.disabled)el.value="";});
    label.required=!account.value;
  };
  account.onchange();
  if(!options.card)form.append(node("strong","","사용 승인 정책"));
  const mode=vaultMode(form,options.mode,options.conditions);
  if(!options.card)form.append(node("small","muted","조건부 승인은 조건이 맞을 때만 자동 승인합니다. 도구 실행 승인은 별도로 적용됩니다."));
  const affected=node("div");
  const choices=new Map();
  const moving=()=>options.item && (target.value!==options.target || area.value!==options.scope);
  function impact(){
    choices.clear();affected.replaceChildren();
    if(moving()){
      affected.append(node("p","vault-warning","저장하면 기존 연결이 새 대상과 범위로 이동합니다."));
      if(options.scope==="chat"){
        for(const plan of data.schedules.filter(s=>s.tool_id===tool.id && s.target===options.target))
          affected.append(node("p","vault-warning","기존 예약 보류 · "+plan.title));
      }
    }
    if(!area||area.value!=="chat") return;
    for(const s of data.schedules.filter(s=>s.tool_id===tool.id && s.target===target.value)){
      if(!choices.size)affected.append(node("strong","","함께 변경할 예약 · 제외하면 계정이 다른 예약은 보류됩니다."));
      const check=node("input");check.type="checkbox";
      check.defaultChecked=!s.blocked;
      const row=node("label");
      row.append(check,document.createTextNode(" "+s.title+" · "+(s.next_run_at?new Date(s.next_run_at*1000).toLocaleString():"일시중지")));
      affected.append(row);
      choices.set(s.id,check);
    }
  }
  target.oninput=impact;
  if(area){
    area.value=options.scope||tool.scopes[0]?.id||"";
    area.onchange=impact;
  }
  impact();
  const status=node("p","muted");status.setAttribute("role","status");
  const btn=node("button","",options.card?"저장하고 이어서 진행":"저장 및 연결");btn.type="submit";
  form.append(affected,status,btn);
  form.addEventListener("change",()=>{status.textContent="";});
  form.onsubmit=async e=>{
    e.preventDefault();
    if(btn.disabled)return;
    btn.disabled=true;
    status.textContent="";
    const mapping=readMapping?.();
    if(!mapping || Object.values(mapping).includes("")){
      status.textContent="도구에 전달할 필드를 선택하세요.";
      btn.disabled=false;
      return;
    }
    const sameMapping=Object.keys({...options.mapping,...mapping}).every(id=>mapping[id]===options.mapping?.[id]);
    const scheduleChange=[...choices.values()].some(check=>check.checked!==check.defaultChecked);
    if(options.item && !options.review && !moving() && account.value===options.item && sameMapping && !scheduleChange){
      try {await save({action:"policy",links:[options.revision],...mode()});}
      catch(err){status.textContent=describe(err);}
      finally{btn.disabled=false;}
      return;
    }
    const payload={action:"bind",tool_id:tool.id,version:tool.version,target:target.value,
      ...(options.card?{}:{edit_link:options.revision??null}),
      ...(Object.keys(mapping).length?{mapping}:{}),
      scope:area?.value||"chat",revision:data.revision,confirm:true,...mode(),
      schedules:[...choices].filter(([,c])=>c.checked).map(([id])=>id),
      ...(account.value?{item:account.value}:{label:label.value,category:category.value})};
    if(choices.size && !confirm("예약 "+choices.size+"건 중 "+payload.schedules.length+"건 적용 · "+(choices.size-payload.schedules.length)+"건 제외\n"+(data.items.find(i=>i.id===options.item)?.label||"미연결")+" → "+(account.selectedOptions[0].value?account.selectedOptions[0].text:label.value)+"\n계정이 바뀌면 제외한 예약은 보류됩니다. 변경할까요?")){
      btn.disabled=false;return;
    }
    if(!account.value)payload.values=take();
    try {await save(payload);}
    catch(err){status.textContent=describe(err);}
    finally{delete payload.values;btn.disabled=false;}
  };
  host.replaceChildren(form);
  vaultDropdowns(host);
}
function vaultPanel(toolId){
  const panel=node("details","tool-extensions vault-panel");
  const heading=node("summary","","계정 연결 및 사용 승인");
  const body=node("div","vault-editor");
  panel.append(heading,body);
  let epoch=0;
  const refresh=async()=>{
    const key=++epoch;
    body.replaceChildren();
    if(!panel.open)return;
    const status=node("p","muted","보관함 확인 중…");body.append(status);
    try{
      const data=await api(vaultPath);
      if(key!==epoch||!panel.isConnected)return;
      const copy=(l)=>data.tools.find(t=>t.id===l.tool_id);
      const name=(l)=>[copy(l)?.name||"이전 도구",l.target,copy(l)?.scopes.find(x=>x.id===l.scope)?.name||"서비스"].join(" · ");
      const rows=data.tools.filter(t=>t.id===toolId);
      status.textContent=rows.length?"저장된 비밀값은 다시 표시하지 않습니다.":"계정 입력을 선언한 도구가 없습니다.";
      const actions=node("div","vault-editor"),editor=node("div");
      body.append(actions,editor);
      async function save(change){
        try{
          await api(vaultPath,"POST",{revision:data.revision,...change});
          for(const p of document.querySelectorAll(".vault-panel"))p.dispatchEvent(new Event("vault-refresh"));
        }catch(e){status.textContent=describe(e);throw e;}
      }
      for(const t of rows)actions.append(cardButton(t.name+" 계정 연결",()=>vaultBind(editor,data,t,save)));
      const search=vaultField(body,"계정 검색 · 별칭 또는 카테고리");
      const selected=new Set();
      const batch=node("div","vault-editor"),list=node("div","vault-editor");body.append(batch,list);
      const policy=vaultMode(batch);
      vaultDropdowns(batch);
      function submit(body){save(body).catch(()=>{});}
      for(const [key,label] of [["policy","선택한 승인 방식 적용"],["detach","선택 연결 해제"]]){
        batch.append(cardButton(label,()=>{
          if(selected.size && confirm(selected.size+"개 연결 · "+label+"할까요?")) submit({action:key,links:[...selected],...policy()});
        }));
      }
      function draw(){
        list.replaceChildren();selected.clear();
        for(const i of data.items){
          const links=data.links.filter(l=>l.item===i.id && l.tool_id===toolId);
          if(!links.length||!(i.label+" "+i.category).toLowerCase().includes(search.value.toLowerCase()))continue;
          const group=node("section","vault-editor");
          group.append(node("strong","",i.category+" · "+i.label),node("small","muted",i.last_use?"마지막 사용 "+new Date(i.last_use*1000).toLocaleString():"사용 기록 없음"));
          const plans=data.schedules.filter(s=>s.item===i.id && s.tool_id===toolId);
          for(const l of links){
            const wrap=node("label");
            const check=node("input");check.type="checkbox";
            check.onchange=()=>check.checked?selected.add(l.revision):selected.delete(l.revision);
            wrap.append(check,document.createTextNode(" "+name(l)+" · "+(l.review?"재승인 필요":grantNames[l.mode])));
            group.append(wrap);
            if(copy(l))group.append(cardButton("계정 변경 · 승인 설정",()=>vaultBind(editor,data,copy(l),save,l)));
          }
          for(const s of plans)group.append(node("p","muted","예약 · "+s.title+(s.blocked?" · 계정 연결 필요":"")));
          list.append(group);
        }
        batch.hidden=!list.querySelector("input[type=checkbox]");
      }
      search.oninput=draw;draw();
    }catch(err){
      if(key!==epoch||!panel.isConnected)return;
      status.textContent=describe(err);
      body.append(cardButton("다시 시도",refresh));
    }
  };
  panel.addEventListener("vault-refresh",refresh);
  panel.addEventListener("toggle",refresh);
  return panel;
}

function approvedPackagesPanel(generation) {
  const panel=node("details","tool-extensions sdk-library");
  const header=node("summary","","승인된 패키지");
  panel.append(header);
  panel.ontoggle=async()=>{
    if(!panel.open)return;
    const content=node("div","","패키지 확인 중…");
    panel.replaceChildren(header,content);
    try{
      const {items}=await api("/v1/tool-library/packages");
      if(!content.isConnected || generation!==libraryGeneration)return;
      const byHash=new Map(items.map(p=>[p.digest,p.name+" "+p.version]));
      header.textContent="승인된 패키지 · "+byHash.size+"개";
      content.replaceChildren();
      for(const [hash,title] of byHash)content.append(node("p","",title+" · "+hash));
    }catch(error){content.textContent=describe(error);}
  };
  return panel;
}

const vaultSettings = (() => {
  const settings=el("chat-settings"), tabs=el("vault-tabs"), body=el("vault-body");
  const actions=el("vault-actions"), backButton=el("chat-settings-back");
  const dialog=el("vault-dialog"), editor=el("vault-form-body");
  const feedback=el("vault-feedback"), submit=el("vault-submit");
  const labels={username:"사용자 이름",password:"비밀번호",api_key:"API 키",
    access_token:"액세스 토큰",ssh_key:"SSH 키",certificate:"인증서",custom:"사용자 지정"};
  const channels={general:"일반",instant:"Instant",schedule:"예약",service:"서비스"};
  let active=null, data=null, generation=0, saving=false;
  const tools=new Map(), accounts=new Map();

  function icon(name,label,fn) {
    return window.actionIcon(cardButton("",fn),name,label);
  }
  function linkName(link) {
    const tool=tools.get(link.tool_id);
    const scope=tool?.scopes.find(s=>s.id===link.scope)?.name || (link.scope==="chat"?"일반 · Instant":"서비스");
    return [tool?.name||"이전 도구",link.target,scope].join(" · ");
  }
  function editable(link) {
    return tools.get(link.tool_id)?.scopes.some(s=>s.id===link.scope);
  }
  function grant(link) {
    if(!editable(link))return "연결 사용 불가";
    if(link.review)return "재승인 필요";
    if(link.mode!=="conditional")return grantNames[link.mode];
    const rule=link.conditions;
    return "조건부 승인 · "+(channels[rule.channel]||"전체")+" · "+rule.field+" = "+rule.equals;
  }
  function heading(title,...controls) {
    const row=node("div","vault-heading");
    row.append(node("h3","",title),...controls);
    body.append(row);
  }
  function row(host,title,description,...controls) {
    const line=node("div","vault-row"), content=node("div");
    content.append(node("strong","",title),node("small","muted",description));
    line.append(content,...controls);
    host.append(line);
    return line;
  }
  function empty(host,message) {
    host.append(node("p","muted",message));
  }

  function layout() {
    const view=!compactSettings.matches?"split":active?"detail":"menu";
    // Rotation must not push a tab above an open editor. Reconcile after dismissal.
    if(!dialog.open){
      const hasDetail=modalHistoryStack.at(-1)==="vault-detail";
      if(view==="detail" && !hasDetail)pushModalHistory("vault-detail");
      if(view==="split" && hasDetail)popModalHistoryFor(["vault-detail"]);
    }
    settings.dataset.vaultView=view;
    el("chat-settings-title").textContent=view==="detail"?active.textContent:settingsTitles.vault;
    backButton.setAttribute("aria-label",view==="detail"?"Secret 및 Key 목록으로 돌아가기":"설정 목록으로 돌아가기");
    if(view==="split" && !active)select(tabs.firstElementChild);
  }
  function select(tab) {
    active?.removeAttribute("aria-current");
    active=tab;
    tab.setAttribute("aria-current","page");
    layout();
    if(compactSettings.matches)el("chat-settings-title").focus({preventScroll:true});
    if(data)render();
    else void load();
  }
  function clear() {
    generation++;
    data=active=null;
    tools.clear();
    accounts.clear();
    tabs.querySelector("[aria-current]")?.removeAttribute("aria-current");
    body.replaceChildren();
    actions.replaceChildren();
  }
  function reset() {
    clear();
    delete settings.dataset.vaultView;
    backButton.setAttribute("aria-label","설정 목록으로 돌아가기");
  }
  function back(fromHistory) {
    const inTab=settings.dataset.vaultView==="detail";
    if(!fromHistory)popModalHistoryFor([inTab?"vault-detail":"chat-settings-panel"]);
    if(inTab){
      const tab=active;
      clear();
      layout();
      tab.focus();
      return;
    }
    if(compactSettings.matches)setSettingsView(null);
    else void showChatSettingsPanel(defaultSettingsPanel);
    el("vault-settings-nav").focus();
  }
  async function load(message="") {
    const current=++generation;
    data=null;
    actions.replaceChildren();
    body.replaceChildren(node("p","muted","보관함 확인 중…"));
    try {
      const snapshot=await api(vaultPath);
      if(current!==generation)return;
      data=snapshot;
      tools.clear();
      accounts.clear();
      for(const tool of data.tools)tools.set(tool.id,tool);
      for(const item of data.items)accounts.set(item.id,item);
      render();
      if(message){
        const status=node("span","muted vault-notice",message);
        status.role="status";
        actions.prepend(status);
      }
    } catch(error) {
      if(current!==generation)return;
      body.replaceChildren(node("p","danger-text",(message?message+" ":"")+describe(error)));
      actions.append(cardButton("다시 조회",()=>load()));
    }
  }
  function render() {
    body.replaceChildren();
    actions.replaceChildren();
    body.scrollTop=0;
    ({items:showItems,links:showLinks,usage:showUsage})[active.dataset.vault]();
  }

  // The editor owns one history entry and discards all secret inputs when closed.
  function dismiss(fromHistory=false) {
    if(saving){
      if(fromHistory)pushModalHistory("vault-dialog");
      return;
    }
    if(!dialog.open)return;
    dialog.close();
    editor.replaceChildren();
    feedback.textContent="";
    if(fromHistory)layout();
    else if(compactSettings.matches && modalHistoryStack.at(-2)!=="vault-detail"){
      modalHistoryStack[modalHistoryStack.length-1]="vault-detail";
      top.history.replaceState({...top.history.state,modal:"vault-detail"},"");
    }else popModalHistoryFor(compactSettings.matches?["vault-dialog"]:["vault-dialog","vault-detail"]);
  }
  dialog.oncancel=e=>{e.preventDefault();dismiss();};
  el("vault-cancel").onclick=()=>dismiss();
  function edit(title,action,destructive=false) {
    el("vault-heading").textContent=title;
    feedback.textContent="";
    submit.textContent=action;
    submit.classList.toggle("danger-text",destructive);
    submit.hidden=false;
    submit.disabled=false;
    const form=node("form","vault-editor");
    form.id="vault-form";
    form.autocomplete="off";
    form.onsubmit=e=>e.preventDefault();
    editor.replaceChildren(form);
    editor.scrollTop=0;
    if(!dialog.open){
      dialog.showModal();
      pushModalHistory("vault-dialog");
    }
    el("vault-heading").focus({preventScroll:true});
    return form;
  }
  async function save(change,message) {
    if(saving)return;
    saving=true;
    submit.disabled=el("vault-cancel").disabled=true;
    feedback.textContent="저장 중…";
    try {
      await api(vaultPath,"POST",{revision:data.revision,...change});
    } catch(error) {
      feedback.textContent=describe(error);
      if(error.code==="vault_changed"){
        submit.disabled=true;
        feedback.textContent="목록이 변경됐습니다. 취소한 뒤 새로고침하세요.";
      } else submit.disabled=false;
      return;
    } finally {
      delete change.values;
      saving=false;
      el("vault-cancel").disabled=false;
    }
    dismiss();
    document.querySelectorAll(".vault-panel[open]").forEach(p=>p.dispatchEvent(new Event("vault-refresh")));
    void load(message);
  }
  function refreshButton() {
    return icon("reload","보관함 새로고침",()=>load());
  }
  function showItems() {
    heading("비밀값 목록",icon("add","비밀값 신규 등록",()=>editItem()),refreshButton());
    empty(body,"저장한 원문은 다시 표시하지 않습니다.");
    const search=vaultField(body,"계정 검색 · 별칭 또는 카테고리");
    const list=node("div");
    body.append(list);
    function draw() {
      list.replaceChildren();
      const query=search.value.trim().toLowerCase();
      for(const item of data.items){
        if(!(item.label+" "+item.category).toLowerCase().includes(query))continue;
        const types=item.fields.map(f=>labels[f.kind]).join(", ");
        const remove=icon("remove",item.label+" 삭제",()=>removeItem(item));
        remove.classList.add("danger-text");
        row(list,item.label,item.category+" · "+types,
          icon("edit",item.label+" 상세 정보 및 수정",()=>editItem(item)),remove);
      }
      if(!list.childElementCount)empty(list,query?"검색 결과가 없습니다.":"등록된 비밀값이 없습니다. 위의 + 버튼으로 등록하세요.");
    }
    search.oninput=draw;
    draw();
  }
  function impact(form,item) {
    const links=data.links.filter(l=>l.item===item.id);
    const plans=data.schedules.filter(s=>s.item===item.id);
    form.append(node("strong","","연결 "+links.length+"개 · 예약 "+plans.length+"건"));
    for(const link of links)empty(form,linkName(link)+" · "+grant(link));
    for(const plan of plans)empty(form,"예약 · "+plan.title);
  }
  function removeItem(item) {
    const form=edit("비밀값 삭제","삭제",true);
    form.append(node("strong","",item.label));
    empty(form,"비밀값을 삭제하면 연결이 해제되고 관련 예약이 보류됩니다. 삭제한 값은 복구할 수 없습니다.");
    impact(form,item);
    form.onsubmit=e=>{
      e.preventDefault();
      void save({action:"delete",item:item.id,confirm:true},"비밀값을 삭제했습니다.");
    };
  }
  function newFields(form) {
    const fields=node("div"), entries=new Map();
    const bar=node("div","vault-heading");
    const plus=icon("add","필드 추가",()=>append("password"));
    bar.append(node("strong","","비밀값 필드"),plus);
    form.append(bar,fields);
    function update() {
      plus.disabled=entries.size>=12;
      for(const entry of entries.values())entry.remove.disabled=entries.size===1;
    }
    function append(initial) {
      const block=node("section"), line=node("div","vault-heading"), grid=node("div","vault-grid");
      const remove=icon("remove","필드 삭제",()=>{
        block.remove();
        entries.delete(block);
        update();
      });
      const kind=vaultField(grid,"종류",initial,Object.entries(labels));
      const id=vaultField(grid,"필드 ID");
      id.pattern="[a-z][a-z0-9_]{0,47}";
      id.maxLength=48;
      id.required=true;
      id.title="영문 소문자로 시작하고 소문자, 숫자, 밑줄만 사용하세요.";
      const value=node("div");
      const name=node("strong");
      line.append(name,remove);
      block.append(line,grid,value);
      fields.append(block);
      const entry={kind,id,remove};
      entries.set(block,entry);
      function setKind() {
        const taken=[...entries.values()].filter(e=>e!==entry).map(e=>e.id.value);
        let number=1;
        id.value=kind.value;
        while(taken.includes(id.value))id.value=kind.value+"_"+(++number);
        name.textContent=labels[kind.value];
        remove.setAttribute("aria-label",remove.title=name.textContent+" 필드 삭제");
        value.replaceChildren();
        entry.take=vaultValues(value,[{id:"value",label:"값",kind:kind.value,purpose:name.textContent}]);
      }
      kind.onchange=setKind;
      setKind();
      vaultDropdowns(block);
      update();
      return block;
    }
    append("username");
    append("password");
    return ()=>{
      const rows=[...entries.values()];
      if(new Set(rows.map(e=>e.id.value)).size!==rows.length){
        feedback.textContent="필드 ID가 중복됩니다.";
        return null;
      }
      return {fields:rows.map(e=>({id:e.id.value,kind:e.kind.value})),
        values:Object.fromEntries(rows.map(e=>[e.id.value,e.take().value]))};
    };
  }
  function editItem(item) {
    const form=edit(item?"상세 정보 및 수정":"비밀값 신규 등록",item?"변경 저장":"저장");
    const grid=node("div","vault-grid");
    form.append(grid);
    const label=vaultField(grid,"계정 별칭",item?.label||"");
    const category=vaultField(grid,"카테고리",item?.category||"일반");
    label.required=category.required=true;
    label.maxLength=80;
    category.maxLength=48;
    let read;
    if(item){
      empty(form,"바꿀 값만 입력하세요. 비워 둔 값은 유지됩니다. 비밀번호 이외의 값을 바꾸면 연결을 다시 승인해야 하며 관련 예약이 보류됩니다.");
      const values=node("div","vault-grid");
      form.append(values);
      const take=vaultValues(values,item.fields,true);
      read=()=>({item:item.id,confirm:true,values:take()});
      // Show affected connections only when changing a value that needs reapproval.
      const affected=node("div");
      form.append(affected);
      const inputs=[...values.querySelectorAll("input,textarea")];
      form.addEventListener("input",()=>{
        affected.replaceChildren();
        if(inputs.some((input,i)=>input.value && item.fields[i].kind!=="password"))impact(affected,item);
      });
    }else{
      empty(form,"별칭, 카테고리, 필드 ID는 목록에 표시됩니다. 비밀값은 값 칸에만 입력하세요. 저장한 뒤 도구 연결 관리에서 연결할 수 있습니다.");
      read=newFields(form);
    }
    form.onsubmit=e=>{
      e.preventDefault();
      if(saving)return;
      const changes=read();
      if(changes)void save({action:item?"replace":"create",label:label.value,category:category.value,...changes},
        item?"변경 사항을 저장했습니다.":"저장했습니다. 아직 도구에 연결되지 않았습니다.");
    };
  }
  function chooseTool() {
    const form=edit("신규 연결","연결");
    submit.hidden=true;
    const list=node("div","settings-group");
    for(const tool of tools.values()){
      if(!tool.scopes.length)continue;
      const button=cardButton(tool.name,()=>bind(tool));
      button.className="settings-nav-item";
      button.append(node("small","muted",tool.fields.map(f=>f.label).join(", ")));
      list.append(button);
    }
    if(!list.childElementCount)empty(form,"비밀값을 사용할 수 있는 도구가 없습니다.");
    form.append(list);
  }
  function bind(tool,link) {
    edit(link?"연결 정보 수정":"신규 연결",link?.review?"저장 및 재승인":link?"변경 저장":"저장 및 연결");
    vaultBind(editor,data,tool,change=>save(change,link?"연결 설정을 저장했습니다.":"도구에 연결했습니다."),link||{});
    const form=editor.querySelector("form");
    form.id="vault-form";
    form.querySelector('[type="submit"]').hidden=true;
    form.querySelector('[role="status"]').setAttribute("aria-live","polite");
  }
  function showLinks() {
    const selected=new Set();
    const detach=cardButton("연결 해제",()=>editSelection([...selected],false));
    detach.classList.add("danger-text");
    const policy=cardButton("승인 방식 변경",()=>editSelection([...selected],true));
    const count=node("span","vault-selection");
    count.setAttribute("aria-live","polite");
    const warning=node("span","danger-text");
    warning.role="status";
    function sync() {
      actions.querySelector(".vault-notice")?.remove();
      const blocked=[...selected].some(link=>link.review || !editable(link));
      count.textContent=selected.size+"개 선택";
      detach.disabled=!selected.size;
      policy.disabled=!selected.size || blocked;
      warning.textContent=blocked?"사용 가능한 연결만 선택해야 승인 방식을 바꿀 수 있습니다.":"";
    }
    heading("연결 "+data.links.length+"개",icon("add","신규 연결",chooseTool),refreshButton());
    empty(body,"연필로 계정과 승인 방식을 수정하거나 여러 연결을 선택해 한꺼번에 변경하세요.");
    if(!data.links.length){
      empty(body,"연결된 도구가 없습니다.");
      return;
    }
    const search=vaultField(body,"연결 검색 · 도구, 대상 ID 또는 계정");
    const list=node("div");
    body.append(list);
    function draw() {
      list.replaceChildren();
      selected.clear();
      sync();
      const query=search.value.trim().toLowerCase();
      for(const link of data.links){
        const account=accounts.get(link.item).label;
        const name=linkName(link);
        if(!(name+" "+account).toLowerCase().includes(query))continue;
        const tool=tools.get(link.tool_id);
        const wrap=node("div","vault-row"), info=node("label");
        const checkbox=node("input");
        checkbox.type="checkbox";
        checkbox.onchange=()=>{
          if(checkbox.checked)selected.add(link);
          else selected.delete(link);
          sync();
        };
        const text=node("span");
        text.append(node("strong","",name),node("small","muted",account+" · "+grant(link)));
        info.append(checkbox,text);
        wrap.append(info);
        if(editable(link)){
          wrap.append(icon("edit",name+" 연결 정보 수정",()=>bind(tool,link)));
        }else{
          text.append(node("small","vault-review","연결 해제만 가능합니다."));
        }
        list.append(wrap);
      }
      if(!list.childElementCount)empty(list,"검색 결과가 없습니다.");
    }
    search.oninput=draw;
    actions.append(warning,count,detach,policy);
    draw();
  }
  function editSelection(links,policy) {
    const form=edit(policy?"승인 방식 변경":"연결 해제",policy?"적용":"연결 해제",!policy);
    for(const link of links)row(form,linkName(link),accounts.get(link.item).label+" · "+grant(link));
    let read=()=>({});
    if(policy){
      const initial=links.length===1?links[0]:{};
      read=vaultMode(form,initial.mode,initial.conditions);
      empty(form,"수동은 매번 확인하고, 조건부는 입력값과 범위가 일치할 때만 자동 승인합니다. 자동은 비밀값 사용을 매번 확인하지 않습니다.");
      vaultDropdowns(form);
    }else{
      empty(form,"선택한 연결을 해제하면 관련 예약이 보류됩니다. 보관함의 값은 유지됩니다.");
      for(const plan of data.schedules){
        if(links.some(l=>l.scope==="chat" && l.tool_id===plan.tool_id && l.target===plan.target))empty(form,"예약 · "+plan.title);
      }
    }
    form.onsubmit=e=>{
      e.preventDefault();
      void save({action:policy?"policy":"detach",links:links.map(l=>l.revision),...read()},
        policy?"승인 방식을 변경했습니다.":"연결을 해제했습니다.");
    };
  }
  function showUsage() {
    heading("사용 현황",refreshButton());
    empty(body,"마지막 사용은 도구에 값을 전달한 시각입니다. 인증 성공 여부는 도구의 실행 결과에서 확인하세요.");
    body.append(node("h4","","마지막 사용 기록"));
    if(!data.items.length)empty(body,"등록된 비밀값이 없습니다.");
    for(const item of [...data.items].sort((a,b)=>(b.last_use||0)-(a.last_use||0))){
      row(body,item.label,item.last_use?new Date(item.last_use*1000).toLocaleString():"사용 기록 없음");
    }
    body.append(node("h4","","연결된 예약"));
    if(!data.schedules.length)empty(body,"연결된 예약이 없습니다.");
    for(const plan of data.schedules){
      const state=plan.blocked?"계정 연결 필요":plan.status==="paused"?"일시중지":
        plan.next_run_at?"다음 실행 "+new Date(plan.next_run_at*1000).toLocaleString():"다음 실행 없음";
      row(body,plan.title,[accounts.get(plan.item)?.label||"연결 해제",tools.get(plan.tool_id)?.name,
        plan.target,state].filter(Boolean).join(" · "));
    }
  }
  for(const tab of tabs.children)tab.onclick=()=>select(tab);
  return {enter(){layout();el("chat-settings-title").focus({preventScroll:true});},layout,reset,back,dismiss};
})();

const sdkBrowser = (() => {
  const dialog = el("chat-settings");
  const list = el("sdk-list");
  const detail = el("sdk-detail");
  const backButton = el("chat-settings-back");
  let selectFirst = null;
  let selected = null;

  function layout() {
    const previous = dialog.dataset.sdkView;
    const mode = !compactSettings.matches ? "split" : selected ? "detail" : "menu";
    if (mode === "detail" && previous !== "detail") pushModalHistory("sdk-detail");
    if (mode === "split" && previous === "detail") popModalHistoryFor(["sdk-detail"]);
    dialog.dataset.sdkView = mode;
    el("chat-settings-title").textContent = settingsTitles.sdk;
    backButton.setAttribute("aria-label", mode === "detail" ? "SDK 목록으로 돌아가기" : "설정 목록으로 돌아가기");
    if (mode === "split" && !selected) selectFirst?.();
  }

  function select(button, item) {
    selected?.removeAttribute("aria-current");
    selected = button;
    button.setAttribute("aria-current", "page");
    const table = node("table");
    const title = node("caption", "", item.name);
    const body = node("tbody");
    table.append(title, body);
    const add = (label, value) => {
      if (!value) return;
      const row = node("tr");
      const header = node("th", "", label);
      header.scope = "row";
      row.append(header, node("td", "", value));
      body.append(row);
    };
    add("설명", item.description);
    add("지원 채널", item.channels?.join(" · "));
    add("적용 범위", item.scope);
    add("사용 정책", item.policy);
    if (typeof item.first_use === "boolean") {
      add("최초 실행 확인", (item.first_use ? "이 키의 확인 대상입니다." : "이 SDK만으로는 확인을 요청하지 않습니다.") +
        " 일반·Instant에서 도구별 자동 승인과 계정 사용 승인은 별도로 적용됩니다.");
    }
    add("호출 규격", item.contract);
    detail.replaceChildren(table);
    detail.scrollTop = 0;
    if (compactSettings.matches) {
      layout();
      detail.focus({preventScroll:true});
    }
  }

  let allBuiltins = [];
  let activeNs = "all";
  let queryText = "";
  const searchInput = el("sdk-search");
  const nsTabs = el("sdk-ns-tabs");

  function sdkNamespace(name) {
    const parts = String(name || "").split(".");
    return parts.length >= 3 ? parts[1] : "core";
  }

  function renderSdkList() {
    const q = queryText.trim().toLowerCase();
    const filtered = allBuiltins.filter(item => {
      if (activeNs !== "all" && sdkNamespace(item.name) !== activeNs) return false;
      if (!q) return true;
      return item.name.toLowerCase().includes(q)
        || String(item.summary || item.description || "").toLowerCase().includes(q);
    });
    if (!filtered.length) {
      list.replaceChildren(node("p", "muted", "일치하는 SDK 함수가 없습니다."));
      selectFirst = null;
      return;
    }
    list.replaceChildren(...filtered.map(item => {
      const button = node("button", "settings-nav-item", item.name);
      button.type = "button";
      button.dataset.sdk = item.name;
      button.setAttribute("aria-controls", detail.id);
      if (selected && selected.dataset.sdk === item.name) {
        button.setAttribute("aria-current", "true");
        selected = button;
      }
      button.onclick = () => select(button, item);
      return button;
    }));
    selectFirst = () => {
      if (list.firstElementChild && filtered[0]) select(list.firstElementChild, filtered[0]);
    };
  }

  function renderNsTabs() {
    if (!nsTabs) return;
    const seen = new Set();
    const groups = ["all"];
    for (const item of allBuiltins) {
      const ns = sdkNamespace(item.name);
      if (!seen.has(ns)) { seen.add(ns); groups.push(ns); }
    }
    nsTabs.replaceChildren(...groups.map(ns => {
      const btn = node("button", "pill-tab" + (ns === activeNs ? " active" : ""), ns === "all" ? "전체" : ns);
      btn.type = "button";
      btn.setAttribute("role", "tab");
      btn.setAttribute("aria-selected", String(ns === activeNs));
      btn.onclick = () => {
        activeNs = ns;
        renderNsTabs();
        renderSdkList();
      };
      return btn;
    }));
  }

  if (searchInput) {
    searchInput.addEventListener("input", () => {
      queryText = searchInput.value;
      renderSdkList();
    });
  }

  async function enter() {
    const status = node("p", "muted", "SDK 목록을 불러오는 중…");
    status.role = "status";
    list.replaceChildren(status);
    layout();
    el("chat-settings-title").focus({preventScroll:true});
    try {
      const {items} = await api("/v1/tool-library/sdk");
      if (!status.isConnected) return;
      allBuiltins = items.filter(item => item.kind === "builtin");
      if (!allBuiltins.length) {
        status.textContent = "등록된 내장 SDK가 없습니다.";
        return;
      }
      activeNs = "all";
      queryText = "";
      if (searchInput) searchInput.value = "";
      renderNsTabs();
      renderSdkList();
      list.scrollTop = 0;
      layout();
    } catch (error) {
      if (!status.isConnected) return;
      status.textContent = describe(error);
      list.append(cardButton("다시 시도", enter));
    }
  }

  function reset() {
    delete dialog.dataset.sdkView;
    selectFirst = null;
    selected = null;
    allBuiltins = [];
    activeNs = "all";
    queryText = "";
    if (searchInput) searchInput.value = "";
    if (nsTabs) nsTabs.replaceChildren();
    list.replaceChildren();
    detail.replaceChildren();
    backButton.setAttribute("aria-label", "설정 목록으로 돌아가기");
  }

  function back(fromHistory) {
    const inDetail = dialog.dataset.sdkView === "detail";
    if (!fromHistory) popModalHistoryFor([inDetail ? "sdk-detail" : "chat-settings-panel"]);
    if (inDetail) {
      const previous = selected;
      if (previous) previous.removeAttribute("aria-current");
      selected = null;
      layout();
      if (previous) previous.focus();
      return;
    }
    if (compactSettings.matches) setSettingsView(null);
    else void showChatSettingsPanel(defaultSettingsPanel);
    el("sdk-settings-nav").focus();
  }
  window.showChatSettingsPanel = showChatSettingsPanel;
  return {enter, layout, reset, back};
})();

async function loadToolLibrary() {
  if (libraryPending) return;
  const generation = ++libraryGeneration;
  libraryListeners?.abort();
  libraryListeners = new AbortController();
  const tree = el("library-tree");
  const state = el("library-state");
  el("library-state").hidden=false;
  el("library-select").hidden=el("library-batch").hidden=true;
  el("library-body").hidden = true;
  el("diagnose-all").disabled = true;
  state.textContent = "도구를 확인하고 있습니다…";
  try {
    const report = await api("/v1/tool-library");
    if (generation !== libraryGeneration) return;
    librarySettings = report.configuration;
    const previous=catalog;
    const c=catalog={report,rows:new Map(),filters:previous?.filters||{},page:previous?.page||"list",selecting:false};
    const shares=el("library-shares");
    shares.replaceChildren(node("summary","","서버 공용 도구"));
    shares.ontoggle=()=>{if (shares.open) void refreshShares();};

    optimizationPanel(report.optimization,generation);

    const extensionPanel=node("details","tool-extensions");
    extensionPanel.append(node("summary","","도구 설치 기록"));
    el("library-installs").replaceChildren(extensionPanel,approvedPackagesPanel(generation));
    extensionPanel.addEventListener("toggle",async()=>{
      if(!extensionPanel.open)return;
      const list=node("div");
      extensionPanel.replaceChildren(extensionPanel.firstChild,list);
      try{
        const data=await api("/v1/tool-library/proposals");
        for(const p of data.proposals || []) {
          const state=p.status==="installed"?"설치 완료":"설치 거부";
          list.append(node("p","",p.name+" · "+state+" · 요청 채널 "+(p.channel==="general"?"일반 대화":p.channel==="instant"?"Instant":p.channel)+(p.error?" · "+(errors[p.error]||p.error):"")+" · "+p.id));
        }
        if(!list.childElementCount)list.textContent="설치 기록이 없습니다.";
      }catch(error){list.textContent=describe(error);}
    });
    libraryBatch(report,generation);
    const labels = {missing_skill:"연결된 스킬 누락", invalid_manifest:"도구 선언 오류",
                    invalid_connection:"서비스 연결 또는 이름 충돌", definition_mismatch:"도구 정의 불일치", alias_mismatch:"호출 이름 불일치"};
    el("library-warnings").replaceChildren(...report.issues.map(issue =>
      node("p", "danger-text", [labels[issue.code] || issue.code, issue.skill_id, issue.service].filter(Boolean).join(" · "))));
    state.textContent=report.issues.length?"스킬·서비스 구성 오류 "+report.issues.length+"건 · 검증 및 최적화에서 확인하세요.":"";
    tree.replaceChildren();
    configureFilters(c);
    for(const tool of report.tools)buildToolRow(c,tool,generation);
    diagnosticPanel(report,generation);
    el("library-body").hidden=false;
    selectLibraryPage(c.page);
    if(previous?.detail){
      const row=c.rows.get(previous.detail.tool.id);
      if(row){
        openToolDetail(row,row.panels.has(previous.tab)?previous.tab:"기본 정보",true);
        c.scroll=previous.scroll;
      }else{
        c.detail=previous.detail;
        closeToolDetail();
      }
    }
  } catch (error) {
    if(generation===libraryGeneration){
      resetToolLibrary();
      state.textContent=describe(error);
    }
  }
}
el("library-search").addEventListener("input", filterToolLibrary);
el("library-refresh").addEventListener("click", loadToolLibrary);
el("vault-settings-nav").addEventListener("click", () => void showChatSettingsPanel("vault"));
el("sdk-settings-nav").addEventListener("click", () => void showChatSettingsPanel("sdk"));
el("library-settings-nav").addEventListener("click", () => void goLibrary("skills"));
el("developer-preset").addEventListener("click", () => {
  el("service-editor-name").value = "개발 에이전트";
  el("service-editor-id").value = "terminal";
  if (serviceEditorCatalog.skills.some(item => item.id === "terminal") && !serviceEditorSkills.includes("terminal")) {
    serviceEditorSkills.push("terminal");
    renderServiceSkillBindings();
  }
  el("service-editor-runner").checked = true;
  notice("service-editor-status", "코드 실행에는 키 관리의 Runner 사용 허용과 서비스 실행 승인 권한이 필요합니다. AGENTS.md에 기본 개발 지침을 사용합니다.");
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
el("service-editor-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = el("save-service-editor");
  if (button.disabled) return;
  button.disabled = true;
  const entry = serviceEditorRecord;
  if (entry?.channel_type === "service_channel") {
    try {
      const saved = await api(sessionsAPI + "/" + encodeURIComponent(entry.session_id) + "/service-settings", "PATCH",
        { expected_revision: entry.revision });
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
  const chosenModel = el("service-editor-model").value;
  const changes = {
    backend: chosenModel.startsWith("claude:") ? "claude" : "codex",
    model: chosenModel.replace(/^claude:/, "") || "codex",
    ubuntu_runner: el("service-editor-runner").checked,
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
        ...changes, workspace: serviceDrafts, service_id: el("service-editor-id").value.trim(), display_name: el("service-editor-name").value.trim(),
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
// Clicks do not bubble across the split iframe. Both documents forward
// outside taps to the open drawer before a header action can run.
document.addEventListener("click", event => {
  const owner = panes.modalOwner;
  if (!panes.secondary || !owner || top.history.state?.modal !== "sidebar") return;
  if (owner === window && event.target.closest("#sidebar, #show-sessions, dialog")) return;
  if (owner.document.querySelector("dialog:modal")) return;
  event.preventDefault();
  event.stopPropagation();
  owner.dismissDrawer();
}, true);
el("drawer-backdrop").addEventListener("click", dismissDrawer);
document.addEventListener("click", (event) => {
  if (!event.composedPath().some((target) => target instanceof Element && target.matches(".setting-picker"))) closePicker();
  if (!event.target.closest("#sidebar, #show-sessions, dialog")) dismissDrawer();
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || document.querySelector("dialog[open]:not(.preview-viewer), .preview-viewer.is-full")) return;
  if (openPicker) {
    event.preventDefault();
    closePicker(true);
  } else if (intentTimeline.back()) event.preventDefault();
  else dismissDrawer();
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
  if (embeddedChat) popModalHistoryFor(["image-viewer"]);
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
  editor.placeholder = "";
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
        notice("fullscreen-editor-status", documentView.draft ? "초안에 적용했습니다. 상위 화면에서 저장하거나 생성하세요." : "저장했습니다.");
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

async function autoLogin() {
  loginButton.disabled = true;
  el("connection-error").hidden = true;
  el("signin-loading").hidden = false;
  try {
    await connect();
  } catch (error) {
    if (error.status === 401) {
      el("signin").hidden = false;
      el("signed-out-nav").hidden = false;
      el("login-form").hidden = false;
      el("signin-key-link").hidden = false;
    } else {
      el("app").hidden = true;
      el("connection-message").textContent = describe(error);
      el("connection-error").hidden = false;
    }
  } finally {
    el("signin-loading").hidden = true;
    loginButton.disabled = false;
  }
}

// Results are read independently of any selected chat. Reopening never submits a job.
const resultCenter=(()=>{
  const url=sessionsAPI+"/automation/inbox", storage="/v1/settings/general/storage";
  const alarm=el("show-results"), pane=el("result-center"), heading=el("center-title");
  const body=el("center-body"), footer=el("center-actions"), note=el("center-notice");
  let version=0;
  const when=t=>new Date(t*1000).toLocaleString("ko-KR",{month:"short",day:"numeric",hour:"2-digit",minute:"2-digit"});
  function badge(count) {
    alarm.dataset.count=count>99?"99+":String(count||"");
    alarm.setAttribute("aria-label","예약 실행 내역"+(count?" · 읽지 않음 "+count+"건":""));
  }
  function control(label,fn,css="") {
    const b=node("button",css,label);
    b.type="button";
    b.onclick=async()=>{
      b.disabled=true;
      try {await fn();} catch(e){note.textContent=describe(e);}
      finally{b.disabled=false;}
    };
    return b;
  }
  function page(title,back) {
    const stamp=++version;
    heading.textContent=title;
    body.replaceChildren();
    body.scrollTop=0;
    note.textContent="";
    footer.replaceChildren(control(back?"뒤로":"닫기",back||(()=>pane.close())));
    if(!pane.open){pane.showModal();pushModalHistory("result-center");}
    return ()=>pane.open&&stamp===version;
  }
  pane.onclose=()=>{version++;body.replaceChildren();popModalHistoryFor(["result-center"]);};
  async function change(action,selection) {
    if(action==="delete"&&!confirm((selection.through?"모든":"선택한")+" 실행 결과와 첨부 파일을 영구 삭제할까요? 예약은 유지됩니다."))return false;
    const result=await api(url,"POST",{action,...selection,confirm:action==="delete"});
    badge(result.unread);
    return true;
  }
  async function detail(id,back=()=>list()) {
    const current=page("예약 실행 결과",back);
    note.textContent="불러오는 중…";
    const item=await api(url+"/"+encodeURIComponent(id));
    if(!current())return;
    note.textContent="";
    body.append(node("p","muted",(item.failed?"실패":"완료")+" · "+when(item.ready)));
    const article=node("article","message assistant has-schedule-result"), text=node("div","content");
    body.append(article);article.append(text);
    renderMessage(text,item.message?.content||"실행 결과가 없습니다.");
    appendImages(article,item.message?.images||[],true);
    appendDownloads(article,item.message?.attachments);
    footer.append(control("결과 삭제",async()=>{if(await change("delete",{ids:[id]}))await back();},"danger-text"));
    await change("read",{ids:[id]});
  }
  async function list(filter="all",back=null) {
    const current=page("예약 실행 내역",back);
    const tabs=node("div","center-tabs"), feed=node("div","center-feed"), chosen=new Set();
    for(const [key,title] of [["all","전체"],["unread","읽지 않음"],["failed","실패"]]){
      const tab=control(title,()=>list(key,back));
      tab.setAttribute("aria-pressed",String(key===filter));tabs.append(tab);
    }
    const remove=control("선택 삭제",async()=>{
      if(chosen.size&&await change("delete",{ids:[...chosen]}))await list(filter,back);
    },"danger-text");remove.disabled=true;
    body.append(tabs,feed);
    let before=null;
    const more=control("더 보기",load,"settings-nav-item");
    async function load(){
      note.textContent="불러오는 중…";
      const data=await api(url+"?category="+filter+(before?"&before="+before:""));
      if(!current())return;
      note.textContent="";badge(data.unread);
      if(!before&&data.through){
        footer.append(control("모두 읽음",async()=>{await change("read",{through:data.through});await list(filter,back);}),remove);
        if(filter==="all")footer.append(control("전체 삭제",async()=>{
          if(await change("delete",{through:data.through}))await list(filter,back);
        },"danger-text"));
      }
      for(const item of data.data){
        const row=node("div","center-row list-row");
        const check=node("input","toggle-switch");check.type="checkbox";check.setAttribute("role","switch");check.setAttribute("aria-label",item.title+" 선택");
        check.onchange=()=>{
          if(check.checked&&chosen.size>=100){check.checked=false;note.textContent="한 번에 100건까지 선택하세요.";return;}
          if(check.checked)chosen.add(item.turn_id);else chosen.delete(item.turn_id);
          remove.disabled=!chosen.size;
        };
        const open=control("",()=>detail(item.turn_id,()=>list(filter,back)),"center-entry");
        const head=node("div","center-entry-head");
        head.append(node("strong","",item.title), node("span",item.failed?"badge-danger":"badge-sec",item.failed?"실패":"성공"));
        open.append(head, node("small","muted tabular",(item.seen?"":"● 읽지 않음 · ")+when(item.ready)+(item.files?" · 첨부":"")),
          node("span","",item.summary));
        row.append(check,open);feed.append(row);
      }
      if(!feed.childElementCount){
        feed.className="center-feed";
        const empty=node("div","card empty-state-card");
        empty.append(node("div","empty-state-icon","📭"),node("strong","","표시할 예약 실행 내역이 없습니다"),node("p","muted","예약된 도구나 자동 메시지가 실행되면 여기에 기록됩니다."));
        feed.append(empty);
      } else {
        feed.className="center-feed card-list";
      }
      before=data.before;
      if(before)body.append(more);else more.remove();
    }
    await load();
  }
  function meter(title,value,max,fn) {
    const row=control("",fn,"center-entry center-meter");
    const line=node("span","center-value");
    line.append(node("strong","",title),node("span","",value==null?"연결 확인":formatRunnerSize(value)));
    const bar=node("progress","disk-meter");
    bar.max=Math.max(max,1);bar.value=value||0;bar.setAttribute("aria-label",title);
    row.append(line,bar);return row;
  }
  async function accounts(){
    const current=page("저장공간 관리");
    note.textContent="용량 확인 중…";
    const data=await api(storage);
    if(!current())return;
    note.textContent=data.skipped?"보호 경로 또는 집계 한도를 넘은 항목이 있습니다.":"";
    const files=data.results+(data.workspace||0), total=data.chat+files+data.cache+(data.trash||0);
    const max=Math.max(data.chat,files,data.cache,data.trash||0);
    const runner=async(bin)=>{
      pane.close();
      await showChatSettingsPanel("task-runner");
      window.runnerFiles.location(data.channel,bin);
    };
    body.append(node("h3","","확인된 데이터 "+formatRunnerSize(total)),
      node("p","muted","현재 키의 대화와 파일 기준입니다. Ubuntu 시스템과 운영 로그는 제외합니다."),
      meter("대화 및 첨부 파일",data.chat,max,function sessionList(){
        page("대화 및 첨부 파일",accounts);
        for(const s of data.sessions) {
          const row=meter(s.name,s.bytes,data.sessions[0].bytes,()=>{
            page(s.name,sessionList);
            body.append(node("p","","대화 "+s.turns+"건 · "+formatRunnerSize(s.text_bytes)),
              node("p","","첨부 및 생성 파일 "+formatRunnerSize(s.file_bytes)),
              node("p","muted","최근 사용 "+when(s.last_used_at)+" · 유지되는 예약 "+s.reservations+"개"));
            if(s.busy||s.protected){note.textContent=s.busy?"작업 또는 승인 대기 중입니다.":"서비스 전용 대화입니다.";return;}
            const reload=async(deleted)=>{
              if(s.session_id===selected?.session_id){
                if(deleted&&!s.instant)newSession();else await openSession(s.session_id);
              }
              await loadSessions();await accounts();
            };
            if(s.file_bytes)footer.append(control("첨부 정리",async()=>{
              if(!confirm("시각화 카드와 보호된 입력을 제외한 이 대화의 첨부·생성 파일을 영구 삭제할까요?"))return;
              await api(storage,"POST",{action:"attachments",session_id:s.session_id,confirm:true});
              await reload(false);
            }));
            footer.append(control(s.instant?"Instant 기록 삭제":"대화 삭제",async()=>{
              if(!confirm(s.name+"의 대화 기록과 첨부 파일을 영구 삭제할까요? 예약과 예약 실행 결과는 유지됩니다."))return;
              await api(s.instant?sessionsAPI+"/instant/history":sessionPath(s.session_id),"DELETE");
              await reload(true);
            },"danger-text"));
          });
          row.append(node("small","muted",[s.session_id===selected?.session_id?"현재 대화":"",s.busy?"작업 중":"",when(s.last_used_at)].filter(Boolean).join(" · ")));
          body.append(row);
        }
      }),
      meter("생성 결과 및 작업공간",files,max,()=>{
        page("생성 결과 및 작업공간",accounts);
        body.append(meter("예약 실행 결과",data.results,files,()=>list("all",accounts)),
          meter("Task Runner · 워크스페이스",data.workspace,files,()=>runner(false)));
      }),
      meter("캐시 및 임시 데이터",data.cache,max,async()=>{
        if(!confirm("서비스 응답 캐시와 다시 생성할 수 있는 도구 색인을 비울까요?"))return;
        await api(storage,"POST",{action:"cache",confirm:true});await accounts();note.textContent="캐시를 비웠습니다.";
      }),
      meter("휴지통",data.trash,max,()=>runner(true)));
  }
  alarm.onclick=()=>list().catch(e=>note.textContent=describe(e));
  el("account-storage").onclick=()=>accounts().catch(e=>note.textContent=describe(e));
  return {badge,list,notify(id){if(/^turn_[a-f0-9]{32}$/.test(id))detail(id).catch(e=>note.textContent=describe(e));}};
})();

el("retry-connect").onclick = autoLogin;
if (!embeddedChat) void autoLogin();
