"""Request-scoped UI history. Only public labels, never arguments, outputs or model reasoning."""
from contextvars import ContextVar

# A handler can enqueue a script while other calls on the same turn are in flight.
_current = ContextVar("work_entry", default=None)

LABELS = {
    "mobile_schedule": "스마트폰 분석 예약",
    "sms_list":"문자 조회", "sms_delete":"문자 복사본 삭제", "notification_list":"앱 알림 조회",
    "notification_delete":"알림 복사본 삭제", "mobile_summary":"스마트폰 수집 현황",
    "tool_search": "사용 가능한 도구 검색", "tool_describe": "도구 사용법 확인",
    "tool_call": "도구 호출", "tool_secure_input": "보안 입력 요청",
    "general_fact_lookup": "연결된 자료 조회", "send_notification": "알림 요청",
    "marui_terminal": "터미널 작업", "ubuntu_runner_shell": "우분투 작업",
    "terminal_run_code": "코드 실행", "service_wait_for_confirmation": "추가 확인 요청",
    "calendar_list": "일정 조회", "calendar_create": "일정 등록",
    "calendar_update": "일정 수정", "calendar_delete": "일정 삭제",
    "web_search": "웹 검색", "web_open": "웹 문서 확인",
    "service_skill_read_file": "서비스 참고 파일 확인",
    "service_web_search": "웹 검색", "service_web_open": "웹 문서 확인",
    "general_web_search": "웹 검색", "general_web_open": "웹 문서 확인",
}
OPERATIONS = {
    "schedule_tools": {"list": "예약 조회", "create": "예약 등록", "edit": "예약 수정",
                       "pause": "예약 일시정지", "resume": "예약 재개", "delete": "예약 삭제"},
    "markdown_document": {
        "list": "문서 목록 조회", "read": "문서 읽기", "read_many": "여러 문서 읽기", "search": "문서 검색",
        "outline": "문서 목차 조회", "read_section": "문서 섹션 읽기",
        "history": "문서 이력 조회", "sources": "참고 자료 조회", "source": "출처 확인",
        "delegate": "문서 공유", "apply": "문서 변경", "create": "문서 작성",
        "update": "문서 수정", "delete": "문서 삭제", "restore": "문서 복원", "move": "문서 이동",
    },
    "tool_develop": {
        "search": "도구 검색", "source": "도구 코드 확인", "run": "도구 실행",
        "build": "도구 제작 및 테스트", "repair": "도구 수정", "history": "도구 이력 조회",
        "verify_live": "도구 연동 검증", "requests": "기능 요청 조회", "usage": "사용량 확인",
        "configure": "도구 설정 변경", "archive": "도구 보관", "restore": "도구 복원",
        "import": "도구 가져오기", "export": "도구 내보내기", "optimize": "도구 최적화",
        "diagnose": "도구 진단", "diagnosis": "진단 확인", "proposals": "제안 조회",
        "submit": "제안 제출", "promote": "도구 등록", "skill_list": "스킬 목록 조회",
        "skill_read": "스킬 읽기", "skill_apply": "스킬 수정", "skill_create": "스킬 생성",
        "skill_restore": "스킬 복원", "skill_history": "스킬 이력 조회", "skill_promote": "스킬 등록",
    },
}


def describe(name, args, dispatch=None):
    # Resolve on-demand names from server bindings. Unrecognized model input is never a label.
    if not isinstance(name, str) or not isinstance(args, dict):
        return None
    if dispatch:
        if name in dispatch.session_direct:
            return "세션 도구 호출", dispatch.display_names[name]
        if name not in dispatch.bindings and name not in ("tool_search", "tool_describe", "tool_call"):
            return None
        if name in ("tool_call", "tool_describe"):
            target = next((b for b in dispatch.bindings.values()
                           if b.tid == args.get("tool_id") and b.mode != "disabled"), None)
            if target:
                if name == "tool_describe":
                    return LABELS[name], dispatch.display_names.get(target.spec["name"], target.spec["name"])
                name, args = target.spec["name"], args.get("arguments")
                if not isinstance(args, dict):
                    return None
        if name in dispatch.display_names:
            display = dispatch.display_names[name]
            return LABELS.get(display, "도구 호출"), display
    if name == "report_progress":
        return None  # publish() records only accepted, changed milestones.
    if name == "general_fact_lookup" and args.get("service") == "gateway":
        connector = args.get("connector")
        if connector == "progress":
            return None
        if connector == "attachments":
            return "첨부 파일 확인", name
        if connector == "reply_views":
            return "시각화 카드 확인", name
        if connector == "terminal":
            return "터미널 작업", "marui_terminal"
    op = args.get("action")
    action = OPERATIONS.get(name, {}).get(op) if isinstance(op, str) else None
    return action or LABELS.get(name, "도구 호출"), name


