# 마루이 LLMServer

Android timeline chat groups local phone schedule results under the question that created the schedule, including schedules created in follow-ups. Older results can be linked if the matching schedule still has the original turn ID. Unlinked results remain visible separately.

Chat opens with the latest 30 turns. Scroll up near the top to load the previous 30 without losing your reading position. Timeline chat loads 30 topics by last activity, keeping each original question and its follow-ups together. A long topic can contain more than 30 turns. This affects display only. Model context, stored history and memory rules stay unchanged.

Use + on the left of a timeline reply to attach photos or files. Each thread keeps its own draft, separate from new topics. Select a pending file’s remove control to detach it. Incoming AI replies keep the current editor active.

In Settings → 채팅창, adjust AI 답변 줄간격 and 사용자 요청 줄간격 independently from 90% to 160%. Each device saves its own values. 줄간격 초기화 restores both to 100%. Conversation pinning uses the dedicated Gateway pin action on updated servers.

When linking a vault account, choose manual (default), conditional or automatic secret approval. Automatic approval applies to future uses of the link. Tool execution approval is separate. Temporary secrets have no persistent policy.

Windows uses neutral switches and contrast-aware calendar dates. In the Windows app, select part of an AI answer and press Ctrl+C to paste Markdown text into another editor. Windows settings Back moves to the parent. The new topic button sits below the timeline and notification cards have black outlines.

Timeline follow-up questions use a theme-colored line. After secure input, the answer continues under the same topic without an extra user question. Clarification replies stay in that topic. Windows shows the Marui icon and name, animated dots, elapsed time and the current step until the run finishes.

[9-1 스킬 유형 선택과 개발 안내 검증](docs/S91_VALIDATION.md) · [개발 요청 10건](docs/S91_CASES.csv) · [비교 결과](docs/S91_RESULTS.csv)

[8-4 일반 대화 50문항과 다중 사용자 승인 실험](docs/S84_VALIDATION.md) · [문항별 비교 대시보드](docs/S84_DASHBOARD.html)

[R-7 일반 대화 검증 결과](docs/R7_VALIDATION.md) · [50문항 비교 대시보드](docs/R7_DASHBOARD.html)

[R-8 Plan 인식과 가계부 조회 검증](docs/R8_VALIDATION.md) · [가계부 10문항 비교](docs/R8_BUDGET.csv)

일반 대화에서 진행 안내 뒤에 여러 줄로 작성된 Plan도 기존 승인 설정에 따라 처리합니다. 가계부 스킬의 [사용 지침 예시](examples/skill-guides/budget/references/tool-usage.md)는 저장 도구가 검증한 위치와 내역을 재사용하고, 확인할 수 없는 저장 결과는 미확인으로 안내합니다. 기존 키에는 예시 파일이 자동으로 설치되지 않습니다.

## 일반 대화의 Plan 선택

[7-2C-2A 검증 기록](docs/C2A_VALIDATION.md) · [7-2C-1과 50문항 비교](docs/C2A_DASHBOARD.html)

한 가지 답을 위한 연속 조회와 비교는 모델이 같은 대화 턴에서 처리할 수 있습니다. 독립된 결과물이나 별도의 확인 단계가 필요하면 Plan을 사용할 수 있습니다. 직접 Plan을 켜면 실행 전 계획을 검토하고 승인합니다. 도구 권한과 개별 작업 승인은 별도로 유지합니다.

선행 결과가 짧은 텍스트이고 마지막 단계가 도구 없는 분석이면 분석 뒤에 함께 검토할 수 있습니다. 단일 텍스트 결과가 이미 충분하면 검토와 서버 확인을 거쳐 해당 응답을 그대로 표시합니다. 도구 실행이나 첨부·출처·저장 기록이 있으면 기존 종합 절차를 사용합니다.

## 일반 대화 지침 전달

[7-2C-3B·4 종합 검증](docs/C4_VALIDATION.md) · [50문항 대시보드](docs/C4_DASHBOARD.html) · [추가 13문항](docs/C4_SCENARIOS.csv)

일반 Codex 대화는 별도 설정이 없는 개인 일정 도구 4개와 스킬 개발 도구를 필요할 때 불러옵니다. 사용자가 저장한 노출 방식과 비활성화 상태는 우선합니다. 보조 모델이 제안한 도구는 주 모델이 선택하며, 후보가 없을 때도 검색할 수 있습니다. 권한과 버전은 실행 직전에 확인합니다. 일반 대화에 이미 연결된 스킬은 기존 설정을 유지합니다.

스킬 개발 시 도구 개발 기능의 requests에서 제공하는 템플릿에 요청별 실행법과 검증 예시를 작성하세요. 자주 쓰는 공통 절차는 references/tool-usage.md에 공개 가능한 텍스트로 1,000자 이내로 작성합니다. 문서가 너무 길면 본문 대신 경로가 전달되고 스킬 검토에 안내가 표시됩니다.

[7-2C-3A 검증 기록](docs/C3A_VALIDATION.md) · [50문항 비교](docs/C3A_DASHBOARD.html) · [도구별 크기](docs/C3A_TOOLS.csv)

일반 Codex 대화에서 모델에 등록할 기본 도구의 설명과 입력 규격을 줄였습니다. 실행용 입력 검증, 승인과 스킬 설정은 유지합니다. 기존 대화는 다음 사용 시 서버가 공개 대화 ID를 유지한 채 이전 대화 기록을 복원하고 내부 스레드의 도구를 한 번 갱신합니다.

[7-2C-1 측정 보고서](docs/C1_VALIDATION.md) · [R-9와 50문항 비교](docs/C1_DASHBOARD.html)

도구를 찾을 때 화면에 제공된 도구와 현재 요청의 실행 규격을 먼저 활용합니다. 식별자만 있으면 규격을 조회하고, 필요한 도구가 없을 때 검색합니다. 일반 대화에서 등록된 도구 설명이나 실행 안내에 같은 내용이 있으면 검토된 기본 문구만 모델 입력에서 생략합니다. 키별 지침 원문과 사용자가 수정한 문구는 그대로 유지합니다.

## 일반 대화 저장 구조와 업그레이드

Gateway DB 버전 59부터 스킬별 설정은 키 소유자와 스킬 ID 단위로 저장합니다. 스킬 이름을 바꿔도 설정은 유지됩니다. 스킬을 삭제하면 해당 설정이 삭제되며, 같은 이름의 새 스킬로 자동 이전되지 않습니다. [설정 이전과 검증 기록](docs/R5_SKILL_SETTINGS.md)을 참고하세요.

Gateway DB 버전 58에서 대화 이력, 진행 보고, 토큰 집계는 일반 Plan의 `plan_steps`를 직접 참조합니다. 일반 대화의 주·보조 모델 설정과 키에 연결한 스킬은 그대로 유지합니다.

**업그레이드 전에 DB와 키별 파일, 암호화 키를 일관된 시점에 백업하세요.** 버전 58은 서비스 전용 등록, 상태, 캐시, 가계부 전용 초안 등을 저장하던 테이블을 삭제합니다. 이전 전용 대화와 하위 메시지는 DB에 보관하고 목록과 실행에서 제외합니다. 기존 전용 예약은 취소되며 일반 대화로 권한이나 예약을 옮기지 않습니다. 이전 서버로 돌아가려면 백업을 함께 복원하세요.

[DB 전환·검증 및 업무별 하드코딩 조사](docs/R4_STORAGE_AUDIT.md) · [R-3 서비스 종료 기록](docs/R3_GENERAL_ONLY.md) · [R-2 공통 기능 분리](docs/R2_GENERAL_CHAT.md)

## 보조 모델 선택

설정 → 일반 설정 → 기본 모델에서 **보조 모델**과 추론 강도를 선택하면 같은 키의 모든 대화에 다음 보조 호출부터 적용됩니다. **주 모델 따르기**는 각 대화의 모델과 추론 강도를 그대로 사용합니다. 별도 모델을 선택한 뒤 **자동**을 고르면 그 모델의 기본 강도를 사용합니다. 다른 공급자를 선택하면 의도·기억 선택, 제목 생성, 요약, 예약·계획 검토, 도구 보정과 별도 추론에 필요한 내용이 그 공급자에게 전달됩니다.

기존 서버를 업데이트하면 Gateway가 시작할 때 보조 모델 설정에 필요한 열을 확인하고 누락된 열만 추가합니다. 기존 대화와 모델 설정은 유지되며, 보조 모델을 지정하지 않은 키는 주 모델을 따릅니다.

## 대화 기록과 알림

기존 고정 대화는 **이전 대화**라는 일반 대화로 열립니다. 메시지, 첨부 파일, 대화 링크와 예약은 같은 ID로 유지됩니다. 일반 대화와 같은 이름 변경·삭제·만료 규칙이 적용됩니다. 새 대화를 시작하려면 대화 목록에서 **＋ 새 대화 시작**을 누르세요.

개인 일정 알림과 예약 결과는 캘린더 옆 자명종의 **예약 실행 내역**에서 확인하세요. 기기 알림은 알림 설정과 방해 금지 시간을 따릅니다. 일반 대화에서 사용할 수 없었던 도구와 계정은 자동으로 허용되지 않습니다. 기존 예약에 필요한 권한이 없으면 연결 상태를 확인하세요.

## 의도 칩으로 대화 읽기

In both 메신저형 and 타임라인형, the cat logo and 마루이 identify assistant replies, including follow-ups. Copying a reply copies only its content.

Web, Android and Windows align the intent chip, answer and follow-up editor within equal left and right margins. Nested replies share the same text column.

웹의 채팅창 설정에서 카드 글자 크기를 조절하면 후속 질문과 작성 중인 답변, 완료된 답변의 본문·표에 같은 크기가 적용됩니다. 브라우저마다 저장한 설정이 다를 수 있습니다. 기본 크기로 돌아가려면 ‘화면 글자 크기 따르기’를 누르세요.

Choose **대화 목록 → ＋ 새 대화 시작**. **메신저형** shows messages in time order. **타임라인형** groups replies and follow-ups under request chips. Select a tile to start, or choose **취소** to keep the current conversation and draft. The first send saves the format with the session so it follows you across updated clients. Older conversations without a saved format use the previous preference on each device. Friend chats stay in messenger view.

Scroll down in 메신저형 or 타임라인형 to slide the top bar out of view. Scroll up anywhere in the conversation to bring it back. On the web, Page Up works even while the message editor is folding. A pinned request chip follows the visible edge of the bar. On Windows, move the pointer to the top edge to reveal the window controls.

- Expand the original request with the right arrow to see sent files, including photos. Select a bold, underlined filename in the chip to open a full-screen preview. Filenames are 10% larger than the original text. Messenger and follow-up links still save files.
- Preview photos, PDFs, text and audio. Office and Hangul documents show extracted text, archives show file lists and videos show the first stored frame. Browsers without a PDF viewer show extracted text when available. Text previews show up to 250,000 characters. Unsupported files and uploads over 50 MiB do not open or download automatically.
- On the web and in the native Android and Windows apps, the request preview or summary shares one line with the send time and arrow. Tags fit between the summary and time when space allows. If any tag would shorten the summary, all tags move below it. The first tag stays mint and the second stays lavender across themes. Select the summary to toggle the AI reply and follow-ups. Only the right arrow toggles the original request and its copy, resend and edit actions. The chip shows up to five lines of the original request. Scroll inside it to read the rest. The line on the left connects each chip to its replies. The marker shows ＋ for collapsed replies and − for expanded replies. Follow-up questions have a short line beside ‘나’. The right margin stays narrow. Resend puts the original text in the composer without attachments. Select Send to submit it.
- 대화 목록을 열면 목록이 입력창과 연필 버튼 위에 표시됩니다. 목록을 닫으면 작성 중이던 초안을 이어 쓸 수 있습니다.
- 맨 아래에서는 마지막 질문이 상단에 고정됩니다. 위로 스크롤하면 이전 질문과 답변을 읽을 수 있습니다. 메신저형에서는 전체 대화가 전송 순서대로 보입니다.
- 답변 아래에서 같은 주제로 계속 질문합니다. 입력란을 누르기 전에도 일반 높이와 전송 버튼이 유지됩니다. 긴 초안은 입력란 오른쪽에 세로 스크롤바가 나타나며 입력란 안에서 위아래로 스크롤할 수 있습니다. 후속 질문은 ‘나’ 표시로 구분합니다. 뒤로 가기로 키보드를 닫아도 각 입력창의 초안은 화면에 남습니다. 새 주제의 첨부 파일과 Plan 설정은 후속 질문에 포함되지 않습니다.
- 실패하거나 중단한 질문은 같은 위치에서 확인하고 재시도합니다. 실행 결과가 불분명하면 실행 대상의 상태를 먼저 확인하세요. 왼쪽으로 밀거나 삭제를 누르면 이 기기의 의도 칩 화면에서 숨깁니다. 5초 동안 실행 취소할 수 있고 서버의 작업 기록은 유지됩니다.
- ‘다시 보내기’ 오른쪽의 **편집**을 누르면 제목(1~40자)과 키워드(최대 2개, 각 16자)를 수정할 수 있습니다. 상단에서 변경된 칩을 바로 확인하세요. ‘원문 복원’을 누르면 편집창을 열 때의 제목과 키워드로 돌아갑니다. 키워드를 지우려면 칸을 비우고 저장하세요. 저장하면 같은 키로 웹과 앱에서 대화를 다시 열 때 반영됩니다. 원문과 답변은 유지되며 모델을 다시 호출하지 않습니다. 취소하면 변경을 버립니다.
- 새 대화에서만 축소된 입력창이 보입니다. 기존 대화에서는 오른쪽 아래 연필을 눌러 새 주제 입력창을 엽니다. 입력 영역을 눌러 작성합니다. 뒤로 가기를 누르면 빈 입력창은 작아지고, 작성 중인 입력창은 펼친 채로 키보드만 닫힙니다. 다시 뒤로 가면 연필로 접힙니다. 연필을 다시 누르면 초안을 이어 쓸 수 있습니다.
- 한 대화 안에서 주제마다 T1, T2 같은 짧은 식별자를 사용합니다. 모델은 현재 주제를 우선해 대상을 해석하고 필요한 경우 다른 주제도 참고합니다. 대화의 맥락과 기존 초기화·압축 기준을 공유합니다. 현재 요청에 스레드 ID가 없는 Original과 친구 공유 대화에서는 기존 대화 맥락을 따릅니다. 임시 스레드 ID는 장기기억에 저장하지 않으며, 일회성 요청을 일반 선호로 간주하거나 다른 스레드의 명령·승인을 재사용하지 않습니다.
- 새 질문의 제목과 키워드(최대 2개)는 기존 사전 판단에서만 받습니다. 이전 대화나 사전 판단이 없는 요청은 원문으로 표시합니다. 제목을 만들기 위해 모델을 다시 호출하지 않습니다.
- 열린 시각화 카드와 승인·보안 입력 카드는 배경이 투명하고 테마 색상의 테두리가 있습니다. HTML 카드 파일을 내려받으면 사본에 흰색 배경이 적용됩니다. 이미지와 문서는 원본 그대로 저장됩니다. HTML 시각화 카드는 설정한 너비를 유지하고 안쪽에 여백을 둡니다. 채팅창에서는 본문과 차트를 50%로 줄이고 입력칸과 버튼은 원래 크기로 유지합니다. ‘펼치기’를 누르면 원래 크기로 볼 수 있습니다. 표시 영역과 조작부가 구분되지 않은 양식은 축소하지 않습니다. 답변 일시 바로 아래 ‘첨부 파일’을 누르면 클립 아이콘과 파일명이 한 줄씩 표시됩니다. 파일명을 눌러 내려받으세요. 전체 화면을 닫아도 입력값과 실행 상태가 유지됩니다.
- 승인·보안 입력·시각화 카드는 질문 아래의 답변 영역에서 사용합니다. 카드를 펼치는 동작만으로 실행이나 승인이 이루어지지 않습니다.

## Android 네이티브 앱 자체 업데이트

