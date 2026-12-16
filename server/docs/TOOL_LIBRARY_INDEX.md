# 마루이 도구 라이브러리와 Gateway 확장 문서

2026-12-16 기준. 새 설계와 변경 기록은 서버 프로젝트의 `server/docs/`에 모은다. 아래의 Gateway 확장 자동화는 설계가 확정된 항목과 운영에 반영된 항목을 구분해서 읽는다.

## 먼저 볼 문서

| 확인할 내용 | 문서 |
|---|---|
| 직접 통신·비밀값 운영 배포 | [사용 방법, 구현과 검증 결과](TOOL_DIRECT_SECRETS_RESULTS.md) |
| 직접 통신·비밀값 보관함 구현 계획 | [코드 대조·개발 순서·기준 시험·배포와 복구](TOOL_DIRECT_SECRETS_IMPLEMENTATION_PLAN.md) |
| HTTPS 중계 제거와 비밀값 전달 | [기기 인증·보관·승인·전환 설계](TOOL_DIRECT_SECRETS_DESIGN.md) |
| 네트워크 전용 Runner와 직접 통신 | [비밀값 전달·중계 제거 확정안 및 기존 운영 기록](TOOL_RUNNER_NETWORK_DESIGN.md) |
| 실행 승인과 요청 제한 | [자동·조건부·수동 승인과 반복 실행](TOOL_EXECUTION_APPROVAL.md) |
| 실행 환경 1~11단계 구현과 시험 | [SDK 실행 환경 결과](TOOL_LIBRARY_SDK_RUNTIME_RESULTS.md) |
| 최신 결정과 후속 13단계 구현·검증 기준 | [도구 실행 환경과 동적 SDK 확장](TOOL_LIBRARY_SDK_RUNTIME_PLAN.md) |
| Gateway 확장 구현과 검증 결과, 적용 경계 | [구현 결과](TOOL_LIBRARY_GATEWAY_EXTENSION_RESULTS.md) |
| 기존 Gateway 확장 정책, 승인, 개발, 배포와 자동 재개 | [Gateway 확장 설계](TOOL_LIBRARY_GATEWAY_EXTENSION_DESIGN.md) |
| 초기 확장 설계의 구현 순서, 단계별 통과 조건과 배포 방법 | [Gateway 확장 구현 계획](TOOL_LIBRARY_GATEWAY_EXTENSION_PLAN.md) |
| 실제 구현·검증·배포 상태와 남은 작업 | [단계별 진행 기록](TOOL_LIBRARY_STAGE_PROGRESS.md) |
| 기존 라이브러리, 스킬, 장기 보관, 최적화와 권한 | [도구 라이브러리 기본 설계](TOOL_LIBRARY_DESIGN.md) |
| 컨테이너, DB 복구, 대화 중 도구 갱신 | [실행 환경 상세 설계](TOOL_LIBRARY_RUNTIME_DESIGN.md) |
| 기존 개발 단계와 검증 기준 | [개발 계획](TOOL_LIBRARY_IMPLEMENTATION_PLAN.md) |
| 기존 단계의 구현과 시험 결과 | [구현·검증 보고서](TOOL_LIBRARY_IMPLEMENTATION_REPORT.md) |
| SDK와 도구 개발 후속 작업 | [SDK 후속 보고서](TOOL_LIBRARY_SDK_REPORT.md) |

## 확장 기능의 확정 사항

- 일반 대화의 원래 카드와 Instant 이동 알림을 사용한다. 개발 착수와 운영 배포를 따로 승인한다. 서버 변경은 페이지 이동 없이 관리자 팝업에서 한 건만 인증한다.
- SDK, 기기 통신·인증 모듈, 시험, 지침을 격리 환경에서 개발한다. 코드와 실행 환경 변경을 함께 검토한다. 마루이의 권한과 승인 정책 자체는 변경하지 않는다.
- 후속 설계에서 전체 5자리 중 1자리는 외부 인터넷·LAN 전용이다. 나머지 4자리 중 개발은 최대 1자리다. 개발 누적 시간은 기본 60분이며 연장할 수 있다. 검증은 한 번에 최대 15분, 자동 수정은 최초 개발 이후 최대 5회다.
- SDK 동적 등록과 모듈·환경 복구를 우선한다. 전체 이미지 자동 교체는 후순위다. 승인 SDK는 서버 공통이며 실행 권한과 연결은 키별로 관리한다. 신규 패키지는 관리자 승인 후 적용한다. 배포 전 진행 중인 작업을 최대 5분 기다리며 작업이 남으면 연기한다. 배포 검증 후 원래 대화의 도구 개발·설치 절차를 재개한다.
- Tapo C211은 마루이가 직접 개발할 첫 검증 사례다. 모의 시험, 실제 장치 연결과 조작 확인을 분리한다. 과거 전용 서비스는 복원하지 않는다.

## 승인 화면과 검증 자료

[관리자 팝업 체험](checks/approval-preview.html) · [모바일](checks/preview-360.png) · [모바일 어두운 테마](checks/preview-390.png) · [데스크톱](checks/preview-1200.png)

미리보기는 인증이나 서버 변경을 수행하지 않는다. [배포·복구 모의 시험](checks/extension_recovery_model.py), [공유 실행기 계산](checks/extension_capacity.py), [자원 한도 시험](checks/test_capacity.py), [기존 관리자 인증](checks/extension_authority_baseline.py), [기존 카드 조회](checks/extension_card_navigation.py), [설치 재개 회귀 시험](checks/extension_resume_baseline.py)은 설계와 구현 중 사용한 검증 자료다. 자원 한도와 설치 재개 시험은 실제 구현을 검사하도록 갱신했다.
