# 마루이 · Android 네이티브 채팅 (v1.1.0)

로그인 화면의 **Gateway 키 관리** 또는 대화 메뉴의 **키 관리**에서 서버 주소를 확인하고 관리 비밀번호로 로그인하세요. 관리자 세션은 채팅 세션과 분리됩니다. 좁은 화면에서는 키를 누르면 하단 시트가 열립니다. 720dp 이상에서는 목록과 상세 정보가 나란히 표시됩니다. 이름과 사용처로 검색할 수 있습니다.

오른쪽 위 **새 키 만들기**에서 이름과 사용처를 입력하고 모델을 하나 이상 선택해 발급하세요. 목록의 복사·편집 아이콘이나 상세 화면에서 작업할 수 있습니다. 목록과 상세에는 키 끝 네 자리만 표시합니다. 이전 서버 또는 미보관 키는 모두 가립니다. **키 복사**를 누를 때만 원본을 요청합니다. 서버에 원본이 없으면 복사할 수 없습니다. 보호된 키는 편집할 수 없습니다. **편집**으로 이름, 사용처, 모델 접근 권한을 변경해도 러너 설정과 기본 지침은 유지됩니다.

폴드폰을 펼쳐 설정을 열면 왼쪽 목록과 오른쪽 일반 설정이 함께 표시됩니다. 앱 너비가 640dp를 넘거나 너비 600dp 이상에 높이 480dp 이상일 때 두 칸으로 표시합니다. 이미 연 항목은 창을 줄여도 유지됩니다. 좁은 화면에서는 왼쪽 위 뒤로 가기를 눌러 목록으로 돌아갑니다.

Chat opens with the latest 30 turns. Scroll up near the top to load the previous 30 without losing your reading position. Timeline chat loads 30 topics by last activity, keeping each original question and its follow-ups together. A long topic can contain more than 30 turns. This affects display only. Model context, stored history and memory rules stay unchanged.

Use + on the left of a timeline reply to attach photos or files. Each thread keeps its own draft, separate from new topics. Select a pending file’s remove control to detach it. Incoming AI replies keep the current editor active.

In Settings → 채팅창, adjust AI 답변 줄간격 and 사용자 요청 줄간격 independently from 90% to 160%. Each device saves its own values. 줄간격 초기화 restores both to 100%. Conversation pinning uses the dedicated Gateway pin action on updated servers. Vertical mouse wheel movement in chats and scrollable menus accumulates small deltas, including Bluetooth mouse input.

When linking a vault account, choose manual (default), conditional or automatic secret approval. Automatic approval applies to future uses of the link. Tool execution approval is separate. Temporary secrets have no persistent policy.

Timeline follow-up questions use a theme-colored line. After secure input, the answer continues under the same topic without an extra user question. Clarification replies stay in that topic.

설정에서 AGENTS.md에는 이 키의 개인 지침을 적습니다. 비워 두어도 Gateway의 공통 운영 규칙은 적용됩니다.

> © 2026 마루랑 루이. All rights reserved. · Developed by 송영준 (Yeongjun Song)

기존 고정 대화는 일반 대화 목록의 **이전 대화**에서 열 수 있습니다. 알림이나 대화 링크로 들어오면 그 항목을 열고, 직접 실행하면 마지막으로 사용한 일반 대화 또는 새 대화 화면을 엽니다. 캘린더 사전 알림은 자명종의 **예약 실행 내역**에서 확인하세요.

## Server network settings

Operator keys can open **설정 → 일반 설정 → 프록시 및 패키지 저장소**. The four public addresses apply across all keys. Clear fields to restore deployment defaults. See [server deployment](../docs/ubuntu-proxy.md) for the required host rebuild.

## 보조 모델 선택

설정 → 일반 설정 → 기본 모델에서 **보조 모델**과 추론 강도를 선택하면 같은 키의 모든 대화에 다음 보조 호출부터 적용됩니다. **주 모델 따르기**는 각 대화의 모델과 추론 강도를 그대로 사용합니다. 별도 모델을 선택한 뒤 **자동**을 고르면 그 모델의 기본 강도를 사용합니다. 다른 공급자를 선택하면 의도·기억 선택, 제목 생성, 요약, 예약·계획 검토, 도구 보정과 별도 추론에 필요한 내용이 그 공급자에게 전달됩니다.

## 의도 칩으로 대화 읽기

In both 메신저형 and 타임라인형, the cat logo and 마루이 identify assistant replies, including follow-ups. Copying a reply copies only its content.

The chip, answer and follow-up editor share the same side margins. Nested replies use the parent column, including in split view.

Choose **대화 목록 → ＋ 새 대화 시작**. **메신저형** shows messages in time order. **타임라인형** groups replies and follow-ups under request chips. Select a tile to start, or choose **취소** to keep the current conversation and draft. The first send saves the format with the session so it follows you across updated clients. Older conversations without a saved format use the previous preference on each device. Friend chats stay in messenger view.

Scroll down in 메신저형 or 타임라인형 to slide the top bar out of view. Scroll up anywhere in the conversation to bring it back. A pinned request chip follows the visible edge of the bar.

- Expand the original request with the right arrow to see sent files, including photos. The chip shows up to five lines of the original request. Scroll inside it to read the rest. Select a bold, underlined filename in the chip to open a full-screen preview. Filenames are 10% larger than the original text. Messenger and follow-up links still save files.
- Preview photos, PDFs, text and audio. Office and Hangul documents show extracted text, archives show file lists and videos show the first stored frame. Browsers without a PDF viewer show extracted text when available. Text previews show up to 250,000 characters. Unsupported files and uploads over 50 MiB do not open or download automatically.
- On the web and in the native Android app, the request preview or summary shares one line with the send time and arrow. Tags fit between the summary and time when space allows. If any tag would shorten the summary, all tags move below it. The first tag stays mint and the second stays lavender across themes. Select the summary to toggle the AI reply and follow-ups. Only the right arrow toggles the original request and its copy, resend and edit actions. The line on the left connects each chip to its replies. The marker shows ＋ for collapsed replies and − for expanded replies. Follow-up questions have a short line beside ‘나’. The right margin stays narrow. Resend puts the original text in the composer without attachments. Select Send to submit it.
- 맨 아래에서는 마지막 질문이 상단에 고정됩니다. 위로 스크롤하면 이전 질문과 답변을 읽을 수 있습니다. 메신저형에서는 전체 대화가 전송 순서대로 보입니다.
- 답변 아래에서 같은 주제로 계속 질문합니다. 입력란을 누르기 전에도 일반 높이와 전송 버튼이 유지됩니다. 긴 초안은 입력란 오른쪽에 세로 스크롤바가 나타나며 입력란 안에서 위아래로 스크롤할 수 있습니다. 후속 질문은 ‘나’ 표시로 구분합니다. 뒤로 가기로 키보드를 닫아도 각 입력창의 초안은 화면에 남습니다. 새 주제의 첨부 파일과 Plan 설정은 후속 질문에 포함되지 않습니다.
- 실패하거나 중단한 질문은 같은 위치에서 확인하고 재시도합니다. 실행 결과가 불분명하면 실행 대상의 상태를 먼저 확인하세요. 왼쪽으로 밀거나 삭제를 누르면 이 기기의 의도 칩 화면에서 숨깁니다. 5초 동안 실행 취소할 수 있고 서버의 작업 기록은 유지됩니다.
- ‘다시 보내기’ 오른쪽의 **편집**을 누르면 제목(1~40자)과 키워드(최대 2개, 각 16자)를 수정할 수 있습니다. 상단에서 변경된 칩을 바로 확인하세요. ‘원문 복원’을 누르면 편집창을 열 때의 제목과 키워드로 돌아갑니다. 키워드를 지우려면 칸을 비우고 저장하세요. 저장하면 같은 키로 웹과 앱에서 대화를 다시 열 때 반영됩니다. 원문과 답변은 유지되며 모델을 다시 호출하지 않습니다. 취소하면 변경을 버립니다.
- 새 대화에서만 축소된 입력창이 보입니다. 기존 대화에서는 오른쪽 아래 연필을 눌러 새 주제 입력창을 엽니다. 입력 영역을 눌러 작성합니다. 뒤로 가기를 누르면 빈 입력창은 작아지고, 작성 중인 입력창은 펼친 채로 키보드만 닫힙니다. 다시 뒤로 가면 연필로 접힙니다. 연필을 다시 누르면 초안을 이어 쓸 수 있습니다.
- 한 대화 안에서 주제마다 T1, T2 같은 짧은 식별자를 사용합니다. 모델은 현재 주제를 우선해 대상을 해석하고 필요한 경우 다른 주제도 참고합니다. 대화의 맥락과 기존 초기화·압축 기준을 공유합니다.
- 새 질문의 제목과 키워드(최대 2개)는 기존 사전 판단에서만 받습니다. 이전 대화나 사전 판단이 없는 요청은 원문으로 표시합니다. 제목을 만들기 위해 모델을 다시 호출하지 않습니다.
- 열린 시각화 카드와 승인·보안 입력 카드는 배경이 투명하고 테마 색상의 테두리가 있습니다. HTML 카드 파일을 내려받으면 사본에 흰색 배경이 적용됩니다. 이미지와 문서는 원본 그대로 저장됩니다. HTML 시각화 카드는 설정한 너비를 유지하고 안쪽에 여백을 둡니다. 채팅창에서는 본문과 차트를 50%로 줄이고 입력칸과 버튼은 원래 크기로 유지합니다. ‘펼치기’를 누르면 원래 크기로 볼 수 있습니다. 표시 영역과 조작부가 구분되지 않은 양식은 축소하지 않습니다. 답변 일시 바로 아래 ‘첨부 파일’을 누르면 클립 아이콘과 파일명이 한 줄씩 표시됩니다. 파일명을 눌러 내려받으세요. 전체 화면을 닫아도 입력값과 실행 상태가 유지됩니다.
- 승인·보안 입력·시각화 카드는 질문 아래의 답변 영역에서 사용합니다. 카드를 펼치는 동작만으로 실행이나 승인이 이루어지지 않습니다.

