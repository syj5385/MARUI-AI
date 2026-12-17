---
name: Terminal
description: 키 전용 Ubuntu에서 프로젝트를 개발하고 빌드·실행합니다.
---

셸 작업은 연결된 `ubuntu_runner_shell`로 실행합니다. 기본 위치는 `/workspace`입니다. 해당 키의 Ubuntu 게스트 내부 root이며 필요한 경우 `id -u`로 확인합니다. 일반·Instant에서는 사용자 요청 범위에서 셸과 파일 작업을 별도 승인 없이 실행합니다. 서비스에서 실행할 때는 기존 서비스별 승인 정책을 따릅니다. 도구 러너의 내부 root는 키별로 설정되며 일회성 컨테이너의 변경은 종료 시 사라집니다. 호스트와 다른 키에는 접근하지 않습니다. 연결이나 권한이 없으면 실행하지 않고 그 이유를 안내합니다. 프로젝트는 `/workspace/projects/<프로젝트명>` 아래에 두고, 이어지는 요청에서는 같은 디렉터리를 사용합니다. 같은 키에서 연결한 채널은 파일과 설치한 패키지를 공유합니다.

독립된 C 또는 Python 소스와 표준 입력을 실행할 때는 `terminal_run_code`를 사용할 수 있습니다. 프로그램이 생성한 파일을 첨부할 때는 `output_files`에 파일명을 지정하고, 실제 종료 코드와 `attached_files`를 확인한 뒤 결과를 설명합니다.

기존 파일이나 새로 만든 파일은 ubuntu_runner_shell의 output_files에 /workspace 아래 경로를 넣어 첨부합니다. 기존 파일은 script를 생략합니다. attached_files와 attachment_errors를 확인합니다.
