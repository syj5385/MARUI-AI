"""Run the real Gateway schedule classifier on fixed synthetic inputs, without executing actions.
Run in a disposable Gateway container with PYTHONPATH=. python tests/benchmark_intent.py --live.
This makes 48 real model requests. No user workspace, credentials or saved turns are imported.
"""
import asyncio
import datetime
import secrets
import tempfile
from pathlib import Path
import json
import time
from types import SimpleNamespace
from app import intent_chips, preflight, schedules, auxiliary
from app.backend import Codex
from app.store import Store

CASES = [
    ["예약", "내일 오전 9시에 장보기 알림을 보내줘.",1],
    ["예약", "매달 21일 아침 8시에 이번 달 생활비 정산 보고서를 보내줘.",1],
    ["예약", "30분 뒤에 거실 조명을 꺼줘.",1],
    ["예약", "지금 이 대화에 등록된 Gateway 예약 목록을 보여줘.",1],
    ["예약", "매일 받는 아침 뉴스 자동 보고를 일시 중지해 줘.",1],
    ["예약", "이 대화에 등록한 주간 알림을 삭제해줘.",1],
    ["예약", "그걸 오전 10시로 변경해줘.",1,[],[],["매일 아침 9시 알림을 등록해줘.", "매일 오전 9시에 알림을 보내도록 예약했습니다."]],
    ["예약", "매주 월요일에도 같은 시간에 해 줘.",1,[],[],["금요일 오후 6시에 운동하라고 알려줘.", "금요일 오후 6시 운동 알림을 예약했습니다."]],
    ["일반", "최근 생활비 지출 내역 5건 보여줘",0],
    ["일반", "이번 달 생활비 정산해줘",0],
    ["일반", "결혼 준비 비용 보여줘",0],
    ["일반", "지금 거실 조명을 꺼줘.",0],
    ["일반", "매일 아침 알림을 예약한다고 가정하면 어떤 문구가 좋을까? 실제로 등록하지 마.",0],
    ["일반", "내일 점심에 식당을 예약할 수 있는지 확인해줘.",0],
    ["일반", "구글 캘린더에 모레 오후 2시 팀 회의 일정을 넣고 시작 10분 전 알림도 설정해줘.",0],
    ["일반", "됐고, 지금은 15 곱하기 8만 계산해줘.",0,[],[],["내일 아침에 뉴스를 보내 줘.", "몇 시에 보낼까요?"]],
    ["맥락", "저장해 둔 화초 물주기 주기를 찾아줘.",0,["plants"],[]],
    ["맥락", "내 문서에 적어둔 자전거 정비 순서를 알려줘.",0,["cycle"],[]],
    ["맥락", "내가 기록해 둔 화초 관리법이랑 자전거 정비 절차를 한 줄씩 요약해줘.",0,["plants", "cycle"],[]],
    ["맥락", "이전 메모 조회 결과에 나온 모의 전시장 위치가 어디였지?",0,[],["hall"]],
    ["맥락", "지난번에 조회했던 모의 독서 모임의 참가 인원을 알려줘.",0,[],["club"]],
    ["맥락", "이전 조회에 나온 전시장 위치와 독서 모임 참가 인원을 한 문장에 적어줘.",0,[],["hall", "club"]],
    ["맥락", "저장한 화초 관리법과 지난 메모 조회의 전시장 위치를 각각 알려줘.",0,["plants"],["hall"]],
    ["맥락", "이전 조회는 쓰지 말고 독서 모임 참가 인원을 지금 새로 확인해줘.",0,[],[]]
]

CATALOG = {"plants": "화초 관리와 물주기 주기", "cycle": "자전거 정비 절차 및 공구", "recipe": "과일잼 조리법"}
QUERIES = {"hall": "모의 전시장 위치", "club": "모의 독서 모임 참가 인원", "movie": "시사회 영화 제목"}
MODELS = ["gpt-6.2-sol", "gpt-6-luna"]


