"""Read-only descriptions for settings. Execution policies stay in the runtime."""
from . import execution_approval, tool_capabilities as caps

# Each entry describes the actual operation, not the tool that calls it.
DETAILS = {
    "gateway.ai.infer": ("입력한 텍스트를 AI가 분석하고 텍스트로 답합니다.",
                         "일반 대화는 실행당 5회, 회당 최대 300초입니다. 비밀값을 보낼 수 없습니다."),
    "gateway.attachment": ("도구가 만든 파일을 대화에 첨부할 수 있도록 검사합니다.",
                           "파일명, 내용, 인코딩과 용도를 검사합니다. 비밀값을 포함하지 마세요."),
    "gateway.card": ("입력과 실행 버튼이 있는 시각화 카드를 첨부합니다. 일반의 기본 답변은 대화 안에 표시되고, 전체 화면은 시각화 카드별로 열립니다. 카드의 글자 크기는 설정 → 화면 → 채팅창에서 조절합니다. 카드 본문은 상대 단위를 사용하세요.",
                     "연결된 도구와 버전, 현재 채널의 사용 권한을 확인합니다. 비밀번호는 자물쇠와 ‘보안 입력’ 제목이 있는 전용 카드로만 받습니다."),
    "gateway.confirm": ("도구가 작업 중 사용자에게 질문하고 답을 기다립니다.",
                        "일반 대화는 최대 1,000자, 90초 후 미승인으로 처리합니다. 비밀값을 요청할 수 없습니다."),
    "gateway.network": ("도구에서 LAN과 인터넷에 직접 연결합니다.",
                        "프로토콜과 목적지 제한이 없습니다. 계정 사용에는 대상별 승인이 별도로 적용됩니다. 모의 검증에서는 연결하지 않습니다."),
    "gateway.preview": ("실시간 뷰어에 JPEG 프레임을 전송합니다.",
                        "일반의 현재 요청에서 초당 최대 60장을 표시합니다. 프레임을 저장하거나 모델에 전달하지 않습니다."),
    "gateway.progress": ("현재 작업과 다음 단계, 실측 건수를 최종 결과 카드 밖에 표시합니다.",
                         "current는 1~100자, next는 선택입니다. completed와 total은 함께 보내며 추정치나 비밀값을 넣지 마세요. 실행 권한이나 최종 결과는 바뀌지 않습니다."),
    "gateway.runtime": ("실행 환경의 자원 한도와 선언한 SDK를 조회합니다.",
                        "인자 없이 호출합니다. memory_mib는 작업 시작 시 적용된 메모리 한도입니다. 키 관리에서 다음 작업의 한도를 1~3 GiB로 설정할 수 있습니다. 현재 도구에 선언된 작업만 반환하며 권한을 변경하지 않습니다."),
    "gateway.file.input": ("현재 요청에 첨부된 파일을 이름으로 가져옵니다.",
                           "동명 파일은 현재 첨부 순서의 index(0부터)를 함께 지정합니다. 보안 입력은 지정된 단일 파일만 허용합니다. 큰 텍스트·코드, 문서와 압축 파일은 미리보기, 오디오는 파일 정보만 제공됩니다. 암호화된 엑셀은 파일 정보만 반환합니다. 보안 입력 직후 연결한 도구는 원래 요청의 첨부를 사용합니다. 나중에 같은 대화에서 다시 시도할 때는 해당 보안 카드의 파일 한 개를 지정하고 실행마다 승인을 받습니다. 일반 대화에서 파일로 첨부한 원본은 확장자와 무관하게 읽습니다. 사진·동영상 미리보기는 원본이 아닙니다. 도구 권한과 승인 조건을 지키고 읽기 실패 시 미확인 범위를 알립니다. 파일 이름과 바이트 offset=0을 지정하면 원본 조각(content, Base64)을 반환합니다. 각 조각을 디코딩하고 next_offset이 null일 때까지 이어 읽습니다. binding=attachment 임시 비밀값을 사용하는 도구는 지정한 파일 하나만 읽습니다. 비밀번호는 보안 입력으로만 받습니다. 로컬 첨부 암호 도구는 gateway.network 없이 실행하며 외부·LAN 통신을 차단합니다."),
    "gateway.file.list": ("폴더의 파일과 경로, 확인용 토큰을 조회합니다.",
                          "한 번에 최대 25개를 반환합니다. 다음 목록은 offset으로 조회합니다."),
    "gateway.file.info": ("파일이나 폴더의 상세 정보를 조회합니다.", "경로와 최신 토큰이 일치해야 합니다."),
    "gateway.file.read": ("파일을 읽어 Base64로 반환합니다.", "경로와 최신 토큰이 일치해야 합니다."),
    "gateway.file.write": ("텍스트 파일을 만들거나 내용을 바꿉니다.", "기존 파일을 덮어쓰려면 해당 파일의 최신 토큰이 필요합니다."),
    "gateway.file.copy": ("파일을 다른 경로에 복사합니다.", "원본의 최신 토큰이 필요합니다. 대상 파일을 덮어쓰지 않습니다."),
    "gateway.file.move": ("파일을 다른 경로로 옮깁니다.", "최신 토큰과 원본 상태를 확인합니다. 대상 파일을 덮어쓰지 않습니다."),
    "gateway.file.delete": ("파일을 휴지통으로 옮깁니다.", "최신 토큰과 원본 상태를 확인합니다. 파일을 영구 삭제하지 않습니다."),
    "gateway.file.attach": ("작업공간의 파일을 현재 응답에 첨부합니다.", "경로와 최신 토큰이 필요합니다. 파일명은 180자까지이며 숨김 이름과 카드 정의는 제외합니다. 동명 다운로드는 번호를 붙이고 최종 다운로드가 6개 이상이면 ZIP으로 묶습니다."),
    "gateway.memory.mkdir": ("기억문서 폴더 만들기", "허용된 경로에 빈 폴더와 상위 폴더를 만듭니다."),
    "gateway.memory.delete": ("기억문서 삭제", "수정과 별개로 대화에서 삭제를 승인해야 하며 최신 버전이 필요합니다. 파일 하나만 삭제하고 변경 이력을 남깁니다."),
    "gateway.memory.list": ("기억문서 목록 조회", "허용된 파일과 빈 폴더를 포함해 최대 100개씩 표시합니다."),
    "gateway.memory.read": ("기억문서 읽기", "한 번에 최대 4,096자를 읽습니다."),
    "gateway.memory.append": ("기억문서 끝에 추가", "기존 원문 뒤에 입력한 내용을 붙입니다."),
    "gateway.memory.create": ("기억문서 생성", "기존 파일을 덮어쓰지 않습니다. knowledge/ 문서는 설명 머리말이 필요합니다."),
    "gateway.memory.update": ("기억문서 수정", "수정 항상 승인을 설정하지 않으면 대화에서 묻습니다. 읽은 버전과 현재 버전이 같아야 저장합니다."),
    "gateway.state.get": ("저장된 JSON 값과 버전을 읽습니다.", "버전을 생략하면 최신 값을 읽습니다. 삭제된 버전은 값이 비어 있습니다."),
    "gateway.state.put": ("JSON 객체를 저장하고 새 버전 번호를 받습니다.", "처음에는 버전 0을 지정합니다. 수정 시 현재 버전이 다르면 저장하지 않습니다."),
    "gateway.state.delete": ("저장한 값을 삭제하고 이력을 남깁니다.", "현재 버전이 일치해야 합니다. 삭제 기록도 새 버전으로 계산합니다."),
    "gateway.state.list": ("저장한 항목의 이름과 최신 버전을 조회합니다.", "삭제된 항목을 제외하고 한 번에 최대 50개를 반환합니다."),
    "gateway.state.search": ("이름에 검색어가 포함된 항목을 찾습니다.", "검색어는 최대 120자이며 한 번에 최대 50개를 반환합니다."),
    "gateway.state.history": ("항목의 변경 이력을 조회합니다.", "삭제 기록을 포함해 최신 버전 6개까지 조회합니다."),
    "gateway.sqlite.list": ("공유 데이터베이스의 이름을 조회합니다.", "인자 없이 호출합니다. 다른 키의 데이터베이스는 표시하지 않습니다."),
    "gateway.sqlite.create": ("이름을 지정해 SQLite 데이터베이스를 만듭니다.", "이름은 최대 96자입니다. 같은 이름이 있으면 기존 데이터를 유지합니다."),
    "gateway.sqlite.execute": ("데이터베이스에서 SQL 문 하나를 실행합니다.", "결과는 최대 1,000행입니다. 외부 DB 연결과 확장 모듈 로드는 차단합니다."),
    "gateway.sqlite.batch": ("여러 SQL 문을 하나의 트랜잭션으로 실행합니다.", "한 문장이라도 실패하면 전체 변경을 취소합니다. 결과는 문장당 최대 1,000행입니다."),
    "gateway.sqlite.delete": ("공유 데이터베이스를 영구 삭제합니다.", "name과 confirm_name이 일치해야 합니다. 같은 키로 이 DB를 사용하는 모든 도구에 영향을 줍니다."),
}


