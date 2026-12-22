# Marui 인공지능 PWA 가이드

`LLMServer` 웹 서비스(`/conversions`, `/conversions/updates`, `/keys`, `/guides`)를 별도 네이티브 앱 없이 iOS, Android, PC에서 독립적인 PWA(Progressive Web App)로 설치·운영하기 위한 구조와 가이드를 정리합니다.

---

## 1. PWA 아키텍처

- **단일 Origin / 루트 스코프**: Caddy Reverse Proxy(`:5447`) 뒤에 단일 FastAPI(`app/main.py`)가 모든 웹 페이지와 API를 제공합니다.
- **Manifest**: `/manifest.webmanifest` (별칭 `/manifest.json`) — `scope: "/"`, `start_url: "/conversions"`, `display: "standalone"`.
- **Service Worker**: `/sw.js` (`Service-Worker-Allowed: /`) — 정적 아이콘·오프라인 화면 캐싱, 앱 JS/CSS Network First, 모든 `/v1/*` API·인증·SSE 스트리밍은 Network Only.
- **공통 PWA 런타임**: `/conversions/pwa.js`가 모든 내부 HTML 페이지에 로드되어 실행 모드(`standalone`/`browser`) 감지, SW 등록·업데이트 안내, `beforeinstallprompt` 처리, 오프라인 배너, 백그라운드 복귀(`visibilitychange`, `pageshow`, `online`) 이벤트를 통합 관리합니다.
- **테마 동기화**: `/conversions/theme.js`가 첫 페인트 전에 저장된 테마를 적용하고 `<meta name="theme-color">`를 해당 테마 배경색으로 동적 갱신합니다.

---

## 2. 플랫폼별 설치 방법

### iOS / iPadOS (Safari)
1. 기기에 서버의 **사설 CA 루트 인증서**가 신뢰 프로파일로 설치되어 있어야 합니다(`설정 → 일반 → 정보 → 인증서 신뢰 설정`).
2. Safari에서 `https://<서버주소>:5447/conversions`로 접속합니다.
3. 공유 버튼(`□↑`) → **홈 화면에 추가**를 선택합니다.
4. **웹 앱으로 열기**가 켜져 있는지 확인한 뒤 **추가**를 누릅니다.
5. 홈 화면 아이콘으로 실행하면 주소창 없이 독립 앱으로 열리며, 채팅·키 관리·안내·업데이트 내역 페이지 이동도 앱 안에서 유지됩니다.

### Android (Chrome / Samsung Internet)
1. 기기에 서버의 **사설 CA 루트 인증서**가 사용자 인증서로 설치되어 있어야 합니다.
2. Chrome에서 `https://<서버주소>:5447/conversions`로 접속합니다.
3. **설정 → 세션 관리 → 일반 설정 → 앱 설치 (PWA)**의 **홈 화면에 앱 설치** 버튼을 누르거나, 브라우저 메뉴(`⋮`) → **앱 설치**를 선택합니다.
4. 지원 환경에서는 WebAPK 형태로 홈 화면과 앱 서랍에 등록됩니다.

### PC (Chrome / Edge 등)
1. 브라우저에서 `https://<서버주소>:5447/conversions`로 접속합니다.
2. 주소창 우측의 **앱 설치** 아이콘 또는 **설정 → 세션 관리 → 일반 설정 → 앱 설치 (PWA)**에서 설치합니다.

---

## 3. Manifest 설정 (`app/chat_web/manifest.webmanifest`)

| 항목 | 값 | 설명 |
| --- | --- | --- |
| `id` | `"/"` | 앱 고유 식별자 |
| `name` / `short_name` | `"Marui 인공지능"` / `"Marui AI"` | 전체/홈 화면 이름 |
| `start_url` | `"/conversions"` | 실행 시 기본 진입 페이지 |
| `scope` | `"/"` | 전체 서비스 경로 포함 |
| `display` | `"standalone"` | 브라우저 주소창·도구 모음 제거 |
| `background_color` / `theme_color` | `"#faf9f5"` | 초기 실행 배경색 (로드 후 `theme.js`가 동적 동기화) |

---

## 4. Service Worker 및 캐시 정책 (`app/chat_web/sw.js`)

| 대상 리소스 | 전략 | 비고 |
| --- | --- | --- |
| `/v1/*`, `/health`, `/sw.js`, `/conversions/update.md` | **Network Only** | 인증, API Key, 대화 내용, SSE 스트리밍은 절대 캐시하지 않음 |
| HTML 탐색 (`mode === "navigate"`) | **Network First** | 오프라인 시 `/offline.html` 표시, 인증 HTML은 캐시 미저장 |
| 앱 JS/CSS (`/conversions/app.js`, `style.css` 등) | **Network First** | 페이지를 새로 불러올 때 최신 코드 반영, 오프라인 시에만 캐시 폴백 |
| 아이콘·벤더·매니페스트 (`icon-*.png`, `markdown-it.js` 등) | **Cache First** | `install` 시 사전 캐시, `CACHE_VERSION` 변경 시 구 캐시 자동 정리 |