async def destination(db, turn):
    # Caller holds the transaction. Derive the parent from the authenticated task, never tool input.
    return await db.one("""
        SELECT COALESCE(p.batch_turn_id,src.turn_id) AS root, m.task_id,
               COALESCE(p.display_name,profile.display_name,m.service_id,'') AS label
        FROM turns t JOIN sessions s USING(session_id) JOIN clients c USING(owner_id)
        LEFT JOIN service_tasks m ON m.task_id=t.service_task_id AND m.owner_id=s.owner_id
            AND m.service_session_id=s.session_id AND m.status='running'
        LEFT JOIN managed_service_profiles profile ON profile.registration_id=m.registration_id
        JOIN turns src ON src.turn_id=COALESCE(m.source_turn_id,t.turn_id)
        LEFT JOIN service_batch_parts p ON p.part_turn_id=src.turn_id
        JOIN turns root ON root.turn_id=COALESCE(p.batch_turn_id,src.turn_id) AND root.session_id=src.session_id
        JOIN sessions dest ON dest.session_id=src.session_id AND dest.owner_id=s.owner_id
        WHERE t.turn_id=? AND t.session_id=? AND s.owner_id=? AND c.enabled=1
          AND t.status='running' AND t.cancel_requested=0 AND root.cancel_requested=0
          AND (t.service_task_id IS NULL OR m.source_session_id=src.session_id)
    """, (turn["turn_id"], turn["session_id"], turn["owner_id"]))


async def append(db, dest, tid, action, tool="", status=""):
    async with db.db.execute("""INSERT INTO work_history(root_id,turn_id,source,action,tool,status)
            VALUES(?,?,?,?,?,?)""", (dest["root"], tid, dest["label"], action, tool, status)) as cursor:
        return cursor.lastrowid


async def milestone(db, turn, label):
    async with db.tx():
        if dest := await destination(db, turn):
            await append(db, dest, turn["turn_id"], label)


async def track(db, turn, description, call):
    if not description or turn.get("automation_kind"):
        return await call()
    async with db.tx():
        dest = await destination(db, turn)
        key = await append(db, dest, turn["turn_id"], *description, status="running") if dest else None
    if not key:
        return await call()
    token = _current.set(key)
    state = "interrupted"
    try:
        result = await call()
        state = "returned" if result[0] else "failed"
        return result
    finally:
        _current.reset(token)
        async with db.tx():
            await db.run("""UPDATE work_history SET status=?,revision=revision+1
                            WHERE id=? AND job_id IS NULL""", (state, key))


async def bind_job(db, job):
    # Use the name verified at submission even for a newly created or session-only script.
    key = _current.get()
    if key and job["turn_id"]:
        await db.run("""UPDATE work_history SET job_id=?,tool=?,status='accepted',
                        action=CASE WHEN action IN ('도구 호출','세션 도구 호출') THEN '도구 실행' ELSE action END,
                        revision=revision+1 WHERE id=? AND turn_id=? AND job_id IS NULL""",
                     (job["job_id"], job["name"], key, job["turn_id"]))


async def finish_job(db, job_id, status):
    await db.run("UPDATE work_history SET status=?,revision=revision+1 WHERE job_id=?", (status, job_id))


STATES = {"running": "진행 중", "returned": "호출 완료", "accepted": "접수",
          "completed": "실행 완료", "cancelled": "취소", "timed_out": "시간 초과",
          "failed": "실패", "interrupted": "중단", "": ""}


async def snapshot(db, root, previous=0):
    if previous:
        # Polling does not need to deserialize the full history again between changes.
        counter = await db.one("SELECT SUM(revision) AS n FROM work_history WHERE root_id=?", (root,))
        if (counter["n"] or 0) <= previous:
            return None
    rows = await db.all("""SELECT h.source,h.tool,h.action,h.status,h.revision,t.status AS turn_status
        FROM work_history h JOIN turns t ON t.turn_id=h.turn_id
        WHERE h.root_id=? ORDER BY h.id""", (root,))
    revision = sum(row["revision"] for row in rows)
    if revision <= previous:
        return None
    items = []
    for row in rows:
        status = row["status"]
        if status == "running" and row["turn_status"] != "running":
            status = "interrupted"
        label = " · ".join(filter(None, (row["source"], row["action"], row["tool"])))
        items.append({"label": label, "status": STATES.get(status, "결과 미확인")})
    return {"revision": revision, "items": items}