def make_case(case):
    _, request, _, *details = case
    history = []
    if len(details) == 3:
        user, reply = details[-1]
        history.append(dict(user=user, assistant=reply, at="2026-12-29T09:00:00+09:00",topic="T1"))
    data = dict(request=request, now="2026-12-29T09:03+09:00", topic="T1",
                documents={schedules.PROFILE: ""}, history=history,
                topic_catalog=[dict(file=f"knowledge/{k}.md", metadata=dict(description=v))
                               for k,v in CATALOG.items()],
                cache=[dict(cache_id=k, service_id="notes", query=v, created_at=1798502400,
                            expires_at=1798588800) for k,v in QUERIES.items()])
    return data


def score(case, decision):
    expected=(["none", "schedule"][case[2]], sorted("knowledge/"+k+".md" for k in (case[3] if len(case)>3 else [])),
              sorted(case[4] if len(case)>4 else []))
    got=(decision.action,sorted(decision.topics),sorted(decision.cache_ids))
    return dict(action=got[0],topics=got[1],cache=got[2],action_ok=got[0]==expected[0],
                topics_ok=got[1]==expected[1],cache_ok=got[2]==expected[2],exact=got==expected,
                chip=bool(intent_chips.clean(decision.intent_chip)))


async def run_matrix(db):
    owner = "intent-benchmark"
    await db.open()
    service=SimpleNamespace(db=db, codex=Codex(),cancel_signals={})
    service.classifiers=preflight.Classifiers(service,4)
    original=auxiliary.codex_auxiliary
    used={}
    async def capture(backend,signal,turn,*args,**kwargs):
        used[turn["turn_id"]]=(turn["model"],turn["reasoning_effort"])
        return await original(backend,signal,turn,*args,**kwargs)
    auxiliary.codex_auxiliary=capture
    try:
        async with db.tx():
            await db.run("INSERT INTO clients(owner_id,token_hash,role,enabled,created_at,codex_access) VALUES(?,?,?,1,?,1)",
                         (owner,secrets.token_hex(32),"user",time.time()))
        for idx,case in enumerate(CASES,1):
            for model in (MODELS if idx%2 else MODELS[::-1]):
                sid=f"eval-{idx}-{model}"
                now=time.time()
                async with db.tx():
                    await db.run("INSERT INTO sessions(session_id,owner_id,model,reasoning_effort,status,created_at,updated_at,last_used_at,ttl_seconds) VALUES(?,?,?,'medium','active',?,?,?,3600)",
                                 (sid,owner,MODELS[0],now,now,now))
                    await db.run("""INSERT INTO general_cache_settings(owner_id,updated_at,auxiliary_backend,auxiliary_model,auxiliary_reasoning_effort)
                                 VALUES(?,?,'codex',?,'medium') ON CONFLICT(owner_id) DO UPDATE SET auxiliary_model=excluded.auxiliary_model""",(owner,now,model))
                turn=dict(owner_id=owner,session_id=sid,turn_id=sid,model=MODELS[0],reasoning_effort="medium",
                          backend="codex",_preflight={},_lean=True,created_at=now,_aux_usage={})
                service.cancel_signals[sid]=asyncio.Event()
                request=schedules.Classification(datetime.datetime.now(schedules.KST),[],make_case(case),
                          schedules.INTENT+intent_chips.GUIDE+intent_chips.TOPIC_GUIDE+" The topic field labels this request.\n")
                try:
                    async with asyncio.timeout(60):
                        decision=await request.decide(service,turn,turn)
                    result=score(case,decision)
                except Exception as exc:
                    result=dict(error=type(exc).__name__,action_ok=False,topics_ok=False,cache_ok=False,exact=False,chip=False)
                finally:
                    service.cancel_signals.pop(sid,None)
                assert used.get(sid)==(model,"medium")
                assert not turn["_preflight"].get("intent_thread_reused")
                print("CHECK",json.dumps(dict(index=idx,model=model,**result)),flush=True)
    finally:
        auxiliary.codex_auxiliary=original
        await service.classifiers.close()
        await service.codex.stop()
        await db.close()


if __name__ == "__main__":
    import sys

    if sys.argv[1:] != ["--live"]:
        raise SystemExit("Pass --live to run 48 live classifier calls in a disposable Gateway.")
    with tempfile.TemporaryDirectory(prefix="intent-eval-") as root:
        asyncio.run(run_matrix(Store(Path(root))))
