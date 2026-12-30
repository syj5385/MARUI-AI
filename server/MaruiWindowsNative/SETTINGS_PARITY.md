# Windows settings · Android and web comparison plan

Baseline [main 429b0d1](https://github.com/syj5385/MARUI-AI/commit/429b0d1) and [PR #79](https://github.com/syj5385/MARUI-AI/pull/79). This plan covers the 16 shared settings entries. The [earlier inventory](UI_PARITY.md) retains the original findings.

## Reference and decision rules

Use Android Native for Korean wording, group order, actions, validation, default values and navigation. Use the web layout when there is room for simultaneous navigation and details. Keep the Windows certificate picker, tray delivery and keyboard access. Exclude Android device collection, launcher and APK administration.

- The Android fixtures use Robolectric API 35 and a Korean 390 × 844 viewport. Compare the current [settings rows](../MaruiAndroidNative/app/src/test/java/kr/marui/chat/DrawerSettingsTest.java), [subpages](../MaruiAndroidNative/app/src/test/java/kr/marui/chat/SettingsParityTest.java), [links](../MaruiAndroidNative/app/src/test/java/kr/marui/chat/VaultLinksTest.java) and [notifications](../MaruiAndroidNative/app/src/test/java/kr/marui/chat/PushSettingsTest.java).
- The web checks use the local [settings UI](../app/chat_web/index.html), [panel navigation](../app/chat_web/app.js), [runner](../app/chat_web/runner.js), [skills](../app/chat_web/skills.js) and [schedules](../app/chat_web/schedules.js) in Chromium at 390 and 1220 CSS pixels. The fixtures use synthetic data and blocked external requests.
- The [Windows tests](tests/MaruiWindowsNative.Tests/WindowsViewTests.cs) render controls from the app, using a stub Gateway. Check the captured images and click paths in addition to the build status. Counts and examples vary by fixture.

## Current work in PR #79

The settings hub and its main subpages are embedded. The drawer now sizes 설정 to the label. The outer Windows title bar remains available. The embedded panel has only its own back arrow, title and close icon. Several compact forms and confirmations still use owned WPF dialogs. The current 600 DIP card needs an adaptive detail layout for wide content.

## Batch A · shared navigation and execution tools

### 1. Shell and shared rows

- [ ] Keep one settings host and navigation stack. Render compact pickers and forms in the same host. Retain only actual system file selection as a native picker. The top-level close action dismisses settings. Back and Esc pop one layer before returning to chat.
- [ ] At 640 DIPs or less, use one full-width panel. Above that, use an inset card with 20 DIP corners. For wide lists, reserve approximately 216 DIPs for navigation when both columns fit. Adapt to available content width and font size. Preserve selection, scroll, pending inputs and keyboard focus on resize.
- [ ] Use a 52 DIP heading area, 16 DIP side margins, grouped rows around 50 DIPs high and icon targets at least 44 DIPs. Leave space between the drawer’s compact 설정 button and the separate update/key buttons. In forms, keep the footer visible while only the body scrolls.
- [ ] Test opening from the drawer, Ctrl+, and calendar. Count application windows, reject duplicate chrome and verify focus returns to the caller.

### 2. Task Runner and Tool Runner

- [ ] Task Runner currently mixes metrics, channel state, file access and maintenance. Start with 상태 보기 → 파일 탐색기 → 폴더별 용량 as three sibling rows. For files and usage open 접속 채널 → 일반 대화. On wide layouts, show the selected row and detail together.
- [ ] 상태 보기 needs an Ubuntu Runner 저장공간 heading, refresh, percentage, total, progress bar, used/free values, reserved bytes, connection switch and timestamp. Keep destructive maintenance in storage management with impact review and exact confirmation.
- [ ] Tool Runner needs 공용 실행 슬롯, ring and legend, 내 대기 작업, 최장 대기 and update time. Verify 10-second refresh, disconnect, denied access, stale responses, tab changes and timer disposal.

### 3. Secret 및 Key

- [ ] Replace the current tab-first entry with 비밀값 목록 → 도구 연결 관리 → 사용 현황 as sibling rows. Match Android search, add and refresh icons, two-line summaries, edit pencil, delete action and empty state.
- [ ] Preserve masked input, account labels, categories and field types. Keep capture protection during editing. Never include real secrets in fixtures, screenshots or logs.
- [ ] Match account and tool filtering, field mapping, conditional and per-use policies, affected schedules, approval changes and link-only renewal. Preserve revisions. After uncertain delivery, read state before any further submission.

## Batch B · skills, scheduling and remaining settings

### 4. 스킬 라이브러리 and Gateway SDK

- [ ] Use a single horizontally scrollable pill row in this order — 내 스킬, 실행 도구, 세션 스킬, 공용 도구, 설치 관리, 검증 및 최적화, 기본 설정. Keep the selected tab visible. Move create and import actions into the plus menu beside refresh.
- [ ] Show skill name, source, tool and file counts, 기본 or 설치 badge and chevron. Keep file-tree edits and full-screen Markdown editing. Confirm replacements and check revision conflicts.
- [ ] 실행 도구 needs selection, verification, search, collapsible filters, sorting, group controls and count summaries. Replace raw technical fields with labeled 기본 정보, 사용 설정, 실행 and 버전 관리 views where applicable. Preserve filters on return.
- [ ] Add dedicated session, sharing, package, maintenance and diagnostics views. In Gateway SDK, filter by namespace, then show signatures, parameters and examples. Verify permission-dependent actions and failed loads.

### 5. 예약 및 자동 메시지, 알림 설정 and calendar

- [ ] Preserve Android’s four entries — 예약 관리, 실행 설정, 예약 실행 내역 and Gateway 실행 기록. Web groups records differently. Keep the inbox and Gateway run history separate. Use session and status filters, plus and refresh controls, a date-ordered list and per-row actions.
- [ ] Match 예약 추가 / 예약 수정 field order, notification defaults, type-specific inputs, model dropdown and full-screen content editing. Reveal only relevant repeat inputs. Keep 한국 시간 and a visible save footer. Confirm run, pause, resume and delete. A failed result delivery must never rerun the scheduled tool.
- [ ] Keep 실행 설정 separate from notifications. Match enabled, chat management, missed run handling, retries and retention. Verify reload, validation and preservation of unrelated preferences.
- [ ] Group 알림 수신, 알림 종류, 소리와 미리보기, 알림 조건 and 방해 금지. Move PC reception, status and 테스트 알림 보내기 behind the device row. Keep the six server categories, failure and seen-message conditions, start/end times and exceptions. Preserve web push. Compare Android’s save flow and rollback on error with Windows’ current per-toggle writes.
- [ ] Test result badge, unread and failed filters, pagination, details, attachment download and bounded deletion. Check month changes, personal/tool filters, overlap confirmation, one/future/all scopes, date boundaries and logout.

### 6. Remaining pages and acceptance

- [ ] 일반 설정 and 대화 세션 — match model/effort selection, storage drill-down, network access by role, memory tree, language and permission document editing. Preserve unsaved changes on validation failure.
- [ ] 일반 옵션, 글꼴, 테마 and 채팅창 — compare limits, font samples, licenses, palette selection, RGB and HEX synchronization, card sample and follow-font behavior. Verify immediate preview and reopening.
- [ ] 친구 관리, 실험실 and 개선 요구사항 — compare profile, received/sent tabs, search and shared roles, permission switches, paging, writing and duplicate prevention.
- [ ] Capture narrow, threshold, restored and desktop layouts. Inspect long Korean labels, 100/125/150/200% scale, light and dark themes, keyboard focus, IME, loading, empty, error, offline and pending saves. Document exact differences that remain.

## Verification cadence

Commit each stage and push after stages 3 and 6 of this plan to the same open PR. On failure fix the affected stage, rerun and inspect the resulting images. Record the commit, fixture, viewport, expected and observed behavior and evidence for each accepted page. Keep live-account, physical-device and high-DPI checks separate from CI.
