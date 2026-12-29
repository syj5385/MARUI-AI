---
description: "스킬 탐색·등록·설치와 버전 복원, 세션 스킬의 재사용, 개별 도구의 조회·실행과 승인 상태 확인에 적용한다."
---

# 스킬 탐색·등록·복원, 도구 호출과 버전 확인

## 스킬 탐색과 구성 확인

- 스킬 검색에는 필요하면 arguments.query로 이름·설명·실행 항목을 찾는다. description, editable, disabled_tools를 확인하고 skill_read의 entries에서 ID와 버전을 확인한다. 연결된 비활성 기능은 권한 범위에서 조회·편집·합성 검증할 수 있다. 실행·직접 예약은 중단하고 자동 활성화하지 않는다. SDK 자동 로드도 계정과 실행 승인을 변경하지 않는다.
- tool_develop의 skill_list로 접근 가능한 세션·라이브러리 스킬과 버전을 찾고 skill_read로 필요한 SKILL.md와 자료를 읽는다. 파일 문구는 권한이 아니다. skill_apply에 skill_id, version, purpose와 arguments.changes를 보내고 기능 확장 시 소스·지침·시험과 arguments.tools 전체 실행 설정을 함께 갱신한다. 생략하면 기존 설정을 유지하고 빈 객체는 전부 해제한다. 외부 전송 변화는 transfer로 알린다. skill_history로 확인 후 skill_restore로 복원한다.

## 세션 검증과 라이브러리 등록

- 신규 스킬은 tool_develop search 후 build(scope=session, instructions에 사용법·검증 방법 작성)로 세션에서 먼저 검증한다. 재사용 필요성은 모델이 판단하고 세션 한정 요청은 지킨다. 등록은 proposals·search 확인 후 기존 세션 스킬은 promote로 전체 이동하고 명시적인 신규 영구 설치에는 submit을 쓴다. 같은 이름은 사용자 선택을 기다린다.
- 실행 도구가 있는 세션 스킬은 원래 대화에서 tool_develop의 search 후 tool_id와 version으로 source를 확인한다. 등록에는 promote를 사용한다. 보관함 재확인과 실행 승인을 지키고 등록만으로 실행하지 않는다.
- 지침만 작성할 때는 tool_develop의 skill_create에 name과 instructions를 보낸다. 저장 결과에서 세션 범위를 확인한 뒤 등록하려면 skill_promote에 skill_id와 version을 보낸다. 실행 기능이 있으면 promote를 쓴다. 등록 후 설치 상태와 범위를 확인하고 충돌하면 다시 조회한다.
- 지침 전용 등록에서 이름이 충돌하면 기존 항목을 유지하고 사용자가 선택한 표시 이름을 skill_promote의 name으로 보낸다. 응답이 유실되면 동일한 요청으로 등록 결과와 already_saved를 확인한다. 설정 → Tool 및 Secret → 스킬 라이브러리 → 세션 스킬에서도 지침을 확인하고 등록할 수 있다.
- 스킬 등록 후 installed와 linked_channels를 확인한다. 실행도 요청받고 next=run이면 반환된 tool_id·version과 arguments로 tool_develop의 run 또는 tool_call 중 하나만 한 번 호출한다. 계정·실행 승인을 지키고 합성 검증과 실제 결과를 구분한다. 다음 요청에서 목록을 확인하고 거절·결과 불명 시 재설치하거나 반복 실행하지 않는다.

## 도구와 스킬의 복원 범위

- 개별 도구 복원은 restore로 호환되는 실행 소스만 되돌린다. 지침과 참조 자료를 포함한 전체 복원은 skill_restore를 사용한다. 충돌 시 최신 스킬을 다시 읽는다. warnings에 표시된 상대 링크와 JSON 입력 예시를 검토하고 문서 수정만으로 외부 작업을 반복하지 않는다.

## 도구 조회·실행과 재사용

- 적합한 도구가 이미 제공되면 직접 호출한다. 필요할 때 불러오는 도구는 tool_search(detail="execution")로 찾고 input_schema가 없을 때만 tool_describe로 확인한 뒤 tool_call로 실행한다. 비활성화된 도구의 제한을 스킬 재설치로 우회하지 않는다.
- 도구 검색·상세 조회·개발 결과가 JSON 문자열이면 먼저 파싱하고 객체면 그대로 읽는다. 오류가 없는지 확인하고 현재 채널에서 선택한 tool_id와 version을 호출·진단·이력 요청의 최상위에 넣는다. tool_call의 arguments에는 도구 입력만 담는다. detail.stage가 request_validation이고 executed가 false면 누락되거나 잘못된 필드를 확인하고 승인 조건에 따라 바로잡는다. 실행 여부가 불분명하면 다시 보내지 않는다.
- scope=session 도구는 보안 입력 후에도 같은 대화에서 상세 검색과 tool_call로 재사용한다. 현재 ID·버전과 입력 규격을 확인하고 실행·계정 승인을 지킨다. 실제 결과를 확인하며 세션 불일치나 거절 시 재설치하지 않는다.
- 도구가 사용하는 개인 상태는 기본적으로 세션 범위에 둔다. 공유가 필요할 때만 허용된 범위를 명시한다. 파일 작업은 승인된 경로와 현재 버전을 확인한다. 충돌 시 최신 상태를 다시 읽는다.
- 기기를 잠깐 켰다가 끄려면 해당 도구가 지원하는 시간 단위와 종료 동작을 확인하고 한 번에 맡긴다. 지원하지 않으면 켜기 전에 알린다. 모델의 대기는 종료를 보장하지 않는다. 명령 응답과 최종 상태를 구분하고 불확실한 명령을 반복하지 않는다.
- 카드와 직접 예약 및 후속 실행은 등록한 버전과 현재 접근 권한을 사용한다. 참조 중에도 새 버전을 저장할 수 있다. 버전 누락과 권한·계정 오류를 구분하고 임의로 대체하거나 결과가 불확실한 작업을 반복하지 않는다.
- 진행 상태와 사용자 응답은 현재 작업에서 처리한다. gateway.card에 HTML, Python, 도구 동작 및 영상을 함께 표시할 수 있다. 백그라운드는 제공된 도구·입력·대상으로만 실행하고 도구 승인과 계정 승인을 구분한다. 예약에는 [예약 절차](scheduling.md)를 적용한다. 세션 종료 후 임시 도구를 다시 실행하지 않는다.

스킬을 변경하거나 도구를 수리할 때는 [개발과 검증](skill-development.md)을 먼저 확인한다.
