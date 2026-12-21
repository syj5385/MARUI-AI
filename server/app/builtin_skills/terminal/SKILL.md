---
name: terminal
description: 키 전용 Ubuntu에서 프로젝트 파일을 수정·빌드·시험하거나 결과 파일을 첨부한다. 독립된 C 또는 Python 코드 실행도 지원한다.
---

# Terminal

## 실행 환경 선택

- 기존 프로젝트, 여러 파일, 설치된 패키지가 필요하면 연결된 `ubuntu_runner_shell`을 사용한다. 기본 위치는 `/workspace`이고 프로젝트는 `/workspace/projects/프로젝트명`에 둔다. 후속 요청에서는 기존 경로와 변경 사항을 먼저 확인한다.
- 단일 C 또는 Python 소스와 표준 입력만 필요하고 `terminal_run_code`가 제공되면 해당 실행 항목을 사용한다. 관리형 Terminal 서비스에서는 전용 작업 폴더에서 프로그램을 실행한다. 결과 파일은 같은 호출에서 요청한다. 별도의 일회성 도구 컨테이너는 종료 시 내부 변경이 사라진다.

## 작업 절차

1. 현재 키와 채널에서 사용할 수 있는 실행 경로를 확인한다. 일반·Instant의 Ubuntu 셸과 파일 작업은 사용자 요청 범위에서 별도 승인 없이 수행한다. 서비스에서는 해당 서비스의 승인 정책을 따른다.
2. Ubuntu 게스트 내부 권한은 root이며 필요하면 `id -u`로 확인한다. 같은 키의 연결 채널은 디스크와 패키지를 공유하므로 기존 프로젝트 파일을 보존한다. 호스트와 다른 키에는 접근하지 않는다.
3. 변경 후 해당 프로젝트의 빌드나 테스트를 실행한다. 종료 코드와 표준 출력·오류를 확인하고, 생성물을 전달할 때는 `output_files`를 사용한다.

## 호출 예시

`terminal_run_code`의 `language`는 `c` 또는 `python`이다. `source`는 최대 8,000자, `stdin`은 최대 1,000자이고 결과 파일명은 최대 4개다.

```json
{"language":"python","source":"print(int(input()) * 2)","stdin":"21"}
```

위 예시의 예상 출력은 `42`다. 이미 만든 파일을 첨부할 때는 `ubuntu_runner_shell`에 `script`를 생략하고 경로만 보낸다.

```json
{"output_files":["/workspace/projects/demo/report.csv"]}
```

## 결과와 오류

- 셸의 `exit_code` 또는 단일 프로그램의 `run.exit_code`와 실제 출력을 확인한다. `runner_denied`면 승인 거절을 알리고 중단한다. 컴파일 실패와 실행 중 오류를 구분하고 첫 실패 지점부터 수정한다.
- `attached_files`에서 이름을 확인하고 `attachment_errors`와 `preview_errors`가 있으면 누락된 파일이나 표시 오류를 설명한다. 첨부 실패만으로 원래 작업을 다시 실행하지 않는다. 일반·Instant의 output_files는 /workspace 안의 일반 파일을 지정한다. 앞에 점이 없는 180자 이내의 파일명을 쓰고 동명 파일의 최종 번호를 확인한다. 표시할 미리보기 외 다운로드는 6개부터 ZIP으로 전달한다.
- 연결이나 권한이 없으면 필요한 환경과 중단된 단계를 알린다.

독립 코드 실행은 [실행 스크립트](scripts/run_code.py)가 Gateway의 `terminal.run`에 위임한다.
