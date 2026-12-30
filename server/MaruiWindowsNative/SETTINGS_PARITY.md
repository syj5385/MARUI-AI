# Windows settings implementation plan after the web walkthrough

Reviewed on 2026-12-31 KST. The current baseline is [main f0d63e5](https://github.com/syj5385/MARUI-AI/commit/f0d63e5) after #79, #81 and #82. This replaces the initial screen sample as the implementation plan. Retain [UI_PARITY.md](UI_PARITY.md) for the historical inventory.

## Evidence and scope

The walkthrough used the real [chat web page](../app/chat_web/index.html), its CSS and JavaScript in Chromium with local assets, synthetic records and intercepted requests. It opened the drawer and clicked 설정 and all 15 menu rows plus 로그아웃 at 390 and 1220 CSS pixels. Additional narrow passes used widths from 412 to 490. The first passes preceded #81. The updated menu and 채팅창 were checked again after that merge. The Windows target has 16 rows because it retains 글꼴. The six group headings stay in Android order.

A click confirms that an interaction was exercised. A captured request confirms client submission only. The fixtures do not persist a real account, execute a tool or change a live schedule. Some early fixtures omitted fields. Repeat tests with populated data supersede incomplete snapshots. Native file pickers were opened and cancelled. Permission grants, real archive import, actual clipboard contents, PWA installation, device delivery, destructive maintenance, conflict recovery and all account-dependent variants still require separate checks. The administrator key page reached via 변경 is outside chat settings.

**Implementation rule.** Keep the wording and interaction order of Android Native. Use the web layout to adapt to desktop space. Keep the Windows tray, certificates and keyboard paths. Preserve the existing API and ownership of each setting. Mark differences explicitly when Android and web diverge.

## Observed interactions to reproduce

These are client-side observations from the click tests. Each row is a Windows acceptance case. Request paths below are relative to `/v1`. Any sample changes were intercepted before reaching a server.

| Route and action | Observed web result | Required Windows check |
| --- | --- | --- |
| Settings at 640 → 641 CSS px | Full-width menu becomes an inset dialog. Task Runner replaces global navigation with local rows next to the selected pane. | Change the layout without clearing the navigation stack or reissuing a write. |
| Resize 390 → 640 → 641 → 1220 → 390 | Typed values survived in proxy, permissions, schedule title, vault alias, tool search, runner search and feedback. No horizontal overflow at the outer dialog in these samples. | Check all seven fields and the caret. Verify the inner form separately. |
| Esc in the schedule, vault and permission editors | The parent settings dialog stayed open. The feedback editor returned to its own list. | Close one layer, restore the triggering row and retain the conversation draft. |
| 일반 설정 → 저장공간 관리 → 대화 및 첨부 파일 → session | Separate attachment cleanup and session deletion controls. Cleanup calls `POST /settings/general/storage`. | Re-read the correct session. Do not delete scheduled results with a conversation. |
| 일반 설정 → default and auxiliary model | Model-specific effort ticks changed and issued `PUT /settings/general`. The network editor also has its own save and cancel. | Rebuild choices on model change. Test with and without operator access. |
| 대화 세션 → document and permissions | Markdown view → edit → done used `PUT /settings/memory/documents/MEMORY.md`. The standalone permission editor used `PUT /settings/workspace-permissions`. | Keep file and permission revisions independent. |
| 예약 관리 → add and edit | A valid sample posted to `/sessions/{sid}/schedules`. Edits used PUT. Both active and paused rows had distinct action menus. | Verify each save, pause, resume, deletion and manual run exactly once. |
| 도구 직접 실행 → Runner 파일 선택 | A filename opened details. Checking a single file exposed 도구 입력으로 선택, field name, Base64 choice, update permission and deselect. | Preserve the file reference across modal layers. Adding and removing a review step must leave the main arguments intact. |
| 예약 관리 → expanded row → 실행 결과 알림 | Both active and paused examples used a per-schedule PUT. | Keep per-schedule delivery independent of notification preferences. |
| 실행 설정 → toggle enablement and chat management → 저장 | Neither toggle wrote immediately. Save sent one `PUT /sessions/automation/settings`. | Keep the footer visible and disable duplicate saves. |
| 알림 설정 → sound and quiet hours | Switches and committed time edits submitted immediately. A simulated HTTP 503 showed a warning but left the changed sound switch visible. | Show an unsaved or reverted state on failure. Do not display success until acknowledged. |
| 실행 기록 → 예약 실행 내역 | Filters, item detail, selection, more, read and delete used the inbox. Purge used `DELETE /sessions/automation/runs`. | Ensure clearing a history never runs a tool or empties the other history. |
| 일반 옵션 → attachment limit | The slider submitted `PUT /settings/general/attachment-limit`. Card and theme previews were local. | Distinguish account and device changes in the UI. |
| 스킬 라이브러리 → edit, share, restore | Editing a file returned to preview before skill save. Installation required consent for a duplicate name. Source review, approval, withdrawal and version restore had separate actions. | Test `PUT /skills`, `PUT /tool-library/shares` and `POST /tool-library/restore` independently. |
| Secret 및 Key → edit alias, delete, change approval, detach | All four dialogs submitted `POST /tool-library/vault` with different actions. | Verify the selected account and link IDs, impact notice and cancel behavior. |
| Gateway SDK → search and select | The list filtered locally after `GET /tool-library/sdk`. Selecting a function changed the detail. | Keep namespace and search when returning. |
| Task Runner → 상태 보기 and file actions | Switching connection sent a PUT. Maintenance presented a separate confirmation. Checking files changed the available actions. | Never execute maintenance when merely opening or dismissing the dialog. |
| Tool Runner → refresh | The chart, legend and age were visible without entering file management. | Stop background requests on navigation and logout. |
| 친구 관리, 실험실 and 개선 요구사항 | Search → request, received/sent actions, the context switch and public feedback posted to distinct endpoints. | Test owner and guest restrictions and block duplicate submission. |

## 1 · Settings host, drawer and navigation

- [ ] Extend [SettingsPanel.cs](src/MaruiWindowsNative.App/Views/SettingsPanel.cs). Retain the compact left-aligned 설정 button and two separate right-hand actions. The gap must not be clickable. Open from the drawer and Ctrl+, without creating a second taskbar entry or a system title bar. Preserve the main window controls.
- [ ] The web uses a 40rem breakpoint. Start Windows at 640 DIPs, then test actual available width and font metrics. In narrow mode show the grouped menu first. Open one full-width page per selection. On desktop, start on 일반 설정 with a left rail approximately 216 DIPs wide. Grow the existing 600 DIP card when needed. Keep rounded corners, selected-row tint, row dividers, section spacing and consistent margins.
- [ ] The web hides the global navigation for 예약, Secret, SDK and Runner pages. Replace it with their local navigation, keeping at most two columns. Give each column its own scrollbar. Preserve the active record, drafts, filters, focus and scroll when changing width.
- [ ] Use one back stack for details, help, forms and confirmations. Back and Esc dismiss one layer. Close returns to the caller. Fixed headers and decision footers surround a scrollable body. Only platform file selection needs a system picker. Use theme dropdowns, hover feedback and visible keyboard focus. Test the bottom option and the last form control with long Korean labels.

## 2 · 실행 환경

Compare [runner.js](../app/chat_web/runner.js) with [RunnerSettings.cs](src/MaruiWindowsNative.App/Views/RunnerSettings.cs). The web menu reads Ubuntu Runner 상태 and Tool Runner 슬롯. Its detail headings and the Android menu use Task Runner and Tool Runner. Use those Android labels.

- [ ] Task Runner currently collects actions on one screen. Start with 상태 보기, 파일 탐색기 and 폴더별 용량. Display storage percentage, total, used, available and reserved space, refreshed time and the 일반 대화 connection switch with its consequence notice. Keep 파일 관리, 비우기 and 완전 초기화 distinct. Show impact, require the prescribed text, and check state after uncertain delivery.
- [ ] File explorer needs channel, parent, search, sort by name/size/date, refresh and trash. Replicate selection actions and per-row menus. Verify folder creation, upload, download, UTF-8 editor, attach to chat, rename, copy, move, ZIP, properties, protection, delete, restore and permanent removal. Check read-only, busy, empty and paged views. Folder totals navigate into the selected location. The file picker for schedules returns to the originating editor.
- [ ] Tool Runner needs a slot ring with used/free legend, waiting count, longest wait, timestamp and refresh. Keep the 10-second refresh active only on this page. Check switch-away, close, lost connection and stale replies.

## 3 · Secret 및 Key

Compare [vault navigation and editors](../app/chat_web/app.js) with [VaultSettings.cs](src/MaruiWindowsNative.App/Views/VaultSettings.cs).

- [ ] Replace the tab-first layout with 비밀값 목록, 도구 연결 관리 and 사용 현황. Each entry opens a full row on narrow screens. A wide local rail keeps the current selection. Match icon-only add, refresh, edit and delete controls, search, two-line row summaries and empty states.
- [ ] Test creation and editing with alias, category and add/remove field actions. Cover 사용자 이름, 비밀번호, API 키, 액세스 토큰, SSH 키, 인증서 and 사용자 지정. Distinguish an unchanged blank field from a missing required value. Keep masking and capture protection. Show affected tools and schedules before deletion or reapproval.
- [ ] Exercise new and existing account selection, target, scope, mapping, search, multi-select, detach and approval changes. Reveal channel, field and matching value only for 조건부 승인. Keep 수동 승인 and 자동 승인 distinct. Show last use separately from authentication success. Preserve revisions and reconnect only the selected links.

## 4 · 스킬 라이브러리 and Gateway SDK

Compare [skills.js](../app/chat_web/skills.js) and the catalog in [app.js](../app/chat_web/app.js) with [LibrarySettings.cs](src/MaruiWindowsNative.App/Views/LibrarySettings.cs).

- [ ] Keep the following seven tabs in a single horizontal strip with the selection visible. Return to the previous search, sort, selection and scroll position after closing a detail.
- [ ] 내 스킬 — move create/import under the plus menu. Display name, origin, tool count and file count. Open the file tree, Markdown preview and full-screen editor. Cover add/rename/delete, save, cancel, dirty state, backup, export, ZIP/folder preview and replacement confirmation.
- [ ] 실행 도구 — search, collapsible kind/channel/state/sort/group filters, reset, count, batch selection, verification and load policy. Match the row menu and 기본 정보, 사용 설정, 실행 and 기록 panels. Include source, time limit, automatic recovery, connection, arguments, versions, changed files, restore and cancellation.
- [ ] 세션 스킬 — group tools by session and skill. Show source and the consequences of promotion before registration. 공용 도구 — distinguish import review, operator review, publishing, rejection, withdrawal and installed copies. 설치 관리 — separate installation history and approved packages.
- [ ] 검증 및 최적화 — separate diagnostics, inactive and duplicate groups, the seven optimization switches and explicit optimization. 기본 설정 — retry count and first-use approvals. Preserve protection and read-only states.
- [ ] Gateway SDK — search function names and explanations, filter namespace and open a structured detail with supported channels, scope, policy, first-use condition, contract and any supplied examples. Replace the generic catalog view.

## 5 · 예약 및 자동 메시지, 알림 설정 and calendar

Compare [schedules.js](../app/chat_web/schedules.js) and the result center with [AutomationSettings.cs](src/MaruiWindowsNative.App/Views/AutomationSettings.cs) and [ResultCenterWindow.cs](src/MaruiWindowsNative.App/Views/ResultCenterWindow.cs).

- [ ] Web has 예약 관리, 실행 설정 and 실행 기록. The latter links to the result inbox. Keep Android’s four sibling rows 예약 관리, 실행 설정, 예약 실행 내역 and Gateway 실행 기록. Replace the centered text buttons with grouped, full-width rows and chevrons.
- [ ] Filter by session and status. Expand a dated record to copy its ID, switch result delivery or open the session. Verify pause, resume, edit, delete and run now, including confirmation, busy state and refresh. Do not submit twice.
- [ ] Add/edit in the same host with a pinned save footer. Preserve target, name, result notification choice, type, content, Korea time and recurrence order. New records default to 받기. Preserve legacy unset values on unrelated edits. Test once, daily, weekdays, weekly, monthly, interval, day selection, end and run limit. AI 작업 adds model selection. 도구 직접 실행 adds search, schema, JSON, clock substitution, Runner input field and encoding, file update permission, review goal, max steps, search permission and follow-up tools.
- [ ] 실행 설정 uses an explicit save. Validate enablement, chat management, missed-run policy, 0–5 retries and 1–365 retention days. Keep unrelated alert settings intact.
- [ ] 예약 실행 내역 has 전체, 읽지 않음 and 실패 filters, unread badge, paged results, attachment detail, read-all, selected deletion (up to 100), single and bounded bulk deletion. Gateway history keeps category, failed/retry filter, detail, open chat and purge. A result delivery retry must never rerun the tool.
- [ ] 알림 설정 groups reception, six categories, sound/preview, failure/seen conditions and quiet hours with exceptions. Distinguish this PC, shared Gateway settings and browser push. Put local status and test delivery on the PC row. The web immediately sends changes including committed time edits. Android uses a save flow. Follow Android for shared preferences with dirty state, retry and rollback. Retain device-specific behavior and preserve web subscriptions.
- [ ] Check calendar entry and return, month/date boundaries, personal/tool filters, overlap confirmation and occurrence scopes separately. Calendar access from outside settings is a pending integration test.

## 6 · Remaining settings and regression checks

- [ ] 일반 설정 — show model-dependent reasoning sliders for primary and auxiliary models, help and automatic defaults. Limit network editing to authorized users. Keep proxy, PyPI, Docker and npm values behind an editor with save/cancel. Storage drills into conversations and attachments, generated results and workspace, cache and trash. Separate file cleanup from conversation deletion. Omit browser installation on Windows.
- [ ] 대화 세션 — language selection, document tree, left-aligned Markdown, edit icon, full-screen source and permission document. Preserve revisions and unsaved text on failure.
- [ ] 일반 옵션 — live 14–22 px text sample and 1–500 MB server attachment limit. 글꼴 remains a native page with preview and licenses. 테마 — 11 palettes, recommended accents, custom color, chip background, HEX sync and reset. 채팅창 — 40–100% width, 12–24 px card text and follow-screen reset. Since #81 the messenger/timeline choice belongs to 새 대화 시작. Do not restore a global style switch.
- [ ] 친구 관리 — name editing destination, search, send, received/sent tabs, accept/reject/cancel and shared conversation roles, open and delete. 실험실 — separate shared AI context switch and its explanation. 개선 요구사항 — newest first, refresh, more, public audience warning, counter, cancel and submit once. 로그아웃 clears account-local views and timers.
- [ ] At 390, 639, 640, 641, 900 and 1220 DIPs check light/dark, 100/125/150/200% scaling, keyboard, IME, long labels, empty, error, denied and loading states. Use synthetic records for automated images. Inspect images for clipping as well as asserting hit areas, focus and post-click requests. Retest sent files in both chat formats after sizing changes.

## Implementation record

Stages 1–3 were verified on [Windows](https://github.com/syj5385/MARUI-AI/actions/runs/52781976379) with 80 passing tests. The 900 DIP screenshot exposed a clipped 예약 및 자동 메시지 label. The next batch increases the rail width, wraps long labels and applies the app scrollbar to the custom menu class.

The [second Windows run](https://github.com/syj5385/MARUI-AI/actions/runs/52784269730) passed 80 tests, startup, resize and installer checks. Screenshot review identified clipping on the lab switch at 390 DIPs. The follow-up moves setting switches to the right, wraps their labels and adds a bounds assertion.

Stages 4–6 add the library, SDK, scheduling, result and settings flows. The Windows fixture visits each menu at 390 and 900 DIPs and checks the 640/641 boundary. Unchecked items above are acceptance targets, not a claim of physical-device verification. The Runner attachment destination is the active primary conversation. Native file selection, capture protection, privileged operations, live delivery and non-default display scaling need separate validation.

## Delivery

Commit separately at each stage. After stages 3 and 6 push to the same open PR, verify that each expected job ran, inspect captured screens, fix regressions and continue after passing. Keep manual merge ownership. Record device-only checks separately. No model prompt, tool definition, account data or Gateway change is needed for this plan.

### Phase 10 regression scope

Compare 일반 옵션, 채팅창, 테마, Gateway SDK and Tool Runner against Android settings and the web reference. Check all 16 settings destinations at 390, 639, 640, 641, 900 and 1220 DIPs in the Windows fixture. Verify that a drag sends one attachment-limit update, a rejected update restores the last acknowledged value and a subsequent edit succeeds. Check 63% card width, font reset, theme switching, combined SDK filters and queue duration. Web-only browser installation and push controls stay platform-specific. Use synthetic data. Physical mixed-DPI movement, Korean IME and live service writes require separate verification.