def items(checks):
    for name, contract in sorted(caps.SDK.items()):
        description, policy = DETAILS.get(name, (contract, "호출 규격과 채널별 실행 정책을 따릅니다."))
        channels = []
        if name in caps.GENERAL:
            channels.append("일반 대화")
        scope = None
        if name in caps.MEMORY:
            scope = "개인 일반 대화에서 신뢰한 스킬은 일반 기억 폴더의 목록·읽기·생성·추가를 사용할 수 있습니다. 그 외에는 경로별 권한을 적용합니다. 스킬 변경 시 승인이 초기화됩니다."
        elif name in caps.STATE:
            scope = "기본은 현재 세션입니다. 도구 단위로 세션 간 공유하거나 일반 대화에서 같은 키의 도구끼리 공유할 수 있습니다. 비밀값은 저장하지 마세요."
        elif name in caps.SQLITE:
            scope = "같은 Gateway 키의 일반 도구가 공유합니다."
        elif name in caps.FILES and name not in {"gateway.file.input", "gateway.card"}:
            scope = "현재 채널에 연결된 Task Runner의 /workspace"
        yield dict(name=name, kind="builtin", contract=contract, description=description,
                   policy=policy, channels=channels, scope=scope,
                   first_use=execution_approval.matches([name], checks) if checks is not None else None)