## 대화창 뒤로가기

채팅방에서 뒤로가기를 누르면 새 채팅으로 이동합니다. 새 채팅에서 다시 누르면 앱 화면이 닫힙니다. 키보드나 메뉴가 열려 있으면 먼저 닫힙니다.

## 테마와 화면 설정

웹과 Android 네이티브 앱에서 시각화 카드를 준비할 때 카드 안에 ‘카드 생성 중…’이 표시됩니다. 비밀값 입력은 ‘보안 입력 준비 중…’으로 표시됩니다. 현재 테마의 기본색과 보조색이 배경에서 움직이고 테두리를 따라 빛이 흐릅니다. 기기에서 애니메이션을 끄거나 웹에서 동작 줄이기를 사용하면 정지된 상태로 표시됩니다. 준비가 끝나면 같은 자리에서 결과나 보안 입력 폼을 확인할 수 있습니다. 보안 입력 준비 표시는 비밀값 저장이나 전달을 의미하지 않습니다.

설정 → 화면 및 테마 → 테마에서 퓨어 화이트와 새 화이트 테마 10종을 선택할 수 있습니다. 퓨어 화이트에서는 8가지 추천색 중 하나를 고르거나 포인트 색을 직접 지정할 수 있습니다. 같은 화면의 ‘의도칩 배경색’에서 색을 고르거나 6자리 HEX 코드를 입력하세요. 선택한 배경색은 브라우저나 기기에 저장되며 테마를 바꿔도 유지됩니다. ‘기본색으로 복원’을 누르면 연회색으로 돌아갑니다. 첫 번째 키워드는 민트색, 두 번째는 라벤더색으로 표시되며 테마를 바꿔도 유지됩니다. 제목과 칩 테두리는 항상 검은색입니다. 기존 시스템 설정이나 삭제된 테마를 쓰던 기기에는 퓨어 화이트가 적용됩니다. 테마를 바꾸면 상태 표시줄과 내비게이션 바의 색상과 아이콘 밝기도 바뀝니다.

