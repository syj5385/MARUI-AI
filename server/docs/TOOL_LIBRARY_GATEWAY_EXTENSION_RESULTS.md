# Gateway 확장 자동화 구현과 검증

> 후속 실행 환경의 현재 동작과 배포 확인은 [SDK 실행 환경 1~11단계 보고서](TOOL_LIBRARY_SDK_RUNTIME_RESULTS.md)를 참조한다.

2026-12-16 KST · [설계](TOOL_LIBRARY_GATEWAY_EXTENSION_DESIGN.md) · [개발 계획](TOOL_LIBRARY_GATEWAY_EXTENSION_PLAN.md) · [진행 기록](TOOL_LIBRARY_STAGE_PROGRESS.md)

## 현재 동작

| 단계 | 구현 | 검증한 내용 |
|---|---|---|
| 1. 요청과 설치 연결 | [설치 기록](../app/tool_extensions.py), [단건 인증](../app/web_login.py), [DB](../app/store.py) | 요청자·원본·세션·채널·후보 지문을 확인한다. 같은 설치의 결과를 재사용하고 변경된 후보를 거절한다. 자동 등록 설정과 관계없이 설치 승인을 요청한다. |
| 2. 카드 | [결정 처리](../app/extension_flow.py), [웹](../app/chat_web/app.js), [알림](../app/chat_web/schedules.js) | 일반 대화와 서비스에서 시작한 요청은 원 대화 카드와 Instant 이동 알림으로 구분한다. Instant에서 시작하면 원 카드 한 장만 쓴다. 관리자 비밀번호는 호스트의 전용 창에서 검증하고 로그인 세션을 발급하지 않는다. |
| 3. 개발 | [개발 에이전트](../app/extension_agent.py), [SDK 검증](../app/extension_runtime.py), [실행기](../app/tool_controller.py) | Codex가 공개 기능 설명과 합성 예제로 SDK 모듈과 계약을 작성한다. 실제 Python 실행은 일회성 컨테이너 안에서만 수행한다. CPU 1개와 메모리 1GiB를 사용한다. 일반 실행과 합쳐 최대 5개, 그중 개발은 최대 1개다. |
| 4. 등록과 복구 | [배포·재개](../app/extension_deploy.py), [실행기 등록부](../app/extension_registry.py), [도구 실행](../app/runner_skill_worker.py) | 승인 전 검증한 산출물과 기준 소스·이미지를 다시 대조한다. 별도 실행기가 SDK를 등록하고 재검증한다. 실패하면 추가 모듈을 해제한다. 성공하면 원래 세션에 재개 작업 한 건을 넣는다. |
| 5. 종단 간 시험 | [실제 모델 연결 시험](../tests/extension_model_docker.py) | 마루이가 합성 사례에서 SDK와 도구 코드를 작성했다. 합성 승인·실제 Docker·임시 DB에서 등록, 설치와 네 가지 모의 동작을 확인했다. |

## 사용 방법과 권한

1. 원래 대화에서 필요한 도구를 요청한다. 모델은 tool_develop의 search, requests와 proposals를 먼저 확인한다. 지원하지 않는 기능은 request_capability에 이름과 동작, 비식별 사유만 전달한다.
2. 카드에서 개발을 승인하거나 거절한다. 이미 접수돼 카드가 없는 옛 요청은 같은 세션에서 같은 도구명과 기능으로 다시 요청할 때 기존 ID에 연결한다. 서버 업그레이드만으로 승인하거나 실행하지 않는다.
3. 개발의 기본 시간은 누적 60분이다. 대기열·승인 대기는 제외한다. 한 번의 검증은 최대 15분이고 자동 수정은 최대 5회다. 시간이 부족하면 카드에서 1시간 연장한다. 실패·복구 뒤 재개발은 사용자가 같은 카드에서 다시 승인한다.
4. 변경본을 검토하고 관리자 팝업에서 배포를 승인하거나 반려한다. 개발 승인과 별개다. 재인증은 해당 변경 한 건에만 적용된다. 운영 작업이 남아 있으면 5분 후 연기로 표시하고 작업 종료를 기다린다. 기존 업무를 강제 종료하지 않는다.
5. 원래 카드에서 등록할 도구의 코드와 연결 채널을 검토한다. 설치 승인은 기존 90초 제한을 따른다. 거절이나 중단 이후에는 설치 기록을 조회한다. 실제 기기 사용은 설치와 분리한다. 인증은 등록된 보안 연결과 전용 입력만 쓴다. 대화에 비밀번호를 넣지 않는다.

## 적용 경계