Android checks [GitHub Releases](https://github.com/syj5385/MARUI-AI/releases) at startup and when you tap the app version in Settings. It selects the newest stable release with `android-update.json` and downloads the APK from the same tag. If the public feed is unavailable, rate-limited or missing Android metadata, it checks the Gateway. An interrupted GitHub download can use the Gateway APK only if it matches the original size, SHA-256, package, version code and pinned signing certificate. Invalid metadata, a TLS verification failure or a digest or signer mismatch stops the update. The existing minimum version and mandatory update policy still apply.

The following Gateway endpoints remain available for older clients and fallback downloads.

- **저장 위치**: Gateway 데이터 볼륨의 `/state/gateway/android-releases` (`ANDROID_RELEASE_DIR` 환경변수로 경로 변경 가능)
- **공개 엔드포인트** (로그인 전·후 모두 허용):
  - `GET /v1/android/update`: 최신 `version_code`, `version_name`, `min_supported_version_code`, `force_update`, `release_notes`, `sha256`, `size_bytes`, `download_path`를 반환합니다. 등록된 APK가 없으면 `{"available": false}`를 반환합니다.
  - `GET /v1/android/update/apk`: 등록된 APK 파일을 `application/vnd.android.package-archive`로 스트리밍 다운로드합니다(`X-APK-SHA256` 헤더 포함).
- **APK 등록 방법**: 같은 릴리스 서명 키로 서명하고 `versionCode`를 올린 APK를 `scripts/publish_android_apk.py`로 등록합니다. 기본값은 강제 업데이트(`force_update: true`)입니다.

```sh
# 호스트/마운트 디렉터리에 직접 등록
python3 scripts/publish_android_apk.py MaruiAndroidNative/app/build/outputs/apk/release/app-release.apk \
  --version-code 53 --version-name 1.0.1 --notes "안정성 개선 및 버그 수정" \
  --dest /state/gateway/android-releases

# 실행 중인 gateway 컨테이너 볼륨으로 복사 등록
python3 scripts/publish_android_apk.py app-release.apk \
  --version-code 53 --version-name 1.0.1 --notes "안정성 개선 및 버그 수정" \
  --container llm-gateway-gateway-1
```

## Windows 및 Android 네이티브 앱 연결

Windows uses the Gateway first setup card and intent chip editor. For draft recovery and the current comparison checklist, see [Windows chat controls](MaruiWindowsNative/README.md#window-and-chat-controls) and [Android parity](MaruiWindowsNative/UI_PARITY.md).

The Windows app shows themed tray notifications while running. Use 설정 → 알림 설정 → 테스트 알림 보내기 to preview a card. Click a card to open its conversation or result. Windows Notification Center does not retain these cards.

Windows displays server pins and shared chats in the session list. Tags and their colors are stored locally for each server and key. Use the session menu to manage them.

See [Windows window and chat controls](MaruiWindowsNative/README.md#window-and-chat-controls) for responsive panels, split view, scrolling and intent chip preferences.

로그인 화면에서 Gateway 서버 주소와 해당 서버에서 발급받은 키를 입력합니다. 예를 들어 `https://chat.example.com:8443`처럼 입력하세요. 호스트 이름이나 IP만 입력하면 HTTPS 5447 포트를 사용하고, `https://`로 시작하는 주소에 포트를 생략하면 443을 사용합니다. 경로는 넣지 마세요. 서버를 바꾸려면 설정에서 로그아웃한 뒤 새 주소와 키를 입력하세요. 주소를 수정하면 입력 중인 키가 지워집니다. 외부에서 접속하려면 해당 주소로 서버에 접근할 수 있어야 하고 서버 인증서가 입력한 호스트와 일치해야 합니다. 알림과 자동 로그인은 로그인에 성공한 서버를 사용합니다.

The Windows client defaults to Windows certificate trust. For a private CA, follow [Windows certificate selection](MaruiWindowsNative/README.md#windows-certificate-selection) to export the public root and verify its fingerprint.

## GitHub Actions 배포

`main`이 갱신되면 Mac의 self-hosted Runner에서 변경된 Gateway 서비스와 `MaruiAndroidNative`를 배포합니다. 병합 전 PR 검사는 GitHub 호스팅 Runner에서 실행합니다. PR 병합으로만 배포하려면 GitHub에서 `main`에 PR을 요구하는 규칙을 설정합니다.

- Windows 앱 소스나 설치 스크립트를 변경하면 Windows 러너가 테스트 후 설치 EXE와 SHA-256 파일을 만듭니다. [GitHub Releases](https://github.com/syj5385/MARUI-AI/releases)의 정식 Windows 설치 파일 중 가장 높은 버전에서 마지막 숫자를 올립니다. 첫 자동 게시 버전은 1.1.1입니다.
- Windows 단독 게시 태그는 `windows-v1.1.1` 형식입니다. Android와 함께 변경하면 Android 태그의 릴리스 하나에 APK, EXE와 각각의 SHA-256 파일을 첨부합니다. Windows 버전은 Android 버전과 별도로 관리합니다.
- Windows만 수동으로 게시하려면 **Deploy Server, Android & Windows Release**에서 서버 배포를 해제하고 Windows 빌드를 선택합니다. **Build MaruiWindowsNative Installer**는 검증용 아티팩트만 만듭니다.

Windows chat and follow-up fields have a contrasting outline. In Windows visualization cards, click an editable field to type or select a date. Picking a date changes the field only. Check the card action separately for any external write.

Right-click the Windows tray icon and choose **업데이트** to check now. The app checks GitHub Releases directly every six hours, beginning on the first timer tick if due. **NEW** stays visible when a newer release is available. Review the version and notes and confirm before downloading and restarting. Finish active chats and clear or send drafts first. Install the first GitHub-enabled Windows version manually from [Releases](https://github.com/syj5385/MARUI-AI/releases). The app uses the latest stable release containing `windows-update.json` and the matching EXE. If GitHub is unavailable, try again later. Windows has no Gateway update path. No forced updates.

The self-hosted macOS deployment runner signs `windows-update.json` using `~/.config/marui-release/windows-v1.pem`. Keep this key private and backed up outside the checkout. A missing or different key stops publication. The Windows app verifies the signed version, installer size and SHA-256 before starting Inno Setup. This signature is separate from Authenticode. Windows-only publication uses the signing host without Docker or Gateway access. Android publishes its verified Gateway metadata as `android-update.json`. Each platform adds its own metadata, installer and checksum to the same GitHub Release when both change. The apps skip drafts, prereleases and unrelated tags, scanning up to ten pages of 30 entries.
- 개발 작업은 `~/Desktop/LLMServer`에서 진행합니다. GitHub Actions와 수동 운영 배포 스크립트는 `~/Desktop/LLMServer-production`을 기본 운영 체크아웃으로 사용합니다. GitHub Actions에서는 저장소 변수 `MARUI_REPO_DIR`로 운영 경로를 지정할 수 있습니다. 운영 체크아웃의 `main`은 배포 커밋까지 fast-forward할 수 있어야 합니다.
- 운영 Compose 명령은 운영 체크아웃의 `server/`에서 실행합니다. `.env`, `compose.yaml`, `Caddyfile`, Firebase 설정 등 호스트 전용 파일은 운영 체크아웃에서 관리합니다. 운영 Compose 목록은 `MARUI_COMPOSE_FILES`로 지정할 수 있습니다.
- Runner는 Docker Desktop의 `desktop-linux` 컨텍스트와 로컬 `household-ledger-android-builder:1` 이미지를 사용합니다. 빌더를 바꾸려면 `MARUI_ANDROID_BUILDER_IMAGE`를 설정합니다. 공개 베이스 이미지는 Runner의 해당 작업에서 키체인 없이 가져옵니다. 서명에는 기본적으로 `~/.android/marui-release/` 아래 기존 키와 암호 파일을 사용합니다.
- APK를 게시할 때 운영 Gateway에서 현재 버전을 조회합니다. `versionCode`와 숫자로 된 `versionName`의 마지막 자리 값을 각각 1 올립니다. Gradle에 운영 버전보다 높은 주·부 버전의 `x.y.0`을 지정하면 해당 버전으로 시작합니다. `1.1.0` / `79` 다음은 `1.1.1` / `80`입니다. 첫 게시에는 Gradle 기본값을 사용하며, Gradle 파일에는 버전 증가분을 기록하지 않습니다.
- 배포는 기존 최소 지원 버전과 강제 업데이트 설정을 유지합니다. 빌드된 APK의 버전과 서명을 검사한 뒤 게시하고, 다운로드 검증을 통과한 버전으로 GitHub Release를 만듭니다.
- Actions의 **Run workflow**에서 **Build and verify selected components without deploying**를 선택하면 별도 Gateway 검증 이미지를 빌드하거나 Gradle 기본 버전으로 단위 테스트와 서명 검증을 실행합니다. 운영 컨테이너 재시작, APK 게시, GitHub Release 생성을 건너뜁니다.

## Codex 대화 재개

Gateway는 기존 대화를 재개하거나 분기할 때 Codex에서 스레드 메타데이터만 받아옵니다. Codex에 보관된 대화 기록은 이어서 사용하며, Gateway에 이미지가 포함된 전체 기록을 다시 전송할 필요가 없습니다.

## 일반 대화 기본 지침

Gateway는 일반 대화에서 서버 전용 `app/SYSTEM.md`와 키별 개인 지침 `AGENTS.md`를 별도로 전달합니다. 서버 운영 규칙은 모든 키에 적용하며 개인 지침으로 권한을 부여할 수 없습니다. 최초 전환 때 기존 키의 배포 원문과 일치하는 공통 문구를 한 번 분리합니다. 수정 문구, 코드 블록과 세션 지침은 유지하며 변경 전 원문은 문서 이력에서 확인할 수 있습니다. 상세 절차 문서 8개는 기존처럼 instructions/에 둡니다.

영준 키의 공통 문서 9개에도 같은 문구를 적용했습니다. 개인 프로필, 지식, 선호와 세션별 지침은 보존합니다.

## 주제 문서 설명과 검색

주제별 기억을 사용하는 개인 키의 instructions/, preferences/, knowledge/ 문서는 맨 위에 YAML 설명을 둡니다. 모델은 문서 경로와 metadata.description만 보고 관련 파일을 고릅니다. 중요한 지침과 프로필은 기존처럼 기본 전달합니다.

```markdown
---
description: "차량 정비 주기와 보험 갱신 조건을 확인할 때 사용"
---

# 자동차
```

설명은 1~150자입니다. 개인정보·비밀값을 제외하고 적용 범위가 바뀌면 본문과 함께 수정하세요. 키워드 필드는 쓰지 않습니다. 설명이 없는 기존 문서는 제목이나 파일명으로 찾습니다. memory/의 날짜별 일지는 작성과 직접 열람을 유지하고 자동 기억 후보에서 제외합니다.

주제 문서가 32개 이하이고 후보 JSON이 3,000자 이내이면 모두 전달합니다. 초과하면 키별 SQLite FTS5 BM25 검색과 서버 내 다국어 E5 검색을 결합해 최대 16개까지 전달합니다. 각 검색 상위 20개에 순위 기반 가중치를 적용하며 이전 발화는 보조 단서입니다. 본문 검색은 로컬에서 처리하고 벡터는 경로와 설명만으로 만듭니다. 색인은 해당 키의 작업공간에 두며 사용 시 원본과 동기화합니다. 임베딩을 쓸 수 없으면 키워드 검색을 유지합니다. 별도의 외부 임베딩 API나 요약 모델을 호출하지 않습니다.

Gateway 이미지 빌드 시 [다국어 E5 small ONNX](https://huggingface.co/Xenova/multilingual-e5-small)의 고정 버전과 토크나이저를 검증해 포함합니다. 런타임 다운로드가 없으며 임베딩 모델은 한도를 넘는 질의에서만 로드합니다. [원본 모델](https://huggingface.co/intfloat/multilingual-e5-small)의 검색용 접두사와 평균 풀링, 정규화를 적용했습니다.

## 저장공간 관리와 러너 초기화

일반 설정 → 저장공간 관리에서 대화 및 첨부 파일, 생성 결과 및 작업공간, 캐시 및 임시 데이터, 휴지통을 비교합니다. 대화별 기록과 첨부 용량은 Gateway에 저장된 내용 기준입니다. 첨부 정리는 보호된 입력과 시각화 카드가 있는 대화를 일부 제외합니다. 개별 세션 삭제와 첨부 정리는 복구할 수 없습니다. 캐시를 비우면 응답 캐시와 재생성 가능한 도구 색인이 삭제됩니다. 러너가 연결되지 않거나 파일 관리 권한이 없으면 해당 용량은 합계에서 제외됩니다.

설정 → 실행환경 관리 → Task Runner → 상태 보기에서 워크스페이스 파일을 선택해 휴지통으로 옮기거나 복원합니다. 워크스페이스 비우기는 ‘비우기’를 입력하면 보호·예약·연결 항목을 제외하고 최상위 파일과 폴더를 휴지통으로 이동합니다. 영구 삭제해야 여유 공간이 늘어납니다. 작업 중에는 종료 후 다시 시도하세요.

러너 완전 초기화는 현재 키에 연결된 모든 채널의 Ubuntu 디스크를 새로 만듭니다. 파일 관리 권한과 연결이 필요합니다. 필요한 파일은 먼저 내려받으세요. 영향 목록을 확인하고 3분 안에 ‘완전 초기화’를 입력하면 프로젝트, 설치 패키지, 휴지통까지 사라집니다. 기본 이미지를 다시 설치한 뒤 기존 연결로 접속을 확인합니다. 키, 설정, 대화, 스킬, 예약과 자명종 내역은 유지됩니다. 파일을 직접 참조하는 예약은 일시정지됩니다. 패키지나 코드의 간접 참조는 확인할 수 없으니 재설치와 재연결을 확인하세요. 연결이 끊기면 초기화를 반복하지 말고 상태와 파일을 먼저 확인하세요.

관리자 키 관리 → 실행 로그 관리에서 전체 키의 Codex 실행 로그, 완료된 응답 조각, 도구 호출 이력, 검사 오류, 성능 측정 기록을 확인합니다. 1·7·30·90일 이전 기록을 선택 정리하거나 매일 자동 정리할 수 있습니다. 추가 자동 정리는 기본 꺼짐이며 기존 보관 기한을 연장하지 않습니다. 용량은 추정치로 DB 내부에 확보한 공간과 실제 디스크 반환량은 다를 수 있습니다. Docker 로그는 기존 순환 정책을 유지합니다. 백업은 별도로 보관합니다.

## 대화 목록 바로가기

## 대화창 팝업

대화 삭제 확인, 이름 변경, 태그 설정 등은 화면 가운데에 내용 길이에 맞춰 열립니다. 긴 내용은 창 안에서 스크롤하세요. 취소와 삭제 같은 버튼은 아래에 고정됩니다. 긴 문서 편집과 사진 확대는 기존 화면을 유지합니다.

## 대화 목록과 로그아웃

대화 목록에서 현재 열어둔 대화는 별도 섹션 없이 **일반 세션** 최상단에 강조 배경과 **열림** 배지로 표시합니다. 설정의 첫 화면 최하단(스크롤 끝) 왼쪽의 빨간 **로그아웃** 텍스트 버튼으로 로그아웃합니다. 중복 배치를 정리해 대화 목록 하단의 로그아웃 버튼은 제거했습니다.

## 작업 시간 연장

일반 대화와 Plan에서 모델 실행 시간은 단계당 기본 15분입니다. 시간을 다 쓰면 대화의 **작업 시간 연장** 카드에서 **10분 연장** 또는 **종료**를 선택하세요. 연장한 시간을 다 쓸 때마다 다시 묻습니다. 카드가 발급된 뒤 5분 안에 선택하지 않으면 해당 단계를 종료합니다.

연장해도 같은 요청을 이어가며 도구 권한과 개별 작업의 제한 시간은 그대로입니다. 선택을 기다리는 동안 Gateway는 새 도구 호출과 모델 결과 전달을 보류합니다. 이미 시작한 외부 작업이나 모델 처리는 계속될 수 있습니다. 종료 후에는 결과를 확인한 뒤 필요한 작업만 다시 요청하세요. 무인 예약은 자동으로 연장되지 않습니다.

기본 실행 시간은 Gateway의 `TURN_TIMEOUT_SECONDS`로 정합니다. 도구 승인 대기 시간은 실행 시간에서 제외합니다. 계획 검토와 별도 입력 질문, 개별 도구 호출은 각각의 제한을 따릅니다.

## 대화 중 승인 요청

카드에서 **자동 승인**을 누르면 추가 확인 없이 이번 작업과 이후 같은 도구의 실행을 승인합니다. 계정 사용 승인은 별도로 유지됩니다. 이번에만 실행하려면 **이번만 허용**을 누르세요.

도구 실행, 패키지 설치, 스킬 수정과 계정 재승인은 대화에 표시되는 승인 카드에서 결정합니다. Plan 실행 중에도 승인 대기 상태가 표시됩니다. Android 네이티브 앱은 입력창 위 **카드 보기**로 승인 요청 위치를 찾을 수 있습니다. 패키지 목록을 확인한 다음 **전체 설치 승인** 또는 **거절**을 선택하세요. 설치 승인 후에도 실제 설치 성공 여부는 결과를 확인해야 합니다.

승인 요청은 서버에서 보낸 시점부터 최대 5분 동안 유효합니다. 승인 대기 시간은 해당 단계의 실행 시간에서 제외됩니다. 앱을 다시 열어도 시간이 초기화되지 않습니다. 거절하거나 만료되면 그 요청으로는 실행할 수 없습니다. 이미 완료된 단계는 확인 후 필요한 작업만 새로 요청하세요. Plan 자체의 실행 확인과 도구의 별도 입력 질문은 기존 동작을 유지합니다.

## 공유 개선 요구사항

Open **설정 → 지원 및 피드백 → 개선 요구사항**. Select **+** to enter a title (1–50 characters) and content (1–1,000 characters). Cards show only the title. Any authenticated Gateway user can open the pencil to read and edit an entry or confirm deletion with the trash icon. Never post credentials or personal data. The author stays hidden. Older entries retain their content and get a title from the first 50 characters.

In **설정 → 대화 세션 → 개인화 Rule**, edit the key's personal instructions and memory files. **도구 승인과 외부 기억 권한** controls access policy separately.

글은 대화와 별개로 저장되며 작성한 키를 폐기하면 함께 삭제됩니다. 대화 내용은 자동으로 게시되지 않습니다.

## 대화 캘린더

월간 캘린더에서 토요일은 파란색, 일요일은 빨간색으로 표시됩니다.

대화 오른쪽 위의 달력 아이콘을 누르면 이번 달이 열립니다. 작은 세로 화면에서는 대화 영역 전체를 사용하고, 가로 화면이나 펼친 폴더블에서는 오른쪽에 표시합니다. 날짜를 눌러 그날의 목록을 보고 ＋에서 개인 일정 또는 도구 실행 예약을 선택하세요. 오늘 버튼은 이번 달의 오늘로 돌아갑니다. 오른쪽으로 밀거나 뒤로 가기로 닫습니다.

개인 일정과 도구 예약을 각각 표시하거나 숨길 수 있습니다. 같은 Gateway 키를 사용하는 기기에서 선택을 공유합니다. 숨겨도 알림과 예약 실행은 유지됩니다. 열어 둔 달력은 약 10초마다 변경 사항을 확인합니다.

일정은 한국 시간 기준입니다. 일반 대화에서 ‘12월 28일 오전 10시부터 11시까지 치과 일정을 등록하고 30분 전에 알려 줘’처럼 요청할 수 있습니다. 대화에서 예약 관리와 해당 도구 사용이 허용돼야 합니다. 날짜를 언급하기만 하면 등록하지 않습니다. 등록한 일정을 선택해 수정·삭제하거나 원본 대화가 남아 있으면 열 수 있습니다. 반복 일정은 이번 일정만, 이번 일정과 이후, 전체 중에서 범위를 고르세요. 종일 일정의 화면 종료일은 마지막 날을 포함합니다. 두 반복 일정의 충돌은 겹치기 시작하는 시점부터 366일 동안 검사합니다.

개인 일정은 대화를 삭제해도 현재 키에 남습니다. 예약 메시지를 켜면 시작 전 알림을 분 단위로 지정할 수 있습니다. 0은 시작 시각, 빈칸은 알림 없음입니다. 알림은 기존 예약 메시지와 방해 금지 설정을 따릅니다. 기기 알림은 별도의 알림 권한이 필요합니다.

도구 예약에는 현재 키의 Gateway 직접 실행 예약과 보관 중인 자동 실행 기록이 표시됩니다. 간격 반복은 하루의 첫 시각과 횟수로 묶습니다. 예정 항목을 눌러 수정·일시정지·재개·삭제할 수 있습니다. 실행 상태와 전달 여부를 구분해 확인하고 자세한 결과는 자명종에서 확인하세요. 단순 메시지, AI 작업, 앱 자체 예약, 외부 캘린더는 이 목록에 포함되지 않습니다.

## 대화 명령어

웹 대화와 MaruiAndroid WebView에서 입력칸에 `/`를 입력하면 위에 명령어 목록이 열립니다. 일부를 입력해 좁힌 뒤 항목을 누르거나 ↑·↓로 선택하고 Enter로 실행하세요. Tab은 자동완성, Esc는 목록 닫기입니다. 명령어만 입력하고 보내기를 눌러도 됩니다.

- `/status`는 현재 창의 세션 정보를 엽니다. 예약은 세션 정보 오른쪽 위의 시계에서 확인합니다.
- `/usage`는 현재 키에 허용된 모델의 한도를 조회합니다. 조회에 실패하면 새로고침을 누르세요.

명령어는 모델에 전송되지 않으며 첨부 파일은 입력칸에 남습니다. 전송이 닫힌 대화에서도 명령어를 쓸 수 있습니다. 분할 화면에서는 입력한 창에만 적용됩니다.

## 요청별 지침과 토큰 집계

일반 대화의 Codex 경로는 개인 지침 원문을 보존하고 서버 운영 규칙의 상세 절차를 필요할 때 읽습니다. 모델이 markdown_document의 guide로 관련 절차를 최대 5개씩 읽습니다. 도구 개발의 전체 규격은 tool_describe로 확인합니다. 승인과 실행 권한은 그대로입니다. 업무별 선호는 preferences, 업무 절차는 instructions, 사실은 knowledge 아래 Markdown으로 관리합니다. 항상 적용할 금지·승인 조건과 개인 문구는 핵심 지침에 둡니다.

일반 대화의 마지막 모델 호출이 96,000토큰 이상이고 완료된 단순 텍스트 대화가 80건 및 48,000바이트 이내일 때 다음 요청에서 사용자가 보는 문답을 재구성해 내부 도구 기록을 줄입니다. 계획·위임·자동화·미완료 작업 등은 제외합니다. 같은 실패 소스가 재생성되면 반복 수리를 중단합니다.

세션 정보(/status)와 응답 usage에서 보고된 모델 호출 수(model_calls), 캐시 입력과 전체 입력을 확인할 수 있습니다. 별도 보조 요청의 집계는 auxiliary에 있습니다. 주 응답 합계에는 보조 요청을 더하지 않습니다. 누락된 사용량은 0으로 간주하지 않습니다. 대화창의 요청 완료 요약(`✓ 작업 · 완료 (N초)`) 오른쪽에는 메인 응답과 보조 요청, 계획 하위 작업의 입·출력 토큰을 모두 합산한 `[↓ 출력 / ↑ 일반 입력 / C 캐시 입력]`이 표시됩니다(입·출력 토큰을 보고하는 모델 기준, 10초 미만 짧은 답변 포함). 캐시 입력이 0이면 C를 생략하고, 보고되지 않았으면 전체 입력과 ‘C 미집계’를 표시합니다. 토큰 표시를 누르면 모델, 주호출과 보조호출별 사용량, 캐시 적중률과 총 토큰을 확인할 수 있습니다. 추론은 출력에, 캐시는 전체 입력에 포함됩니다. 별도 제목 생성, 백그라운드 실행까지 포함한 계정 과금 수치로 해석하지 마세요.

## 모델 한도 조회

채팅에서 `/usage`를 실행하면 현재 키에 허용된 백엔드의 계정 한도가 표시됩니다. Claude Code는 해당 소유자의 CLI가 응답 중 제공한 최근 한도와 갱신 시각을 표시합니다. 한도 정보가 없거나 초기화되면 다음 한도 응답을 기다립니다. 오른쪽 위에서 잔여량과 사용량을 전환하세요. 같은 모델 그룹이나 계정을 쓰는 다른 키의 사용분도 포함됩니다. 새로고침 시 최대 15초 전 조회 결과를 표시할 수 있습니다.

## 자동 로그인과 대화 복귀

저장한 로그인 정보가 유효하면 키 입력 화면을 건너뛰고 대화를 엽니다. 네트워크 오류가 나면 **다시 시도**를 누르세요. 진행 중인 대화로 돌아오면 기존 요청을 유지하면서 작업 상태를 다시 확인합니다. 질문을 다시 보낼 필요가 없습니다.

## 일반 대화의 사전 판단

신규 Gateway 키는 일반 대화에서 첫 설정 카드 하나를 공유합니다. 웹에서는 첫 설정 카드가 대화창 너비에 맞춰 가운데에 표시되고, 공간이 좁으면 입력란이 한 줄에 하나씩 배치됩니다. 제출하면 빈칸만 기본값으로 채우고, 다음에 하기를 선택하면 모든 항목에 기본값을 사용합니다. 기본값은 마루이, 사용자, 친절하고 상냥하게입니다. 나중에 설정의 대화 지침 및 장기기억에서 바꿀 수 있습니다.

카드 조회와 제출은 모델을 호출하지 않습니다. GET 또는 POST /v1/settings/first-setup은 로그인한 키 범위에서 처리합니다. 제출 필드는 name, address, personality이고 later가 true이면 입력을 무시합니다. 선택적인 session_id는 같은 키의 개인 대화여야 합니다. 세 문서를 저장한 뒤 BOOTSTRAP.md를 삭제합니다. 실패 시 카드를 다시 열거나 같은 카드에서 재시도하세요.

일반 대화의 사전 판단에서는 요청 의도와 관련 기억, 캐시를 함께 선택합니다. 기억 후보는 파일명과 짧은 설명으로 전달하고 선택한 문서만 주 응답에 추가합니다. 정보가 부족하면 허용된 문서를 더 찾거나 필요한 내용을 질문합니다. 핵심 지침과 프로필은 주 응답에 계속 적용됩니다.

기존 키에서 Codex 첫 설정을 미뤘다면 설정 재개 여부와 예약 의도를 동시에 판단할 수 있습니다. 설정 재개가 우선이며 이때 예약 후보를 폐기합니다. 실제 예약 등록·수정, 기억 조회는 판단 이후 기존 조건에 따라 처리합니다. 별도 설정은 필요하지 않습니다.

Codex 일반 대화에서 보조 모델도 Codex일 때 의도 판단에는 키와 세션별 임시 스레드를 사용합니다. 격리와 계정 상태를 호출마다 확인합니다. 첫 요청에 후보 문서 목록, 예약 선호와 최근 완료 기록 최대 8턴을 전달합니다. 이후에는 직전 주 모델의 실제 답변과 새 요청을 보내고, 후보 경로·설명이나 예약 선호가 바뀌면 해당 항목을 통째로 교체합니다. 이전 분류 결과는 대화 답변으로 사용하지 않습니다. 현재 후보에 없는 경로는 선택에서 제외합니다.

판단 맥락이 16,000토큰에 도달하거나 30분 동안 사용하지 않으면 다음에 다시 구성합니다. 모델·인증·대화 기록 변경, 종료, 서버 재시작, 작업 공간 부족이나 연결 오류 때도 재사용이 중단될 수 있습니다. 주 대화의 맥락은 이 과정에서 지우지 않습니다. 기존 첫 설정 판단은 매번 새 임시 스레드를 사용하고 유휴 프로세스는 120초 뒤 정리합니다.

`intent_thread_reused`는 해당 요청의 보조 스레드 재사용 여부, `catalog_sent`는 문서 후보 목록 전송 여부입니다. 모델 입력의 캐시 적중 여부는 별도 사용량의 `auxiliary.cached_input_tokens`로 확인합니다. `/v1/metrics`의 `pre_submit_ms`는 수신부터 본 모델 호출 직전, `main_prepare_ms`는 본 모델 준비 시간입니다. `setup_ms`와 `schedule_ms`는 해당 보조 판단 호출 시간이며 `parallel`이면 겹칩니다. `queue_wait_ms`는 DB 등록부터 실행 배정까지이며 기존 `queue_ms`에는 사전 판단이 포함됩니다.

Codex 일반 대화의 `timings`에는 실행한 구간만 밀리초 단위로 추가합니다. 재시도한 구간은 누적합니다. 상위 시간과 하위 시간을 합산하지 마세요.

- `schedule_input_ms`, `classifier_epoch_ms`, `schedule_parse_ms`, `schedule_apply_ms`는 각각 분류 입력 구성, 최초 인증 상태 확인, JSON 검증, 결과 반영입니다. 분류 호출 시간 밖에서 측정합니다.
- `schedule_ms` 안에서 `schedule_identity_ms`는 분류 실행기 대여 시 인증 확인, `schedule_connect_ms`는 Codex 연결 및 계정 확인, `schedule_thread_ms`는 새 임시 스레드 생성, `schedule_response_ms`는 요청 제출부터 응답 완료까지입니다. 스레드를 재사용하면 생성 시간은 없습니다.
- 첫 텍스트 조각을 받으면 `schedule_first_delta_ms`와 `schedule_after_delta_ms`로 응답 시간을 나눕니다. 전송과 대기를 포함하며 모델 내부의 첫 토큰 생성 시각은 알 수 없습니다.
- `main_prepare_ms` 안에서 `main_context_ms`, `main_tools_ms`, `main_thread_ms`, `main_guidance_ms`, `main_inject_ms`는 각각 기억·이전 결과, 도구 준비, 스레드 확보, 지침 구성, 지침 전달에 사용한 시간입니다. 이외의 준비 작업도 상위 시간에 포함됩니다.

Codex 일반 대화에서 새 의도 판단 스레드를 정상적으로 사용한 뒤에는 다음 요청에 대비해 Gateway 전체에서 빈 연결을 최대 하나 더 준비합니다. 준비 중이거나 준비에 실패하면 기존 연결 절차를 따릅니다. 빈 연결에는 스레드와 대화 내용이 없으며 준비 완료 후 120초가 지나면 폐기합니다. 같은 키와 인증 상태에서만 사용할 수 있고 사용 전에 격리와 계정을 다시 확인합니다. 다른 키는 이 연결을 사용하지 않습니다.

- `schedule_prewarmed`는 미리 준비한 빈 연결을 사용한 경우입니다. 새 스레드를 시작하므로 이전 대화의 판단을 이어서 사용하는 `intent_thread_reused`와 구분합니다. 연결을 준비하는 동안에는 모델에 요청을 보내지 않습니다.
- `main_prefetch_ms`는 분류와 병행한 주 모델 연결 준비 및 직전 메시지·알림·첨부 목록 조회 시간입니다. `main_prefetch_wait_ms`는 분류 후 남은 대기 시간입니다. 두 필드는 `main_prepare_ms` 앞에서 기록하며, 전체 시간에 별도로 더하지 않습니다. 선택한 기억 반영, 권한 확인, 스레드 생성 및 지침 전달은 분류 후 진행합니다.

## 실행 결과 검토와 계획 수정

일반 대화에서 실행 계획의 각 작업 묶음이 끝나면 모델이 결과가 충분한지 확인합니다. 필요하면 공개 자료를 검색하거나 실패 단계를 재시도하고 남은 계획을 수정합니다. 검색 도구와 계정의 기존 승인 조건은 유지됩니다. 도구 없는 추가 분석과 허용된 공개 검색 외에 실행 내용을 바꾸거나 다시 실행할 때는 변경 승인을 요청합니다. 취소해도 끝난 작업은 유지됩니다. 대화에서 계획 검토 기록을 펼쳐 변경 사유를 확인할 수 있습니다.

직접 답변, 예약에는 이 검토 절차가 없습니다. 최초 계획에 검색이 없어도 일반 대화와 자명종에서 실행 결과를 검토할 때마다 현재 키와 세션 지침, USER.md의 검색 도구 선호와 한도, 채널에 연결된 검색 수단을 다시 확인합니다. 모델이 필요한 공개 검색을 추가하고 Gateway가 검색어와 연결 상태, 권한을 검증합니다. 검색을 금지한 요청은 그대로 따릅니다. 검토 모델이 `search_routes`에 있는 이름을 `route`로 선택합니다. 검색 경로를 미리 예약하지 않습니다. 계정이 바뀌거나 지침·도구 버전이 변경되면 검증한 이전 경로로 전송하지 않습니다. 연결 도구는 일반에 허용된 채널, 고정된 버전, 단일 계정 연결과 `account`, `action=search`, `query` 입력 규격을 검증합니다. 검색 결과 요약과 원문 확인은 구분합니다. 검색 경로가 없으면 모델은 다른 방법이나 질문·중단을 선택할 수 있습니다.

일반 작업은 최대 12개로 시작합니다. 계획 하나에서 검색·수정·재시도를 합쳐 최대 3회, 재시도는 최대 2회이며 같은 실패 단계는 한 번만 재시도합니다. 모델 검토와 분리된 분석은 호출당 최대 90초입니다. 검토가 실패하거나 허용되지 않는 변경이면 기존 계획을 유지하고 실패한 선행 단계에 의존하는 작업은 실행하지 않습니다. 이미 전송한 실행 요청과 문서 저장·개발 의뢰는 자동 재실행하지 않습니다. 실행 변경 승인에서는 승인과 취소만 가능합니다. 추가 질문에 답하면 같은 대화의 후속 요청으로 이어집니다.

## 최종 답변 카드

일반 대화에서는 진행 상황은 텍스트로, 최종 결과는 카드로 표시합니다. 웹과 마루이 Android 네이티브 앱 0.7.0부터 실행 중에는 경과 시간과 단계가 답변 위에 표시됩니다. 작업이 병렬로 진행되면 도구별 상태를 구분합니다. 완료 수와 전체 수는 작업에서 직접 보고한 값만 표시하며 전체 요청의 예상 완료율이 아닙니다. 글과 표는 대화 안에서 읽고 답변 아래에서 작성 시간을 확인하거나 내용을 복사할 수 있습니다. 답변에 시각화 카드가 여러 개 있으면 각 카드의 ‘펼치기’로 선택한 카드만 전체 화면에서 볼 수 있습니다. 예약 결과는 별도 카드로 표시합니다. 추가 질문과 승인은 기존 방식으로 진행합니다. 이전 대화의 일반 답변도 다시 열면 카드로 표시됩니다.

메모 등 HTML 시각화 카드에서 날짜, 제목, 본문을 선택하면 포커스 선이 입력칸 안쪽에 표시됩니다. HTML 시각화 카드에는 파일명 대신 본문만 표시하며, 가장자리에 12px(Android 12dp)의 안쪽 여백을 둡니다. 계정 연결을 요청하는 카드에는 자물쇠 아이콘과 ‘보안 입력’ 제목이 표시됩니다. 도구와 연결 대상을 확인하고 ‘보안 입력 열기’를 누르세요. 비밀값은 채팅 메시지에 입력하지 마세요.

## 시각화 카드 표시와 재시도

웹과 Android 네이티브 앱에서 시각화 카드를 준비할 때 카드 안에 ‘카드 생성 중…’이 표시됩니다. 비밀값 입력은 ‘보안 입력 준비 중…’으로 표시됩니다. 현재 테마의 기본색과 보조색이 배경에서 움직이고 테두리를 따라 빛이 흐릅니다. 기기에서 애니메이션을 끄거나 웹에서 동작 줄이기를 사용하면 정지된 상태로 표시됩니다. 준비가 끝나면 같은 자리에서 결과나 보안 입력 폼을 확인할 수 있습니다. 보안 입력 준비 표시는 비밀값 저장이나 전달을 의미하지 않습니다.

일반 대화에서 직접 답변과 여러 작업의 최종 결과 정리에 현재 요청과 USER.md의 공통·대화 유형별 선호를 적용합니다. HTML을 항상 시각화 카드로 보려면 이 선호를 USER.md에 저장하세요. 이번에 파일만 받으려면 요청에 명시하세요. HTML을 반환하도록 선언한 연결 도구의 결과는 같은 답변에서 카드로 보여줄 수 있습니다. 표시 방식이 누락되면 모델이 파일 내용 없이 요청과 선호를 한 번 더 확인합니다. 확인에 실패하면 첨부 파일을 유지하고 안내합니다. 도구가 HTML을 반환했지만 카드 표시 지시가 잘못된 경우, 같은 요청에서 만든 HTML로 표시 방법을 다시 확인합니다. 이 과정에서 검색이나 저장을 다시 실행하지 않습니다.

일반 대화에서 직접 생성하는 미리보기는 이번 응답의 `MARUI_FILE` 블록을 먼저 보내고, 마지막 종료 줄 다음에 설명을 씁니다. 도구가 첨부한 카드는 중복 생성하지 않습니다. Gateway는 카드 형식과 미리보기 등록 여부를 검사합니다. 표시할 수 있는 카드가 없으면 `preview_generation_failed`로 실패하고, 일부만 열 수 있으면 해당 파일과 경고를 함께 남깁니다.

채팅 웹은 HTML 카드가 로드와 화면 크기 측정을 마치거나 이미지가 로드되면 답변과 작업 완료 안내를 표시합니다. 영상·음성 재생, 외부 실행 및 저장은 별도로 확인합니다. 15초 내로 표시를 확인하지 못하면 ‘다시 불러오기’로 해당 카드만 다시 열 수 있습니다. 생성 실패 후 요청을 재전송하면 작업이 다시 실행될 수 있으니 먼저 기존 결과를 확인하세요.

## 대화창 파일 첨부

다운로드 전용 5개까지는 개별 첨부하고 6개부터 ZIP 하나로 전달합니다. 표시할 카드와 미리보기는 별도로 보존합니다. 동명 다운로드는 번호를 붙이고 숨김 파일은 반환하지 않습니다. 일반 대화의 명시적 종료·세션 삭제 시 저장된 첨부 원본과 결과 파일을 함께 정리합니다. 다른 세션에 복제한 파일과 Runner 작업공간은 유지합니다.

허용된 일반 도구는 현재 요청의 원본이 필요할 때 `gateway.file.input`으로 이름과 offset=0을 보내고, 응답의 content를 Base64로 디코딩한 다음 next_offset이 null일 때까지 이어 읽습니다. 동명 파일에는 전체 첨부 목록의 index(0부터)를 함께 지정합니다. 보안 입력은 지정된 단일 파일과 실행 승인을 유지하며 index를 받지 않습니다. 수정본은 별도 파일로 첨부합니다. 실행 승인과 파일 반환은 구분합니다.

일반 대화에서 **＋ → 모든 파일**을 선택하면 확장자 없는 파일을 포함해 어떤 형식이든 원본을 첨부할 수 있습니다. 파일과 사진의 개수나 개별 크기 제한은 없습니다. **설정 → 일반 옵션 → 메시지당 첨부 총용량**에서 1~500 MB를 선택하세요. 기본값은 500 MB이며 1 MB는 1,048,576바이트입니다. 같은 Gateway 키의 웹과 Android에 함께 적용됩니다. 한도를 초과하면 첨부를 줄이거나 한도를 조절한 뒤 다시 보내세요.

**사진·동영상**으로 선택하면 이미지 입력을 지원하는 모델에 사진은 축소한 JPEG로, 동영상은 소리 없이 대표 장면 4장으로 보냅니다. 원본 크기와 변환한 장면 합계 중 더 큰 값을 파일별로 합산합니다. 기기에서 한 번에 선택할 수 있는 수를 넘으면 여러 번 추가하세요. 모델의 입력 한도는 별도로 적용됩니다.

첨부한 파일 중 미리보기를 지원하지 않는 형식, 분석에 실패한 파일, 50 MiB 초과 파일은 원본으로 보관합니다. 허용된 도구가 현재 요청의 원본을 나눠 읽을 수 있습니다. 파일을 첨부해도 코드나 매크로는 자동 실행되지 않습니다.

UTF-8 텍스트와 코드(txt, md, csv, tsv, json, log, yaml, yml, xml, py, js, html, css, java, kt)는 본문을 읽습니다. 문서(pdf, doc, docx, hwp 5, hwpx, xls, xlsx, ppt, pptx)는 글자와 표에서 추출한 내용을 읽습니다. 서식과 그림은 생략될 수 있고 스캔본의 글자 인식은 지원하지 않습니다. 열기 비밀번호가 설정된 엑셀(.xls, .xlsx)의 보안 입력 연결은 50 MiB까지 지원합니다. 업로드 시 내용을 열거나 미리보기를 만들지 않습니다. 파일을 열려면 보안 입력과 암호화된 원본 읽기를 지원하는 스킬을 연결하고, 해당 스킬을 사용할 요청에 파일을 첨부하세요. 비밀번호는 채팅에 쓰지 마세요. 보안 입력을 마치면 연결된 도구가 원래 요청의 첨부로 작업을 이어갑니다. 이전에 이 단계에서 중단됐다면 같은 대화에서 파일을 다시 올리지 않고 이어서 처리해 달라고 요청하세요. 기존 보안 카드의 도구와 연결이 유지된 경우 이전 엑셀 파일 하나를 선택해 다시 사용할 수 있습니다. 승인 화면에서 파일명과 실행 대상을 확인하세요. 오디오(mp3, wav, m4a)는 길이·코덱 등 파일 정보만 확인하며 음성을 전사하지 않습니다.

압축 파일(zip, 7z, rar, tar.gz)은 내부 목록과 UTF-8 텍스트를 읽습니다. 압축 해제 후 합계 256MiB, 최대 4,096개 항목까지 지원합니다. 암호·분할 압축·링크는 지원하지 않습니다. ZIP은 저장 또는 Deflate 방식만 지원합니다. 파일 안의 코드와 매크로는 실행하지 않습니다.

Gateway 이미지의 판독기는 requirements-uploads.txt 패키지와 libarchive13, antiword를 사용합니다. 32,000자를 넘는 텍스트와 문서·압축·오디오 원본은 대화 요청에 연결해 별도로 저장합니다. 허용된 `general_fact_lookup`으로 같은 대화에서만 조회하며 맥락 초기화 이전 자료는 제외합니다. 일반 채팅은 JSON 본문 72 MiB까지 지원합니다. 파일명은 최대 180자입니다. GET /v1/settings/general에서 attachment_limit_mib를 조회하고 PUT /v1/settings/general/attachment-limit에 같은 필드 하나를 정수로 보내 변경합니다. 대용량 파일은 POST /v1/sessions/{session_id}/chat에 Content-Type `application/vnd.marui.chat`을 사용하세요. 첫 줄은 UTF-8 JSON과 LF입니다. 각 첨부에 data 대신 binary_size(원본 바이트 수)를 적고 해당 파일을 목록 순서대로 구분자 없이 이어 보냅니다. 원본 파일은 kind=file, 사진·영상은 source_size와 JPEG별 frame_sizes를 지정하고 해당 순서로 바이트를 보냅니다. 미리보기 분석 실패 시 keep_original=true로 원본을 보존합니다. 메타데이터 4 MiB와 키별 총용량(최대 500 MiB)이 적용됩니다. 요청 동안 전용 임시 파일에서 한 개씩 검증합니다. 기존 설치는 Caddyfile의 대화 경로 제한도 함께 변경하세요.

이전에 받은 파일은 일반 대화에서 파일명이나 전달 시각을 말해 다시 확인할 수 있습니다. `general_fact_lookup`의 `service=gateway, connector=attachments`에서 `list` 또는 `search`로 같은 대화의 사용자 텍스트·코드·문서·압축·오디오와 답변 첨부를 조회합니다. `arguments={query?, role?, offset?}`에서 query는 파일명 일부, role은 user 또는 assistant입니다. `read`는 반환된 ref 또는 기존 upload_id를 받습니다. 압축 파일은 목록에서 index를 골라 member로 지정합니다. 최대 50MiB 파일에서 텍스트와 추출된 문서 본문을 12,000자씩 읽고 next_offset으로 이어 갑니다. 압축 후에도 검색할 수 있지만 맥락 초기화 전 자료, 삭제된 파일, 바이너리 내용과 실행 카드 설정은 제외합니다. 답변 작성 중 내보낸 파일은 임시 ref로 읽고, 전달 후에는 목록에서 다시 찾습니다.

일반 대화에서 도구 개발이 허용되면 `tool_develop`의 `search`에서 연결된 라이브러리 도구의 현재 tool_id와 version을 확인하고 `action=source`에 두 값을 최상위로 전달합니다. 기본은 주 소스이며 `arguments={path,offset}`으로 paths에 표시된 포함 파일이나 해당 도구의 실행 설정(@tool)을 조회합니다. 조회는 실행이나 추가 승인 없이 처리합니다. 수정·실행 권한은 그대로 적용합니다.

## 러너 내부 권한

Ubuntu 러너는 키별 영구 환경 안에서 root로 실행합니다. 키 관리 → Tool Runner 설정 → 도구 러너 내부 root 권한 허용을 켜면 해당 키의 일반 대화에서 도구가 일회성 컨테이너 안에서 root로 실행됩니다. 시스템 파일 변경과 임시 실행 파일을 지원하며 작업이 끝나면 사라집니다. 신규 키는 기본 해제입니다. 해제하면 제어기가 설정을 동기화하면서 진행 중인 해당 root 작업을 중지합니다. 호스트·다른 키 접근 권한은 없습니다. 재사용 패키지 환경은 읽기 전용이며 네트워크 선언, 보관함 권한, 실행 승인과 자원 한도는 별도입니다.

## 도구 실행과 SDK 관리

일반 대화에서 새 도구를 개발할 때 누락된 이름·설명과 스킬 문서 형식, 입출력 스키마, 의존성 표기, SDK 모의 응답, 보안 입력 필드를 보정합니다. 필요한 경우 도구를 쓸 수 없는 보조 모델에 누락된 소스·시험·모의 응답 등 한 항목만 요청합니다. 보정한 정의는 원래 검사와 합성 시험을 통과해야 합니다. 패키지 관리자·이름·버전 고정 조건을 유지하고 설치 승인을 따릅니다. 새 SDK 권한, 비밀값, 영구 계정 연결을 만들지 않습니다. 승인 거부와 지원하지 않는 설정은 중단합니다.

도구별 합성 시험은 1~10개이고 `tests` 배열 전체가 8,192바이트 이하여야 합니다. 크기는 비ASCII 문자를 이스케이프하고 불필요한 공백을 제거한 JSON으로 계산합니다. 새 도구를 만들거나 등록할 때 한도를 넘긴 배열을 제출하면 보조 모델에 수정을 요청하지 않고 `invalid_tool_tests`와 `detail.stage=test_limits`를 반환합니다. `count`와 `bytes`를 각각 `max_count`와 `max_bytes`에 대조하고 성공·경계·거절 사례를 유지하며 중복이나 긴 예시를 줄여 다시 제출하세요. 기존 시험을 자동으로 삭제하지 않습니다.

저장한 AI 단독 SDK 도구의 대화 중 코드 예외나 잘못된 응답은 기존 합성 시험과 규격에서 만든 추가 입력으로 검증합니다. 재현되면 소스만 수정합니다. 실제 호출 인자와 응답, 계정 값은 수정 모델에 보내지 않습니다. 예약·카드·실시간 영상, 공유 소스, 보호 도구, 권한·승인 오류, 재현되지 않은 오류는 이 경로에서 수정하지 않습니다. tool_sdk_repair_ready는 수정본을 검증해 저장했다는 뜻입니다. 원래 작업은 반복하지 않습니다. 이미 발생한 효과를 확인한 후 새 요청에서 최신 버전과 승인 조건을 확인하세요.

일반 대화에서 로컬 첨부 파일의 암호는 보안 입력으로 받고 매번 실행 승인을 받습니다. 도구 개발 시 requests.attachment_contract를 참고해 gateway.file.input과 binding=attachment인 password 필드, 공개 문자열 대상을 선언하세요. 로컬 도구에는 gateway.runtime, gateway.progress, gateway.attachment만 추가할 수 있습니다. 컨테이너의 외부·LAN 통신과 소켓 생성을 차단합니다. gateway.network를 이미 선언한 도구의 권한과 승인 조건은 유지됩니다.

build·submit의 자동 수정은 제출별로 정의·시험 예시·소스가 한도를 공유합니다. 기본 3회이며 0~5회로 설정합니다. 대화를 다시 열어도 제출 순서와 실제 수정 횟수, 한도, 검증 결과 또는 중단 사유를 확인할 수 있습니다. 개발 결과의 development 또는 detail.development로 단계별 횟수를 확인합니다. 정의 오류의 detail.path와 hint는 수정할 항목과 방법을 알려 줍니다.

- 일반 대화에서 도구는 키별로 제공되는 공통 SDK를 자유롭게 조합합니다. SDK 자체는 서버 개발과 배포를 통해서만 변경합니다. 도구 개발은 Python과 JavaScript를 지원합니다. 설정 → Tool 및 Secret → Gateway SDK 목록에서 SDK를 선택하면 설명, 지원 채널, 현재 키의 최초 실행 확인 대상 여부, 사용 정책과 호출 규격을 표로 확인할 수 있습니다. 승인된 패키지는 도구 관리 → 설치 관리에서 확인합니다.
- 모든 실제 대화 도구는 서버의 유휴 실행 슬롯 5개 중 하나를 이용합니다. 네트워크 전용 슬롯은 없습니다. 로컬 첨부 암호 전용 도구를 제외한 일반 도구는 모든 슬롯에서 인터넷과 LAN에 직접 연결할 수 있으며, 선언하지 않은 코드도 통신할 수 있습니다. 목적지별 필터와 전송별 확인은 없습니다. 신뢰하는 도구만 실행하세요.
- 모의 검증은 네트워크와 실제 계정 없이 실행합니다. 세션 도구도 실제 실행할 수 있습니다. 실행 환경은 일회성 컨테이너입니다. Python의 subprocess로 컨테이너 내 셸 명령을 실행할 수 있습니다. 영구 Ubuntu 작업공간과는 분리됩니다.

### 스킬 시험 범위와 실행 실패 진단

일반 대화에서 스킬을 개발하거나 수정하면 에이전트가 합성 시험별 SDK 호출과 모의 보안 필드 사용 여부를 확인합니다. `test_coverage`에 시험 번호와 선언된 이름만 기록하며, 거절 사례에서만 사용했거나 확인할 수 없는 경로를 구분합니다. 호출 기록만으로 기능 성공을 보장할 수 없습니다.

대화 중 실행한 스킬이 `ok: false`를 반환하면 실행 상태는 유지하고 모델에 `_gateway_review`를 전달합니다. 같은 대화와 도구 버전의 시험 기록이 있으면 함께 보여 줍니다. 이전 요청의 실패 건수는 서로 다른 입력을 포함할 수 있습니다. 모델이 예상한 거절과 처리 실패를 구분하고 코드, 전달 경로, 의존성 버전 등을 비교해 기존 수정 절차로 검증합니다. 다른 형식의 결과도 요청의 성공 조건과 대조합니다. 이 안내가 자동 재실행이나 추가 권한을 부여하지 않습니다. 승인 거절이나 외부 처리 여부가 불명확하면 멈춥니다. 예약·백그라운드·카드 실행에는 대화 중 진단을 추가하지 않습니다.

### 영상 처리와 실패 진단

일반 대화에서 `tool_develop`의 `requests.tool_modules`에 `av`와 `PIL`이 표시될 때만 도구에서 PyAV와 Pillow를 직접 가져옵니다. 별도의 wheel이나 기기별 SDK가 필요하지 않습니다. 새로 배포할 때는 실행 이미지도 함께 빌드하세요. 승인된 직접 통신 도구가 보관함 필드를 읽고 메모리 안에서만 인증합니다. RTSP 열기와 읽기에 시간 제한을 두고 영상·주소·오류 원문을 로그에 남기지 않습니다. 일반 미리보기와 JPEG 첨부, 별도 등록한 라이브 스트림은 서로 다른 경로입니다. 기존 도구와 계정 권한은 자동 변경되지 않습니다.

일반 대화에서 카메라 도구를 재생하면 기존 도구 승인과 계정 설정을 확인합니다. 영상의 최대 속도는 초당 60장입니다. 원본의 프레임 속도와 실행 시간, 네트워크, 브라우저 처리 능력에 따라 달라집니다. 영상을 닫거나 대화를 이동하면 재생을 중단합니다.

[RTSP 영상 도구](examples/rtsp-live/SKILL.md)는 PyAV와 Pillow로 사설망 TCP 554의 stream1 또는 stream2를 읽습니다. 직접 통신이 가능한 도구이므로 신뢰하는 코드와 카메라에만 계정을 연결하세요. 일반 대화에서 gateway.network와 gateway.preview만 선언한 도구를 연결하고, preview:true인 .marui.json에 stream 객체의 label, tool_id, version, arguments를 지정합니다. 실제 도구 ID와 버전을 쓰고 인자에는 device와 stream만 넣습니다. 영상 카드의 재생 확인은 한 번만 유효하며 통신이 끊기면 약 10초 뒤 실행을 취소합니다. Ubuntu에 등록하는 기존 소스 방식과 별개입니다.

[RTSP 사진 도구 예제](examples/rtsp-frame/SKILL.md)는 신뢰할 수 있는 사설망의 카메라에서 554번 포트와 확인된 stream1 또는 stream2 경로만 사용합니다. 설치 및 연결 후 해당 도구에 계정 사용을 별도로 허용하세요. 실제 계정이 필요 없는 검증은 `python -m pytest -q tests/media_runner_docker.py`로 실행합니다. 호스트에 ffmpeg와 Docker가 필요합니다.

## 스킬 라이브러리

실행 스킬의 도구들이 함께 사용할 절차는 파일 목록의 `references/tool-usage.md`에 1,000자 이내로 적습니다. 연결한 도구의 상세 규격에서 `skill_usage`로 전달되고 상시 노출 도구는 직접 호출 설명에 포함됩니다. 모델이 읽는 공개용 문서이므로 비밀값을 넣지 마세요. [업무별 예시와 적용 방법](docs/R6_SKILL_GUIDES.md)을 참고하세요.

설정 → Tool 및 Secret → 스킬 라이브러리에서 내 스킬을 열면 출처와 파일, 실행 도구, 변경 이력을 확인할 수 있습니다. AI가 기존 기능을 확인한 뒤 개발·확장 여부를 판단하고 작업 전에 대화에 알립니다. 일반 대화에서 새 스킬은 세션에서 먼저 사용하고 모델이 재사용할 가치가 있다고 판단하면 등록합니다. 지속 사용을 요청하면 바로 등록할 수 있습니다. 등록 전에도 알림이 표시됩니다. 세션 스킬 등록 시 포함된 실행 도구 전체를 함께 검증하고 이동합니다.

라이브러리에 등록된 모든 실행 도구가 직접 예약 대상입니다. 설정 → 예약 및 자동 메시지 → 도구 직접 실행에서 연결된 기능을 고릅니다. 사용 중지, 명시적 차단, 검증 실패와 입력·계정 누락을 먼저 해결하세요. 지침만 있는 스킬은 AI 작업으로 예약합니다.

- **실행 도구** 이름을 누르면 기본 정보와 지원하는 사용 설정, 실행, 기록이 열립니다. ⋯, 우클릭, 길게 누르기 또는 Shift+F10으로 개별 작업을 엽니다. 선택을 누르면 표시 중인 도구를 함께 검증하거나 키 기본값을 바꿀 수 있습니다. 모두 비활성화는 채널별 예외도 바꿉니다. 소스와 연결은 유지됩니다.
- **세션 스킬 등록** 설정 → Tool 및 Secret → 스킬 라이브러리 → 세션 스킬에서 원래 대화와 버전, 최근 사용, 동일 버전을 확인하세요. 활성 상태이며 개발이 허용된 대화의 도구만 표시합니다. 소스와 연결 대상을 확인한 뒤 등록 및 연결을 승인하세요. 이름이 겹치면 새 스킬 이름을 지정합니다. 모의 검증 후 일반 대화로 이동하며 실제 작업은 실행하지 않습니다. 계정 연결을 재확인하세요. 실패 시 설치 관리에서 기록을 확인하고, 패키지 설치가 필요하면 원래 대화에서 요청하세요.
- **스킬 라이브러리 메뉴** 공용 도구에서 공개된 항목을 가져와 검토하고 설치합니다. 설치 관리에서 설치 기록과 승인된 패키지를 확인합니다. 검증 및 최적화에서 연결 오류, 90일 미사용, 동일 버전 중복과 작업·예약·카드 참조를 확인하세요. 검토 목록을 여는 것만으로 도구가 삭제되지 않습니다. 기본 설정에는 자동 수정 횟수와 SDK별 최초 실행 승인이 있습니다.

일반 대화의 `tool_search`는 호출 별칭과 원래 도구 이름(`registered_name`), 소속 스킬 이름(`skill_name`), 개별 설명과 스킬 설명을 검색합니다. 정확한 도구 이름을 먼저 보여줍니다. 도구명과 개별 설명에서는 공백·밑줄·하이픈 표기도 대조합니다. 문구 전체가 일치하지 않으면 두 단어 이상이 일치하고 도구 자체에 일치 단어가 있는 후보를 찾습니다. 모델이 보낸 검색어만 사용하며 실행할 도구는 모델이 고릅니다.

일반 Codex 대화의 기존 예약 의도 분류가 실행될 때 현재 키에 연결된 필요시 사용 스킬 도구의 등록명과 설명(최대 160자)을 함께 보냅니다. 이름이 겹치거나 비활성화된 도구는 제외합니다. 목록은 12 KiB 이내이며 분류기는 후보를 최대 3개까지 추천하거나 빈 목록을 반환합니다. 주 모델에는 현재 권한과 버전을 재확인한 후보의 실행 규격을 상세 검색과 같은 한도에서 제공합니다. 추천은 승인이나 실행 요청이 아닙니다. 주 모델은 후보를 무시하거나 추가 검색할 수 있습니다. 상시 제공 도구의 기존 경로는 유지합니다.

서로 다른 기능을 함께 찾아야 할 때는 `tool_search(query="데이터 조회", also=["카드"], detail="execution")`처럼 추가 검색어를 최대 두 개 전달할 수 있습니다. 같은 ID는 한 번만 표시합니다. 일반 검색에서 같은 우선순위의 필요시 사용 도구와 상시 제공 도구가 함께 검색되면 상시 제공 도구의 입력 규격은 생략합니다. 정확한 이름이나 direct 범위로 검색하면 상시 제공 도구의 상세 정보도 요청할 수 있습니다. 해당 검색어의 우선순위가 낮은 후보는 `detail_omitted="related"`로 요약합니다. 같은 턴에서 이미 제공한 동일 규격은 `already_returned`로 표시합니다. 이전 규격을 쓸 수 없으면 선택한 ID로 `tool_describe`를 호출하세요. 등록명과 별칭은 검색·표시용이며 필요할 때 불러오는 도구는 결과의 `tool_id`와 `version`으로 실행합니다.

일반 대화에서 필요할 때 불러오는 도구의 실행 규격은 현재 채널에서 `tool_search(query="검색어", detail="execution")`으로 함께 조회할 수 있습니다. 기본값 `summary`는 기존 요약 형식을 반환합니다. 상세 모드는 앞쪽 후보 3개까지 검토하고 상세 항목 합계 12 KiB 안에서 입력·출력 규격, 권한 조건, ID와 버전을 반환합니다. `detail_omitted`가 `limit`(순번) 또는 `size`(크기)이거나 `input_schema`가 없으면 선택한 ID로 `tool_describe`를 호출합니다. 검색 뒤 버전이 바뀌면 다시 검색하고, 거절되면 중단합니다. 실행 시점에 권한과 승인을 다시 확인합니다. JavaScript에서는 `const result = typeof raw === "string" ? JSON.parse(raw) : raw`로 읽고 오류를 검사합니다. 상세 검색에서 선택한 `result.tools` 항목 또는 개별 상세 조회 결과를 `d`로 사용합니다. `tool_call`에 `{tool_id: d.tool_id, version: d.version, arguments: inputs}`를 전달합니다. 도구의 입력 규격은 `inputs`에 적용됩니다. 진단·진단 결과·이력 조회도 같은 ID와 버전을 최상위에 지정합니다.

요청 검증에서 거부하면 기존 오류 코드와 함께 `detail.stage=request_validation`, `executed=false`, `missing`과 `invalid` 목록을 제공합니다. 이 표시는 해당 호출이 시작되지 않았다는 뜻입니다. 누락된 값은 추측하지 않고 현재 채널에서 확인합니다. 승인과 버전 검사는 그대로 적용하며 결과가 불명확한 외부 작업은 재전송하지 않습니다.

**설정 → Tool 및 Secret → 스킬 라이브러리 → 기본 설정 → 도구 최초 실행 승인**에서 최초 확인 대상을 선택합니다. 기본 대상은 파일 및 네트워크 SDK입니다. 여러 대상이 있어도 한 번만 확인합니다. 자동 승인은 이 키의 일반 대화에서 같은 도구가 변경되어도 유지됩니다. 임시 도구는 동일한 이름과 소스·규격일 때 재사용합니다. 거절하면 중단하고, 이번만 허용은 다음 실행에 적용되지 않습니다. 기존에 별도 지정한 수동·조건부·자동 설정은 개별 도구에서 변경할 수 있습니다.
예약 등록과 실행에는 최초 실행 승인과 계정 사용 승인 창이 뜨지 않습니다. 명시적 차단, 계정·채널 연결 및 버전 검증은 유지됩니다. 조건부 승인 규칙은 설정 → 일반 대화 세션 → 도구 승인과 외부 기억 권한에서 편집합니다.

웹 대화의 **설정 → Tool 및 Secret → 스킬 라이브러리**에서 내장 도구와 스킬의 실행 항목을 검색합니다. 필터 및 정렬에서 분류, 연결 채널, 상태, 정렬 순서와 출처별 묶음을 선택합니다. 이 화면을 열어도 외부 서버를 새로 조회하거나 스크립트를 실행하지 않습니다.

- 키 기본값은 **항상 로드**, **필요시 사용**, **비활성화** 중에서 선택합니다. 필요시 사용은 모델이 검색하고 현재 버전을 확인한 뒤 공통 호출로 실행하는 방식입니다. 변경한 목록은 다음 요청부터 적용되며 실행 시 권한과 연결을 다시 검사합니다. 로드 설정만으로 접근 권한이 생기지 않습니다.
- 검색 결과를 선택해 키 기본값을 일괄 변경할 수 있습니다. 도구별 호출 횟수, 성공 횟수, 평균 시간, 마지막 사용일과 정의 크기의 토큰 추정치를 확인합니다. **최적화에서 제외**를 켜면 해당 도구의 자동 로드 변경, 보관·중복 검토와 자동 수정을 막습니다.
- 일반 대화에서 마루이가 설치·자동 등록한 라이브러리 도구는 같은 키의 일반 대화에 기본 연결됩니다. 최초 로드 방식은 **필요시 사용**입니다. **일반 대화에 연결**로 사용 여부를 조정할 수 있습니다. 격리 도구와 Ubuntu 작업공간의 권한은 별도입니다. **현재 대화에서 실행**을 열고 JSON 객체를 입력한 뒤 실행합니다. 모델이 요청한 실행은 기존 승인 정책을 따릅니다.
- 일반 대화에 연결한 라이브러리 도구가 Gateway SDK를 사용하지 않으면 작업 접수 후 최대 3초 동안 결과를 기다립니다. 그 안에 완료된 16 KiB 이하의 JSON 결과는 모델이 같은 답변에 사용할 수 있습니다. 첨부 파일이 있거나 결과가 더 크면 작업 카드에 보관합니다. 대기 시간이 지나면 같은 작업이 계속 실행되므로 다시 요청할 필요가 없습니다. HTML 결과를 대화에 제공하거나 완료 알림을 요청한 경우에는 기존처럼 완료까지 기다립니다.
- 대화에서 실행 중인 전경 도구는 진행 영역에 표시하고, 별도로 계속 실행하는 작업의 결과 카드는 답변 아래에 남습니다. 도구 목록에서 직접 실행한 작업은 실행 시각 순으로 표시합니다. 진행 중인 작업을 취소할 수 있습니다. 별도 작업 카드는 진행 상황과 결과를 함께 보여 줍니다. **첨부 파일**을 누르면 내려받을 파일을 볼 수 있습니다. 화면을 다시 열어도 기존 작업을 조회합니다. 도구 버전·권한·연결이 바뀌면 이전 결과가 보이지 않을 수 있습니다. **이 키에서 격리 도구 실행 허용**을 끄면 대기·실행 중인 스크립트 작업도 취소를 요청합니다.
- 관리자가 **키 관리 → Ubuntu runner 설정 → Runner 파일 관리 및 다운로드 허용**을 켜면 해당 키로 파일 내용을 읽거나 변경하고 내려받을 수 있습니다. 기존 키는 기본 해제이며 운영자 키는 관리할 수 있습니다. 도구 실행 승인과 별도로 관리합니다.

### 도구의 데이터, 파일과 카드

- gateway.state는 JSON을 저장합니다. 일반 대화에서 session은 현재 대화, tool은 같은 키의 동일 도구, key는 같은 키의 여러 도구가 공유합니다. 기존 채팅용 저장 용량 상한은 제거했습니다. 변경 시 최신 리비전을 사용하세요.
- gateway.sqlite.list, create, execute, batch, delete는 키별로 이름을 지정한 독립 SQLite DB를 관리합니다. 같은 키에서 여러 도구가 사용할 수 있습니다. SQL 값은 params에 제공하며 일괄 처리는 오류 시 모두 취소합니다. SELECT는 LIMIT과 OFFSET으로 1,000행씩 읽을 수 있습니다. 삭제에는 confirm_name으로 이름을 다시 전달합니다. Gateway 운영 DB에는 연결할 수 없습니다.
- gateway.file은 키별 작업공간의 목록, 읽기, 쓰기, 복사, 이동, 휴지통과 첨부를 지원합니다. 별도 승인 없이 최신 버전 토큰을 검사하고 신규 생성 시 덮어쓰기를 차단합니다. 직접 파일 관리 화면의 다운로드 권한과는 별개입니다.
- gateway.confirm은 1,000자 이내 질문, choices 문자열 목록과 선택적 fields 입력을 받습니다. 대기는 90초입니다. 민감한 인증정보는 tool_secure_input에서만 받습니다.
대화가 종료되면 해당 세션의 임시 도구와 결과 파일을 정리합니다. 결과 첨부는 5개까지 개별 제공하고 더 많으면 하나의 ZIP으로 묶습니다.

### 실행 전 진단

설정 → Tool 및 Secret → 스킬 라이브러리의 제목 오른쪽에서 체크 표시로 **전체 검증**을 시작하고 원형 화살표로 목록을 새로고침합니다. 기본 정보에서 **개별 검증**을 실행할 수 있습니다. 키당 한 회차만 실행하며 같은 버전의 마지막 결과만 표시합니다. 내장 도구는 등록 규격과 설정을 확인합니다. 예제 또는 모의 응답이 없는 스크립트는 격리 환경에서 컴파일만 검사합니다. 합성 테스트는 외부 서비스를 호출하거나 기존 실행 허용 상태를 변경하지 않습니다. 연결된 스크립트는 모델이 tool_develop의 diagnose로 검사하고 diagnosis로 결과를 조회할 수 있습니다.

### 도구 개발과 시각화 카드

- 일반 대화에서는 Ubuntu Runner를 연결하지 않아도 Tool Runner에서 도구를 개발·실행합니다. Ubuntu 셸과 실제 작업공간에는 기존 연결이 필요합니다.
- 모델이 Python 또는 Node.js JavaScript를 선택합니다. `tool_develop`에서 `search`와 `requests`로 기존 도구와 SDK를 확인하고 `build` 또는 `submit`을 사용합니다. 일반 대화의 기본 저장 범위는 세션입니다. instructions에 사용법과 결과 확인 방법을 적고, 세션 스킬의 라이브러리 전환에는 promote를 사용합니다. 이름이 겹치면 동일 카드에서 새 이름을 입력하거나 교체 가능한 단일 스킬을 교체합니다.
- 새로운 `packages`는 pip, npm, apt 이름과 버전을 배열로 함께 보냅니다. 한 번의 사용자 동의로 하위 의존성까지 설치합니다. Runner Controller는 키마다 가장 최근에 만든 패키지 이미지를 보관합니다. 이전 이미지 정리는 분마다 점검하며, 실행이나 준비 중인 작업과 컨테이너가 참조하는 이미지는 보호합니다. 정리된 조합을 다시 쓰려면 설치 승인이 필요합니다. 패키지 설치 스크립트도 실행되므로 출처와 버전을 확인하세요. 도구 이미지 생성은 기본 Runner 이미지 빌드 이후 `docker build -t llm-gateway-tool-runtime:dev51 - < ops/Tool.Dockerfile`을 사용합니다.
- `verify_live`는 검증된 핸들과 합성 예제 번호만 받아 임시 파일·상태·SQLite 또는 공개 조회를 시험합니다. 모델은 개인정보와 외부 쓰기가 필요한 경우 생략합니다. Tool Runner는 LAN·인터넷에 접속할 수 있어 직접 네트워크 요청의 동작까지 차단하지는 않습니다. 실제 실행은 `run`으로 구분합니다.
- 설정 → Tool 및 Secret → 스킬 라이브러리 → 기본 설정에서 자동 수정은 0~5회(기본 3회)로 지정합니다. 사용자·SDK 도구 수정 시 라이브러리 변경 사실을 알립니다. 일반 도구의 구성·사용 중지·복원·내보내기는 별도 승인 없이 수행합니다. 패키지 설치, 보관함 가져오기·최적화, SDK별 도구 최초 확인, 계정 사용 조건은 독립적으로 적용합니다.
- 이전에 올린 암호화 엑셀의 비밀번호를 아직 입력하지 않았다면 같은 대화에서 ‘앞서 첨부한 파일의 보안 입력을 열어 줘’라고 요청하세요. 원본이 남아 있고 사용 가능한 도구와 고정 대상이 하나면 첫 입력 카드가 열립니다. 후보가 여러 개면 도구와 대상을 먼저 확인합니다. 카드 표시만으로 비밀값이 저장되거나 도구가 실행되지 않습니다.
- 일반 대화에서 파일 비밀번호는 **보안 입력 → 임시 연결하고 계속**으로 입력합니다. 대상 파일과 도구를 확인한 뒤 실행마다 허용하세요. 같은 대화에서 미완료 작업을 재시도할 때는 원래 파일을 지정하세요. 같은 도구 ID와 호환되는 필드라면 코드 수정·라이브러리 전환 후에도 다시 입력하지 않고 새 버전 사용을 승인할 수 있습니다. 보관함에 기존 값을 복사하거나 삭제하지 않습니다.
- 임시값은 현재 대화의 도구·대상별로 별도 암호화해 재시작 후에도 유지합니다. 첨부는 원래 메시지와 업로드 ID까지 일치해야 합니다. 대화 복제, 예약, 다른 실행 환경에는 전달하지 않습니다. 대화 삭제, 원본 업로드 삭제 시 해당 임시값을 삭제합니다. 대화 닫기는 삭제와 다릅니다. 맥락 초기화 후 이전 대상 재사용은 차단됩니다.
- 개발 시 secret_fields의 필드마다 binding을 지정합니다. tool 또는 생략은 영구 연결, attachment는 gateway.file.input이 있는 도구의 파일별 임시 입력, session은 파일 입력 없는 도구의 대상별 임시 입력입니다. 한 도구에서 임시 유형 하나와 영구 필드를 조합할 수 있습니다. 영구 필드는 설정에서 먼저 연결합니다. tool_secure_input에 tool_id, version, target을 전달합니다. 첨부는 binding=attachment와 사용자 파일 attachment_ref를 함께 지정합니다. 현재 업로드가 하나면 ref를 생략할 수 있습니다. 기존 비밀번호 전용 파일 도구도 명시적으로 이 방식을 선택할 수 있습니다. 재선택할 때는 attachment_ref만 전송합니다. 새 카드에서 같은 대상의 값을 교체할 수 있습니다.
- 설정 → Tool 및 Secret → 스킬 라이브러리 → 설치 관리 → 도구 설치 기록에서 등록 결과를 확인하세요.
- **설정 → Tool 및 Secret → Secret 및 Key**에서 비밀값을 관리합니다. 비밀값 목록의 + 버튼으로 도구 없이 1~12개 필드를 묶어 등록할 수 있습니다. 별칭·카테고리·필드 ID에는 비밀값을 넣지 마세요. 도구 연결 관리에서 도구와 대상 ID, 범위를 선택하고 기존 계정을 연결하거나 새로 만드세요. 필드 ID가 다르면 같은 종류의 필드를 직접 선택합니다. 등록만으로 연결하거나 인증하지 않습니다. 설치된 도구의 보안 입력 카드도 사용할 수 있습니다.
- 앱에 이미 열려 있던 대화에서 이전 승인 화면이 보이면 ‘새 버전이 준비되었습니다’ 안내의 ‘새로고침’을 누르세요. 작성 중인 내용은 먼저 보관하세요. ‘나중에’를 누르면 현재 화면을 유지합니다. 안내가 보이지 않는 이전 앱 화면은 앱을 완전히 종료했다가 다시 열어 주세요. 승인이나 실행 요청을 다시 보낼 필요는 없습니다. 목록 조회 승인에서는 같은 대상이 두 번 표시되지 않으며, 원래 입력은 ‘기술 정보’에서 확인할 수 있습니다.
- 도구 실행 승인과 계정 재승인 카드에서 대상과 권한을 확인하세요. 버튼 위에는 지금 실행할지, 남은 작업을 이어갈지, 연결만 갱신할지가 표시됩니다. ‘기술 정보’를 누르면 도구 버전, 필드 연결 또는 실행 요청 원문이 펼쳐집니다. 펼치거나 접어도 승인되지 않습니다. 채팅 테마를 변경해도 펼침 상태는 유지됩니다.
- 일반 대화에서 스킬을 수정하거나 변경된 도구를 사용할 때, 원래 채팅에 ‘계정 재승인’ 카드가 표시됩니다. 대상, 계정 별칭, 전달 정보와 기존 승인 정책을 확인하고 ‘재승인하고 계속’을 누르면 같은 요청의 남은 작업을 이어갑니다. 별도 실행 승인은 그대로 적용됩니다. 앱으로 돌아오면 대기 중인 승인 카드를 다시 확인합니다. 5분이 지나 요청이 만료됐다면 답변 아래 ‘새 재승인 카드 열기’를 누르세요. 대상과 계정을 확인하고 5분 안에 ‘연결만 재승인’을 누르면 연결만 갱신합니다. 이전 작업은 재개되지 않습니다. 실행하려면 다시 요청하세요. 승인 기록이 남아 있는 원래 대화에서만 열 수 있습니다. 거절·취소한 요청에는 표시되지 않습니다. 계정이나 필드를 바꾸려면 도구 연결 관리를 이용하세요.
- 도구 연결 관리의 연필 버튼으로 계정, 대상 ID, 사용 범위, 비밀값 승인 방식(수동·조건부·자동)을 함께 수정합니다. 대상 ID나 범위를 바꾸면 기존 대상의 예약은 보류됩니다. 체크한 연결의 승인 방식을 일괄 변경하거나 연결을 해제할 수 있습니다. 재승인이 필요한 연결은 먼저 개별 검토하세요. 사용 현황에서 마지막으로 도구에 값을 전달한 시각과 관련 예약을 확인합니다. 사용 시각만으로 인증 성공 여부를 알 수 없습니다. 일반 대화는 같은 키의 사용 허가를 공유합니다. 키마다 나눈 암호화 키로 영구 저장하며 원문을 다시 표시하지 않습니다. 변경과 삭제는 설정에서만 가능합니다.
- 계정 사용 승인은 자동·조건부·수동 중 선택하며 도구 실행 승인과 별개입니다. 비밀번호만 바꾸면 기존 허가는 유지되고, 계정이나 코드가 바뀌면 재승인합니다. 직접 실행 예약은 등록한 계정을 수동·조건부 설정에서도 자동 사용합니다. 계정을 전환할 때 반영할 예약을 고르세요. 제외한 예약은 보류합니다.
- 일반 대화에서 보안 카드의 ‘저장하고 이어서 진행’을 누르면 계정 연결 후 원래 요청의 남은 작업을 자동으로 이어갑니다. 필요한 승인과 결과는 같은 카드에 표시됩니다. 계정 연결만으로 인증이나 실제 작업이 성공한 것은 아닙니다. 대화 맥락이 초기화된 경우 이전 요청은 재개하지 않습니다. 다시 열 때는 상태만 확인합니다. 설정에서 계정을 저장해도 이전 작업은 실행하지 않습니다.
- 등록은 접속 시험을 하지 않습니다. 실제 실행에서 인증이 거절되면 계정과 대상 설정을 확인하세요. 채팅·HTML·코드에 값을 입력하지 마세요. 승인된 도구와 패키지는 원문을 받아 외부로 보낼 수 있습니다. 전송 대상 제한이 없으므로 신뢰할 수 있는 코드에만 연결하세요.
- 개발 시 tool_develop의 requests에서 credential_contract를 확인합니다. gateway.network와 secret_fields, target_field를 선언하고, 실행 프로세스 안에서만 `operation("gateway.secret", field="password")["value"]`를 읽습니다. 설치 시험은 live=false와 합성 값으로 진행합니다.
- 대화에서 기본 지침, MEMORY.md와 일지, 하위 폴더의 Markdown 문서를 같은 방식으로 관리합니다. [문서 관리 방법](#대화에서-지침과-장기기억-관리하기)을 참고하세요.

### 스킬 최적화

**설정 → Tool 및 Secret → 스킬 라이브러리 → 검증 및 최적화 → 스킬 최적화**에서 항목을 선택합니다. 정기 실행은 기본으로 꺼져 있습니다. 켜면 매주 일요일 오전 4시(한국 시간)에 실행합니다. **지금 최적화**는 정기 실행을 끈 상태에서도 같은 항목을 적용하며 다음 정기 시각을 바꾸지 않습니다. 이미 진행 중이면 해당 회차를 표시합니다.

일반 대화의 최적화는 AI가 직접 개발한 라이브러리 스킬을 대상으로 합니다. SDK를 사용하는 실행 기능도 같은 자동 로드 기준을 적용합니다. 자동 로드로 계정과 실행 승인이 바뀌지 않습니다. 실행 환경과 휴지통 정리는 키 단위의 별도 설정을 따릅니다.

- **채널별 자동 로드 조정**은 키 기본값이 필요시 사용이고 채널에서 기본값을 따르는 항목에 적용합니다. 최근 30일 중 3일 이상, 서로 다른 요청 10건 이상에서 성공하면 해당 채널에 항상 로드합니다. 같은 요청 안에서 반복 호출해도 한 건입니다. 30일간 호출이 없으면 자동 지정만 해제합니다. 직접 설정한 채널, 예약·작업 참조, 최적화 제외 항목은 유지합니다. 대화가 진행 중이면 로드 변경을 건너뜁니다.
- **미사용·중복 도구 검토**는 연결 없이 90일 이상 사용하지 않은 스크립트와 동일 버전의 중복 후보를 표시합니다. 코드의 병합, 보관, 삭제는 자동으로 하지 않습니다.
- **이전 도구 버전 정리**는 환경 정리와 독립적이며 기본 해제입니다. 최근 5개와 검증된 최근 5개, 참조·보호 버전을 유지하고 30일이 지난 나머지 이전 버전만 정리합니다. 삭제된 비공유 AI 실행 기능은 삭제 날짜가 확인될 때만 삭제 후 30일부터 정리하며 보호·참조 및 스킬 전체 복원 이력은 유지합니다. 합성 시험 실패 단계·코드·재시도 횟수는 원문 없이 30일 보관합니다. 검토나 전달이 끝나지 않은 예약은 실행 결과와 회차 이력을 보존합니다.
- **환경 정리**와 **휴지통 7일 후 영구 삭제**는 각각 기본 해제입니다. 파일 관리 권한이 필요합니다. 환경은 마지막 사용 후 7일이 지나고 참조가 없으며 같은 이미지와 승인 패키지로 재생성할 수 있을 때만 정리합니다. 휴지통은 옵션을 켠 뒤에 옮긴 항목 중 7일 이상 지나고 변경되지 않은 항목만 최적화 실행 시 영구 삭제합니다. 이 옵션을 끄면 이전 대상은 자동 정리에서 빠집니다. 프로젝트, 보호 파일·폴더와 이를 포함한 폴더는 유지합니다.
- 모델이 작성하는 도구는 결과의 `_attachments` 항목마다 `purpose`를 지정할 수 있습니다. 임시(`temporary`), 캐시(`cache`), 전달용(`delivery`), 재사용(`reusable`), 장기 보관용(`permanent`), 미분류(`unknown`)를 지원합니다. 용도는 참고 정보이며 파일의 보관 기간, 소유권이나 삭제 권한을 바꾸지 않습니다.
- **예약 실행 내역**에는 영구 도구 등록·삭제 알림과 회차별 최적화 카드가 표시됩니다. 변경 내용과 정리 전후 여유 공간 차이를 확인하세요. 중단되면 같은 카드에서 다시 시도할 수 있습니다. 카드를 다시 열어도 작업을 실행하지 않습니다.
- 성공 이력은 7일, 오류 이력은 14일, 일별 통계는 한국 날짜 기준 최근 90일만 보관합니다. 키별 누적 통계는 유지합니다. 기존 누적 통계에서 과거 요청과 일별 사용량을 추정하지 않으므로 최근 사용 지표는 배포 후부터 쌓입니다.

### 실행환경 관리

예약 및 자동 메시지와 같은 너비 기준을 사용합니다. 넓은 창에서는 Task Runner나 Tool Runner를 열면 왼쪽에 하위 메뉴, 오른쪽에 선택한 내용이 표시됩니다. Task Runner는 상태 보기부터 열리고 Tool Runner는 실행 현황을 표시합니다. 좁은 창에서는 Task Runner의 목록에서 항목을 선택합니다.

**Task Runner → 상태 보기**에서 Ubuntu Runner의 `/workspace`가 있는 디스크의 사용률, 총용량, 사용량, 사용 가능한 용량과 일반 대화의 연결 설정을 확인합니다. 연결 상태 오른쪽 스위치로 일반 대화 연결을 켜고 끕니다. 변경은 즉시 저장됩니다. 키에서 Ubuntu Runner를 허용해야 하며 연결이 꺼져 있어도 여기서 다시 연결할 수 있습니다. 디스크 사용량은 일반 대화를 연결하면 표시되며 사용 가능한 용량에서 시스템 예약 공간은 빠집니다. 새로고침 아이콘으로 다시 조회할 수 있습니다.

**설정 → 실행환경 관리 → Task Runner → 파일 탐색기**에서 접속 채널로 Ubuntu Runner에 연결된 일반 대화를 선택합니다. 연결 설정과 파일 관리 권한은 그대로 유지됩니다. 현재 폴더를 검색하고 경로 옆 **세 줄 아이콘**을 눌러 이름순, 큰 파일순, 최근 수정순 중 하나를 선택할 수 있습니다. 폴더는 항상 파일보다 먼저 표시됩니다. 파일 관리 권한이 있으면 **폴더별 용량**에서 각 폴더로 이동할 수 있습니다.

- 상단 아이콘은 왼쪽부터 **폴더 생성, 파일 업로드, 다운로드, 수정, 복사, 이동, ZIP 압축, 대화에 첨부, 삭제**입니다. 파일 관리 권한이 필요합니다. 선택에 따라 사용할 수 있는 작업이 달라집니다. 말풍선은 대화 초안에 첨부하고 빨간 휴지통은 확인 후 선택 항목을 휴지통으로 옮깁니다. 경로 옆 휴지통은 휴지통을 엽니다.
- 행을 우클릭하거나 길게 누르거나 **⋯**를 누르면 같은 작업과 이름 변경, ZIP 압축 풀기, 상세 정보를 선택할 수 있습니다. 키보드로는 Shift+F10을 누릅니다. 선택한 행에서 메뉴를 열면 선택 전체에 적용하고, 선택하지 않은 행에서 열면 그 행만 선택합니다.
- 파일을 누르면 상세 정보와 지원되는 이미지·PDF 미리보기가 열립니다. 자동 정리 제외를 지정할 수 있습니다. PDF 지원 여부는 브라우저에 따라 다릅니다. 링크·특수 파일·하드링크는 처리하지 않습니다.
- 항목을 선택해 이름 변경, 복사·이동, ZIP 생성·해제, UTF-8 편집과 다운로드를 진행합니다. 경로는 현재 키의 작업공간을 기준으로 입력합니다. 기존 경로를 덮어쓰지 않습니다. 파일 전송과 복사·ZIP 작업은 16 MiB, 편집은 1 MiB, ZIP은 최대 2,000항목입니다. 다운로드 번호는 120초간 한 번만 유효합니다.
- **대화에 첨부**는 일반 대화의 초안에 복사합니다. 메시지는 직접 보내세요. 첨부 제한은 기존 입력창과 같습니다. 다른 대화의 초안은 현재 페이지에서 유지합니다. 원본을 지워도 이미 복사한 첨부는 남습니다.
- 스킬 라이브러리의 실행 도구에서 기능을 열고 **실행 → 현재 대화에서 실행 → Runner 파일을 입력값으로 선택**에서 96,000바이트 이내 파일을 JSON 문자열 필드 하나에 전달할 수 있습니다. 텍스트 또는 Base64를 선택합니다. 실행 요청 시 버전과 권한을 확인합니다. 입력 전체 128 KiB와 도구 스키마 제한도 적용됩니다. 대기 중에 원본이 바뀌어도 실행은 요청 시 복사한 내용만 사용합니다.
- 프로젝트와 보호 파일도 직접 휴지통으로 옮길 수 있습니다. 연결된 프로젝트 선택은 해제됩니다. 작업 중이면 완료 후 다시 시도하세요. 휴지통은 공간을 계속 사용하며 복원 또는 별도 확인 후 영구 삭제가 가능합니다. 복원 경로가 겹치면 새 경로를 선택하세요. 휴지통 자동 비우기는 스킬 최적화에서 별도로 켠 경우에만 적용합니다.

**Tool Runner → 실행 현황**은 공용 슬롯의 점유 수와 빈자리를 원형 차트로 보여 줍니다. 현재 슬롯은 5개로, 실행 준비와 정리 중인 작업도 자리를 차지합니다. 내 대기 작업 수와 가장 오래 기다린 시간은 현재 키 기준입니다. 화면을 보는 동안 10초마다 갱신하며 수동으로도 새로고침할 수 있습니다. 미사용 환경 정리는 설정 → Tool 및 Secret → 스킬 라이브러리 → 검증 및 최적화 → 스킬 최적화에서 선택할 수 있습니다.

### AI 도구 만들기와 복구

일반 대화는 Ubuntu Runner 연결 없이 도구를 개발하고 실행할 수 있습니다. 일반 대화에서 등록한 라이브러리 도구는 일반 대화에 연결됩니다.

검증한 `scope=session` 도구는 보안 입력 후 또는 다음 메시지에서도 **같은 세션**에서만 재사용합니다. `linked_channels: []`는 정상입니다. `tool_search`의 available 또는 on_demand에서 상세 검색하고, 입력 규격이 생략된 경우 `tool_describe`로 확인한 뒤 `tool_call`에 `tool_id`, `version`, `arguments`를 전달합니다. 실행 승인과 보관함 계정 사용 조건은 그대로 적용됩니다. 일반 세션을 명시적으로 종료하거나 삭제할 때 정리합니다. 기존 클라이언트가 명시한 `scope=turn`은 이전처럼 다음 요청에 공개하지 않습니다.

일반 대화의 원래 대화에서 “세션 도구를 수정하고 시험해 줘”라고 요청하세요. 라이브러리 전환은 필요 없습니다. `tool_develop`의 `search`와 `source` 후 `repair`에 현재 `tool_id`, `version`, 수정한 `source`와 합성 `tests`를 보냅니다. 세 채널 모두 패키지 변경을 지원하며 새 패키지 설치에는 승인이 필요합니다. 기존 시험과 추가 시험을 통과하면 같은 ID로 두고 새 버전을 저장합니다. 사용 중이거나 버전이 바뀌면 저장하지 않습니다. `verified`와 버전을 확인하고 `vault_reapproved`가 참이면 해당 연결의 재승인이 완료된 상태입니다. `vault_review_required`가 남으면 실행을 멈추고 연결을 확인하세요. 실행 승인은 별도입니다. 요청한 실제 작업만 새 버전으로 호출합니다.

세션에서 `diagnose`와 `diagnosis`로 모의 진단과 결과를 확인하고, `history`와 `usage`로 버전과 사용량을 조회합니다. `restore`에는 `target_version`을 지정합니다. 기존 도구의 소스 수정과 세션 도구 복원은 별도 승인이 없습니다. `export`로 소스 ZIP을 첨부할 수 있습니다. `archive`로 중지한 뒤 `configure`로 다시 켤 수 있습니다. 기본값은 필요시 사용이며 항상 사용은 다음 요청부터 적용됩니다. 세션 이력은 대화 삭제·초기화 및 라이브러리 전환 시 정리됩니다.

기존·신규 세션 도구의 소스는 도구 개발이 허용된 원래 대화에서 `tool_develop`의 `search` 후 `action=source`로 조회합니다. 일반 대화에서 같은 방식으로 페이지를 읽습니다. 설치 요청 시 `proposals`와 `search`를 확인한 후 `{"action":"promote","tool_id":"…","version":"…"}`을 보냅니다. 기존 코드와 모의 시험을 그대로 검증하며 실제 기기를 호출하지 않습니다. 패키지 설치에는 해당 승인이 필요합니다. 이름이 겹치면 사용자가 선택한 새 스킬 이름(`library_name`)으로 저장합니다. 내부 호출 이름은 유지됩니다. 취소, 사용 중, 시험 실패 시 기존 도구를 유지합니다.

성공하면 `status=installed`, `scope=library`, `linked_channels`를 확인합니다. 세션 목록에서 빠지고 ID·버전은 유지됩니다. 재승인을 완료하지 못하면 `vault_review_required=true`가 유지됩니다. 실행에는 라이브러리 승인 설정이 적용됩니다.

일반 대화에서 방금 등록한 도구도 같은 요청에서 검색하고 상세 조회할 수 있습니다. 실행을 요청한 경우 계정과 실행 승인을 확인한 뒤 한 번만 실행합니다. 합성 시험 통과와 실제 실행 결과는 구분합니다. 설치 직후 `next=run`이면 반환된 ID·버전과 입력으로 `tool_develop`의 `run`을 사용합니다. 공통 `tool_call`도 같은 실행 경로를 사용하므로 두 번 호출하지 않습니다.

`tool_not_linked`는 채널 연결, `tool_disabled`는 사용 중지, `tool_approval_denied`는 승인 미성립, `tool_action_unsupported`는 지원하지 않는 관리 작업을 뜻합니다. `tool_catalog_stale`은 다음 요청에서 새 목록을 확인합니다. 기존 별칭은 재연결하지 않습니다.

현재 키에서 찾을 수 없는 도구(`tool_not_found`)는 다시 검색합니다. 다른 대화의 세션 도구(`tool_session_mismatch`)는 원래 대화에서 사용합니다. 권한이나 연결 제한(`tool_not_allowed`)은 설정을 확인합니다. 실행 결과가 불확실하면 중복 실행하지 마세요.

- 스킬의 합성 시험이 실패하면 최초 실패한 시험과 원인, 마지막 검증 결과, 자동 수정 상태를 구분해 안내합니다. 자동 수정 모델은 한 번에 최대 90초 동안 응답을 기다립니다. 도구별 검증 시작 후 180초 안에서 수정과 재검증을 진행하며, 대화에 남은 시간이 짧으면 더 일찍 중단합니다. 검증에 실패하면 기존 버전을 유지합니다. 일반 대화에서 최초 실패는 `tool_test_failed`의 `detail.suite`, `path`, `reason`으로 확인합니다. 코드 분석 실패에는 줄 번호가, 실행 중 예외에는 유형이 포함될 수 있습니다. 자동 수정 후 마지막 실패는 `latest_failure`, 수정 결과는 `repair.status`에서 확인합니다. 기존 30일 정리 정책에 따라 소유자별로 실패 종류와 시험 위치, 수정 상태를 기록합니다. 원문 예외와 입력·출력값은 이 기록에 저장하지 않습니다.
- `tool_develop`의 `repair`에서 기존 시험과 새 `tests`를 모두 통과해야 합니다. 추가 시험에만 최상위 `mocks`로 기존 모의 응답을 덮어쓸 수 있습니다(도구당 16 KiB). 실제 네트워크와 비밀값은 사용할 수 없습니다. 일반 대화에서는 같은 소스와 추가 시험을 보내면 기존 승인 절차를 거쳐 저장이나 자동 수정 없이 검증합니다. 이때 `status=unchanged`, `verified=true`를 함께 확인합니다. `executed=false`는 실제 업무를 실행하지 않았다는 뜻입니다.
- **설정 → Tool 및 Secret → 스킬 라이브러리 → 기본 설정 → 자동 수정 횟수**에서 0~5회 중 선택합니다. 기본은 3회입니다. SDK가 없는 도구의 자동 복구는 AI가 만든 독립 스크립트의 코드 오류가 합성 입력으로 재현되는 경우에 적용합니다. 호환되는 이전 정상 버전을 먼저 검사하고, 필요하면 모델이 제안한 수정본을 재검증합니다. 일반 도구 수정은 대화에 미리 알립니다. 스킬에 포함된 소스는 스킬의 수정 정책을 따릅니다. 최적화 제외 항목·권한 문제·환경 장애·외부 작업은 자동 수정 대상에서 제외합니다.
- 새로 개발한 도구를 같은 요청에서 실행하다 복구하면 새 버전의 실행 권한을 다시 확인하고 한 번만 이어서 시도합니다. 이미 대화와 분리된 작업은 카드에서 결과를 확인한 뒤 새 버전으로 직접 실행하세요. 외부 쓰기를 자동 반복하지 않습니다.
- 일반 대화의 gateway.ai.infer는 비밀값이 없는 텍스트를 도구 실행당 최대 5회, 회당 최대 300초 동안 처리합니다. 모델의 실제 문맥·출력 한도는 적용됩니다.

- **스킬 라이브러리 → 실행 도구 → 검증 완료한 독립 스크립트 → 서버 공용 도구로 공유 요청**을 누릅니다. 운영자가 **서버 공용 도구**에서 코드와 예제를 검토한 버전만 공개됩니다. 다른 키는 **스킬 라이브러리 → 내 스킬 → 스킬 추가**에서 검토하고 별도로 설치합니다. 공유를 중단해도 이미 설치한 복사본은 회수되지 않습니다.

### 스킬 작성 지침과 기본 템플릿

Write new skill instructions and references in concise English. Keep literal identifiers, quoted values and source labels intact. Replies follow the user's language. The memory language setting still controls new memory text. Default headings for new profile entries, facts and journal progress are in English.

- 도구 개발이 허용된 일반 대화에서는 tool_develop의 action=requests 응답에 skill_template이 제공됩니다. 모델은 이를 참고해 업무에 맞는 문서를 작성합니다. 신규 build·submit의 instructions에는 SKILL.md 전체를 넣습니다. YAML name은 소문자·숫자·하이픈으로 적고 description은 기능과 사용 시점을 설명합니다.
- 경계값이나 예외에 따라 결정을 내리는 새 실행형 스킬에는 결과 상태 `status`(문자열), 값의 확정 여부 `confirmed`(불리언), 판단 근거 `reason`(문자열)을 출력 규격의 필수 항목으로 선언하도록 안내합니다. 보류·거절·입력 오류에는 확정값을 생략하고 필요하면 `next_action`(문자열)으로 다음 조치를 알려줍니다. 단순 조회와 지침형 스킬에는 이 형식을 강제하지 않습니다.
- 일반 대화에서 세 필드의 타입과 필수 선언이 모두 맞는 도구는 사용 안내에 결과 전달 방법이 추가됩니다. 확정값은 0도 그대로 전달하며 미확정이면 대안 수량을 추정하지 않습니다. 이 표시로 외부 실행이 승인되거나 실제 저장이 보장되지는 않습니다. 기존 스킬의 코드와 규격은 자동 변경되지 않습니다.
- 본문에서 적용 대상과 권한, 실제 호출 순서, 가상 입력과 예상 결과, 성공 판정, 오류별 조치와 재시도를 멈출 조건을 설명합니다. 관련 파일은 상대 링크로 연결합니다. 지침 전용 스킬은 실제 요청과 처리 방법을 예로 들고 실행 항목을 만들지 않습니다.
- 일반 대화에서 동작을 바꾸면 skill_read로 기존 지침과 실행 설정을 확인하고 skill_apply로 문서·관련 소스와 필요한 시험·설정을 함께 저장합니다. 본문만 변경하면 기존 YAML을 보존합니다. 패키지 지침 변경이 필요하면 소유자에게 알립니다.
- 구형 요청에서 실행 스킬 지침을 생략하거나 설명을 그대로 반복하면 Gateway가 입력·출력 규격에 맞춘 기본 안내를 생성합니다. 시험 원문이나 계정 정보는 예시로 복사하지 않습니다. 특정 업무에 대한 설명과 예외 처리는 모델이 작성하며 제목 개수나 글자 수로 내용의 품질을 판정하지 않습니다.
- 기본 제공 [Terminal](app/builtin_skills/terminal/SKILL.md)과 [웹 검색](app/builtin_skills/web_search/SKILL.md)에 같은 기준을 적용합니다. 신규 키의 기본 스킬은 계속 Terminal이며 저장된 스킬과 사용자가 작성한 지침을 일괄 교체하지 않습니다.

### 스킬 수정과 복원

- 일반 대화의 스킬 목록은 arguments.query로 이름, YAML description, 실행 항목을 검색합니다. editable, disabled_tools와 skill_read의 entries를 확인하세요. 현재 채널에서 관리할 수 있는 비활성 기능은 수정과 합성 검증 후에도 비활성 상태입니다. 다시 켜기 전에는 실행·직접 예약할 수 없습니다. 미연결 채널의 수정 제한을 유지합니다.
- 단일 도구의 restore는 호환되는 실행 소스만 복원합니다. 스킬 전체 복원은 skill_restore입니다. 저장 중 다른 수정이 있으면 현재 스킬을 다시 읽으세요. SKILL.md의 누락된 상대 링크와 입력 예시는 warnings 및 내 스킬에서 확인합니다. JSON 입력 코드 블록에 json tool=실행항목명으로 대상을 명시할 수 있습니다. 경고만으로 저장을 막지 않습니다.
- 지침 전용은 설정 → Tool 및 Secret → 스킬 라이브러리 → 세션 스킬 → 지침 확인 및 라이브러리 등록에서 직접 등록할 수 있습니다. 이름 충돌 시 다른 표시 이름을 사용합니다. skill_promote에는 name을 추가하고, 같은 요청의 재전송은 already_saved와 최초 등록 결과를 확인합니다. 지침 전용은 실행 도구를 만들지 않습니다.

- DB v55부터 일반 대화에서 기존 카드·영상, 직접 실행 예약과 지정 후속 단계, 대기·실행 중인 작업은 각각 저장한 버전을 사용합니다. 이를 참조하는 동안에도 새 버전을 저장할 수 있습니다. 새 호출은 최신 버전을 사용합니다. 기존 연결·사용 중지·계정·권한·취소 상태를 매번 확인하며 파일이나 권한이 없으면 대체 실행하지 않습니다.
- 같은 스킬을 다시 설치하면 동일한 내용이라도 해당 스킬의 세션 수정 권한을 모두 초기화합니다. 재전송 때는 같은 install_request를 사용하세요. 일반 편집·복원으로는 초기화하지 않습니다.
- 지침 전용 스킬은 tool_develop의 skill_create에 name과 instructions를 보내 세션에 만들고 skill_promote에 skill_id와 version을 보내 등록합니다. 실행 기능은 build로 만들고 promote로 등록합니다. 일반 대화에서는 scope를 생략하면 reusable만으로 영구 저장하지 않습니다.

- 일반 대화에서 `tool_develop`의 `skill_list`로 접근 가능한 스킬과 출처·버전을 확인합니다. `skill_read`와 `skill_history`로 지침과 참조 파일·이력을 읽습니다. `skill_apply`로 변경을 일괄 적용하고 `skill_restore`로 전체 버전을 복원합니다. 수정은 대화에서 실행하며 기존 기능의 이름을 유지하면 도구 ID도 유지됩니다. 확장 시 소스, 시험, 지침을 함께 수정하세요. 실행 설정 변경은 skill_read로 받은 이름별 선언 전체를 arguments.tools에 넣습니다. 이 필드를 생략하면 유지하고 빈 객체를 보내면 모두 해제합니다. 계정 파일은 편집 대상에서 제외합니다.
- 사용자 설치·기본 제공 스킬은 일반 대화에서 세션별로 스킬당 한 번 수정 승인을 받습니다. 같은 세션의 다음 요청에도 지침·파일·실행 기능을 함께 수정하거나 복원할 수 있습니다. 다른 세션과 공유하지 않으며 세션 종료·삭제 시 만료됩니다. 그 외 스킬은 기존 SDK 범위에서 AI가 자율 수정합니다. 미연결 기능은 대화에서 변경할 수 없습니다.
- 일반 대화에서 AI가 스킬을 수정하거나 복원하면서 도구에 SDK 작업을 추가하면 기존 수정 승인 여부와 관계없이 추가 항목이 표시됩니다. **수정 및 이후 실행 허용**을 누르면 검증과 저장에 성공한 해당 도구의 이후 실행도 자동 승인됩니다. 승인만으로 도구가 실행되지는 않습니다. 다른 SDK 작업을 추가하면 다시 확인합니다. 비활성 상태, 채널 제한, 패키지 설치와 계정 확인은 유지됩니다. 등록 도구에는 같은 키의 도구 ID 기준으로, 임시 도구에는 같은 키의 이름과 소스·규격 기준으로 적용됩니다.
- 설정 → Tool 및 Secret → 스킬 라이브러리 → 내 스킬에서 스킬을 열고 변경 이력을 펼치세요. 전체 복원은 지침, 실행 설정, 소스와 자산을 함께 되돌린 뒤 새 리비전으로 저장합니다. 기존 설치는 v53 전환 당시의 저장본부터 이력을 보관합니다. 직접 저장에는 에이전트 승인 카드가 표시되지 않습니다. 개별 도구 이력 정리와 별도로 스킬 이력은 키를 삭제할 때까지 남습니다.

### 스킬 교환과 최초 검증

**설정 → Tool 및 Secret → 스킬 라이브러리 → 내 스킬**에서 ZIP이나 폴더를 선택합니다. 스킬을 열고 내려받기 아이콘을 누르면 전체 스킬을, **실행 도구**의 스크립트 항목에서는 해당 도구와 선언한 보조 소스를 ZIP으로 받습니다. 내보내기 전에 사용자 데이터와 비밀값이 코드·자료에 포함되지 않았는지 확인하세요. 알려진 민감 경로·키 형식은 내보내기를 차단합니다. 계정 연결, 실행 이력, 승인 정보, 가상환경은 패키지에 넣지 않습니다.

- `SKILL.md`의 YAML 머리말과 패키지 경로를 검사합니다. 웹 폴더와 ZIP은 `assets/` 및 `references/`의 바이너리를 SHA-256으로 확인합니다. 파일당 64,000바이트, 전체 600,000바이트, SKILL.md 포함 26개까지입니다. 마루이 백업의 내부 실행 설정 1개는 파일 수에서만 제외합니다. Android 2.12부터 폴더에서 바이너리를 가져올 수 있습니다. 이전 버전은 ZIP을 사용하세요.
- 표준 ZIP은 SKILL.md의 YAML name과 일치하는 루트 폴더를 쓰고 description과 업무 지침, 선택적인 scripts/, references/, assets/를 담습니다. 표준 폴더와 ZIP을 가져올 때 자동 실행하거나 함수명만으로 등록하지 않습니다. 미연결 스크립트는 대화에서 검토와 연결을 요청하세요. Gateway SDK를 쓰는 도구는 해당 실행 환경이 필요합니다.
- 내 스킬에서 **마루이 백업**을 누르면 현재 파일과 실행 선언을 백업합니다. 스킬 추가 → 파일에서 가져오기 → ZIP 파일 선택으로 복원합니다. 과거 이력과 계정 연결, 승인은 제외하며 복원 전 이름과 설정을 확인하세요. 구형 scripts.json은 이전 입력으로만 읽습니다.
- 새로 추가하거나 바꾼 스크립트는 최초 실행 전에 검증합니다. 각 실행 설정에 `"tests":[{"input":{"n":2},"expected":{"sum":4}}]`처럼 합성 예제를, SDK 사용 시 `"mocks":{"state.get":{"value":1}}`처럼 응답을 추가할 수 있습니다. 예제가 없으면 스키마로 입력을 만듭니다. 필수 값을 유추할 수 없다면 예제를 명시하세요. 검증 실패 시 실제 요청을 실행하지 않습니다. 도구 관리에서 수정하거나 다시 검증을 선택합니다. 기존 설치 버전은 수정 전까지 현재 동작을 유지합니다.
- Docker 통합 검증은 `PYTHONPATH=. python tests/tool_development_docker.py`로 실행합니다. 합성 키를 쓰며 실제 모델이나 외부 계정은 사용하지 않습니다.

### 대화에서 스킬 만들기

사용할 업무와 기대 결과를 설명하면 모델이 기존 기능을 확인합니다. 글쓰기와 판단, 기존 도구를 조합하는 절차에는 지침형을, 반복 계산과 경계값 검사처럼 결과를 재현해야 하거나 새 동작이 필요한 경우에는 실행형을 우선 검토합니다. 원하는 유형이나 저장 범위가 있으면 직접 지정할 수 있습니다.

“코드 없이 이번 대화에서만 쓸 지침으로 만들어 줘”와 “검증 도구를 포함하고 새 대화에서도 쓸 수 있게 등록해 줘”처럼 요청할 수 있습니다. 등록 후 유형과 범위, 검증한 동작을 확인하세요. 등록은 실행 승인을 대신하지 않습니다.

### 실행 한도와 운영

일반 대화에서 도구가 승인 카드를 표시하면 현재 요청과 연결을 유지합니다. 승인만 기다리는 동안 다른 대화가 빈 실행 자리를 사용할 수 있습니다. 같은 대화의 후속 요청은 순서를 지킵니다. 승인 후에는 실행 자리가 날 때까지 기다릴 수 있으므로 같은 요청을 다시 보낼 필요가 없습니다. 거절·취소·5분 만료 시 해당 작업을 승인하지 않습니다. 연결 재승인과 도구 실행 승인은 별개입니다.

[8-3 승인 대기 검증 및 운영 조건](docs/APPROVAL_SLOTS.md)

Tool Runner는 도구 작업마다 일회성 컨테이너를 생성합니다. CPU 1개, 메모리 1 GiB(키 관리 → Tool Runner 설정에서 새 작업마다 1·2·3 GiB 선택), 임시 공간 32 MiB, 프로세스 48개가 기본입니다. 일반 모든 슬롯에서 네트워크를 사용할 수 있습니다. 파일은 고정 크기 정책 없이 실제 저장공간, 실행 시간, 전송·메모리 및 DB 한도 내에서 처리합니다.

- 실행 설정의 `wheels`에는 관리자가 Runner 제어기의 `/run/key-runner/approved-wheels/<sha256>.whl`에 배치한 순수 Python 패키지의 SHA-256 목록을 지정합니다. 설치 시 네트워크를 사용하지 않습니다. 키·이미지·의존성 목록이 같으면 하나의 읽기 전용 환경을 재사용합니다. 기본 키별 한도는 64 MiB(`TOOL_ENV_BUDGET_MIB`)이며 새 환경 생성에 36 MiB의 여유가 필요합니다. 별도 의존성이 없으면 기본 Python을 사용합니다.
- 스크립트 입출력 검사는 `app/tool_schema.py`에 정의한 타입, 속성, 필수 항목, 추가 속성, 배열 항목, 길이·개수·수치 범위, enum, const, anyOf, oneOf를 지원합니다. 지원하지 않는 제약은 등록 시 거부합니다.
- 대화의 실행 요청은 대상·버전·입력·권한에 연결됩니다. 대기 상태에서 15분이 지나면 만료합니다. 대기 입력과 카드 결과는 Gateway DB에 암호화해 두고, 입력은 종료 시 제거합니다. 성공 기록은 7일, 실패·취소 기록은 14일 후 정리하며 누적 통계는 키가 유지되는 동안 남습니다.
- `GET /v1/tool-library`로 목록과 설정을 조회하고 `PUT /v1/tool-library/rules`에 최신 `revision`, 대상별 전체 설정 `edits`를 보냅니다. 충돌 시 다시 조회하세요. 장기기억 검색용 기존 `PUT /v1/tool-library/load`도 유지합니다.
- `POST /v1/sessions/{session_id}/tool-jobs`에는 `tool_id`, `version`, `arguments`, `request_id`를 보냅니다. 응답이 유실되면 같은 ID와 입력으로 다시 요청합니다. 같은 경로의 GET은 상태와 결과를, 하위 `/{job_id}/cancel`의 POST는 취소를 처리합니다.
- Docker 실행 검증은 준비된 `llm-gateway-key-runner:bounded` 이미지와 테스트 전용 임시 DB로 `PYTHONPATH=. python tests/tool_runtime_docker.py`를 실행합니다.

### 스킬 도구의 버전 이력과 복원

**설정 → Tool 및 Secret → 스킬 라이브러리 → 도구 이름 → 기록 → 버전 이력**에서 현재 버전과 다른 파일을 확인합니다. 복원 전 버전도 같은 화면에서 다시 선택할 수 있습니다.

- 현재 등록된 도구의 실행 파일과 선언된 보조 파일, 해당 진입점의 설정을 보관합니다. 동일한 파일은 한 키 안에서 한 번만 저장합니다. 최초 확인 전의 코드나 삭제한 스킬 전체를 복원할 수는 없습니다. 스킬에서 도구를 제거하면 목록에서 사라지며 기존 보관본은 DB에 남습니다. 키를 폐기하면 해당 키의 이력과 코드도 삭제합니다.
- 입력 규격·요청 권한·파일 구성 등이 달라졌거나 다른 도구가 함께 쓰는 파일까지 바뀌는 복원은 차단합니다. 현재 스킬 지침, 일반 참고 파일은 유지합니다. 복원은 코드를 실행하거나 외부 작업을 재시도하지 않습니다.
- 현재 버전 외에 실행 검증을 통과한 최근 5개 버전을 구분해 표시합니다. 검증 이력이 없는 기존 항목에는 기본 검사 표시를 사용합니다. 자동 정리 전까지 과거 보관본도 유지합니다.
- `GET /v1/tool-library/history?tool_id=…`는 코드 본문을 제외한 이력과 현재 상태값 `state`를 반환합니다. 다음 페이지는 응답의 `before`를 같은 이름의 쿼리 매개변수로 전달합니다. `POST /v1/tool-library/restore`에는 `tool_id`, 대상 `version`, 조회한 `state`를 보냅니다. 409 응답 시 최신 연결과 버전을 다시 확인합니다.
- 기존 스킬 저장 형식과 DB 버전 48을 유지합니다. 구 서버에서는 이력과 검색 설정을 사용하지 않습니다. 구 서버를 사용하는 동안 여러 번 수정하면 재배포 시 최종 상태만 보관할 수 있습니다.

## macOS와 Ubuntu에서 시작하기

`GATEWAY_HTTP_BIND` selects the host IPv4 address for HTTPS (5447) or direct HTTP (8000). The default is loopback. See [LAN access and existing installations](docs/ubuntu-proxy.md#lan-access) before changing it.

On Ubuntu with AppArmor enabled, `./setup.sh` and `python3 scripts/gateway_apparmor.py --apply` detect the installed parser. AppArmor 3.x uses ABI 3.0 and 4.x uses ABI 4.0. No manual profile edits are needed.

[Ubuntu, proxies and backend containers](docs/ubuntu-proxy.md) covers corporate CA trust, mirrors, first installation and upgrades. Operator keys can save public server-wide addresses in **설정 → 일반 설정 → 프록시 및 패키지 저장소**. Apply image and service changes with `python3 -m scripts.network_compose -- up -d --build --wait` while Gateway is running.

With Runner Controller installed, saving **키 관리 → 모델 접근** starts the installed workers needed by any active key. Removing the last grant stops that worker. Login and permission are separate. The Antigravity overlay now selects the shared Dockerfile's `antigravity-worker` target.

웹 안내의 [Ubuntu 서버 설치](https://localhost:5447/guides#install)에서 접속 방식과 러너 사용 여부에 맞는 명령을 복사할 수 있습니다. 원격 서버에서는 해당 서버 주소의 `/guides#install`을 여세요.

Mac은 Docker Desktop, Ubuntu는 Docker Engine과 Compose v2 이상을 사용합니다. 실행 계정에서 `docker info`가 성공해야 합니다. 기본 구성은 로컬 Docker 엔진을 사용합니다. 개인 스킬과 기존 서버의 인증서는 필요하지 않습니다.

```sh
cd server
./setup.sh
docker compose up -d --build --wait
docker compose exec -T gateway python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health').status)"
./keygen.sh web-password
```

`setup.sh`는 없는 경우에만 `.env`, `compose.yaml`, `Caddyfile`을 예시에서 복사합니다. 새 Ubuntu 설치 시 Docker 소켓의 그룹 번호를 `.env`에 기록합니다. 이미 설치한 경우 호스트를 옮겼다면 `stat -c %g /var/run/docker.sock`의 결과와 `DOCKER_SOCKET_GID`를 맞추세요. 소켓을 모든 사용자에게 개방하지 마세요. Ubuntu에서 Docker가 AppArmor를 사용하면 설치 스크립트가 관리자 권한으로 Gateway 격리 프로필과 러너 초기화 전용 프로필 두 개를 설치하고 새 설정에 `RUNNER_APPARMOR=1`을 기록합니다. SSH 러너에는 Docker 기본 정책이 유지됩니다. 기존 호스트 설정을 옮기는 경우 Compose에도 해당 환경 변수와 그룹 설정을 반영하세요.

- 기본 HTTPS 주소는 `https://localhost:5447`입니다. Caddy가 내부 인증서를 생성합니다. `docker compose exec -T caddy cat /data/caddy/pki/authorities/local/root.crt > ./gateway-local-ca.crt`로 공개 루트 인증서를 복사하고 `curl --cacert ./gateway-local-ca.crt https://localhost:5447/health`로 검증할 수 있습니다. 원격 Ubuntu는 SSH 포트 포워딩으로 접근하세요. 공용 인터넷에 자동 노출되지 않습니다.
- 실제 추론에는 `.env`의 `LIVE_INFERENCE=1`, `docker compose up -d gateway` 및 아래의 Codex 로그인이 필요합니다. Sheets MCP는 별도로 연결합니다. 문서의 192.0.2.x와 203.0.113.x는 예시 주소입니다.
- Gateway와 Caddy만 필요하면 일반 설치 대신 `./setup.sh --gateway-only`를 사용한 후 `docker compose up -d --build --wait gateway caddy`로 시작하세요. 키별 Ubuntu 러너는 로컬 Docker 소켓에 접근하는 컨트롤러와 커널의 loop 장치, ext4 지원이 필요합니다. 러너를 사용하지 않는 환경에서는 이 두 서비스만 실행할 수 있습니다.

### Caddy 없이 HTTP로 설치하기

새로 clone한 저장소의 `server`에서 기본 설치 대신 다음 명령을 실행합니다.

```sh
./setup.sh --http
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:8000/health
./keygen.sh web-password
```

기본 주소는 `http://127.0.0.1:8000/marui`와 `http://127.0.0.1:8000/keys`입니다. 실제 추론에는 위의 LIVE_INFERENCE 설정과 Codex 로그인이 필요합니다. 러너도 생략하려면 `./setup.sh --http --gateway-only`를 실행하고 `docker compose up -d --build --wait gateway`로 시작합니다.

HTTP는 비밀번호, 키, 대화 내용을 평문으로 전송합니다. 다른 기기에서 직접 접속해야 한다면 시작 전에 `.env`의 `GATEWAY_HTTP_BIND`를 서버의 신뢰할 수 있는 내부망 IP로 지정하고 방화벽에서 접속 범위를 제한하세요. 포트는 `GATEWAY_HTTP_PORT`로 변경합니다. 외부망에는 공개하지 마세요. localhost 외 HTTP 주소에서는 브라우저의 푸시 알림, 오프라인 설치 및 클립보드 기능이 제한될 수 있습니다. HTTPS 프록시 뒤에서는 기본 HTTPS 인증 정책을 유지하세요.

설치 모드는 `.env`의 `COMPOSE_FILE=compose.yaml:compose.http.yaml`로 유지됩니다. 기존 HTTPS 설치는 자동 전환하지 않습니다. 전환하려면 먼저 현재 구성으로 `docker compose down`을 실행하고 볼륨은 유지하세요. 그런 다음 `.env`의 COMPOSE_FILE에서 compose.yaml 바로 뒤에 `:compose.http.yaml`을 추가하거나 HTTPS 복귀 시 제거합니다. 다른 오버레이는 유지하고 `docker compose config --services`로 Caddy 포함 여부를 확인한 뒤 다시 시작하세요.

### Ubuntu에서 Gateway 격리 오류 복구

Ubuntu 24.04에서 Docker가 AppArmor를 사용하는 경우 `./setup.sh`는 러너 포함 여부와 관계없이 Gateway에만 `marui-gateway` 프로필을 연결합니다. 설치에는 Python 3, AppArmor 4, 로컬 Docker Engine과 관리자 권한이 필요합니다. `.env`의 기존 COMPOSE_FILE 목록에 `compose.apparmor.yaml`이 추가됩니다. 이후에는 프로젝트 폴더에서 `docker compose`를 사용하세요. 파일을 직접 지정하면 이 오버레이도 마지막에 포함해야 합니다.

기존 v48 서버에서 `isolation_policy_unavailable`과 `bwrap: Failed to make / slave: Permission denied`가 함께 발생하면 업데이트한 소스 또는 패치 파일을 기존 서버 폴더에 넣고 작업이 끝난 뒤 실행합니다.

```sh
python3 scripts/gateway_apparmor.py --apply
```

기존 이미지로 먼저 임시 컨테이너에서 격리를 검사합니다. 검사에 성공하면 기존 HTTP 또는 HTTPS 구성을 유지하고 Gateway만 다시 만듭니다. 연결이 잠시 끊길 수 있습니다. 마지막에 `marui-gateway: gateway-sandbox-ok`를 확인하세요. CLI 실행 계정이 .env를 관리해야 합니다. Compose 파일 선택을 셸에서 재정의하지 마세요.

새 컨테이너의 첫 상태 검사에서는 비공개 상태 파일 읽기, 작업 공간 쓰기, 네트워크 연결이 모두 차단되는지 검증합니다. 실패하면 `docker compose logs --tail 50 gateway`와 `docker inspect "$(docker compose ps -q gateway)" --format '{{json .State.Health.Log}}'`를 확인하세요. AppArmor 프로필이 있는 다른 호스트로 이전할 때도 먼저 설치 스크립트를 실행하세요. AppArmor가 없는 Mac으로 옮길 때는 COMPOSE_FILE에서 `:compose.apparmor.yaml`만 제거하세요.

## 일반 대화와 키별 RAM

- **키 관리 → 새 키 발급 또는 키 설정 수정 → RAM 한도**에서 1·2·4·8·16 GiB를 선택하세요. 한 키에 연결한 모든 채널이 이 한도를 공유합니다. 기본값은 1 GiB입니다. 영구 디스크의 크기와 파일은 유지됩니다.
- 변경 후 키 목록에서 **적용됨**을 확인하세요. Docker에 할당된 메모리보다 큰 값은 적용할 수 없습니다. 실행 중인 프로세스가 있거나 현재 사용량이 새 한도 이상이면 **축소 대기**로 표시하고 주기적으로 다시 시도합니다. 백그라운드 프로그램이 계속 실행 중이면 종료한 뒤 새로고침하세요.
- 서버 업데이트 시 Gateway와 runner-controller를 함께 빌드하고 교체하세요. 기존 Compose 설정과 볼륨을 유지합니다. DB 스키마 48은 첫 시작에 적용되므로 업데이트 전 Gateway DB와 키 복사 데이터를 함께 백업하세요. Ubuntu와 macOS, 직접 HTTP와 Caddy HTTPS에 동일한 기능이 적용됩니다.

## 키별 데이터 보관

스키마 47부터 각 키의 스킬 지침, 스크립트, 참조 파일, 리비전을 `gateway-data` 볼륨의 `gateway.sqlite3`에 함께 저장합니다. 기존 서버를 옮길 때는 이 볼륨과 암호화 키가 들어 있는 `key-copy-data`를 함께 안전하게 백업하세요. 첫 시작 시 기존 키별 파일을 읽고 원본과 대조합니다. 이전이 실패하면 원본을 복원한 뒤 다시 시작하세요. 이전에 성공하면 기존 폴더는 읽지 않습니다. 이전 파일은 복구용으로 남기며 직접 편집해도 반영되지 않습니다. 스키마 37 미만의 가계부 DB에서만 `LEGACY_LEDGER_OWNER_ID`로 원래 소유 키를 지정해야 합니다.

설정 → 화면 및 테마 → 테마에서 퓨어 화이트와 새 화이트 테마 10종을 선택할 수 있습니다. 퓨어 화이트에서는 8가지 추천색 중 하나를 고르거나 포인트 색을 직접 지정할 수 있습니다. 같은 화면의 ‘의도칩 배경색’에서 색을 고르거나 6자리 HEX 코드를 입력하세요. 선택한 배경색은 브라우저나 기기에 저장되며 테마를 바꿔도 유지됩니다. ‘기본색으로 복원’을 누르면 연회색으로 돌아갑니다. 첫 번째 키워드는 민트색, 두 번째는 라벤더색으로 표시되며 테마를 바꿔도 유지됩니다. 제목과 칩 테두리는 항상 검은색입니다. 기존 시스템 설정이나 삭제된 테마를 쓰던 기기에는 퓨어 화이트가 적용됩니다. 직접 선택한 테마는 브라우저나 기기에 저장됩니다. 빈 대화 첫 화면의 즐겨찾기 명령어 3개는 클릭하면 즉시 실행되고 길게 누르면(웹 우클릭 포함) 버튼 위에 수정·삭제 아이콘 바가 나타나 편집할 수 있으며, 비어 있는 슬롯은 별도의 `+` 아이콘 버튼 없이 `＋ 자주 쓰는 요청 추가` 버튼 자체를 눌러 등록합니다. 초기 대화 화면에서 키보드가 올라오면 즐겨찾기 버튼은 자동으로 숨겨집니다. 작업 내역은 펼쳤을 때도 테두리 상자 없이 깔끔하게 표시되고, 모든 팝업 다이얼로그는 둥근 모서리와 하단 버튼 여백을 적용했습니다. 종료·만료된 대화는 별도 재개 버튼 없이 메시지를 입력하고 전송하면 자동으로 재개 후 처리됩니다. 입력창 `+` 버튼은 `사진 첨부`·`파일 첨부` 세로 메뉴를 열고, 모델·추론 수준은 Bottom Sheet에서 Pill 버튼으로 고릅니다. 모든 설정·캘린더·러너·키 관리 화면은 카드 리스트와 토글 스위치로 통일되어 있으며, 신규 키 로그인과 부트스트랩은 일반 대화 채널에서 진행됩니다. 설정 화면 맨 아래에는 로그아웃과 같은 줄 오른쪽에 앱 버전(`v1.0.0`)이, 그 아래에 저작권 및 개발자 정보가 표시됩니다.

기존 키의 권한·기억문서·스킬·도구 라이브러리·비밀값 보관함(새 키 소유자로 재암호화 및 도구 ID 재매핑)을 모두 복제하면서 초기 `BOOTSTRAP.md`만 넣어 새 키를 만들려면 서버에서 아래 명령을 실행하세요.

```sh
docker compose exec gateway python -m scripts.clone_key --source-purpose 영준 --purpose 은주
```

(`IDENTITY.md`·`SOUL.md`·`USER.md`까지 빈 초기 템플릿으로 되돌리려면 `--reset-persona`, 대화형 부트스트랩을 쓰려면 `--bootstrap-mode chat` 옵션을 추가할 수 있습니다.)

Codex, Antigravity, Claude Code를 하나의 HTTPS Gateway로 사용하는 LLM 서버입니다. Codex와 Claude Code는 OpenAI 호환 채팅 API를 제공하고, Antigravity는 로그인한 Google 계정에서 사용할 수 있는 모델과 추론 강도를 대화별로 선택할 수 있습니다. 세 백엔드 모두 세션을 만들어 대화를 이어가거나 응답을 스트리밍하고 진행 중인 요청을 취소할 수 있습니다.

로컬 서버 바로가기 · [서버 안내](https://localhost:5447/guides) · [웹 대화](https://localhost:5447/conversions) · [키 관리](https://localhost:5447/keys)

개발 코드는 `~/Desktop/LLMServer/server`에 있습니다. 운영 Docker Compose 명령은 `~/Desktop/LLMServer-production/server`에서 실행합니다.

Android 채팅 앱은 [MaruiAndroid](../MaruiAndroid/README.md)에서 개발합니다. Android Studio에서 해당 폴더를 열면 됩니다.

## 대화에 파일 첨부하기

첨부한 파일은 입력창 위에 클립 아이콘과 함께 한 줄씩 쌓입니다. 파일이 4개면 첫 파일명과 `+3`만 표시합니다. `+3`을 눌러 전체 목록을 펼치고 파일명 옆의 ×를 눌러 개별 파일을 뺄 수 있습니다.

## 시각화 카드

HTML 카드의 높이는 마지막 문단이나 차트 범례의 아래쪽 여백까지 포함합니다. 같은 카드에서 요약과 상세 내역을 오가면 현재 내용에 맞춰 높이가 늘거나 줄어듭니다. 기존 대화를 다시 열어도 적용됩니다.

시각화 카드 아래의 ‘첨부 파일’을 누르면 원본 파일 목록이 펼쳐집니다. 파일 이름을 눌러 내려받거나 ‘첨부 파일’을 다시 눌러 목록을 접을 수 있습니다. 목록을 열고 닫아도 카드에 입력한 내용은 유지됩니다. 기본 답변 카드의 파일도 같은 ‘첨부 파일’ 버튼으로 열 수 있습니다. 시각화 카드의 기본 화면과 입력란이 채팅 테마와 글자 크기 변경을 바로 반영합니다. 카드 폭이 좁아지면 문서 선택란과 날짜 등 각 입력란이 제목과 함께 다음 줄로 이동합니다. 그래프나 그림에 직접 지정한 색상은 유지됩니다. HTML 양식에는 `marui-fields` 클래스와 항목별 label을 사용합니다. 색상은 `--marui-surface`, `--marui-text`, `--marui-accent` 등으로 지정하고 캔버스는 `marui-theme-change` 이벤트에서 다시 그립니다.

시각화 카드 안에서 입력, 실행, 결과 확인을 이어갈 수 있습니다. Windows 앱에서는 카드 입력칸을 한 번 클릭한 뒤 바로 입력할 수 있습니다. ‘펼치기’로 연 창을 닫으면 입력한 값이 채팅 안의 같은 카드에 남습니다.

직접 만든 HTML은 `inline:true`와 `actions`를 선언한 실행 카드에서 버튼으로 `await marui.invoke("calculate",{value:"42"})`를 호출합니다. 호스트에서 확인한 뒤 등록된 Python만 실행합니다. `await marui.loadState()`로 먼저 복원하고 `await marui.saveState({...})`로 최대 16 KiB의 JSON 객체를 저장합니다. 승인된 작업과 저장된 상태는 해당 답변의 카드에 한정됩니다. 네트워크 접근과 임의 스킬 호출은 제공하지 않습니다.

## 웹 대화 진행 상태와 오류

일반 대화의 계획 실행 중에도 장기기억에 저장할 수 있습니다. 모델이 일반 기억 저장을 필수로 지정한 단계는 저장 결과 또는 이미 같은 내용이 있다는 확인이 필요합니다. 읽기만 한 경우에는 저장 완료로 처리하지 않습니다. 각 단계는 원래 사용자 요청에서 저장 근거를 확인하며, 저장이 거부되거나 파일 쓰기에 실패한 단계는 완료 건수에서 제외됩니다. 해당 단계에 의존하는 작업은 실행하지 않습니다.

Plan 모드에서 계획이 완성되면 답변 아래에 **계획대로 실행**, 계획 수정, 취소가 텍스트 버튼으로 표시됩니다. 실행 버튼은 테마 강조색과 굵은 글씨로 구분됩니다.

실행 카드 형식에 오류가 있으면 채팅에 안내가 표시됩니다. 함께 첨부한 index.html 또는 하나뿐인 HTML 페이지는 화면 미리보기로 열립니다. 실제 실행은 정상 등록된 카드에서 가능합니다. 답변 사진을 열면 오른쪽 위에 저장, 공유, 닫기 아이콘이 순서대로 표시됩니다. 답변에 파일로 첨부된 사진도 그림을 누르면 전체화면에서 원본을 저장하거나 공유할 수 있습니다. Android에서 첨부 사진 공유는 앱 2.11부터 지원합니다.

웹 대화에서 내가 보낸 말풍선의 날짜·시각 오른쪽에 있는 복사 아이콘을 누르면 본문만 바로 복사됩니다. 줄바꿈과 마크다운은 유지되고 작성자, 시각, 첨부 목록은 제외됩니다. 키보드로는 복사 아이콘에 포커스를 두고 Enter를 누르세요.

일반 대화에서 웹 검색을 사용하려면 현재 키에 허용된 검색 도구를 연결하세요. 모델은 지침과 도구 설명에 따라 검색 여부를 결정합니다.
일반 채팅의 Codex, Claude Code와 Antigravity는 직접 검색하지 않습니다. 검색 스킬 연결이 없으면 웹 조사를 수행할 수 없습니다. 웹 검색과 원문 열람은 각각 HTTP 요청당 연결 5초, 수신 포함 14초의 제한이 적용됩니다. 웹 서치 실행 시간은 `TURN_TIMEOUT_SECONDS`와 900초 중 큰 값입니다.

현재 진행 상황은 최대 두 줄로 표시됩니다. 일반 대화에서 답변 위의 ‘작업 내역 N건’을 누르면 AI가 사용한 도구와 작업 내용, 진행 보고를 순서대로 볼 수 있습니다. 처음에는 접혀 있고 한 번 더 누르면 접힙니다. 대화를 다시 열면 내역은 유지되고 목록은 접힙니다. 건수에는 진행 보고도 포함됩니다. ‘접수’는 실행 요청을 받았다는 뜻입니다. ‘호출 완료’나 ‘실행 완료’가 표시돼도 실제 저장이나 대상의 상태는 결과에서 확인하세요. 명령어 원문과 입력값, 도구 출력은 목록에 표시하지 않습니다. 내역이 없는 답변에는 버튼이 없습니다. 여러 단계의 작업은 주요 시점에 모델이 확인한 내용과 수량을 보고합니다. 긴 작업은 새로운 정보가 있을 때 15~30초 간격으로 보고하도록 안내하지만, 도구 실행 중에는 보고가 늦어질 수 있습니다. 이때 최근 보고와 실행 단계, 경과 시간을 확인하세요. 작업이 끝나면 내역과 최종 답변을 함께 확인할 수 있습니다. 간단한 답변은 진행 보고를 생략할 수 있습니다.

대화를 맨 아래에서 보고 있으면 새 답변과 진행 내용이 늘어날 때 자동으로 아래를 따라갑니다. 이전 내용을 읽으려면 위로 스크롤하세요. 다시 맨 아래로 내려오면 자동 스크롤이 재개됩니다. 입력창 위의 재연결 안내는 연결이 복구될 때까지, 복사 완료 알림은 3초간 표시됩니다. 기기의 동작 줄이기를 켜면 점은 움직이지 않습니다.

재시도 대기 중에는 백엔드가 보낸 오류 문구를 확인할 수 있습니다. 최종 실패하면 답변 위치에 오류가 남습니다. 원문이 없거나 인증 정보가 감지되면 오류 코드를 표시합니다. 재시도가 끝난 뒤 질문 옆의 재전송 버튼으로 다시 보낼 수 있습니다.

## 일반 대화 제목

웹에서 새 일반 대화에 첫 메시지를 보내면 선택한 모델이 요청 본문 앞 4,000자를 바탕으로 40자 이내의 제목을 만듭니다. 제목 생성에는 별도 모델 호출이 한 번 추가되며 첨부 파일 내용은 보내지 않습니다. 생성한 제목은 실제 세션 이름으로 저장됩니다. 생성에 실패하면 첫 요청의 앞부분을 유지합니다. 대화 목록에서 이름을 직접 변경하면 그 이름이 유지됩니다.

## 웹 설정 조작

채팅의 선택 목록은 아래로 부드럽게 펼쳐지고 위로 접힙니다. 방향키와 Enter로 항목을 선택하거나 Esc로 선택을 바꾸지 않고 닫을 수 있습니다. 기기에서 동작 줄이기를 켜면 선택 목록과 대화 더보기(⋯), 첨부(+) 메뉴가 즉시 열리고 닫힙니다.

설정·편집 창에서는 본문만 스크롤하고 저장·취소·적용 등은 하단에 고정합니다. 항목을 추가할 때는 +, 수정할 때는 연필, 제거할 때는 휴지통 아이콘을 사용합니다. 즉시 반영되는 설정은 별도로 저장할 필요가 없습니다.

대화의 프롬프트·코드·Markdown 블록은 오른쪽 위 **복사하기**를 눌러 해당 블록의 내용만 복사합니다.

일반 대화에서는 직접 눌러보는 화면이나 생성된 음성·영상을 답변 안에서 열 수 있습니다. 시간이 오래 걸리는 작업은 제안된 범위를 선택한 뒤 진행합니다. 파일 이름을 누르면 내려받을 수 있습니다. 시각화 카드 위의 ‘펼치기’를 누르면 전체 화면에서 내용을 확인할 수 있습니다. 왼쪽 위 ‹ 버튼이나 기기·브라우저의 뒤로 가기로 대화에 돌아옵니다. 입력값과 실행 상태는 유지됩니다. 첨부 파일 목록은 별도로 열고 닫습니다. 설정 → 화면 → 채팅창의 ‘카드 글자 크기’ 슬라이더로 본문 크기를 12~24px로 조절합니다. 처음에는 화면 글자 크기를 따릅니다. 조절하면 열린 카드와 전체 화면에 바로 적용되며, ‘화면 글자 크기 따르기’를 누르면 다시 연동됩니다. 같은 메뉴에서 ‘대화창 카드 가로 최대 크기 비율’을 40~100%로 조절합니다. 대화 내역과 입력창은 창 너비에 맞춰 늘어납니다. 분할 화면에서는 각 창의 메시지 영역을 기준으로 카드 너비를 계산합니다. 기본값은 80%이며, 100%로 설정하면 카드가 메시지 영역을 가득 채웁니다. 이 설정은 브라우저나 앱에 자동 저장됩니다. 높이는 내용에 맞춰 늘어나므로 카드 안에서 따로 스크롤하지 않고 대화를 내려 끝까지 볼 수 있습니다.

일반 대화에서 계획을 다시 요청하면 같은 대화의 최근 사용자 요구사항을 인용할 수 있습니다. Plan의 일반 대화 단계에서 만든 실시간 보기 카드는 최종 답변에서도 열 수 있습니다. MP4 첨부는 대화 안에서 바로 재생할 수 있습니다. PNG·GIF는 원본으로 표시하고 HEIC·HEIF는 JPEG, MOV·MKV는 MP4 미리보기를 만들어 표시합니다. 첨부 링크에서는 원본을 받을 수 있습니다. 유튜브 영상 링크 아래의 채팅에서 재생을 누르면 공식 플레이어가 열립니다. Android 앱에서는 2.9부터 지원합니다. 서버 재시작으로 중단된 Plan 요약은 완료된 단계의 결과로 이어집니다. 표시할 HTML이 없는 카드에는 실행 및 실시간 보기 컨트롤만 표시됩니다. 실행형 미리보기에서 **실행 및 실시간 보기**를 열고 값을 입력한 뒤 버튼을 누르면 해당 답변에 저장된 Python 작업이 키 전용 Ubuntu runner에서 실행됩니다. 일반 대화의 runner 연결이 필요합니다. 실시간 영상은 소리를 제외한 최대 초당 5프레임으로 표시되며 영상 닫기 또는 대화 이동으로 종료됩니다. 기존 Ubuntu 등록 소스 방식은 runner의 FFmpeg와 외부 네트워크 연결이 필요합니다. runner 안의 `/workspace/.marui/streams.json`에 `{"front":"rtsp://camera.example/live"}` 형식으로 등록하고 인증정보가 있으면 파일 권한을 0600으로 설정하세요. 미리보기에는 소스 ID만 넣습니다.

일반 대화에서는 첫 줄에 핵심 답을 짧은 한 문장으로 제시합니다. 세부 설명이 필요하면 그 아래에 요청한 항목별로 번호를 붙여 구체적으로 설명하고 항목 사이에 한 줄을 띄웁니다. 이번 요청이나 대화 지침, 개인 설정에서 지정한 형식이 우선합니다.

일반 설정의 ‘기본 모델’에서 일반 대화의 모델과 추론 강도를 각각 설정합니다. 각 대화 제목 옆 물음표에서 두 설정의 설명을 함께 볼 수 있습니다.

## AI 직접 알림과 예약별 알림

일반 대화에서 “보고서를 완성하면 휴대폰으로 알려줘”처럼 요청하세요. **설정 → 알림 설정 → Android 알림 종류 → AI 직접 알림**을 켜면 요청한 알림을 받을 수 있습니다. 기본값은 켜짐입니다. 일정 및 예약 메시지, 예약 도구 실행 결과, 즉시 실행 도구 결과 설정과 따로 적용됩니다.

새 예약은 별도로 묻지 않고 **예약 결과 알림**을 **받기**로 설정합니다. 알림을 원하지 않으면 대화에서 “이번 예약은 알림 없이 등록해 줘”라고 하거나 예약 화면에서 **받지 않기**를 선택하세요. 알림을 꺼도 자명종의 실행 내역에 결과가 남습니다. 기존 예약을 수정할 때는 따로 변경하지 않는 한 원래 알림 설정을 유지합니다.

같은 키로 연결한 Android 앱에서 기기 알림과 대화별 푸시를 허용해야 합니다. 소리, 미리보기, 방해 금지와 예약 예외 설정이 적용됩니다. 예약 결과에는 확인한 메시지 생략과 실패 알림 설정도 적용됩니다. 방해 금지 시간에 즉시 알림은 보내지 않습니다. 예약 알림을 누르면 실행 결과가 열립니다.

AI는 확인한 결과를 `send_notification(title, body)`으로 한 턴에 한 번 요청할 수 있습니다. 제목은 60자, 본문은 240자까지 한 줄씩 받습니다. 별도 승인 창이 없으며 도구 라이브러리에서 제한할 수 있습니다. 같은 요청의 백그라운드 작업에는 `after_job_id`를 지정합니다. `waiting_for_job`은 종료 대기, `automatic_job_alert`는 기존 종료 알림 경로 사용, `queued`는 서버 접수, `inbox_only`는 앱 조회용 저장입니다.

새 예약의 `notify`가 참이면 AI 예약에서 같은 도구로 최종 알림 문구를 지정할 수 있습니다. `staged`는 문구가 저장됐다는 뜻입니다. 완료 전에 푸시를 보내지 않습니다. 별도 문구가 없으면 최종 결과를 사용합니다. 여러 단계로 이어지는 예약 도구의 지연 확인에는 `tool.review.follow_after_seconds`에 1~3600초를 지정하고 검증할 조회 단계 한 건을 연결합니다. 설정한 지연 시간은 첫 실행 종료 후부터 계산하며 대기열에 따라 늦어질 수 있습니다. 별개로 등록한 두 예약은 각각 결과를 전달합니다.

푸시 요청만으로 실제 수신을 확인할 수 없습니다. 휴대폰에서 표시 여부를 확인하고, 미수신 때문에 원래 작업을 다시 실행하지 마세요.

## 예약 및 자동 메시지

### 대화에서 도구 관리

일반 대화에서 연결된 스크립트의 이력과 사용량을 요청할 수 있습니다. `tool_develop`의 `configure`와 `archive`는 현재 채널만 변경합니다. `restore`는 연결된 일반 대화에 적용되며 영향 범위를 표시합니다. 예약과 진행 중인 작업은 기존 버전을 유지합니다. `import`는 해당 키의 imports 보관함에서 읽고 자동 연결하지 않습니다. `export`는 선택한 도구의 소스만 SKILL.md와 함께 ZIP으로 첨부합니다. 변경·내보내기·최적화는 한 번씩 승인합니다. 도구 관리에서 암호화한 상태 데이터 용량을 확인할 수 있습니다.

최적화 후 격리 검증은 기본으로 꺼져 있습니다. 활성화하면 주간·수동 최적화 후 보호 도구와 예약·작업이 참조하는 도구를 제외하고 진단을 시작합니다. 최적화 완료 후에도 진단이 진행 중일 수 있습니다.

### 도구 직접 실행 예약

한 요청에서 다른 시각과 동작을 최대 24건까지 등록합니다. 한 항목이라도 서버 검증에 실패하면 전체 등록을 취소합니다. 일반 대화에서는 모델이 필요한 경우 `schedule_tools`의 `list`로 사용 가능한 도구를 확인하고 필요한 정보를 조회한 뒤 `create`의 `specs`로 등록합니다. 등록과 실제 실행은 별개입니다. 각 회차는 독립적으로 자동 실행되며 하나의 실패가 이미 실행된 다른 동작을 취소하지 않습니다.

간격 반복은 첫 시각을 기준으로 1~525600분을 지정합니다. 놓친 주기를 몰아서 실행하지 않습니다. 도구의 실행 시각 반영을 켜면 최초 도구의 JSON 문자열 값에 쓴 `{{date}}`, `{{time}}`, `{{datetime}}`을 회차 준비 시점의 한국 날짜, 시각, ISO 날짜·시각으로 치환합니다. 계정 대상은 고정합니다.

**모델이 결과 검토 및 재계획**을 선택하면 검토 목표에 따라 보조 모델이 결과를 평가합니다. 기본 직접 예약은 실행 후 설명만 만들며 후속 작업을 선택하지 않습니다. 모델은 도구 결과 일부와 이전 단계의 근거로 다음 단계를 결정하며 미래 회차의 원본은 바꾸지 않습니다. 추가 실행은 기본 2회, 최대 5회이고 0이면 평가만 합니다. 회차당 검토 호출은 최대 추가 횟수+1회이며 공개 검색에는 추가 검증 호출이 있습니다. 검토 한 단계는 최대 90초입니다. 공개 검색은 일반에 연결된 단일 계정 검색 도구와 별도 허용이 필요합니다.

후속 후보는 버전과 입력을 지정합니다. 예약 목표와 실행 권한 내에서 새 도구·입력과 실패한 안전한 읽기의 1회 재시도도 승인 없이 진행합니다. 실행 여부가 불분명하면 추가 실행을 중단합니다. 검토에 실패해도 원래 결과의 전달은 시도합니다. 사용량과 실행 한도는 그대로 적용됩니다.

**설정 → 예약 및 자동 메시지 → 예약 관리 → +**에서 대상 세션과 이름을 입력하고 **실행 유형 → 도구 직접 실행**을 선택하세요. 스킬 이름이나 도구 이름으로 검색하고 입력 규격을 확인한 뒤 연필을 눌러 JSON 객체를 작성합니다. 인증 키와 비밀번호는 넣지 마세요. 첫 실행 때 검증을 마쳐야 실제 입력으로 실행합니다.

- 일반 대화는 모든 공통 SDK를 사용하는 등록 도구를 예약할 수 있습니다. 상태 조회도 원래 대화의 권한으로 실행하고 결과는 자명종의 실행 내역에 표시합니다. 계정 및 예약별 실행 조건은 유지합니다.
- **예약 자동 실행**은 새 예약과 기존 예약에 모두 적용됩니다. 대화와 편집 화면에서 등록·수정하거나 정기·일회·지금 실행을 할 때 사용자 승인을 요청하지 않습니다. 도구와 계정의 일반 대화 승인 설정은 바뀌지 않습니다. 명시적으로 차단된 동작이나 연결되지 않은 계정은 사용할 수 없습니다. 추가 선택이나 입력이 필요한 도구는 값을 추측하지 않고 중단합니다.
- 파일이 바뀌면 실행을 보류합니다. 같은 경로의 새 내용까지 허용하려면 별도 옵션을 켜세요. 일반 대화에서 파일 관리 권한이 있으면 Runner 파일 하나를 최대 96,000바이트까지 입력 필드로 지정할 수 있습니다. 예약이 참조하는 파일을 이동하거나 삭제하려면 예약을 먼저 변경하거나 삭제하세요.
- **결과 수신**은 같은 키의 예약 실행 내역으로 고정됩니다. 전달에 실패하면 권한을 확인하고 **실행 기록 → 해당 회차 → 예약 실행 내역에 결과만 다시 전달**을 누르세요. 성공 결과는 실행 종료 후 7일 동안 재전달할 수 있습니다.
- **지금 실행**은 정기 일정과 남은 횟수를 유지합니다. 일반 대화에서는 다음 회차에도 지정한 버전을 사용합니다. 버전을 바꾸려면 예약에서 현재 도구와 입력을 다시 선택하세요. 이미 시작된 회차는 원래 버전을 유지합니다. 예약의 도구 실행 이력은 정상 7일, 오류 14일 이내로 보관하며 자명종에 전달된 메시지와 파일은 별도로 유지합니다.

### 기존 예약과 공통 설정

스킬 트리에서 파일을 열고 연필로 원문을 편집합니다. 초안을 적용한 후 스킬 설정에서 저장하세요. 예약 본문도 연필로 편집한 뒤 예약 화면에서 저장합니다.

예약 필터와 놓친 예약 처리 목록은 기본 모델 설정처럼 입력칸 아래에 열리며 방향키와 Enter로 선택할 수 있습니다. 좁은 창에서는 설정 목록에서 항목을 선택하고 뒤로 가기로 돌아갑니다. 창 너비가 640을 넘거나 너비 600 이상에 높이 480 이상이면 왼쪽에 설정 목록, 오른쪽에 선택한 항목이 표시됩니다. 기준 단위는 Android의 dp, 웹의 CSS 픽셀, Windows의 DIP입니다. **실행 설정**, **알림 설정**은 설정 내용만 스크롤되며 아래의 **저장** 버튼은 고정됩니다.

- 일반 대화에서 “매일 아침 8시에 물 마시라고 알려줘”, “예약 목록 보여줘”, “아침 알림 취소해줘”처럼 요청합니다. “1분뒤에 안녕이라고 인사”처럼 짧은 요청도 대화에서 선택한 모델이 예약 여부와 시간, 내용을 판단합니다. **예약 및 자동 메시지 → 실행 설정 → 대화에서 예약 관리 허용**을 켜면 일반 대화의 사용자 메시지마다 별도 모델 호출이 발생해 응답 시간과 사용량이 늘 수 있습니다. 끄면 일반 대화는 그대로 이어지고 예약 관리 화면에서 직접 등록할 수 있습니다. 채팅과 설정의 예약 관리 목록에서 제목 오른쪽에 다음 실행까지 남은 시간이 표시됩니다. 반복 예약은 가장 가까운 회차를 기준으로 합니다. 시간 줄을 눌러 상세 내용을 펼치면 예약 ID를 복사하거나 실행 결과 알림을 바꿀 수 있습니다. 시계에서 현재 세션의 예약을 직접 추가하거나 수정·중지·재개·삭제할 수도 있습니다.
- **설정 → 예약 및 자동 메시지**에서 키별 전체 목록을 세션별로 필터링합니다. **예약 관리**에서 필터 오른쪽의 **+**를 누르면 예약을 추가합니다. 모든 시각은 한국 시간입니다. 한 번, 매일, 평일, 매주, 매월, 매월 말일, 선택 요일, 간격 반복을 지원합니다. 월에 해당 날짜가 없으면 말일에 실행합니다. **지금 실행**은 실제 작업을 한 번 더 실행하고 다음 예약은 유지합니다.
- **설정 → 일반 대화 세션 → 대화 지침 및 장기기억 → USER.md**에서 예약 기본 시간이나 알림 문구 등 키별 선호를 편집합니다. 저장하면 다음 예약 판단에 반영됩니다. 기존 예약은 바뀌지 않습니다.
- Codex 일반 대화에서 예약 관리를 켜면 보조 모델이 예약 의도, 읽을 문서와 참고할 캐시를 한 번에 고릅니다. 현재 요청과 시각, 필요한 캐시 후보를 보내며 최근 대화 맥락과 USER.md의 예약 선호, 문서 목록은 세션별로 재사용합니다. 키별 AGENTS.md와 상세 예약 규격은 이 판단에서 제외합니다. 선택한 문서 본문과 개인 지침은 주 모델이 읽습니다. 정보가 부족하면 주 모델이 문서를 추가로 조회할 수 있습니다.
- 단독 알림과 미래 작업은 주 모델이 schedule_tools로 처리합니다. 직접 등록할 수 있는 일회성 메시지·AI 예약 이외에는 먼저 목록과 조건을 확인합니다. 변경은 같은 대화에서 조회한 ID를 사용합니다. 조회 뒤 목록이 바뀌면 다시 확인하고, 결과가 불명확한 쓰기는 반복하지 않습니다. 등록과 실행 결과는 구별합니다. 개인 달력 일정의 알림은 해당 일정에 설정합니다. 주 모델이 예약 도구 결과를 확인하는 요청은 일반 질문보다 모델 호출과 토큰이 늘 수 있습니다.
- 모델은 현재 요청과 함께 해당 키의 `AGENTS.md`, `USER.md`, `IDENTITY.md`, `SOUL.md`와 같은 대화의 최근 완료된 대화 최대 8턴, 모델이 필요할 때 선택한 기억 파일 최대 5개를 참고합니다.
- 캘린더 왼쪽 자명종에서 현재 키의 예약 실행 내역을 확인합니다. 전체·읽지 않음·실패를 선택하고 결과를 열어 시각화 카드와 첨부 파일을 확인하세요. 예약 알림은 해당 결과를 엽니다. 실행 내역을 삭제해도 예약은 유지됩니다. 전체 삭제는 필터와 관계없이 모든 결과와 결과 파일을 영구 삭제합니다.
- 도구 직접 실행에서 **모델 검토**를 켜면 검토한 응답을 카드 본문으로 받습니다. 검토를 꺼도 완료된 도구 결과는 예약한 대화의 모델이 한 번 읽고 쉬운 말로 설명합니다. 결과 일부(최대 7,000자)와 예약 제목, 해당 대화의 지침을 사용합니다. 첨부 파일 본문과 도구 입력값은 별도로 보내지 않습니다. 모델 사용량이 발생하며 도구 실행·검색·재시도는 허용하지 않습니다. 설명을 만들 수 없으면 도구가 제공한 요약이나 확인 가능한 값을 표시합니다. 실패와 결과 미확인은 구분해 안내합니다.
- 등록 안내는 원래 대화에 남습니다. 일반 대화를 종료하거나 삭제하면 활성·일시정지 예약은 독립 예약으로 유지됩니다. 기존 대화 원문과 개별 지침을 복사하지 않으므로 필요한 조건은 예약 본문에 적어 주세요. 같은 키의 모델, 도구, 계정과 파일 권한을 실행 시 다시 확인합니다. 예약 취소는 예약 관리에서 하세요. 개인 일정 사전 알림도 자명종의 예약 실행 내역에 한 번 표시됩니다.
- 단순 메시지는 모델 없이 발송합니다. AI 작업은 해당 대화의 백엔드로 실행하며 Codex와 Claude Code에서는 모델을 별도로 지정할 수 있습니다. 일반 세션을 삭제해도 예약은 유지됩니다.
- **알림 설정**에서 방해 금지 시간과 직접 예약한 알림의 예외를 지정합니다. **예약 및 자동 메시지 → 실행 설정**에서 놓친 예약 처리, 실행 전 오류 재시도 및 기록 보관 기간을 지정합니다. 기본 복구 정책은 1시간 이내에 놓친 예약을 한 번 실행합니다. 처리 중인 작업이 있으면 발송이 늦어질 수 있습니다. 결과를 알 수 없는 작업은 중복 실행을 피하기 위해 재시도하지 않습니다.
- **실행 기록 → 휴지통**은 이 키의 모든 세션에서 실행 기록을 영구 삭제합니다. DB에서 해당 행을 삭제하고 WAL을 정리합니다. 메시지, 예약, 제한 횟수, 이미 생성한 외부 백업은 유지됩니다.
- 화면을 열면 5초 간격으로 새 메시지를 확인합니다. 백그라운드 알림은 지원 브라우저의 HTTPS 웹 푸시를 사용합니다. 각 기기에서 **웹 푸시 사용**을 켜고 저장한 뒤 권한을 허용하세요. 로그아웃 후 다시 연결한 경우 재등록하세요. 운영자는 Gateway의 `VAPID_SUBJECT`에 연락 가능한 `mailto:` 주소 또는 HTTPS 사이트를 설정할 수 있습니다. 알림 본문 미리보기는 기본적으로 꺼져 있습니다.

#### 스마트폰 알림

In an updated Android native private chat, ask “10분마다 새 문자와 앱 알림을 보고 결제 금액과 가맹점만 내 가계부에 등록해 줘.” Enable chat scheduling and grant access to the relevant records. Check the action, destination and automatic execution warning before choosing 예약 저장. A summary request stays read-only. Existing schedules keep their trigger times and prior claims. Specify the receipt window, conditions, destination and minimum fields. Receipt time and event time are evaluated separately.

Each scheduled run may choose up to five calls from all tools currently eligible for Gateway scheduling, including newly connected tools. Saving authorizes those calls without further prompts. Explicit denials and accounts requiring interactive consent still apply. Only extracted facts should reach tools. Check 예약 실행 내역 on the originating phone. 지금 실행 only previews the review. Before reading the records, the planner narrows the available tools, versions, fixed destinations and input fields for this run. The Gateway rechecks that scope before dispatch. A record stopped after a lookup can be reconsidered if a later window includes it. Confirmed and uncertain writes are excluded from subsequent runs. Check the target service before any manual follow-up. No missed runs are replayed by this change. Separate records for the same event can still need application-level deduplication.

**설정 → 알림 설정**을 알림 수신, Android 알림 종류, 소리와 미리보기, 알림 조건, 방해 금지로 나눴습니다. **방해 금지 사용**을 켜면 시작·종료 시간과 **직접 예약한 작업과 알림 허용**이 나타납니다. 이 예외를 켜도 **확인한 메시지 알림 생략**은 그대로 적용됩니다. 기존 설정값과 알림 발송 규칙은 유지됩니다.

같은 Gateway 키로 접속하고 **설정 → 알림 설정**을 엽니다. 세션별 푸시 허용, 방해 금지, 실패 알림, 미리보기와 확인한 메시지 생략 규칙을 공유합니다. 알림을 누르면 해당 대화가 열립니다.

- iPhone은 iOS 16.4 이상에서 Safari로 홈 화면에 추가한 뒤 해당 아이콘으로 열고 **웹 푸시 사용**을 켜고 저장합니다. 알림 권한을 허용하세요. 운영 환경에서는 `VAPID_SUBJECT`에 연락 가능한 주소를 설정하세요.
- 네이티브 0.8.14 및 MaruiAndroid 2.15부터 Google FCM을 지원합니다. **설정 → 알림 설정 → 이 기기에서 앱 알림 설정**에서 알림을 켜고 권한을 허용하세요. **Google FCM 등록됨**이 보이면 **테스트 알림**을 눌러 휴대폰 알림 창에서 확인하세요. 등록 전에는 약 20초마다 서버를 확인합니다. AI 직접 알림, 일정, 예약 도구, 즉시 실행 도구, 승인 요청 중 받을 종류를 선택하고 **저장**하세요. 즉시 실행 도구 결과는 기본으로 꺼져 있습니다. 알림을 누르면 대화가 열리며 승인 여부는 대화에서 직접 결정합니다. [Firebase 등록과 서버 설정](docs/android-fcm.md)을 참고하세요.

API는 `/v1/sessions/{session_id}/schedules`에서 GET(조회), POST(생성), PUT(세션 알림 설정)을 지원합니다. 개별 수정은 `PUT …/schedules/{id}`, 동작은 `POST …/schedules/{id}/{pause|resume|run|delete}`입니다. `GET /v1/sessions/automation/overview`로 현재 키의 목록과 설정을 확인합니다. 기록 조회·전체 삭제는 `GET` 및 `DELETE /v1/sessions/automation/runs`를 사용합니다.

## 일반 대화 이어가기

**두 대화 나란히 보기** 대화 목록이 왼쪽에만 열리는 화면에서는 다른 일반 대화의 **⋯ → 화면 분할**을 누릅니다. 선택한 대화가 왼쪽에, 보고 있던 대화가 오른쪽에 열립니다. 어느 쪽 창에서든 대화 목록 바깥을 누르면 목록만 닫힙니다. 가운데 **↔**로 위치를 바꿔도 입력 중인 내용과 응답은 각 대화에 남습니다. 한쪽 창 오른쪽 위의 **×**를 누르면 그 창만 닫히고 남은 대화가 화면을 채웁니다. 대화 기록은 삭제되지 않습니다. 분할 상태에서 뒤로 가기를 누르거나 대화 목록이 전체를 덮는 화면으로 바뀌면 추가한 창이 닫힙니다. 열린 목록이나 대화상자가 있으면 먼저 닫습니다.

대화 목록이나 세션 정보, 전체 화면 카드가 열려 있으면 먼저 닫힙니다.

웹이나 Android 네이티브 앱을 열면 같은 키로 마지막 메시지를 보낸 일반 대화 중 계속 사용할 수 있는 대화를 엽니다. 고정 순서, 빈 대화, 자동 알림은 선택에 영향을 주지 않습니다. 해당 대화가 없으면 새 일반 대화를 엽니다. 특정 대화 링크는 우선합니다. 상단 고양이를 누르면 새 일반 대화를 엽니다. 대화 목록은 세로로 긴 화면에서 전체 화면으로, 가로 화면과 펼친 폴드폰에서는 왼쪽 메뉴로 열립니다. 각 제목은 목록 항목보다 크고 굵게 표시됩니다. 대화 목록 상단에서 **일반대화**를 누르면 새 일반 대화가 열립니다. 대화 삭제 확인창에서는 **취소**와 빨간색 **삭제**가 텍스트 버튼으로 표시되며 키보드로 선택한 버튼에는 밑줄이 생깁니다. 현재 대화는 초록색 점으로 구분하며 상단 버튼의 음영은 누르는 동안만 표시합니다. Codex에서 GPT-6.2 Sol · Medium을 기본으로 사용하며 모델이 없으면 허용된 기본 모델을 선택합니다. 좁은 화면에서 설정을 열면 설정 목록이 먼저 표시됩니다. 항목을 눌러 내용을 보고 왼쪽 위 뒤로 가기 버튼으로 목록에 돌아옵니다. 폴드폰을 펼쳐 창이 넓어지면 왼쪽에 설정 목록이, 오른쪽에 **일반 설정**이 먼저 표시됩니다. 이미 항목을 열었다면 접거나 펼쳐도 해당 항목을 유지합니다. 일반 설정에서 모델과 추론 강도를 따로 지정할 수 있습니다. 모델과 승인 방식의 선택 목록은 모두 해당 칸 바로 아래에 열립니다. 설정 창에서 직접 수정할 수 있는 입력값은 가운데 정렬됩니다. 두 손가락으로 화면을 확대하는 동작은 제한됩니다. **설정 → 화면 → 일반 옵션 → 화면 글자 크기**에서 14~22 px로 조절하세요. 기본값은 16 px입니다. 슬라이더를 움직이는 동안 숫자만 바뀌고, 손을 떼면 대화와 선택 목록, 화면 글자 크기를 따르는 시각화 카드에 적용되어 이 브라우저나 앱에 저장됩니다. 방향키로는 한 단계씩 바로 적용됩니다. 터치 기기에서는 입력란을 누를 때 화면이 자동으로 확대되지 않도록 입력 글자를 최소 16px로 표시합니다.

대화 지침 및 장기기억 목록에서 Tab으로 이동하면 선택할 파일이나 폴더 안쪽에 테두리가 표시됩니다. Enter로 파일을 열거나 폴더를 펼치고 접을 수 있습니다.

### 키 전용 Ubuntu 러너 사용

일반 대화에서 연결된 Ubuntu Runner는 Plan 승인 전, 계획 수정·결과 정리 중, 지침 변경안 등록 후에도 root로 Bash 명령과 파일 조회·생성·수정·삭제를 바로 실행할 수 있습니다. 계획을 취소해도 이미 실행한 명령의 결과는 남습니다. 일반 셸 승인 모드와 명령별 규칙은 사용하지 않습니다. 등록 도구, 파일 SDK, 첨부와 파일 관리 화면에는 각 기능의 기존 정책이 적용됩니다.

키 관리에서 **Ubuntu runner 사용 허용**을 켜고 RAM, 저장공간과 외부 네트워크를 설정합니다. 일반 대화는 **설정 → 실행환경 관리 → Task Runner → 상태 보기**에서 러너를 연결합니다. 연결한 채널은 SSH로 같은 키의 `/workspace`를 공유합니다. 명령 실행과 패키지 설치 결과는 재시작 후에도 유지됩니다. 채널 연결을 끄면 이후 명령이 차단됩니다. 키 관리의 재시작 버튼으로 해당 키의 러너를 다시 시작할 수 있습니다.

### 대화에서 지침과 장기기억 관리하기

일반 대화에서는 기억 검색과 문서 섹션 조회·수정 규칙을 도구 설명과 실행 안내에 중복해서 보내지 않습니다. 도구 설명에 빠진 규칙은 실행 안내로 전달합니다.

Codex의 usage.auxiliary에는 보조호출 횟수와 총량 외에도 모델이 보고한 input_tokens, cached_input_tokens, output_tokens, reasoning_output_tokens를 집계합니다. 캐시와 추론 수치는 각각 입력과 출력에 포함되며 추가로 더하지 않습니다. 이전 기록에는 소급하지 않습니다.

조건부 승인과 외부 조회 결과의 허용 필드는 설정 → 일반 대화 세션 → 도구 승인과 외부 기억 권한에서 직접 저장합니다. 각 코드 블록은 한 개씩만 사용합니다. 빈 설정에서는 조건부 실행을 매번 확인하고 외부 연결의 필드는 기억하지 않습니다. Markdown 문서의 내용은 권한을 부여하지 않습니다. 구형 문서에 있던 규칙이 필요하면 별도로 설정하세요. 다음은 예시입니다.

```marui-approval
ask isolated_tool /example
```

```marui-memory
{"example/connector/list_devices":["devices.*.name"]}
```

웹과 Android 네이티브의 설정 → 일반 대화 세션 → 새 기억 저장 언어에서 영어(기본값) 또는 대화 언어를 선택합니다. 설정은 키별로 저장됩니다. 일반 대화에서 모델이 새로 작성하는 장기기억과 선호에 적용되며, 기존 기억의 문구와 실제 인용·확인된 값은 보존합니다. 답변 언어는 대화에서 따로 결정합니다.

일반 대화에서는 “기억해 줘”라고 말하지 않아도 모델이 지속적인 선호와 사실을 구분해 저장을 제안합니다. 예를 들어 오늘 마신 차와 평소 즐기는 차를 한 번에 말하면 평소 취향만 기억할 수 있습니다. “이번만”, “이번에만”, “저장하지 마”로 범위를 제한한 발언은 일반 장기기억의 저장 근거에서 제외합니다. 대화 기록은 별도로 유지됩니다. 모델은 이번 요청에서 이미 읽은 온전한 항목을 활용하고, 정보가 부족하면 추가 조회합니다. 실제 반영 여부는 대화의 저장 알림과 설정의 문서에서 확인하세요.

신규 Gateway 키를 발급할 때 영어로 작성된 루트 문서 5개(AGENTS, BOOTSTRAP, IDENTITY, SOUL, USER)와 instructions/의 상세 지침 8개를 생성합니다. 상세 지침은 첨부 파일, 기억 관리, 알림, 예약, 보안, 스킬 개발, 스킬 관리, 시각화를 다룹니다. 기존 키에는 소급 적용하지 않습니다. 삭제한 문서는 재시작·토큰 교체 후에도 되살리지 않습니다. 구형 general_context의 개인 기억을 읽거나 병합하지 않습니다.

기본지침을 생략하거나 null로 발급하면 docs/guideline/workspace/AGENTS.md 원문을 사용합니다. API에 직접 작성한 지침이나 빈 문자열을 주면 개인 지침만 저장합니다. 한국어 기본본은 `md_korean/docs/guideline/workspace/`에 보관합니다. 세션별 지침은 해당 세션에서만 적용합니다. 첫 설정 카드에서 이름·성격·호칭을 정합니다.

일반 대화는 같은 키의 문서를 공유합니다. 한 사실은 필요한 곳에 한 번만 기록합니다. 예를 들어 “보고서/분류 기준.md를 만들고 보고서 지침에서 참조해 줘”라고 요청할 수 있습니다. 이번에만 적용할 조건, 저장 거부와 비밀값은 기록하지 않습니다.

- 주제 문서가 여러 개 필요할 때는 `markdown_document(action="read_many", scope="shared", paths=["instructions/scheduling.md","preferences/report.md"])`로 중복을 제외한 최대 5개를 함께 읽습니다. instructions/, preferences/, knowledge/ 안의 파일만 조회합니다. 전체 본문은 합계 16,000자까지 반환합니다. 각 파일의 next_offset은 단일 read의 offset에 넣고 missing과 errors를 따로 확인하세요. 수정 시 이번 요청에서 읽은 revision을 사용하며 전체 교체 전에는 끝까지 읽어야 합니다.
- 일반 대화에서 Codex와 Antigravity는 같은 스레드에 완전히 전달된 최신 본문을 재사용합니다. 수정·삭제한 문서는 이전 내용을 무효화하며 맥락 압축, 대화 교체, 재접속 등으로 전달 여부가 불확실하면 다시 읽습니다. 요청별로 실행되는 Claude에는 이 재사용을 적용하지 않습니다.
- `markdown_document`에서 shared 범위로 list·search·read·history, create·update·move·delete·restore를 사용합니다. 수정·삭제·이동은 read 결과의 revision을 expected_revision으로 넣습니다. 전체 교체 전에는 next_offset으로 끝까지 읽고, 부분 교체는 previous와 content, 추가는 append를 사용합니다. 긴 문서는 부분 편집합니다.
- 관련 파일 생성과 상대 링크 추가는 apply의 changes로 묶습니다. 삭제·이동 때에는 기존 링크를 정리합니다. 같은 범위의 일괄 변경은 함께 적용하며 충돌 시 최신 버전을 다시 확인합니다.
- Plan 수립·수정·실행·종합 중에도 확정된 내용은 즉시 저장되며 개별 승인 카드가 없습니다. 계획 취소로 완료된 저장이 취소되지는 않습니다. 변경을 원치 않으면 계획만 작성하고 저장하지 말라고 요청하세요.
- 이전 버전을 복원하려면 파일의 변경 이력을 확인하고 복원할 버전을 지정합니다. 삭제한 문서는 expected_revision에 missing을 사용합니다. 변경 이력은 별도 만료 없이 키 삭제 시까지 보관합니다. 문서 삭제가 대화·백업·이력까지 지우지는 않습니다.
- 설정 편집기는 기존 경로에서 revision으로 충돌을 확인하고 긴 문서를 분할 저장합니다. PUT /v1/settings도 GET 응답의 revision을 expected_revision에 넣어야 합니다.

| 파일 | 저장하는 내용 |
|---|---|
| `AGENTS.md` | 이 키의 일반 대화에 적용할 개인 지침 |
| `BOOTSTRAP.md` | 신규 키의 첫 설정 표시용 문서. 제출 또는 다음에 하기 후 삭제 |
| `IDENTITY.md` | 에이전트 이름과 역할 |
| `SOUL.md` | 처음 합의한 성격과 기본 말투 |
| `USER.md` | 호칭, 공통·일반·예약 선호와 프로필 |
| `knowledge/주제.md` | 신규 키의 지속적인 사실과 결정 |
| `MEMORY.md` | 이전 저장 방식을 사용하는 키의 장기기억 |
| `memory/YYYY-MM-DD.md` | 한국 날짜별로 선택한 경험과 진행 상황. 자동 만료 없음 |

신규 Gateway 키는 여러 대화에서 사용할 사실과 결정을 knowledge/ 아래에 주제별 Markdown 파일로 기록합니다. 날짜별 일지는 memory/에, 업무별 선호는 preferences/에, 실행 절차는 instructions/에 보관합니다. 신규 키의 기본·사용자 지정·빈 지침 모두 instructions/memory-management.md를 포함한 상세 지침 8개가 제공됩니다. 키의 저장 방식은 최초 발급 때 결정되며 토큰을 교체해도 유지됩니다.

설정 → 일반 대화 세션 → 대화 지침 및 장기기억에서 기존 파일을 편집합니다. 필수 문서의 실행 문맥은 64,000자입니다. 일반 대화에서 장기기억을 조회할 때 Gateway는 선택된 파일 경로와 해당 공유 기억문서의 목차를 응답 모델에 전달합니다. 모델은 목차에서 필요한 위치가 분명하면 해당 섹션을 바로 읽고, 서로 독립적인 섹션은 한 번에 병렬로 요청합니다. 위치가 불분명하거나 짧은 발췌로 충분할 때는 검색 결과를 최대 240자씩 확인합니다. 본문은 한 번에 최대 16,000자씩 읽습니다.

기억과 도구를 함께 찾아야 할 때는 모델이 정확한 도구명을 알고 있고 도구 조회와 기억 읽기가 독립적이면 병렬로 진행합니다. 기억을 봐야 도구를 알 수 있으면 필요한 섹션이나 검색 결과를 먼저 확인하고, 확인한 도구명으로 도구를 찾습니다.

일반 대화에서 공유 주제 문서와 기존 `MEMORY.md`는 `outline`으로 Markdown 제목(`#`~`######`)을 확인하고 `read_section`으로 선택한 섹션을 읽을 수 있습니다. 사전 판단에서 선택한 문서는 처음 40개 제목과 계층, 섹션 ID, 리비전을 함께 전달하므로 바로 읽을 수 있습니다. 나머지 제목은 목차의 다음 페이지에서 확인하고, 문서가 바뀌면 목차를 다시 조회합니다. 대화에서 여러 주제를 저장할 때는 제목으로 구분하고 수정할 때는 해당 섹션과 필요한 설명만 갱신합니다. 제목이 없는 기존 문서는 계속 `read`로 읽을 수 있습니다.

`markdown_document`로 검색할 때는 경로를 알고 있어도 비어 있지 않은 `query`를 넣어야 합니다. 파일 목록이 필요하면 `list`, 경로를 아는 파일의 본문이 필요하면 `read`를 사용합니다.

## 대화 요청을 판단하는 기준

- 모델이 작업을 나눌지 결정하고 선행 작업을 지정합니다. Gateway는 실행 권한과 의존 순서를 검증합니다.
- 일반 대화에서 모델은 주제 파일명과 짧은 설명을 보고 관련 파일을 선택합니다. 필요한 경우 도구로 추가 내용을 확인합니다.

## Gateway 키로 시작하기

1. 키 관리 페이지에서 운영자가 설정한 웹 관리 비밀번호로 로그인합니다.
2. 키의 사용처와 허용할 백엔드(Codex, Antigravity, Claude Code 중 하나 이상)를 선택해 키를 발급합니다. Claude Code를 선택했다면 [계정 로그인](#claude-code-로그인)을 진행하세요. 외부 앱 실행이 필요할 때만 해당 권한을 허용합니다.
3. **복사**를 눌러 키를 가져옵니다. 웹 대화에서는 이 키로 연결하고, API에서는 `Authorization: Bearer <Gateway 키>` 헤더로 보냅니다.

### 첫 API 요청

Mac의 `LLMServer` 폴더에서 아래 명령으로 연결을 확인합니다. 키는 입력 중 화면에 표시되지 않습니다. 다른 기기에서 호출할 때는 `GATEWAY_URL`을 해당 기기에서 접속할 수 있는 서버 주소로, `GATEWAY_CA`를 그 기기에 저장한 Caddy 루트 CA 파일 경로로 바꿉니다.

```sh
GATEWAY_URL="https://localhost:5447"
GATEWAY_CA="../../Container/_shared/certs/caddy-root-ca.crt"
printf 'Gateway 키: '
read -r -s GATEWAY_KEY
printf '\n'

curl -sS --cacert "$GATEWAY_CA" \
  -H "Authorization: Bearer $GATEWAY_KEY" \
  "$GATEWAY_URL/v1/capabilities"
```

응답의 `agent_backends`에 표시된 백엔드에 맞춰 아래 예제를 실행합니다.

#### Codex에 질문하기

`codex`는 기본 모델 별칭입니다. 특정 모델을 쓰려면 `GET /v1/models`에서 확인한 모델 ID를 넣습니다.

```sh
curl -sS --cacert "$GATEWAY_CA" \
  -H "Authorization: Bearer $GATEWAY_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"codex","messages":[{"role":"user","content":"안녕하세요. 한 문장으로 답해 주세요."}]}' \
  "$GATEWAY_URL/v1/chat/completions"
```

JSON 응답의 `choices[0].message.content`에 답변이 들어 있습니다.

#### Antigravity에서 대화 이어가기

먼저 세션을 만듭니다. 모델을 지정하려면 `GET /v1/antigravity/models`에서 조회한 `value`를 요청 본문의 `model`에 넣습니다.

```sh
curl -sS --cacert "$GATEWAY_CA" \
  -H "Authorization: Bearer $GATEWAY_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"backend":"antigravity","name":"첫 대화"}' \
  "$GATEWAY_URL/v1/sessions"
```

응답의 `session_id`를 아래에 넣고 질문을 보냅니다. 답변은 `message.content`에서 읽고, 후속 질문은 같은 세션으로 보냅니다.

```sh
SESSION_ID='반환된 session_id로 바꾸세요'
curl -sS --cacert "$GATEWAY_CA" \
  -H "Authorization: Bearer $GATEWAY_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"message":"안녕하세요. 한 문장으로 답해 주세요."}' \
  "$GATEWAY_URL/v1/sessions/$SESSION_ID/chat"
```

### 스트리밍과 비동기 응답

- **스트리밍** — 요청 본문에 `"stream": true`를 추가하고 `curl -N`으로 호출합니다. Codex 호환 API는 SSE 청크의 `choices[0].delta.content`를 이어 붙이고, 세션 API는 `message.delta` 이벤트를 읽습니다.
- **비동기** — 세션 질문에 `"async": true`를 넣으면 `202 Accepted`와 `turn_id`를 먼저 받습니다. 이 ID로 진행 상태를 조회하거나 이벤트 스트림에 연결할 수 있습니다. 한 요청에서는 `stream`과 `async` 중 하나만 활성화합니다.

- **작업 보고** — 일반 대화는 기존 이벤트 스트림의 `turn.report`를 읽습니다. Plan은 원래 요청의 `/progress`를 구독하고 연결이 끊기면 해당 요청 상태의 `reports`를 다시 읽습니다. 한 요청의 최신 목록을 교체하세요. 보고에는 작업 제목과 현재 내용, 선택적인 다음 단계 및 실측 수량이 포함됩니다. 최종 판정은 요청·Plan 상태를 따릅니다.

## Gateway 키별 스킬 관리

1. 웹 대화의 **설정 → Tool 및 Secret → 스킬 라이브러리 → 내 스킬**에서 스킬을 선택하거나 **+**로 추가합니다. 새 키의 기본 스킬은 Terminal입니다. **+**를 누르면 스킬 추가 제목에 포커스가 놓입니다. 세로 목록에서 **파일에서 가져오기**를 누르고 다음 목록에서 **ZIP 파일 선택** 또는 **폴더 선택**을 누릅니다. 이어서 파일 목록을 확인한 뒤 **설치**를 누릅니다. 같은 이름은 기존 스킬 업데이트를 선택하거나 이름을 변경합니다. 서버에 직접 복사할 때는 키의 `imports/` 폴더에 넣고 스킬 관리를 다시 열어 선택합니다.
2. 지침은 `SKILL.md`로, 스크립트와 참고 자료는 원래 상대 경로로 관리합니다. 가져온 패키지는 키별로 독립된 사본이 됩니다.
3. SQLite의 `skill_catalogs`에 키별 스킬 본문과 파일, 리비전을 함께 저장합니다.
4. **스킬 저장**을 누릅니다. 변경 사항은 같은 키를 사용하는 Codex·Claude Code·Antigravity 대화의 다음 요청부터 적용됩니다.

## 지원 API

인증이 필요한 일반 API에는 Gateway 키를 사용합니다. 아래 경로의 `{session_id}`, `{turn_id}` 등은 해당 요청의 응답에서 받은 값으로 바꿉니다.

### 연결, 권한과 모델

| HTTP 요청 | 설명 |
| --- | --- |
| `GET /health` | 키 없이 Gateway 응답 상태를 확인합니다. |
| `GET /ready` | 백엔드가 요청을 받을 준비가 됐는지 확인합니다. |
| `GET /v1/capabilities` | 현재 키의 백엔드 권한과 서버 기능, 제한을 확인합니다. |
| `GET /v1/models` | 허용한 Codex 및 Claude Code 모델 ID를 조회합니다. |
| `GET /v1/claude/models` | 현재 키의 Claude 로그인 상태, 계정에서 조회한 버전별 모델 ID와 추론 강도를 조회합니다. |
| `POST /v1/tts` | Gateway 키로 텍스트를 보내고 MP3를 받습니다. 음성 합성에는 Microsoft Edge 온라인 서비스를 사용합니다. |
| `GET /v1/antigravity/models` | 계정에서 사용할 수 있는 모델과 기본값을 조회합니다. |
| `GET /v1/skills` | 연결된 키의 내장·Markdown 스킬과 하위 파일을 조회합니다. |
| `PUT /v1/skills` | 웹 관리 인증을 거쳐 연결된 키의 스킬과 파일을 저장합니다. 다른 변경이 먼저 저장됐으면 HTTP 409를 반환합니다. |
| `GET /openapi.json` | OpenAPI 요청·응답 스키마를 조회합니다. |

### 질문과 대화 관리

| HTTP 요청 | 설명 |
| --- | --- |
| `POST /v1/chat/completions` | OpenAI 호환 요청으로 JSON 또는 스트리밍 응답을 받습니다. |
| `POST /v1/sessions` | Choose the backend, model and optional `ttl_seconds`. Set `chat_style` to `original` (메신저형) or `intent` (타임라인형). The session list and detail responses return the selection. Omit it for legacy clients. Fork and restart preserve the source format. |
| `GET /v1/sessions` | 일반 대화를 백엔드와 상태로 필터링합니다. |
| `GET /v1/sessions/{session_id}` | 대화 상태, 모델, 현재 처리 중인 요청을 확인합니다. |
| `PATCH /v1/sessions/{session_id}` | 대화의 이름을 변경합니다. |
| `POST /v1/sessions/{session_id}/chat` | 첫 질문이나 후속 질문을 보냅니다. 일반 JSON, 스트리밍, 비동기 응답을 지원합니다. |
| `GET /v1/sessions/{session_id}/history` | For recent pages, use `recent=turns` or `recent=topics` with `limit=30&include_incomplete=true`. Pass `next_cursor` as `cursor` on the next request until null. Legacy offset requests are unchanged. |
| `POST /v1/sessions/{session_id}/close` | 대화를 닫습니다. 나중에 같은 세션을 재개할 수 있습니다. |
| `POST /v1/sessions/{session_id}/resume` | 기존 세션을 다시 엽니다. |
| `POST /v1/sessions/{session_id}/fork` | 완료된 이력을 바탕으로 새 세션을 만듭니다. |
| `DELETE /v1/sessions/{session_id}` | Gateway 기록을 삭제합니다. 백엔드 기록 삭제 여부는 응답에서 확인합니다. |
| `GET /v1/sessions/{session_id}/options` | 대화에서 선택할 수 있는 모델과 추론 강도를 확인합니다. |
| `PATCH /v1/sessions/{session_id}/options` | 대화의 모델 또는 추론 강도를 변경합니다. |

### 요청 상태, 스트리밍과 지표

| HTTP 요청 | 설명 |
| --- | --- |
| `GET /v1/sessions/{session_id}/turns` | 세션에 보낸 질문의 처리 상태를 조회합니다. |
| `GET /v1/sessions/{session_id}/turns/{turn_id}` | 진행 상태와 완료된 답변을 확인합니다. |
| `GET /v1/sessions/{session_id}/turns/{turn_id}/progress` | 위임 작업의 최신 보고 목록을 SSE `work.reports`로 받습니다. |
| `POST /v1/sessions/{session_id}/turns/{turn_id}/cancel` | 대기 중이거나 실행 중인 질문을 취소합니다. |
| `GET /v1/sessions/{session_id}/turns/{turn_id}/events` | `Last-Event-ID`로 마지막 이벤트 다음부터 SSE를 이어받습니다. |
| `GET /v1/metrics` | 응답 시간과 제공된 사용량을 JSON 또는 CSV로 조회합니다. |
| `GET /metrics` | 운영 키로 Prometheus 지표를 조회합니다. |

### External jobs

Marui Developer jobs open a live card in their original private conversation. Expand **작업 기록** for reported stages. Select **작업 취소** and confirm the current attempt before publication. Wait for the worker's acknowledgement. Ask to resume in the same conversation. A summary and any verified PR link appear on the card. Each attempt has a detailed report directly below the card in the originating question, including follow-ups. **수정 완료 · 검증 필요** means edits exist but required checks could not run. Read the Korean reason before requesting a resume. This status does not publish a PR.

Use **설정 → 일반 설정 → 개발 작업 모델** after local-mac reports its catalog. Select a model and reasoning effort for analysis, local editing, implementation for a PR, and independent review. Tests run with the implementation profile. Changes apply on the next claim, including explicit resumes. Select **추천값 복원** to restore the worker recommendations.

Register a dedicated worker with `POST /v1/workers`. In a private general chat, ask for a supported task, keep its job ID and ask for progress, cancellation or an explicit resume in the same chat. The original conversation receives a completion message and an optional result link. A queued receipt does not confirm execution. Check external state before resuming interrupted work.

See [External jobs](docs/external-jobs.md) for the owner API, separate worker credentials, leases, recovery rules and revocation effects.

### 운영자용 키 관리

키 관리에는 운영 권한이 있는 Bearer 키 또는 웹 관리 로그인 세션이 필요합니다.

| HTTP 요청 | 설명 |
| --- | --- |
| `GET /v1/admin/keys` | 키의 사용처, 권한, 상태를 조회합니다. |
| `POST /v1/admin/keys` | 사용처, 백엔드 권한과 외부 실행 허용 여부를 지정해 새 키를 발급합니다. |
| `PATCH /v1/admin/keys/{owner_id}` | 일반 키의 사용처, 모델 접근 권한과 외부 실행 허용 여부를 변경합니다. |
| `GET /v1/admin/keys/{owner_id}/skills` | 지정한 키의 내장 스킬과 Markdown 지침을 조회합니다. |
| `PUT /v1/admin/keys/{owner_id}/skills` | 지정한 키의 스킬 목록과 Markdown 지침을 저장합니다. |
| `DELETE /v1/admin/keys/{owner_id}` | 해당 키와 이 키로 만든 Gateway 대화 기록을 영구 삭제합니다. |
| `POST /v1/admin/login` | 관리 비밀번호로 웹 세션을 엽니다. |
| `POST /v1/admin/logout` | 웹 관리 세션을 종료합니다. |

## 계정별 실행 컨테이너

Gateway의 BackendManager는 제공자와 인스턴스 이름으로 연결을 선택합니다. 현재 기본 인스턴스만 등록합니다. 기존 설치는 compose.example.yaml의 codex, claude 서비스와 소켓, 네트워크, Gateway 마운트를 운영 compose.yaml에 반영하고 `docker compose up -d --build --wait codex claude gateway`로 시작합니다. 기존 codex-data는 유지하며 Gateway에는 생성 이미지 하위 경로만 읽기 전용으로 연결합니다. 이전 버전으로 복구할 때는 이전 Compose 파일과 Gateway 이미지를 함께 복원하고 볼륨은 유지하세요.

## Claude Code 로그인

본인의 Claude 계정으로 로그인하면 `ANTHROPIC_API_KEY`를 설정하지 않아도 됩니다. 로그인은 서버 터미널에서 한 번 진행하며, 각 Gateway 키의 인증 정보는 `claude-data` 볼륨에 따로 보관됩니다.

1. **관리자 키 관리**(`/keys`)에서 새 키를 발급하거나 기존 키의 **수정**을 엽니다. **모델 접근 → Claude Code**를 선택하고 발급 또는 저장합니다.
2. 발급 결과 또는 키 수정 화면의 **Claude Code 로그인**에서 명령을 복사합니다. 저장 후 창이 닫혔다면 같은 키의 **수정**을 다시 열면 됩니다.
3. 서버 터미널에서 `~/Desktop/LLMServer-production/server` 폴더로 이동한 뒤 복사한 명령을 실행합니다. 아래 예시의 `OWNER_ID`는 화면에 표시된 `owner_`로 시작하는 식별자입니다. `gw_`로 시작하는 비밀 키를 넣지 마세요.

   ```sh
   cd ~/Desktop/LLMServer-production/server
   docker compose exec claude marui-claude OWNER_ID login
   ```

4. 터미널에 표시된 인증 링크를 브라우저에서 열고 본인 계정으로 승인합니다. 인증 코드를 요청받으면 명령을 실행한 터미널에 입력합니다. 채팅에는 인증 링크나 코드를 공유하지 마세요.
5. 같은 식별자로 다음 명령을 실행해 `"loggedIn": true`인지 확인합니다.

   ```sh
   docker compose exec claude marui-claude OWNER_ID status
   ```

6. 같은 Gateway 키로 채팅 웹(`/conversions`)을 새로고침합니다. **새 일반 대화 → 모델 선택**에서 Claude Code의 Sonnet, Opus, Haiku 계열과 버전을 선택합니다. 설정의 기본 모델과 새 채팅은 로그인한 Claude Code가 제공하는 버전 목록을 공유합니다. API 키 방식에서는 Anthropic Models API를 조회합니다. 목록에 없는 이전 버전은 선택할 수 없습니다. 조회 실패 시 로그인과 연결을 확인한 뒤 새로고침하세요. 응답의 토큰 사용량에서 Claude가 보고한 모델 ID를 확인합니다.

### 로그아웃과 계정 변경

계정을 바꾸거나 키를 폐기하기 전에 아래 명령으로 로그아웃합니다. 계정을 바꿀 때는 같은 식별자로 위의 로그인 절차를 다시 진행합니다.

```sh
docker compose exec claude marui-claude OWNER_ID logout
```

- **로그인 후에도 인증 안내가 뜨면** 채팅에 연결한 키의 식별자와 로그인 명령에 사용한 식별자가 같은지 확인합니다. 인증이 만료됐으면 `login`을 다시 실행합니다. 호스트에서 직접 실행한 `claude auth login`은 컨테이너의 키별 프로필에 적용되지 않습니다.
- **인증과 과금**은 본인 계정에 연결됩니다. 구독 계정으로 다른 사람의 요청을 중계하지 마세요. 기존 서버 API 키는 로그인 프로필을 만들기 전까지만 사용됩니다. 프로필을 만든 뒤에는 로그아웃해도 서버 API 키로 자동 전환되지 않습니다.
### Claude Code 사용 범위

같은 세션의 본 요청은 순서대로 실행합니다. 자리가 나면 대기 중 실행 가능한 가장 오래된 요청부터 시작합니다. 워커에서 60초 안에 시작하지 못하면 `claude_busy`가 반환됩니다. 연결을 끊거나 취소하면 워커 대기 목록에서 제외됩니다. Gateway의 공통 대기열과 요청별 시간 제한은 별도로 적용됩니다.
- **운영 설정** — 서버의 `.env`에서 `CLAUDE_MAX_CONCURRENT`를 양의 정수로 지정한 뒤 `docker compose up -d --no-deps claude`로 적용합니다. `docker compose logs claude`의 `claude_queue`에서 최초 대기 사유(`session` 또는 `capacity`), 처리 결과와 대기 시간(ms)을 확인할 수 있습니다.
- **대화와 기억** — 일반 대화는 Gateway가 완료한 기록을 다시 구성합니다. 기록이 12만 자를 넘으면 오래된 내용을 같은 계정으로 요약하고 최근 내용을 함께 보냅니다. CLI에 별도 대화 사본을 저장하지 않습니다.
- **도구와 권한** — 대화에 연결된 스킬, 장기기억, 파일, 승인 요청, Runner, Plan, 예약을 Gateway에서 처리합니다. Claude의 기본 셸과 파일 도구는 비활성화하고 요청별 MCP 연결로 허용한 도구만 제공합니다. 웹 검색은 해당 키에 연결된 검색 스킬이 필요합니다.
일반 대화와 다른 백엔드로 위임하려면 두 백엔드의 권한과 인증이 필요합니다. 진행 중인 작업이 있으면 완료된 뒤 변경하세요.
- **첨부와 출력** — 이미지, 동영상에서 추출한 프레임, 문서, 코드와 압축 파일은 공통 첨부 처리 경로를 이용합니다. 파일과 HTML 카드 결과를 받을 수 있습니다. Codex 자체 이미지 생성 기능은 Claude에서 호출하지 않습니다.
- **호환 API** — `POST /v1/chat/completions`의 모델 ID는 `claude-sonnet`, `claude-opus`, `claude-haiku`입니다. 대화 API에서는 `{"backend":"claude","model":"sonnet"}`처럼 지정합니다. 모델별 사용 가능 여부는 로그인 계정에 따릅니다.

## CLI 다시 로그인하기

Claude Code는 [Claude Code 로그인](#claude-code-로그인) 절차를 따릅니다. Codex와 Antigravity는 서버의 `LLMServer/server` 폴더에서 아래 명령을 실행합니다. 각 컨테이너는 호스트와 별도로 인증 정보를 보관합니다.

**Codex**는 기기 코드 인증을 허용한 계정으로 로그인합니다. 인증 정보는 `codex-data` 볼륨에 저장됩니다.

```sh
docker compose run --rm --no-deps codex codex logout
docker compose run --rm --no-deps codex codex login --device-auth
docker compose run --rm --no-deps codex codex login status
docker compose restart gateway
```

**Antigravity**는 컨테이너의 GNOME Keyring과 `antigravity-data`, `antigravity-keyring` 볼륨에 인증 정보를 보관합니다. 로그인 후에도 이전 연결이 유지되면 `docker compose restart gateway`도 실행합니다.

```sh
docker compose exec antigravity agy acp --login
docker compose restart antigravity
```

## 문제 해결

| 증상 | 확인할 내용 |
| --- | --- |
| `401` 또는 `403` | Gateway 키가 올바르고 선택한 백엔드 권한이 있는지 확인합니다. |
| `429 rate_limit` | 웹 대화의 알림 확인, 대화 목록·기록 열기, 응답 진행 조회, 이미지·첨부 조회를 메시지 전송과 분리해 키별로 집계합니다. 각 그룹의 기본 한도는 최근 60초에 60회입니다. 같은 키의 여러 화면은 그룹별 한도를 공유합니다. |
| `429` 또는 `503` | 응답의 `Retry-After`를 확인합니다. 웹 대화에서 요청 한도를 넘으면 표시된 시간만큼 기다린 뒤 다시 시도합니다. 로그인 오류가 함께 표시되면 해당 CLI에 다시 로그인합니다. |
| 인증서 오류 | 브라우저나 클라이언트가 서버의 Caddy 루트 CA를 신뢰하는지 확인합니다. |
| 응답이 중간에 끊김 | 새 질문을 보내기 전에 기존 `session_id`와 `turn_id`로 처리 상태와 결과를 조회합니다. |

## 대화에서 선택하여 답하기

모델이 선택형 질문을 하면 항목을 고르고 오른쪽 아래의 **답변 보내기** 텍스트를 누릅니다. 마지막 **추가 의견** 칸에는 선택에 붙일 조건을 쓰거나 의견만 입력할 수 있습니다. 열린 질문에는 기존 대화 입력창으로 답합니다. 웹과 MaruiAndroid 앱에서 같은 방식으로 사용합니다.

## 러너 저장공간과 네트워크

키 설정의 저장공간 한도는 Ubuntu 기본 파일, 설치한 패키지와 `/workspace`가 공유하는 ext4 디스크의 총 크기입니다. 파일시스템 관리 공간과 Ubuntu가 차지하는 만큼 실제 여유 공간이 작습니다. 기존 디스크는 증설을 지원하며 축소하려면 오프라인 데이터 이전이 필요합니다.

전용 컨트롤러를 사용하는 환경에서는 키 설정의 외부 네트워크 옵션이 인터넷과 LAN 송신 연결을 함께 제어합니다. SSH 명령 전달은 로컬 소켓을 사용합니다. 컨트롤러는 격리된 키별 Docker 네트워크를 만들고, 외부 연결을 켠 키에만 별도 브리지를 연결합니다. `KEY_RUNNER_NETWORK_POOL`은 현장 LAN 및 VPN과 겹치지 않는 주소 대역으로 지정할 수 있습니다. 기본 풀은 `10.240.0.0/12`이고 각 네트워크에는 /29를 할당합니다.

운영 Compose는 `runner-controller`와 `llm-gateway-key-runner:bounded` 이미지를 사용합니다. 키별 러너의 저장공간은 해당 키의 Docker 볼륨에 유지됩니다. 호스트나 Docker VM 재부팅 후에도 `runner-controller`가 기존 ext4 디스크를 다시 연결하고 loop 볼륨 번호가 바뀐 중지 컨테이너를 자동 재바인딩해 Ubuntu Runner를 기동합니다. 키의 Ubuntu Runner를 끄면 컨테이너만 중지해 저장공간을 보존하고, Gateway 키를 삭제하면 연결된 Ubuntu Runner 컨테이너와 볼륨·네트워크·SSH 키 디렉터리까지 함께 중지·제거합니다.

시험 컨트롤러는 서버 폴더에서 `docker build -t llm-gateway-key-runner:bounded runtime/key-runner`로 만든 이미지를 사용합니다. 호스트의 전용 사용자 디렉터리에 `python -m app.runner_controller --root <절대경로> --namespace <환경이름>`으로 실행하고, 같은 경로를 보는 Gateway에 `KEY_RUNNER_SSH_DIR=<절대경로>`와 `KEY_RUNNER_CONTROL_SOCKET=<절대경로>/control.sock`을 지정합니다. Gateway에는 OpenSSH 클라이언트와 Unix 소켓을 지원하는 nc가 필요합니다.

러너 파일을 대화에 첨부하려면 ubuntu_runner_shell의 output_files에 /workspace 아래 경로를 지정합니다. 기존 파일은 script 없이 첨부할 수 있습니다. 6개 이상이면 전체 결과를 ZIP으로 묶어서 전달합니다.

러너에서 답변에 첨부한 JPEG 사진은 원래 채팅에 미리보기와 다운로드 링크로 표시됩니다.

## 배포 이미지 보관

서버 호스트에서 운영 배포 직전에 현재 이미지에 복구 태그를 붙이고, 배포와 상태 확인이 모두 성공하면 `--keep 1 --prune-cache 8GB`로 직전 이전 버전 이미지와 dangling(`<none>`) 이미지, 오래된 BuildKit 캐시(최근 8GB 유지)까지 함께 정리합니다. 실제 배포하는 서비스만 지정하세요. 지원 서비스는 `gateway`, `runner-controller`, `antigravity`, `codex`, `claude`입니다.

```sh
# 새 이미지를 빌드하기 전 (배포 중 롤백용)
python3 ops/retain_images.py --save-current gateway runner-controller
# 배포와 운영 검증 후 미리보기 및 적용
python3 ops/retain_images.py --keep 1 gateway runner-controller
python3 ops/retain_images.py --apply --keep 1 --prune-cache 8GB gateway runner-controller
```

호스트의 배포 절차에서 실행합니다. 여러 태그는 같은 이미지 ID일 때 한 버전입니다. 가동 또는 중지된 컨테이너가 참조하는 이미지와 롤백 후 더 새로운 이미지는 보존됩니다. 볼륨이나 `bounded` 러너 이미지는 정리하지 않습니다.

---

**Marui AI v1.0.0**
© 2026 마루랑 루이. All rights reserved.
Developed by 송영준 (Yeongjun Song)

## Android 홈 화면 위젯

Android 홈 화면을 길게 누르고 위젯 → 마루이를 추가하세요. 벤토와 퀵 도크는 3개, 스마트 덱은 3개씩 3묶음, 필 플로우는 5개의 요청을 설정할 수 있습니다. 연필 버튼으로 아이콘, 버튼 이름과 요청 내용을 바꿉니다. 위젯 글자 크기는 80%부터 130%까지 10%씩 조절할 수 있습니다. 미리보기에서 확인하고 저장하세요. 기본값은 100%이며 위젯마다 따로 적용됩니다. 버튼을 누르면 현재 로그인한 키의 새 일반 대화에 문구가 입력됩니다. 직접 전송하기 전에는 실행되지 않습니다.

위젯 설정은 이 기기의 위젯별로 저장되며 로그인 키를 바꿔도 유지됩니다. 홈 화면에 표시되는 이름에는 민감한 내용을 넣지 마세요. 퀵 도크의 최근 응답 미리보기는 기본으로 꺼져 있습니다. 켜면 해당 위젯에서 시작해 앱에서 완료된 첫 답변 일부를 표시합니다. 스마트폰 기록을 사용한 요청은 미리보기에서 제외하며 로그아웃하면 표시된 답변을 지웁니다.

## 스마트폰 데이터

Android 일반 대화에서 “오늘 오후 2시부터 한 시간마다 문자와 앱 알림을 5번 정리해 줘” 또는 “내일 09:00에 문자만 한 번 요약해 줘”라고 요청하세요. 대화에서 예약 관리와 해당 키의 조회 권한이 켜져 있어야 합니다. 휴대폰에 표시된 대상·시각·검토 목표를 확인하고 ‘예약 저장’을 누르세요. 저장하면 이 대화는 기기 전용으로 바뀝니다. 응답이 끊기면 다시 요청하기 전에 예약 관리에서 확인하세요.

스마트폰 예약에서 새 항목 추가를 명시적으로 허용하면 모델은 검증과 저장 결과 확인을 지원하는 추가 도구를 우선 선택합니다. 필수 정보가 부족하면 실행 내역에서 보완할 항목을 확인하세요. 도구가 알려진 오류 코드를 반환하면 실행 내역에 코드와 사유가 표시됩니다. 저장 여부가 미확인이면 대상 서비스에서 결과를 먼저 확인하세요. 같은 쓰기를 자동으로 다시 실행하지 않습니다.

예약을 만든 Android 기기의 일반 대화에서 “밤 11시 30분 스마트폰 예약을 평일 오후 9시로 바꾸고 결과 알림은 꺼 줘”처럼 요청하세요. 이름, 시각, 반복, 결과 알림, AI 검토 목표를 한 번에 최대 8건까지 수정할 수 있습니다. ‘조회 허용’을 누르면 같은 키의 활성 예약 정보가 이 대화의 모델에 전달됩니다. 변경 전후를 확인하고 ‘변경 저장’을 누르세요. 취소하면 기존 설정을 유지합니다. 저장은 예약을 즉시 실행하지 않습니다. 일부만 저장되거나 응답이 끊기면 설정 → 예약 및 자동 메시지 → 예약 관리 → 스마트폰에서 각 항목을 확인하세요. 일시정지된 예약은 이 화면에서 관리하세요.

대화에서 새로 등록한 스마트폰 예약은 해당 답변의 카드에서 수정·일시정지·재개·삭제하거나 바로 실행할 수 있습니다. 대화가 만료되거나 종료·삭제·재시작되어도 예약은 이 기기에서 계속 실행됩니다. 결과는 예약 실행 내역과 남아 있는 원래 대화에 표시됩니다. 일시정지된 예약은 설정 → 예약 및 자동 메시지 → 예약 관리 → 스마트폰에서 재개를 누르세요. 기기에만 남은 예약은 일반 대화를 선택하고 실행 조건을 확인하세요. ‘확인 후 재개’를 누르면 다음 시각부터 실행합니다. 지난 한 번 예약은 미래 시각을 지정하세요. 한 번 예약은 완료 후 관리 카드가 사라지고 결과가 남습니다. ‘실행 결과 상세 보기’를 누르면 같은 내역이 열립니다. 내역을 삭제하거나 보관 기간이 지나면 대화에서도 결과가 사라집니다.

설정 → 스마트폰 데이터에서 앱 알림과 문자 건수, 암호화 저장소 용량을 확인합니다. 앱별 스위치로 수집을 켜고, 앱 이름을 누르면 지속성 알림도 설정할 수 있습니다. 수집 데이터 관리에서는 전체·앱 알림·문자로 나눠 검색할 수 있습니다. 민감정보 보호의 상태 배지를 누르면 ‘AI 전달 전 가림’도 선택할 수 있습니다.

Android 네이티브 앱의 **설정 → 예약 및 자동 메시지 → 예약 관리**에서 전체·Gateway·스마트폰으로 예약을 구분해 볼 수 있습니다. **＋ 예약 추가**에서 공유하지 않은 일반 대화를 고르고 **도구 직접 실행 → 도구 직접 실행 설정**에서 앱 알림, 문자 또는 두 종류를 함께 조회하는 도구를 선택하세요. 첫 실행 기준은 한국 시간입니다. 한 번, 매일, 평일, 매주, 매월, 매월 말일, 요일 선택, 간격 반복 중 하나를 고르세요. 한 시간마다 실행하려면 간격 반복에 60분을 입력하세요. 종료 시각과 남은 실행 횟수도 지정할 수 있습니다. 간격 반복은 각 예정 시각 직전 한 주기, 그 외에는 직전 24시간을 조회합니다. 절전 등으로 늦어지면 놓친 예약 처리 설정을 따릅니다. 새 반복 옵션은 네이티브 앱 업데이트가 필요합니다. 웹에는 Gateway 예약만 표시됩니다.

**예약 실행 내역**에서 회차별 결과를 확인하세요. 스마트폰 탭에서 이 기기의 결과만 읽거나 삭제할 수 있습니다. 결과를 삭제해도 예약과 수집 원본은 유지됩니다. 스마트폰 결과는 해당 데이터의 보관 기간을 따릅니다. 두 종류를 함께 조회하면 더 짧은 기간이 적용됩니다.

Android 네이티브 앱의 설정에서 앱 알림, SMS와 MMS 텍스트 수집을 선택하고 키별 AI 권한을 설정합니다. 이 기기의 일반 대화에서 “오늘 받은 문자 보여줘”처럼 바로 요청하세요. 원문은 답변의 **이 기기에서 기록 보기**에서 확인하고, 삭제는 단말에서 대상을 확인합니다. 첫 조회 후 해당 대화 전체가 기기 전용이 됩니다. 공유 대화, 웹에서는 사용할 수 없습니다. [설정 방법과 지원 범위](docs/MOBILE_IMPLEMENTATION.md)를 확인하세요.

### Private knowledge in library tools

In private general chat, installed skills can use declared memory operations across this key’s ordinary memory folders, including folders excluded from search. This includes file creation, reading, appending, editing and deletion. Previous path restrictions no longer apply. No separate memory approval is required on first use or after edits. Review network-enabled tools before connecting them because they can send documents externally.

In 설정 → 대화 세션 → 개인화 Rule → 장기기억 검색 폴더, turn off a folder to exclude it and future descendants from automatic recall and model discovery. Turning it back on preserves prior choices for its subfolders. Each key shares this setting across web, Android and Windows. Direct document opening and editing still work. This preference does not erase chat history or revoke SDK permissions.

See [Knowledge SDK](docs/GUIDEBOOK/gatewaySDK.md) for card submission, version checks and retry behavior.

### Choice cards in private chat

Select an option, add a comment or enter a comment alone, then press **답변 보내기**. The card closes on acceptance. The assistant receives the full answer. Only your comment appears in your bubble, including after reopening the chat. The original response remains in the model history. Earlier submissions keep their existing display.

### 시각화 카드 열기

시각화 카드를 열기 전에는 검은 테두리의 흰색 표지에 포스터 아이콘과 제목이 표시됩니다. 제목 아래에는 답변 완료 시각이 한국 시간으로 표시됩니다. 완료 시각이 없으면 요청 시각을 사용합니다. 오른쪽 아래 ‘열기’를 누르면 대화 안에서 본문을 볼 수 있습니다. 오른쪽 위 ‘펼치기’로 바로 크게 볼 수도 있습니다. 큰 화면을 닫으면 이전 상태로 돌아갑니다. 열어 둔 상태는 현재 대화방을 나가면 초기화됩니다. 보안 입력, 승인 요청과 실시간 영상은 기존 방식으로 표시합니다.