- **홈 화면 및 대화창**: 72dp 고양이 마스코트 카드와 클릭 즉시 실행되는 즐겨찾기 명령어 3개(항목이 있을 때는 길게 눌러 버튼 위 수정·삭제 아이콘 바로 편집, 비어 있을 때는 별도 `+` 없이 `＋ 자주 쓰는 요청 추가` 버튼 표시, 키보드 표시 시 자동 숨김), 비대칭 사용자 말풍선, 전체 가로 폭 AI 답변, 둥근(`16dp`) 시각화·비밀값(간소화)·사진·비디오/실시간 스트리밍 카드, 둥근 모서리(`20dp`)와 하단 버튼 여백이 적용된 모든 팝업 다이얼로그, 상자·테두리 없는 `✓ 작업 · 완료` 요약·`작업 내역 N건 ›`(Primary 색) 및 펼침 목록·연한 도구 저장 알림, 테마형 대기 요청(큐) 카드, 둥근 입력창·Pill 버튼(`+` 세로 `사진 첨부`/`파일 첨부` 메뉴, `✦ Plan`, 2줄 세로 배치 `모델명 / 추론 수준 ▾`)·원형 전송 버튼, 모델 및 추론 수준 Bottom Sheet를 제공합니다. 상단 고양이 아이콘 탭은 동작하지 않으며, 신규 키 로그인과 부트스트랩은 일반 대화 채널에서 진행됩니다. 종료·만료된 세션도 별도 재개 버튼 없이 입력 후 전송하면 자동으로 재개해 요청을 처리합니다.
- **그룹화된 카드 UI**: 설정 허브와 하위 설정(일반 설정, 대화 세션, 기본 접힘 폴더형 기억문서 카드 트리, 일반 옵션, 글꼴, 테마, 앱 아이콘, 채팅창, 알림, 스킬 라이브러리, Gateway SDK, Task/Tool Runner, 캘린더, 예약 실행 내역)을 `bgBase` 바탕 위 `bgSurface` 카드 리스트로 구성했습니다.
- **앱 아이콘 및 상단 알림 아이콘**: **설정 → 화면 및 테마 → 앱 아이콘**에서 **아이보리**(기본값)·**화이트**·**스카이**·**피치**·**라벤더**·**세이지**·**블랙** 7종의 적응형 앱 아이콘을 선택해 홈 화면·앱 서랍에 적용할 수 있습니다. 상단 알림 아이콘은 기기의 라이트·다크 테마에 맞춰 자동 전환됩니다.
- **퓨어 화이트 포인트 색 직접 선택**: `퓨어 화이트` 테마를 선택하면 8종의 추천 포인트 색 또는 RGB·HEX 직접 입력으로 원하는 포인트 색을 지정할 수 있습니다.
- **캘린더 및 예약 실행 내역**: 캘린더 상단 `+` 왼쪽의 표시 항목 아이콘 버튼에서 체크박스 다이얼로그로 `개인 일정`·`도구 예약`을 선택하고, 하단 날짜별 카드에서 `전체`·`개인 일정`·`도구 예약` 필터와 카드별 수정·일시정지·삭제·지금 실행을 바로 조작합니다. 예약 실행 내역은 우측 상단에서 `모두 읽음`·`전체 삭제`를 실행하고, 개별 둥근 카드를 오른쪽에서 왼쪽으로 스와이프해 삭제합니다.
- 대화 목록은 채팅창과 같은 `bgBase` 배경을 사용하고, `+ 새 대화 시작` 버튼은 채움 없이 테마 기본 색 테두리만 표시합니다. 별도 `현재 대화` 섹션 없이 현재 열어둔 대화를 `일반 세션` 최상단에 강조 배경·좌측 포인트 바·`열림` 배지로 표시하며, `...` 메뉴 버튼 배경은 투명하게 유지됩니다. 대화 삭제나 설정 진입 후 닫기·뒤로 가기를 눌러도 대화 목록 창이 그대로 유지됩니다.
- 상단 바의 **개선 요구!!** 말풍선을 제거하고 **설정 → 지원 및 피드백 → 개선 요구사항**(및 고양이 아이콘 길게 누르기)으로 옮겼습니다.
- Android checks [GitHub Releases](https://github.com/syj5385/MARUI-AI/releases) at startup and when you tap the app version in Settings. It selects the newest stable release with `android-update.json` and downloads the APK from the same tag. If the public feed is unavailable, rate-limited or missing Android metadata, it checks the Gateway. An interrupted GitHub download can use the Gateway APK only if it matches the original size, SHA-256, package, version code and pinned signing certificate. Invalid metadata, a TLS verification failure or a digest or signer mismatch stops the update. The existing minimum version and mandatory update policy still apply.
- 대화 목록의 중복 로그아웃 버튼을 제거하고 설정 첫 화면 최하단 왼쪽의 빨간 텍스트 버튼과 오른쪽 회색 버전 표시(`v1.0.0`), 그리고 최하단 저작권·개발자 정보로 정리했습니다.
- 설정 → 화면 → 일반 옵션에 실시간 글자 크기 미리보기 카드를 추가하고, 알림 설정은 토글 변경 즉시 저장되며 `이 기기에서 앱 알림 받기` 토글이 실제 수신 상태와 동기화됩니다.
- Gateway SDK 화면에 실시간 검색과 위아래 여백이 확보된 네임스페이스 Pill 필터를 추가했습니다.

## 새 기억 저장 언어

설정 → 대화 세션 → 새 기억 저장 언어에서 영어(기본값) 또는 대화 언어를 선택합니다. 같은 Gateway 키의 웹과 Android에 함께 적용됩니다.

## 0.8.33 · 2026-12-23 (KST)

웹이나 Android 네이티브 앱을 열면 같은 키로 마지막 메시지를 보낸 일반 대화 중 계속 사용할 수 있는 대화를 엽니다. 고정 순서, 빈 대화, 자동 알림은 선택에 영향을 주지 않습니다. 해당 대화가 없으면 새 일반 대화를 엽니다. 특정 대화 링크는 우선합니다.

[↓ 출력 / ↑ 일반 입력 / C 캐시 입력]에서 캐시 입력이 0이면 C를 생략하고, 보고되지 않았으면 전체 입력과 ‘C 미집계’를 표시합니다. 토큰 표시를 누르면 모델, 주호출과 보조호출별 사용량, 캐시 적중률과 총 토큰을 확인할 수 있습니다. 추론은 출력에, 캐시는 전체 입력에 포함됩니다.

## 0.8.32 · 2026-12-23 (KST)

대화창에서 요청이 완료되면 작업 완료 결과 오른쪽에 요청 전체의 다운로드(출력)·업로드(입력) 토큰 합계를 `[↓ 출력 / ↑ 입력]` 형식으로 표시합니다. 메인 응답과 보조 요청, 계획 하위 작업의 사용량을 합산하며, 입·출력 토큰이 보고된 짧은 일반 답변에도 함께 표시합니다. 입·출력 토큰을 따로 제공하지 않는 모델은 기존처럼 생략합니다.

## 0.8.31 · 2026-12-23 (KST)

주제별 기억을 사용하는 키의 문서 목록에 YAML description 작성법을 안내합니다. 문서 편집기에서 설명과 본문을 함께 수정할 수 있습니다. 날짜별 일지는 기록과 직접 열람을 유지하고 자동 기억 선택에서 제외합니다.

## 0.8.30 · 2026-12-23 (KST)

신규 키의 대화 지침 및 장기기억 화면에서 knowledge/와 memory/의 용도를 안내합니다. 기존 키는 저장된 문서 목록을 그대로 사용합니다.

## 0.8.29 · 2026-12-23 (KST)

신규 Gateway 키는 일반 대화에서 첫 설정 카드 하나를 공유합니다. 첫 설정 입력란은 대화창 너비에 맞춰 표시됩니다. 제출하면 빈칸만 기본값으로 채우고, 다음에 하기를 선택하면 모든 항목에 기본값을 사용합니다. 기본값은 마루이, 사용자, 친절하고 상냥하게입니다. 나중에 설정의 대화 지침 및 장기기억에서 바꿀 수 있습니다.

0.8.28에서 /status를 열면 서버가 보고한 입력·출력, 캐시 재사용과 제외 입력, 모델 호출 횟수를 볼 수 있습니다. 사전 판단 등 별도 보조 요청은 최근 응답 합계와 분리해 표시합니다.

## 자명종과 저장공간 관리 · 0.8.27

캘린더 왼쪽 자명종에서 현재 키의 예약 실행 내역을 확인합니다. 전체·읽지 않음·실패를 선택하고 결과를 열어 시각화 카드와 첨부 파일을 확인하세요. 예약 알림은 해당 결과를 엽니다. 실행 내역을 삭제해도 예약은 유지됩니다. 전체 삭제는 필터와 관계없이 모든 결과와 결과 파일을 영구 삭제합니다.

등록 안내는 원래 대화에 남습니다. 일반 대화를 종료하거나 삭제하면 활성·일시정지 예약은 독립 예약으로 유지됩니다. 기존 대화 원문과 개별 지침을 복사하지 않으므로 필요한 조건은 예약 본문에 적어 주세요. 같은 키의 모델, 도구, 계정과 파일 권한을 실행 시 다시 확인합니다. 예약 취소는 예약 관리에서 하세요. 개인 일정 사전 알림도 자명종의 예약 실행 내역에 한 번 표시됩니다.

일반 설정 → 저장공간 관리에서 대화 및 첨부 파일, 생성 결과 및 작업공간, 캐시 및 임시 데이터, 휴지통을 비교합니다. 대화별 기록과 첨부 용량은 Gateway에 저장된 내용 기준입니다. 첨부 정리는 보호된 입력과 시각화 카드가 있는 대화를 일부 제외합니다. 개별 세션 삭제와 첨부 정리는 복구할 수 없습니다. 캐시를 비우면 응답 캐시와 재생성 가능한 도구 색인이 삭제됩니다. 러너가 연결되지 않거나 파일 관리 권한이 없으면 해당 용량은 합계에서 제외됩니다.

설정 → 실행환경 관리 → Task Runner → 상태 보기에서 워크스페이스 파일을 선택해 휴지통으로 옮기거나 복원합니다. 워크스페이스 비우기는 ‘비우기’를 입력하면 보호·예약·연결 항목을 제외하고 최상위 파일과 폴더를 휴지통으로 이동합니다. 영구 삭제해야 여유 공간이 늘어납니다. 작업 중에는 종료 후 다시 시도하세요.

러너 완전 초기화는 현재 키에 연결된 모든 채널의 Ubuntu 디스크를 새로 만듭니다. 파일 관리 권한과 연결이 필요합니다. 필요한 파일은 먼저 내려받으세요. 영향 목록을 확인하고 3분 안에 ‘완전 초기화’를 입력하면 프로젝트, 설치 패키지, 휴지통까지 사라집니다. 기본 이미지를 다시 설치한 뒤 기존 연결로 접속을 확인합니다. 키, 설정, 대화, 스킬, 예약과 자명종 내역은 유지됩니다. 파일을 직접 참조하는 예약은 일시정지됩니다. 패키지나 코드의 간접 참조는 확인할 수 없으니 재설치와 재연결을 확인하세요. 연결이 끊기면 초기화를 반복하지 말고 상태와 파일을 먼저 확인하세요.


## AI 작업 내역 (0.8.26)

일반 대화에서 답변 위의 ‘작업 내역 N건’을 누르면 AI가 사용한 도구와 작업 내용, 진행 보고를 순서대로 볼 수 있습니다. 처음에는 접혀 있고 한 번 더 누르면 접힙니다. 대화를 다시 열면 내역은 유지되고 목록은 접힙니다.

건수에는 진행 보고도 포함됩니다. ‘접수’는 실행 요청을 받았다는 뜻입니다. ‘호출 완료’나 ‘실행 완료’가 표시돼도 실제 저장이나 대상의 상태는 결과에서 확인하세요. 명령어 원문과 입력값, 도구 출력은 목록에 표시하지 않습니다. 내역이 없는 답변에는 버튼이 없습니다.

## 대화 속 예약 카드 (0.8.23)

예약을 등록하면 답변 아래에 예약 이름, 내용, 반복 주기, 한국 기준 실행 시각과 결과 알림 설정이 표시됩니다. 한 번에 여러 건을 등록하면 각각의 카드에서 관리할 수 있습니다.

아래 아이콘은 왼쪽부터 **수정**, **일시정지** 또는 **재개**, **지금 실행**, **삭제**입니다. 수정은 저장할 때 반영됩니다. 나머지 동작은 확인 창에서 선택하세요. 번개 아이콘으로 실행을 요청한 뒤에는 자명종에서 실행 결과를 확인하세요.

## AI 직접 알림과 예약별 알림

일반 대화에서 “보고서를 완성하면 휴대폰으로 알려줘”처럼 요청하세요. **설정 → 알림 설정 → Android 알림 종류 → AI 직접 알림**을 켜면 요청한 알림을 받을 수 있습니다. 기본값은 켜짐입니다. 일정 및 예약 메시지, 예약 도구 실행 결과, 즉시 실행 도구 결과 설정과 따로 적용됩니다.

새 예약은 별도로 묻지 않고 **예약 결과 알림**을 **받기**로 설정합니다. 알림을 원하지 않으면 대화에서 “이번 예약은 알림 없이 등록해 줘”라고 하거나 예약 화면에서 **받지 않기**를 선택하세요. 알림을 꺼도 자명종의 실행 내역에 결과가 남습니다. 기존 예약을 수정할 때는 따로 변경하지 않는 한 원래 알림 설정을 유지합니다.

같은 키로 연결한 Android 앱에서 기기 알림과 대화별 푸시를 허용해야 합니다. 소리, 미리보기, 방해 금지와 예약 예외 설정이 적용됩니다. 예약 결과에는 확인한 메시지 생략과 실패 알림 설정도 적용됩니다. 방해 금지 시간에 즉시 알림은 보내지 않습니다. 예약 알림을 누르면 실행 결과가 열립니다.

## 알림 설정

**설정 → 알림 설정**을 알림 수신, Android 알림 종류, 소리와 미리보기, 알림 조건, 방해 금지로 나눴습니다. **방해 금지 사용**을 켜면 시작·종료 시간과 **직접 예약한 작업과 알림 허용**이 나타납니다. 이 예외를 켜도 **확인한 메시지 알림 생략**은 그대로 적용됩니다. 기존 설정값과 알림 발송 규칙은 유지됩니다. 예약 실행과 기록 보관은 **설정 → 예약 및 자동 메시지 → 실행 설정**에서 관리합니다.

## 고양이 알림 아이콘 (0.8.18)

새 알림의 상태 표시줄에는 고양이 두 마리의 얼굴 윤곽이 표시됩니다. 큰 아이콘을 지원하는 알림창에는 배경을 뺀 마루이 고양이 그림이 표시됩니다. 앱을 업데이트하면 기존 알림 설정을 그대로 사용합니다.

## 대화 목록 바로가기 (0.8.16)

대화 목록 상단의 일반대화 버튼은 배경이 투명합니다. 테마를 바꾸면 테두리 색도 바뀝니다.

## 대화 스크롤 (0.8.15)

긴 질문 아래에서 Plan 진행 상황을 보고 있을 때 상태가 갱신돼도 질문 첫 줄로 이동하지 않습니다. 위로 스크롤해 이전 내용을 읽다가 맨 아래로 돌아오면 다시 최신 답변을 따라갑니다.

## 일정과 도구 실행 알림 (0.8.14)

**설정 → 알림 설정 → 이 기기에서 앱 알림 설정**에서 알림을 켜고 권한을 허용하세요. **Google FCM 등록됨**이 보이면 **테스트 알림**을 눌러 휴대폰 알림 창에서 확인하세요. 등록 전에는 약 20초마다 서버를 확인합니다. 일정, 예약 도구, 즉시 실행 도구, 승인 요청 중 받을 종류를 선택하고 **저장**하세요. 즉시 실행 도구 결과는 기본으로 꺼져 있습니다. 알림을 누르면 대화가 열리며 승인 여부는 대화에서 직접 결정합니다. [Firebase 연결 방법](../docs/android-fcm.md)

## 대화창 팝업 (0.8.11)

대화 삭제 확인, 이름 변경, 태그 설정 등은 화면 가운데에 내용 길이에 맞춰 열립니다. 긴 내용은 창 안에서 스크롤하세요. 취소와 삭제 같은 버튼은 아래에 고정됩니다. 긴 문서 편집과 사진 확대는 기존 화면을 유지합니다.

## 대화 목록과 로그아웃 (0.8.9)

대화 목록 하단 오른쪽의 **로그아웃**은 목록을 스크롤해도 같은 위치에 있습니다. 설정 첫 화면에서도 **로그아웃**은 메뉴 아래에 고정됩니다. 확인 화면에서 **취소**를 누르면 로그인 상태와 읽던 위치를 유지합니다. **로그아웃**을 선택하면 이 기기에 저장한 키와 앱 알림이 해제됩니다.

## 대화 중 작업과 시간 연장 (0.8.8)

긴 답변이 갱신될 때 맨 아래에 있으면 마지막 줄을 계속 보여 주고 위로 올리면 읽던 위치를 유지합니다. 승인 카드로 이동하려면 **카드 보기**를 누르세요. 입력창의 **＋**를 누르면 바로 위에 사진·동영상과 파일 아이콘이 나란히 표시됩니다. 이미지 입력을 지원하지 않는 모델에서는 사진·동영상 선택이 비활성화됩니다.

카드에서 **자동 승인**을 누르면 추가 확인 없이 이번 작업과 이후 같은 도구의 실행을 승인합니다. 계정 사용 승인은 별도로 유지됩니다. 이번에만 실행하려면 **이번만 허용**을 누르세요.

일반 대화와 Plan에서 모델 실행 시간은 단계당 기본 15분입니다. 시간을 다 쓰면 대화의 **작업 시간 연장** 카드에서 **10분 연장** 또는 **종료**를 선택하세요. 연장한 시간을 다 쓸 때마다 다시 묻습니다. 카드가 발급된 뒤 5분 안에 선택하지 않으면 해당 단계를 종료합니다.

연장해도 같은 요청을 이어가며 도구 권한과 개별 작업의 제한 시간은 그대로입니다. 선택을 기다리는 동안 Gateway는 새 도구 호출과 모델 결과 전달을 보류합니다. 이미 시작한 외부 작업이나 모델 처리는 계속될 수 있습니다. 종료 후에는 결과를 확인한 뒤 필요한 작업만 다시 요청하세요. 무인 예약은 자동으로 연장되지 않습니다.

## 대화 입력과 자동완성 (0.8.5)

채팅 입력칸은 Samsung Pass 등에서 ID와 비밀번호를 채우는 대상에서 제외했습니다. 일반 대화, 분할 화면 양쪽에 적용됩니다. 키보드의 단어 추천과 앱의 `/` 명령어 목록은 그대로 사용할 수 있습니다. 기기의 자동완성 설정은 변경하지 않습니다.

## 개선 요구사항

Select **+** in **설정 → 지원 및 피드백 → 개선 요구사항** and enter a title (up to 50 characters) and content (up to 1,000). All signed-in Gateway users can edit or delete each entry. The list shows titles. Select the pencil to view the full text. Avoid personal data and credentials.

**개인화 Rule** under 대화 세션 opens personal instructions and memory files. Expand 장기기억 검색 폴더 to exclude folders and their descendants from automatic search across devices. Direct file access remains available.

## 대화 중 승인 카드 · 0.8.7

일반 대화와 Plan에서 권한 확인이 필요하면 [승인 카드](screens/plan-package-approval.png)가 대화에 표시된다. 입력창 위 **승인 대기 · 카드 보기**를 누르면 해당 카드로 이동한다. 설치 목록과 영향을 확인한 후 **전체 설치 승인**이나 **거절**을 선택한다. 설치 성공 여부는 작업 결과에서 확인한다.

각 요청은 서버에서 보낸 시점부터 최대 5분간 유효하다. 대화로 돌아와도 시간이 초기화되지 않는다. 만료되거나 거절하면 실행하지 않는다. 처리 결과가 불분명하면 다시 열어 상태를 확인한다. 대화 복원이나 카드 보기만으로 승인을 전송하지 않는다.

## 캘린더 (0.8.0)

월간 캘린더에서 토요일은 파란색, 일요일은 빨간색으로 표시됩니다.

대화 오른쪽 위의 달력 아이콘을 누르면 이번 달이 열립니다. 작은 세로 화면에서는 대화 영역 전체를 사용하고, 가로 화면이나 펼친 폴더블에서는 오른쪽에 표시합니다. 날짜를 눌러 그날의 목록을 보고 ＋에서 개인 일정 또는 도구 실행 예약을 선택하세요. 오늘 버튼은 이번 달의 오늘로 돌아갑니다. 오른쪽으로 밀거나 뒤로 가기로 닫습니다.

개인 일정과 도구 예약을 각각 표시하거나 숨길 수 있습니다. 같은 Gateway 키를 사용하는 기기에서 선택을 공유합니다. 숨겨도 알림과 예약 실행은 유지됩니다. 열어 둔 달력은 약 10초마다 변경 사항을 확인합니다.

일정은 한국 시간 기준입니다. 일반 대화에서 ‘12월 28일 오전 10시부터 11시까지 치과 일정을 등록하고 30분 전에 알려 줘’처럼 요청할 수 있습니다. 대화에서 예약 관리와 해당 도구 사용이 허용돼야 합니다. 날짜를 언급하기만 하면 등록하지 않습니다. 등록한 일정을 선택해 수정·삭제하거나 원본 대화가 남아 있으면 열 수 있습니다. 반복 일정은 이번 일정만, 이번 일정과 이후, 전체 중에서 범위를 고르세요. 종일 일정의 화면 종료일은 마지막 날을 포함합니다. 두 반복 일정의 충돌은 겹치기 시작하는 시점부터 366일 동안 검사합니다.

개인 일정은 대화를 삭제해도 현재 키에 남습니다. 예약 메시지를 켜면 시작 전 알림을 분 단위로 지정할 수 있습니다. 0은 시작 시각, 빈칸은 알림 없음입니다. 알림은 기존 예약 메시지와 방해 금지 설정을 따릅니다. 기기 알림은 별도의 알림 권한이 필요합니다.

도구 예약에는 현재 키의 Gateway 직접 실행 예약과 보관 중인 자동 실행 기록이 표시됩니다. 간격 반복은 하루의 첫 시각과 횟수로 묶습니다. 예정 항목을 눌러 수정·일시정지·재개·삭제할 수 있습니다. 실행 상태와 전달 여부를 구분해 확인하고 자세한 결과는 자명종에서 확인하세요. 단순 메시지, AI 작업, 앱 자체 예약, 외부 캘린더는 이 목록에 포함되지 않습니다.

[모바일 설계서](../docs/app/README.md)를 기준으로 만든 첫 독립 Android 프로젝트다. 앱 이름은 **마루이**, applicationId는 `kr.marui.chat.nativeapp`이다. 기존 MaruiAndroid와 함께 설치할 수 있다. 기존 앱의 암호화 키와 기기 설정을 가져오지 않으므로 최초 실행 시 Gateway 키를 입력한다.

런처는 서버 앱 아이콘의 산타 모자 쓴 고양이 두 마리다. 채팅 상단은 서버의 중앙 고양이 SVG 도형을 테마 색으로 그린다. 누르면 새 일반 대화를 연다.

입력창이 접혀 있으면 하단의 Plan과 모델 이름 사이 빈 공간을 눌러 다시 펼친다. 답변을 생성하는 동안에도 현재 요청을 중지하지 않고 다음 메시지를 작성할 수 있다.

대화 내역과 입력창은 양옆 여백을 제외한 창 너비를 사용한다. 분할 화면에서는 각 창의 메시지 영역을 기준으로 카드 너비를 계산한다. 창 크기를 바꿔도 설정한 카드 비율과 작성 중인 초안은 유지된다.

대화 목록에서 일반 세션 제목은 한 줄로 표시한다. 긴 제목은 끝에 말줄임표를 표시하며 원래 이름은 유지한다. 고정하거나 태그로 분류한 일반 세션에도 동일하게 적용한다.

대화 목록에서 제목 오른쪽의 **⋯**을 누르면 [가로 아이콘 메뉴](screens/session-actions.png)가 열린다. 왼쪽부터 고정 또는 고정 해제, 태그, 이름 변경, 삭제 순이다. 채워진 핀은 이미 고정된 대화다. 삭제는 확인 후 실행된다. 메뉴 밖을 누르거나 뒤로 가면 목록으로 돌아간다.

[설정 첫 화면](screens/settings-indent.png)에서 섹션 아래의 항목은 한 단계 들여쓴다. 화살표를 포함해 행 전체를 눌러 열 수 있다.

## 실시간 진행과 최종 카드 · 0.7.0

- 일반 대화에서 [실행 중](screens/live-work.png)에는 경과 시간, 현재 단계, 작업이 보고한 다음 단계와 실측 건수를 표시한다. 중간 설명은 배경 없이 본문 너비로 표시한다. 도구가 동시에 실행되면 각 작업과 취소 동작을 따로 제공한다. 별도 입력이나 권한 승인은 기존 확인 절차를 유지한다.
- [시각화 카드를 만드는 동안](screens/live-preview.png)에는 임시 본문 대신 생성 단계를 표시한다. 요청이 끝나면 서버가 구분한 중간 설명을 카드 위에 두고 [최종 답변](screens/live-result.png)을 카드에 표시한다. 짧은 일반 답변은 웹과 같이 완료 요약을 생략한다. 구분 정보가 없으면 최종 응답 원문을 보존한다.
- 작업 상태를 받는 요청은 읽기 전용이다. 앱을 다시 열면 현재 상태를 조회한다. 개별 도구의 완료는 전체 요청 완료와 다르며, 확인할 수 없는 진행률은 표시하지 않는다.

## 답변 본문 터치 효과 · 0.6.2

답변 본문과 표에 마우스를 올리거나 눌러도 문단 전체에 색이 깔리지 않는다. 대화에서 글자를 선택하고 링크를 열 수 있다. 답변 아래에는 작성 시간과 복사 버튼만 표시한다. 앱의 공통 터치 효과는 펼치기와 복사 등 버튼에만 적용한다.

## 도구 연결 관리와 말풍선 · 0.6.1

- **설정 → Tool 및 Secret → Secret 및 Key → 도구 연결 관리**에서 도구 이름, 파일명 등 대상 ID, 계정 별칭으로 [연결 목록](screens/vault-links.png)을 검색한다. 각 행에서 사용 범위와 수동·조건부·자동 승인, 재승인 필요 여부를 확인한다.
- **+**를 누르고 도구를 고르면 새 계정을 등록하거나 보관함 계정을 연결할 수 있다. [연필 버튼](screens/vault-link-editor.png)으로 기존 연결의 대상, 사용 범위, 계정과 전달할 필드를 바꾼다. 종류가 같은 필드만 선택할 수 있다. 비밀값 원문은 다시 표시하지 않는다. 저장한 값 자체는 **비밀값 목록**에서 수정한다.
- 대화 안의 **보안 입력 열기**를 누르면 같은 카드에 도구와 대상이 표시됩니다. **보관함 항목**에서 기존 계정을 선택하거나 **새 계정 등록**으로 별칭, 카테고리와 비밀값을 입력합니다. 기존 계정으로 전환하거나 취소하면 입력한 값은 지워집니다.
- 대화의 보안 입력에서 영구 계정을 연결할 때 수동(기본)·조건부·자동 승인을 선택합니다. 저장 후 진행 상황과 결과는 원래 대화에 표시됩니다. 승인 카드의 **비밀값 자동 승인**은 해당 도구와 대상의 계정 사용에만 적용됩니다. 임시 비밀값은 실행마다 승인합니다.
- [사용 승인 정책](screens/vault-policy.png)의 조건부 승인은 입력 필드와 값, 허용 범위가 일치할 때만 자동 승인한다. 도구 실행 승인은 별개다. **재승인 필요**가 표시되면 변경된 도구와 필드를 확인하고 **저장 및 재승인**을 누른다. 연결 설정을 저장해도 도구를 즉시 실행하지 않는다.
- 오른쪽 체크박스로 여러 연결을 선택해 승인 방식을 일괄 변경하거나 연결을 해제한다. 재승인이 필요하면 일괄 승인 변경이 제한되고, 사용할 수 없는 연결은 해제만 가능하다. 연결을 해제하면 보관함의 값은 남고 관련 예약이 보류된다.
- 계정이 바뀌면 함께 변경할 예약을 선택하고 적용·제외 건수를 확인한다. 대상을 옮기면 이전 예약은 새 대상으로 이동하지 않는다. 저장 전에 서버에서 연결이나 도구가 바뀌면 목록을 새로고침한 뒤 다시 확인한다.
- [짧은 메시지](screens/short-bubble.png)는 내용과 보낸 시각, 복사 버튼이 들어갈 만큼만 오른쪽에 표시한다. 긴 메시지와 첨부 파일명은 AI 카드 너비에서 줄바꿈한다.

## 대화 명령어 · 0.6.0

채팅 입력칸에 `/`를 쓰면 [명령어 목록](screens/chat-commands.png)이 바로 위에 열린다. 글자를 더 입력해 목록을 좁힌 뒤 항목을 누르거나 전송 버튼으로 실행한다. 외부 키보드에서는 ↑·↓로 선택하고 Tab으로 완성하거나 Enter로 실행한다. Esc나 뒤로 가기로 목록을 닫는다.

- `/status`로 현재 창의 세션 정보와 사용량을 확인한다. 저장된 세션의 예약은 **이 세션의 예약**에서 연다.
- `/usage`로 모델 한도를 확인한다. 허용된 백엔드가 있는 키에서만 목록에 나타난다. 조회에 실패하면 **다시 시도**를 누른다.

일반 대화와 종료된 대화에서 사용할 수 있다. 명령어는 모델에 보내지 않고 입력칸에 첨부한 파일도 전송하지 않는다. 종료된 대화에서 명령어를 실행해도 세션은 재개되지 않는다. 명령어 뒤에 설명을 붙인 문장은 일반 메시지로 처리한다.

## 빌드와 실행

이 폴더를 Android Studio에서 연다. JDK 17, Android SDK 35, Build Tools 35.0.0을 사용한다. Android 8.0(API 26) 이상이 대상이다. 최초 빌드의 의존성 및 Robolectric 테스트 이미지 다운로드에는 인터넷 연결이 필요하다. Robolectric 화면 테스트는 시작 시 실제 릴리스를 조회하지 않는다. 업데이트 동작은 AppUpdaterTest에서 별도 응답으로 검증한다.

```sh
./gradlew :app:assembleDebug :app:testDebugUnitTest :app:lintDebug
```

디버그 APK는 `app/build/outputs/apk/debug/app-debug.apk`에 생성된다. 서명 키를 프로젝트에 포함하지 않는다. 배포용 서명과 업데이트 정책은 별도다.

자동 게시용 릴리스 빌드는 운영 Gateway의 현재 `versionCode`와 `versionName`으로 다음 버전을 정한다. 디버그 빌드와 배포 없이 검증하는 빌드는 Gradle 기본값을 사용한다. 서명과 배포 전 검증은 [GitHub Actions 배포](../README.md#github-actions-배포)를 따른다.

로그인 화면에서 Gateway 서버 주소와 해당 서버에서 발급받은 키를 입력합니다. 예를 들어 `https://chat.example.com:8443`처럼 입력하세요. 호스트 이름이나 IP만 입력하면 HTTPS 5447 포트를 사용하고, `https://`로 시작하는 주소에 포트를 생략하면 443을 사용합니다. 경로는 넣지 마세요. 서버를 바꾸려면 설정에서 로그아웃한 뒤 새 주소와 키를 입력하세요. 주소를 수정하면 입력 중인 키가 지워집니다. 주소와 키는 Android Keystore를 이용해 함께 암호화합니다. 새 주소에는 Android가 신뢰하는 HTTPS 인증서가 필요합니다. 기존 서버의 내장 CA 신뢰 범위와 앱 업데이트 배포 주소는 그대로 유지됩니다. 앱 알림은 설정 → 알림 설정에서 별도로 켠다.

## 화면 수정 위치

기준 경로는 `app/src/main`이다. 화면 뼈대와 동적 행 모두 XML에서 inflate한다. LinearLayout이 기본이고 목록에는 RecyclerView, 겹치는 상단·빈 화면·분할 버튼에는 FrameLayout을 사용한다. 시각화 카드의 HTML 본문만 별도의 WebView에서 표시한다. 채팅·설정·재생·승인은 Android View를 사용한다.

|영역|XML 또는 데이터|Java (java/kr/marui/chat)|
|---|---|---|
|시작·로그인·상단|activity_main, view_login, view_header|MainActivity, Gateway, GatewayKeyStore|
|대화 목록·태그|view_drawer, item_shortcuts, item_session|Sessions, SessionDrawer|
|진행 상태|view_work_progress, item_work_job|WorkProgress, Transcript, RunWatcher, EventStream|
|기록·작성·대기|view_chat, view_composer, dropdown_list, item_model_option, item_message, item_downloads|MessageLayout, Chat, ChatCommands, Transcript, ClarificationForm, EventStream, RunWatcher|
|답변·표|view_markdown, markdown_table, markdown_row, markdown_cell|MarkdownBlocks, MarkdownTable|
|테마·크기|assets/ui.json, values, item_theme, item_theme_sample, item_slider, item_card_sample, item_font, res/font|Appearance, DisplaySettings|
|설정 공통|view_page, view_choices, item_setting, item_choice, item_dropdown, dropdown_list, item_model_option, item_inline_input, item_input, view_editor|Page, Dropdown, Settings, ModelPreference, ModelUsage|
|도구·예약|공통 페이지와 선택·입력 행|Tools, Automation, Settings|
|스킬 라이브러리·비밀값|item_tab, item_panel_bar, item_vault_row, item_vault_link, vault_mapping|SkillLibrary, Tools, VaultSettings, VaultLinks, VaultLinkEditor|
|Runner 상태|view_runner_status, item_disk, item_slot_chart, item_metric|RunnerMonitor, SlotRing|
|사진·첨부·알림|item_image, ic_message|Media, ChatImageProvider, SkillFolderReader, MessageService|
|시각화 카드|item_preview, item_html, assets/preview.html|Previews, HtmlPreview|
|동영상·오디오·실시간 영상|item_player, item_live_frame, item_preview|VideoPreview, LivePreview, Gateway|
|실행 승인·보안 입력|item_approval, item_action, item_input, view_page|Approvals, ApprovalActions, Cards, SecurePreview|

## 구현 범위

- 추가 질문은 최신 대화 메시지에서 바로 답합니다. 항목을 선택하거나 추가 의견만 입력할 수 있고, 두 가지를 함께 보낼 수도 있습니다. **답변 보내기**를 누르기 전에는 전송하지 않습니다. 평소 채팅 입력란의 초안과 첨부는 답변에 포함되지 않습니다.
- 일반 대화, 모델과 추론 설정, 전송과 SSE 응답, 중지·대기·즉시 보내기·재전송, Plan과 승인, 추가 질문, 목록 고정·이름·분기·삭제·태그 및 두 창을 제공한다.
- Markdown 답변과 표, 답변 복사, 시각화 카드별 펼치기, 사진·영상 프레임·문서 첨부, 원본 다운로드·사진 공유, 도구 질문과 일부 실행형 카드, 보안 입력을 제공한다. 실행형 편집은 해당 응답에서 네이티브 상세 화면으로 연다.
- 화이트 테마 11종, 글자·카드 크기, 기본 모델, 지침·장기기억, 예약·앱 알림, 스킬·도구·계정·SDK·Runner 등 설정 메뉴를 제공한다.
- 서버의 기존 API와 권한·승인 규칙을 사용한다. 모델 요청을 앱이 키워드로 분류하지 않는다. 계정 연결과 외부 저장은 각각 서버의 결과로 확인한다. 시각화 카드 복원은 읽기부터 하고 외부 쓰기를 자동 재실행하지 않는다.

## 웹과 남아 있는 차이

- YouTube 내장 플레이어와 외부 웹사이트 삽입은 지원하지 않는다. 일반 링크는 외부 앱으로 연다. 카드에서는 자체 포함된 HTML과 인라인 CSS·스크립트를 사용한다. 외부 라이브러리나 원격 이미지를 직접 불러올 수 없다.
- 기기에서 지원하지 않는 코덱, 서버 변환 실패, 4 MiB를 넘는 HTML 미리보기는 원본 첨부로 확인한다. 실시간 카메라와 Runner는 무음 JPEG 프레임을 이용하며 임의 RTSP 주소나 HLS 재생 목록을 앱에 직접 입력하는 기능은 없다.
- 일부 카드의 인라인 편집·복원과 키보드·제스처 동작은 웹과 차이가 있다.
- 예약의 후속 도구 검토·재계획과 Runner 입력, 스킬 버전 복원·공유 승인, 도구 일괄 작업과 상세 정책, 도구 연결과 별개로 비밀값을 신규 등록할 때의 사용자 지정 필드 구성, Runner의 다중 파일 관리·휴지통 등은 일부만 제공하거나 웹에서만 지원한다.
- 웹의 PWA 설치·웹 푸시와 기존 WebView 로컬 데이터 이전은 포함하지 않는다. 일반 설정·대화·예약은 같은 서버 계정의 데이터를 읽고 태그·표시 설정과 전송 전 초안은 기기에서 관리한다. 프로세스 종료 후 작성 중인 초안 복원은 지원하지 않는다.

실기기 검증 범위와 주요 변경은 [작업 기록](CHANGELOG.md)을 참조한다.

## 0.5.1 · 시각화 카드와 대화 가독성

- 시각화 카드는 서버에서 인증한 HTML을 가져와 격리된 프레임에 표시한다. Android WebView의 초기 문서 요청은 내부에서 처리한다. 주 문서 로딩이 실패하면 카드 안에서 오류와 **다시 시도**를 표시한다. 다시 불러오면 저장 전 입력은 초기화될 수 있다.
- [답변의 표](screens/ledger.png)는 모든 행에 같은 열 너비와 정렬을 사용한다. 행은 가는 선으로 구분한다. 표가 카드보다 넓으면 표 위에서 좌우로 스크롤한다. 원문 복사에는 Markdown 표 문법이 포함된다. 한 번에 65,536자를 넘는 문서 또는 표의 전체 칸 수가 1,500개를 넘는 문서는 원문으로 보여 준다.
- [설정 드롭다운](screens/dropdown-open.png)은 선택칸 바로 아래에서 열린다. 선택한 항목에 체크를 표시한다. 목록 바깥을 누르거나 뒤로 가면 값을 바꾸지 않고 닫힌다. 긴 목록은 목록 안에서 스크롤한다.

## 0.5.0 · 설정 화면

- **설정 → 화면 → 글꼴**에서 시스템 글꼴과 Pretendard, Noto Sans KR, 나눔고딕의 예문을 비교하고 고른다. 이 기기에 저장하며 글꼴을 추가로 내려받지 않는다. 시각화 카드는 앱이 제공한 글꼴을 우선 요청한다. WebView 버전이나 문서 자체 스타일에 따라 대체 글꼴이 표시될 수 있다. 코드와 암호 입력은 전용 표시를 유지한다.
- **테마**에서는 각 색 조합을 미리 보고 선택한다. **채팅창**에서는 카드 너비와 글자 크기를 바꾸면 예시 본문과 그래프에 바로 적용된다.
- **스킬 라이브러리**는 웹과 같은 7개 탭으로 나눈다. 실행 도구에서 종류·연결 채널·상태·정렬·보기 방식을 선택한다. 키 기본값 변경과 전체 비활성화는 적용 범위를 확인하고 진행한다. 실행 도구 상세의 사용 설정, 실행, 버전 관리는 도구와 대화 종류에 맞춰 나타난다.
- **Secret 및 Key → 비밀값 목록**에서 별칭이나 카테고리를 검색한다. 연필 아이콘은 수정 창, 휴지통은 삭제 확인 창을 연다. 기존 값은 가져오지 않으며 비워 둔 칸은 변경하지 않는다. 사용 현황에는 마지막 전달 시각과 예약별 계정·도구·대상·다음 실행 정보를 구분해 표시한다.
- **Task Runner → 상태 보기**에는 사용률과 저장공간, 일반 대화 연결 상태가 표시된다. **Tool Runner**의 분할 원형 그래프는 전체 슬롯 중 사용 중인 슬롯 수를 표시한다. 실행 현황은 화면이 열려 있는 동안 10초마다 갱신한다.

### 포함된 글꼴

원본 글꼴과 각 SIL Open Font License 문서를 함께 배포한다. 앱의 글꼴 선택 화면에서 각 라이선스를 읽을 수 있다.

|글꼴|배포처|앱에 포함된 문서|
|---|---|---|
|Pretendard|[공식 저장소](https://github.com/orioncactus/pretendard)|[라이선스](app/src/main/assets/licenses/pretendard.txt)|
|Noto Sans KR|[Google Fonts](https://github.com/google/fonts/tree/main/ofl/notosanskr)|[라이선스](app/src/main/assets/licenses/noto_sans_kr.txt)|
|나눔고딕|[Google Fonts](https://github.com/google/fonts/tree/main/ofl/nanumgothic)|[라이선스](app/src/main/assets/licenses/nanum_gothic.txt)|

## 0.4.0 · 대화 목록과 일반 설정

- 상단의 메뉴를 누르면 헤더 아래에 [대화 목록](screens/chat-list.png)이 열린다. 메뉴를 다시 누르거나 왼쪽으로 밀거나 뒤로 가면 닫힌다. 넓은 창에서는 목록 바깥을 눌러도 닫힌다. 고양이 버튼으로 새 일반 대화를 연다.
- 왼쪽 아래의 **설정**에서 **일반 설정**을 선택한다. [일반 대화](screens/general-settings.png)마다 드롭다운에서 모델을 고르고 추론 강도를 슬라이더나 단계 이름으로 선택한다. 모델 선택과 추론 강도 변경은 자동 저장한다. 일반 대화의 자동 기본값은 서버의 기본 선택을 따른다.
- `/usage`로 연 **모델 한도** 화면에서 잔여량과 사용량을 전환한다. 캐시, Runner 연결은 스위치로 제어한다.
- 목록 하단의 별 모양 버튼을 누르면 로그인한 서버의 업데이트 내역을 조회한다. 새로고침과 오류 후 다시 시도가 가능하다.

## 0.3.1 · 대화창 카드 너비와 HTML 표시

카드 가로 크기 비율은 AI 답변의 너비와 보낸 메시지의 최대 너비에 적용한다. 보낸 메시지는 오른쪽, 답변은 왼쪽에 붙는다. HTML 본문은 앱과의 메시지 연결을 기다리지 않고 표시한다. 실행형 카드에서 연결이 지연되면 **다시 연결**로 미리보기를 새로 불러올 수 있다. 서버에 저장하지 않은 입력은 초기화될 수 있다.

## 0.3.0 · 시각화 카드와 영상

- 일반 대화 등에서 서버가 제공한 HTML 미리보기를 답변 안에서 확인한다. 여러 카드 중 하나에서 **펼치기**를 누르면 그 카드만 크게 열린다. 뒤로 가면 같은 카드로 돌아온다. 테마를 바꾸거나 첨부 파일 목록을 열어도 입력 중인 화면을 다시 로드하지 않는다. 화면 밖의 카드가 메모리에서 해제되거나 대화가 바뀌면 카드가 서버에 저장한 상태만 복원할 수 있다.
- HTML 문서는 네트워크와 기기 파일 접근을 끈 WebView의 sandbox iframe에 표시한다. 로그인 쿠키는 네이티브 통신에서만 사용한다. 카드별로 허용된 상태 읽기와 저장, 도구 실행 요청을 구분한다. 실행 요청은 원래 첨부의 controls에서 입력 정의를 조회하고 Android 확인 화면을 거친다. 보안 입력과 기존 계정 승인은 네이티브 화면을 사용한다.
- **동영상 재생** 또는 **오디오 재생**을 누르면 Media3로 서버 미리보기를 재생한다. 원하는 구간으로 이동하거나 닫고 같은 카드에서 이어 볼 수 있다. MP4·WebM·MP3·WAV·OGG 등은 단말 코덱에 따라 재생한다. MOV·MKV는 서버가 변환한 MP4를 사용한다.
- 카메라 카드의 **실시간 보기**를 누르면 서버가 도구·계정·대상을 확인한다. 승인이 필요하면 5분 안에 결정한다. **자동 승인**은 이후 같은 도구에 적용되므로 사용 전에 범위를 확인한다. Runner 영상은 **실행 및 실시간 보기**에서도 열 수 있다.
- **영상 닫기**, 대화 전환, 앱 백그라운드 이동 시 시청을 중단한다. 영상 카드에서 시작한 작업은 서버에 취소를 요청한다. 이미 실행 중인 다른 도구의 영상만 보고 있었다면 해당 도구는 계속 실행된다. 앱에 돌아와도 영상을 자동 재생하지 않는다.

## 0.2.0 · 대화 복귀와 승인

- 대화 목록의 **일반대화**로 새 대화를 시작한다. 저장된 키로 로그인하는 동안 입력 양식은 숨긴다. 일시적인 연결 오류가 발생하면 저장된 키로 다시 시도할 수 있다.
- 승인 화면에서 계정·작업·대상·권한과 실행 결과 안내를 확인한다. **기술 정보**는 원문만 펼친다. 실행 중인 요청의 **재승인하고 계속**은 기존 계정을 변경된 도구에 다시 연결하고 남은 요청을 이어간다. 도구 실행 승인 설정은 유지한다.
- 만료된 요청의 **새 재승인 카드 열기**를 선택하면 5분 동안 확인할 수 있다. **연결만 재승인**으로 갱신한 뒤 기기 제어 등은 따로 요청해야 한다. 대화를 다시 열거나 앱으로 복귀해도 실행 결정을 자동 전송하지 않는다.
- 보안 입력에서 **임시 연결하고 계속**을 선택하면 대상별 임시 비밀값을 해당 대화에만 연결한다. 보관함에 계정을 만들지 않는다. 도구가 비밀값을 받을 때마다 확인한다. 원본이나 대화 기록을 삭제하면 임시 연결도 삭제된다.
- 답변이나 도구 결과의 **첨부 파일**을 누르면 목록만 열리고 닫힌다. 같은 이름은 순번으로 구분한다. 파일 용도는 도구가 제안한 값이며 저장 위치와 보관 기간에는 영향을 주지 않는다.

## 0.1.1 · 대화 파일

일반 대화에서 **＋ → 모든 파일**을 선택하면 확장자 없는 파일을 포함해 어떤 형식이든 원본을 첨부할 수 있습니다. 파일과 사진의 개수나 개별 크기 제한은 없습니다. **설정 → 일반 옵션 → 메시지당 첨부 총용량**에서 1~500 MB를 선택하세요. 기본값은 500 MB이며 1 MB는 1,048,576바이트입니다. 같은 Gateway 키의 웹과 Android에 함께 적용됩니다. 한도를 초과하면 첨부를 줄이거나 한도를 조절한 뒤 다시 보내세요.

**사진·동영상**으로 선택하면 이미지 입력을 지원하는 모델에 사진은 축소한 JPEG로, 동영상은 소리 없이 대표 장면 4장으로 보냅니다. 원본 크기와 변환한 장면 합계 중 더 큰 값을 파일별로 합산합니다. 기기에서 한 번에 선택할 수 있는 수를 넘으면 여러 번 추가하세요. 모델의 입력 한도는 별도로 적용됩니다.

첨부한 파일 중 미리보기를 지원하지 않는 형식, 분석에 실패한 파일, 50 MiB 초과 파일은 원본으로 보관합니다. 허용된 도구가 현재 요청의 원본을 나눠 읽을 수 있습니다. 파일을 첨부해도 코드나 매크로는 자동 실행되지 않습니다.

일반 결과 파일을 저장할 때는 스트리밍으로 전송합니다. 사진 미리보기 및 공유에는 별도 제한이 있습니다. 일반 대화를 명시적으로 종료하거나 세션을 삭제하기 전에 필요한 파일을 내려받으세요.

## Android 홈 화면 위젯

Android 홈 화면을 길게 누르고 위젯 → 마루이를 추가하세요. 벤토와 퀵 도크는 3개, 스마트 덱은 3개씩 3묶음, 필 플로우는 5개의 요청을 설정할 수 있습니다. 연필 버튼으로 아이콘, 버튼 이름과 요청 내용을 바꿉니다. 위젯 글자 크기는 80%부터 130%까지 10%씩 조절할 수 있습니다. 미리보기에서 확인하고 저장하세요. 기본값은 100%이며 위젯마다 따로 적용됩니다. 버튼을 누르면 현재 로그인한 키의 새 일반 대화에 문구가 입력됩니다. 직접 전송하기 전에는 실행되지 않습니다.

위젯 설정은 이 기기의 위젯별로 저장되며 로그인 키를 바꿔도 유지됩니다. 홈 화면에 표시되는 이름에는 민감한 내용을 넣지 마세요. 퀵 도크의 최근 응답 미리보기는 기본으로 꺼져 있습니다. 켜면 해당 위젯에서 시작해 앱에서 완료된 첫 답변 일부를 표시합니다. 스마트폰 기록을 사용한 요청은 미리보기에서 제외하며 로그아웃하면 표시된 답변을 지웁니다.

## 스마트폰 데이터

Android 일반 대화에서 “오늘 오후 2시부터 한 시간마다 문자와 앱 알림을 5번 정리해 줘” 또는 “내일 09:00에 문자만 한 번 요약해 줘”라고 요청하세요. 대화에서 예약 관리와 해당 키의 조회 권한이 켜져 있어야 합니다. 휴대폰에 표시된 대상·시각·검토 목표를 확인하고 ‘예약 저장’을 누르세요. 저장하면 이 대화는 기기 전용으로 바뀝니다. 응답이 끊기면 다시 요청하기 전에 예약 관리에서 확인하세요.

예약을 만든 Android 기기의 일반 대화에서 “밤 11시 30분 스마트폰 예약을 평일 오후 9시로 바꾸고 결과 알림은 꺼 줘”처럼 요청하세요. 이름, 시각, 반복, 결과 알림, AI 검토 목표를 한 번에 최대 8건까지 수정할 수 있습니다. ‘조회 허용’을 누르면 같은 키의 활성 예약 정보가 이 대화의 모델에 전달됩니다. 변경 전후를 확인하고 ‘변경 저장’을 누르세요. 취소하면 기존 설정을 유지합니다. 저장은 예약을 즉시 실행하지 않습니다. 일부만 저장되거나 응답이 끊기면 설정 → 예약 및 자동 메시지 → 예약 관리 → 스마트폰에서 각 항목을 확인하세요. 일시정지된 예약은 이 화면에서 관리하세요.

대화에서 새로 등록한 스마트폰 예약은 해당 답변의 카드에서 수정·일시정지·재개·삭제하거나 바로 실행할 수 있습니다. 대화가 만료되거나 종료·삭제·재시작되어도 예약은 이 기기에서 계속 실행됩니다. 결과는 예약 실행 내역과 남아 있는 원래 대화에 표시됩니다. Android 타임라인에서는 예약을 만든 질문의 스레드에 성공·실패 결과가 함께 표시됩니다. 원래 질문을 찾을 수 없으면 결과가 별도로 표시됩니다. 일시정지된 예약은 설정 → 예약 및 자동 메시지 → 예약 관리 → 스마트폰에서 재개를 누르세요. 기기에만 남은 예약은 일반 대화를 선택하고 실행 조건을 확인하세요. ‘확인 후 재개’를 누르면 다음 시각부터 실행합니다. 지난 한 번 예약은 미래 시각을 지정하세요. 한 번 예약은 완료 후 관리 카드가 사라지고 결과가 남습니다. ‘실행 결과 상세 보기’를 누르면 같은 내역이 열립니다. 내역을 삭제하거나 보관 기간이 지나면 대화에서도 결과가 사라집니다.

설정 → 스마트폰 데이터에서 앱 알림과 문자 건수, 암호화 저장소 용량을 확인합니다. 앱별 스위치로 수집을 켜고, 앱 이름을 누르면 지속성 알림도 설정할 수 있습니다. 수집 데이터 관리에서는 전체·앱 알림·문자로 나눠 검색할 수 있습니다. 민감정보 보호의 상태 배지를 누르면 ‘AI 전달 전 가림’도 선택할 수 있습니다.

Android 네이티브 앱의 **설정 → 예약 및 자동 메시지 → 예약 관리**에서 전체·Gateway·스마트폰으로 예약을 구분해 볼 수 있습니다. **＋ 예약 추가**에서 공유하지 않은 일반 대화를 고르고 **도구 직접 실행 → 도구 직접 실행 설정**에서 앱 알림, 문자 또는 두 종류를 함께 조회하는 도구를 선택하세요. 첫 실행 기준은 한국 시간입니다. 한 번, 매일, 평일, 매주, 매월, 매월 말일, 요일 선택, 간격 반복 중 하나를 고르세요. 한 시간마다 실행하려면 간격 반복에 60분을 입력하세요. 종료 시각과 남은 실행 횟수도 지정할 수 있습니다. 간격 반복은 각 예정 시각 직전 한 주기, 그 외에는 직전 24시간을 조회합니다. 절전 등으로 늦어지면 놓친 예약 처리 설정을 따릅니다. 새 반복 옵션은 네이티브 앱 업데이트가 필요합니다. 웹에는 Gateway 예약만 표시됩니다.

**예약 실행 내역**에서 회차별 결과를 확인하세요. 스마트폰 탭에서 이 기기의 결과만 읽거나 삭제할 수 있습니다. 결과를 삭제해도 예약과 수집 원본은 유지됩니다. 스마트폰 결과는 해당 데이터의 보관 기간을 따릅니다. 두 종류를 함께 조회하면 더 짧은 기간이 적용됩니다.

Android 네이티브 앱의 설정에서 앱 알림, SMS와 MMS 텍스트 수집을 선택하고 키별 AI 권한을 설정합니다. 이 기기의 일반 대화에서 “오늘 받은 문자 보여줘”처럼 바로 요청하세요. 원문은 답변의 **이 기기에서 기록 보기**에서 확인하고, 삭제는 단말에서 대상을 확인합니다. 첫 조회 후 해당 대화 전체가 기기 전용이 됩니다. 공유 대화, 웹에서는 사용할 수 없습니다. [설정 방법과 지원 범위](../docs/MOBILE_IMPLEMENTATION.md)를 확인하세요.

### 과거 문자가 보이지 않을 때

**설정 → 스마트폰 데이터 → 문자 수집**에서 문자 읽기 권한과 수집 스위치를 확인합니다. 수신 SMS를 켜고, 긴 메시지를 가져오려면 수신 MMS 텍스트도 켭니다. 허용 번호는 쉼표로 구분하며 제외 번호가 우선합니다. **저장 후 가져오기**를 누르고 보관 기간 안의 날짜를 선택하세요.

결과 화면에서 새 기록, 중복, 삭제 이력, 민감정보 보호, 번호 조건에 따른 제외 건수를 확인합니다. 재수집할 때 이미 저장한 문자는 추가되지 않습니다. **수집 기록 보기**에서 같은 기간의 기존 문자를 확인하세요. RCS 채팅과 첨부파일은 가져오지 않습니다. AI 권한은 수집 설정과 별개입니다.

## Phone automation from chat

In an updated Android native private chat, ask “10분마다 새 문자와 앱 알림을 보고 결제 금액과 가맹점만 내 가계부에 등록해 줘.” Enable chat scheduling and grant access to the relevant records. Check the action, destination and automatic execution warning before choosing 예약 저장. A summary request stays read-only. Existing schedules keep their original behavior.

Each scheduled run may choose up to five calls from all tools currently eligible for Gateway scheduling, including newly connected tools. Saving authorizes those calls without further prompts. Explicit denials and accounts requiring interactive consent still apply. Only extracted facts should reach tools. Check 예약 실행 내역 on the originating phone. 지금 실행 only previews the review. Records claimed before the first dispatch are skipped for that schedule, even after a partial failure. Check the target service before repeating an uncertain action. Separate records for the same event can still need application-level deduplication.

## Hardware keyboards and answer selection

In a chat or a thread, press Enter on a hardware keyboard to send and keep typing. Use Shift+Enter for a line break. Drag with the left mouse button to select part of one answer, or long-press a word and drag a handle on a touchscreen. Extend the selection across paragraphs and table cells. Use **복사** or Ctrl+C. Copied table columns use tabs and rows use line breaks. A regular finger swipe or mouse wheel scrolls. Tap a link to open it.


### Skill access to memory

In private general chat, installed skills can use declared memory operations across this key’s ordinary memory folders, including folders excluded from search. This includes file creation, reading, appending, editing and deletion. Previous path restrictions no longer apply. No separate memory approval is required on first use or after edits. Review network-enabled tools before connecting them because they can send documents externally.

### Choice cards in private chat

Select an option, add a comment or enter a comment alone, then press **답변 보내기**. The card closes on acceptance. The assistant receives the full answer. Only your comment appears in your bubble, including after reopening the chat. The original response remains in the model history. Earlier submissions keep their existing display.

### Approving new SDK operations

Review the added operations on a skill edit or restore card. **수정 및 이후 실행 허용** authorizes the edit and future runs of the tools gaining operations after verification and saving. The card does not start a run. Additional operations require a fresh decision. Package installation, account checks and disabled tools keep their existing rules.

### 시각화 카드 열기

시각화 카드를 열기 전에는 검은 테두리의 흰색 표지에 포스터 아이콘과 제목이 표시됩니다. 제목 아래에는 답변 완료 시각이 한국 시간으로 표시됩니다. 완료 시각이 없으면 요청 시각을 사용합니다. 오른쪽 아래 ‘열기’를 누르면 대화 안에서 본문을 볼 수 있습니다. 오른쪽 위 ‘펼치기’로 바로 크게 볼 수도 있습니다. 큰 화면을 닫으면 이전 상태로 돌아갑니다. 열어 둔 상태는 현재 대화방을 나가면 초기화됩니다. 보안 입력, 승인 요청과 실시간 영상은 기존 방식으로 표시합니다.

## Live development cards

Marui Developer opens a live progress card in the original chat. Use 작업 기록 to inspect stages. Select 작업 취소 and confirm to request a stop before publication. Wait for cancellation to be acknowledged. Ask in the original chat to resume. The same card displays the verified PR link after publication.

In General Settings, use 개발 작업 모델 to select separate models and reasoning levels for analysis, local edits, PR implementation and independent review. The registered Mac supplies the supported choices. Changes apply on the next start or resume. 추천값 복원 resets all four. The chat also shows a detailed result.