- 첫 배포는 운영자가 Gateway와 Runner Controller를 함께 갱신한다. 그 이후 자동화하는 변경 단위는 추가형 SDK 모듈이다. 검증된 모듈을 독립된 Controller 등록부에 넣고 해당 모듈이 필요한 일회성 도구 실행에 포함한다. 모델 코드가 Gateway 프로세스, Docker 소켓, 운영 DB와 비밀값에 직접 접근하지 않는다.
- 실행기는 네트워크 없는 계산과 기존에 등록한 HTTPS 연결의 요청 구성·응답 해석을 지원한다. HTTPS는 gateway.http 선언과 별도 사용자 승인을 요구한다. 임의 패키지 설치, Docker 권한이나 보안 정책 변경, 새 네트워크 경로와 새로운 비밀값 교환 방식, Gateway 기본 이미지 전체 자동 교체는 지원하지 않는다. 이런 의존성이 있으면 중단 사유를 확인하고 별도 구현·검토한다.
- 복구 단위는 추가한 모듈이다. 확인할 수 없는 배포는 unknown으로 남기고 뒤따르는 배포를 차단한다. 대화 삭제 후에도 최소 배포 기록이 남는다. 기본 이미지를 교체하는 운영 배포와 모듈 등록의 복구 범위를 구분한다.
- 실제 모델 시험의 첫 프롬프트는 마루이의 보조 모델 연결로 처리하고 구조화된 제안을 실제 개발 API로 전달했다. 휴대전화에서 사용자가 대화를 시작한 시험은 아니다. 승인과 비밀번호는 임시 시험용이다. 장치 계정, LAN 연결, 실제 사진이나 실시간 영상은 사용하지 않았다. TapoCam 서비스나 카메라 전용 구현을 서버에 추가하지 않았다.

## 시험 근거

| 경로 | 결과 |
|---|---|
| [설치·인증·카드](../tests/test_extension_workflow.py), [자동 수정](../tests/test_extension_agent.py), [배포·복구](../tests/test_extension_deploy.py) 및 기존 권한·탐색·재개 | 최종 부분 묶음 65건 통과. 채널, 거절, 권한 회수, 중복 요청, 잘못된 후보 구분, 복구 불명과 재시작을 포함한다. |
| [실행기 혼합 부하](../tests/extension_docker.py) | 실제 Docker에서 개발 1개와 일반 4개를 확인했다. 6번째 작업과 두 번째 개발을 차단했고 금지된 import와 오답을 검출했다. |
| [독립 서버 통합](../tests/extension_release_docker.py) | 임시 운영 대상에서 모의 모델과 실제 Docker로 배포, 도구 설치, 실행과 복구를 확인했다. |
| [웹 카드](checks/extension_card.cjs) | 실제 렌더러와 모의 인증으로 Chromium 360×740, 740×360, 1200×800에서 승인·반려·닫기와 테마, 스크롤을 검증했다. |
| [MaruiAndroid WebView](checks/extension_webview.cjs) | 연결된 앱의 가이드 화면에서 격리된 비표시 카드 폭 317px, 가로 넘침 0px, 버튼 3개였다. 실제 관리자 로그인이나 기기 화면 전환은 하지 않았다. |
| [Tapo C211 합성 시험](../tests/extension_model_docker.py) | 최초 형식 오류와 설치 후보 거절 후 수정했다. 세 번째 실행에서 79.79초에 통과했다. 시험 산출물 SHA-256은 e944f98facdfe959e1d5833158f4ded216c4d6359b36f2218c0de7b15fbf65c5다. 운영 SDK로 등록하지 않았다. |

| C211 요청 | 모델이 작성한 도구의 합성 결과 | 실제 기기 |
|---|---|---|
| 상태 조회 | status 예상값 일치 | 미확인 |
| 방향 제어 | move, right 예상값 일치 | 미조작 |
| 사진 캡처 | capture 예상값 일치 | 미촬영 |
| 실시간 영상 | live 모의 응답 일치 | 미재생 |

구현 중 여러 차례 실행한 시험 묶음에는 중복이 있다. 단순 합산하지 않는다. 최종 운영 버전과 회귀 시험 결과는 [진행 기록](TOOL_LIBRARY_STAGE_PROGRESS.md)에서 확인한다.

## 운영 확인

2026-12-16 10:34 KST에 확장 관리 기능을 Gateway와 Runner Controller에 배포했다. 최종 일괄 회귀 시험 489건 통과, 경고 65,024건, 운영 경로 및 컨테이너별 변경 파일 26개 일치. 최초 전체 시험의 실패 원인, 백업, 이미지 해시 및 확인 절차는 [배포 기록](TOOL_LIBRARY_STAGE_PROGRESS.md)에 남겼다. 운영에서 신규 모듈을 실제 승인하지 않았으며, 기존 대기 요청 한 건도 그대로 보존했다.

### 시험 재현

서버 프로젝트 루트에서 실행한다. 일반 시험의 모의 소켓을 만들 수 있는 임시 디렉터리가 필요하다.

```sh
PYTHONPATH=.:tests .venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=short --disable-warnings tests docs/checks/test_capacity.py docs/checks/extension_{authority_baseline,card_navigation,resume_baseline,recovery_model}.py
```

별도의 Docker 시험은 tests/extension_docker.py 직접 실행 및 tests/extension_release_docker.py의 pytest 실행으로 분리한다. tests/extension_model_docker.py는 실제 마루이의 Codex 모델 사용량을 소모하므로 일반 회귀 시험 수집에서 제외했다. 합성 모델 시험은 임시 DB와 별도 컨테이너 이름을 사용한다.