- 서버는 시작할 때 채팅 HTML, JavaScript, CSS와 공통 화면 파일에서 버전 값을 계산한다. 화면 파일만 변경돼도 /sw.js 응답이 바뀌어 이전 클라이언트의 업데이트 검사에서 감지할 수 있다. 정적 캐시의 CACHE_VERSION은 별도로 관리한다.
- 채팅 화면은 복귀·재연결 시와 화면이 보이는 동안 60초 간격으로 HEAD /conversions의 X-Marui-Chat-Build를 확인한다. 서비스 워커를 등록할 수 없는 브라우저도 이 경로를 사용한다. ‘나중에’를 누른 화면에는 같은 버전을 다시 안내하지 않는다. 다른 탭의 업데이트만으로 작성 중인 대화가 새로고침되지 않는다.
- **업데이트 적용**: 새 SW가 대기(`waiting`) 상태가 되면 강제 새로고침 대신 상단에 비침습 배너(`새 버전이 준비되었습니다 · 새로고침 / 나중에`)를 띄워 입력 중인 내용을 보호합니다.

---

## 5. 앱 아이콘 구성 및 변경 방법

- `app/chat_web/cat-touch-icon.png`: iOS Apple Touch Icon (`180×180`)
- `app/chat_web/icon-192.png`: Android PWA Icon (`192×192`, `purpose: "any"`)
- `app/chat_web/icon-512.png`: Android PWA Icon (`512×512`, `purpose: "any"`)
- `app/chat_web/icon-maskable-512.png`: Android Maskable Icon (`512×512`, `purpose: "maskable"`, Safe Zone 75% 중앙 배치 + `#FAF9F5` 여백)
- `app/home_web/favicon.ico`, `app/chat_web/cat-icon.svg`: Favicon

아이콘을 교체할 때는 위 파일을 갱신하고 `sw.js`의 `CACHE_VERSION`을 올린 뒤 컨테이너를 재빌드·배포합니다.

---

## 6. 내부 페이지 Navigation 정책

- `/conversions`, `/conversions/updates`, `/keys`, `/guides` 모두 동일 Origin과 `scope: "/"` 안에 있으며, 4개 HTML 모두 동일한 `<link rel="manifest">`와 `apple-mobile-web-app-capable`을 포함합니다.
- 내부 링크는 현재 앱 컨텍스트에서 이동하며(`target="_blank"` 미사용), 외부 `https://` 링크만 새 창/외부 브라우저로 엽니다.

---

## 7. HTTPS 및 보안 구성

- 기본 설정 예시는 `https://localhost:5447`을 제공합니다. LAN이나 외부 접속에는 Compose 포트, Caddy 사이트 주소와 인증서를 함께 설정합니다.
- Service Worker 및 WebAPK 설치는 **신뢰된 HTTPS(Secure Context)**를 요구하므로, 사설 CA 환경에서는 대상 기기에 루트 CA 인증서를 신뢰 등록해야 합니다.
- CSP(`app/main.py`)는 `worker-src 'self'; manifest-src 'self';`를 허용하면서도 기존 `default-src 'none'`, `SameSite=Strict`, `HttpOnly`, `Secure` 쿠키 정책을 그대로 유지합니다.

---

## 8. PWA 업데이트 및 캐시 초기화 방법

1. **서버 배포 후 업데이트**: 앱을 다시 열거나 백그라운드에서 복귀하면 SW가 자동으로 새 버전을 확인하고, 상단 배너의 **새로고침** 버튼으로 즉시 적용할 수 있습니다.
2. **수동 캐시 초기화**:
   - **Android Chrome**: 사이트 설정 → 저장용량 삭제 → 캐시 지우기
   - **iOS Safari**: 설정 → Safari → 고급 → 웹사이트 데이터에서 해당 호스트 데이터 삭제 후 재실행
   - **개발자 배포 시 강제 갱신**: `app/chat_web/sw.js`의 `CACHE_VERSION` 문자열을 증가시켜 배포하면 `activate` 단계에서 이전 캐시가 자동 삭제됩니다.

---

## 9. 플랫폼별 제약사항 및 향후 확장성

- **iOS**: 브라우저와 홈 화면 PWA의 쿠키·LocalStorage가 분리될 수 있으므로, PWA 최초 실행 시 Gateway 키를 한 번 다시 연결해야 합니다. 또한 `beforeinstallprompt`를 지원하지 않아 Safari 공유 메뉴로 수동 추가해야 합니다.
- **백그라운드 실행**: iOS/Android 모두 앱이 백그라운드로 전환되면 JS 타이머와 SSE 연결이 중단될 수 있습니다. 복귀 시 `visibilitychange` / `pageshow` / `online` 이벤트로 세션 상태와 진행 중인 턴을 자동 복구합니다.
- **Web Push 확장성**: `window.maruiPwa`에 `supportsNotifications()`, `supportsPush()`, `supportsBadge()` 기능 감지 헬퍼가 준비되어 있으며, `sw.js`에 `notificationclick` 핸들러 스캐폴드가 포함되어 있어 추후 VAPID 기반 Web Push를 쉽게 붙일 수 있습니다.

---

## 10. 문제 해결 가이드

- **홈 화면 추가 후에도 Safari 주소창이 보일 때**: 홈 화면 아이콘을 삭제한 뒤, iOS Safari에서 공유 → **홈 화면에 추가** 시 **웹 앱으로 열기**가 켜져 있는지 확인하고 다시 추가하세요.
- **Android에서 설치 버튼이 안 보일 때**: (1) 이미 설치되어 실행 중인지, (2) 기기에 사설 CA 루트 인증서가 신뢰 등록되어 있는지, (3) Chrome 일반 탭(시크릿 모드 제외)에서 접속했는지 확인하세요.
- **오프라인 화면이 계속 보일 때**: 네트워크 복구 후 **다시 시도** 버튼을 누르거나 앱을 완전히 닫고 다시 실행하세요.
