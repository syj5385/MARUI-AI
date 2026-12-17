"""Durable, single-consumer SDK authoring. No model output is run inside Gateway."""
import asyncio
import json
import logging
import time

from pydantic import ValidationError

from . import extension_flow as flow, extension_runtime as sdk, instant, tool_capabilities
from .store import encoded
from .tool_controller import canonical, checksum

log=logging.getLogger(__name__)


STOP_REASONS = {
    "transport":"요청한 통신 방식을 SDK에서 지원하지 않습니다. 도구의 직접 통신 가능 여부를 확인하세요.",
    "auth":"SDK는 보관함 계정을 직접 읽을 수 없습니다. 인증은 승인된 도구에서 처리하세요.",
    "package":"SDK에 필요한 승인 패키지가 없습니다. 도구 내장 모듈과 승인 패키지를 확인하세요.",
    "permission":"추가 권한이 필요합니다. 요청 범위와 키별 권한을 확인하세요.",
    "specification":"입출력 규격이 부족합니다. 공통 기능의 입력과 출력을 먼저 정하세요.",
    "tool_scope":"기기별 동작은 기존 도구에서 처리하세요. 공통으로 부족한 기능만 확장할 수 있습니다.",
    "unsupported":"현재 SDK 규격에서 구현할 수 없습니다. 요청 범위와 실행 조건을 검토하세요.",
}


class Stale(Exception):
    pass


async def active(db, row):
    current=await flow.get(db,row["request_id"])
    if not current or current["revision"]!=row["revision"] or not await flow.permitted(db,current):
        raise Stale()
    return current


async def checkpoint(db,row,state,*,running=False,**fields):
    """Count model and test execution only, including the last active interval before a restart."""
    rid=row["request_id"]
    now=time.time()
    await db.run("""UPDATE extension_workflows SET elapsed=elapsed+coalesce(
        (SELECT max(0,?-started) FROM extension_drafts WHERE request_id=?),0) WHERE request_id=?""",(now,rid,rid))
    await db.run("UPDATE extension_drafts SET started=? WHERE request_id=?",(now if running else None,rid))
    return await flow.change(db,row,state,"developer",**fields)


async def recover(db):
    async with db.tx():
        for row in await db.all(flow.JOIN+"WHERE w.state IN ('developing','testing')"):
            # No external operations occur during development. Never silently resubmit a lost model call.
            await checkpoint(db,row,"paused",detail="서버 재시작으로 중단되었습니다. 재개 전에 변경본을 확인하세요.")


async def monitor(db,row,work,timeout):
    task=asyncio.create_task(work)
    try:
        async with asyncio.timeout(timeout):
            while True:
                done,_=await asyncio.wait([task],timeout=.5)
                if done:
                    return task.result()
                async with db.lock:
                    await active(db,row)
    finally:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)


async def generate(service,session,task):
    return await instant.auxiliary(service,session,encoded(task),instructions=sdk.INSTRUCTIONS)


async def develop(service,rid):
    db=service.db
    runtime=db.tool_runtime
    async with db.tx():
        row=await flow.get(db,rid)
        if not row or row["state"]!="queued":
            return
        if not await flow.permitted(db,row) or row["capability"] in tool_capabilities.SDK:
            await flow.change(db,row,"failed","gateway",detail="권한·연결 또는 제공 중인 SDK가 변경되었습니다.")
            return
        session=await db.one("SELECT backend,model,reasoning_effort FROM sessions WHERE session_id=?",(row["session_id"],))
        if session["backend"]!="codex":
            await flow.change(db,row,"failed","gateway",detail="현재 개발 실행기는 Codex 모델을 사용합니다.")
            return
        await db.run("INSERT OR IGNORE INTO extension_drafts(request_id) VALUES(?)",(rid,))
        row=await checkpoint(db,row,"developing",running=True)
    stage="environment"
    try:
        from .sdk_packages import available
        base=await sdk.baseline(runtime,row["owner_id"])
        packages=await available(runtime)
        while True:
            async with db.tx():
                row=await active(db,row)
                draft=await db.one("SELECT * FROM extension_drafts WHERE request_id=?",(rid,))
                error=draft["failure"]
                if error and row["repairs"]>=5:
                    await checkpoint(db,row,"failed",failure_code="repair_limit",detail="자동 수정 5회를 소진했습니다. "+error[:180])
                    return
                if error:
                    await db.run("UPDATE extension_workflows SET repairs=repairs+1 WHERE request_id=?",(rid,))
                row=await checkpoint(db,row,"developing",running=True,
                                     detail="자동 수정 "+str(row["repairs"]+1)+" / 5" if error else "SDK 변경본 작성 중")
            task={"approved_packages":packages,"existing_sdk":dict(tool_capabilities.SDK),
                  "capability":row["capability"],"reason":row["reason"],"tool":row["tool_name"],
                  "previous":json.loads(draft["candidate"]) if draft["candidate"] else None,"failure":error}
            stage="model"
            text=await monitor(db,row,generate(service,session,task),row["budget"]-row["elapsed"])
            stage="validation"
            invalid=None
            try:
                candidate=sdk.parse(text)
                if candidate and not set(candidate.get("wheels",[]))<={v["digest"] for v in packages}:
                    invalid="package_not_approved"
            except ValidationError as exc:
                issue=exc.errors(include_input=False,include_context=False)[0]
                allowed=set(sdk.Adapter.model_fields)|set(sdk.Example.model_fields)
                field=".".join(str(v) if v in allowed or isinstance(v,int) else "extra" for v in issue["loc"])
                invalid=field+" "+issue["type"]
            except (TypeError,ValueError,OverflowError,RecursionError) as exc:
                invalid=str(exc) if str(exc) in ("size","unsafe_contract","private","examples","fixture","unexpected_fixture","reserved_result") else "invalid_json"
            if invalid:
                candidate={"invalid_digest":checksum(text.encode())}
                log.info("SDK candidate validation: %s",invalid)
            async with db.tx():
                row=await active(db,row)
                if candidate is None:
                    reason=json.loads(text)["stop"]
                    code=reason if isinstance(reason,str) and reason in STOP_REASONS else "unsupported"
                    await checkpoint(db,row,"failed",failure_code=code,
                                     detail=STOP_REASONS[code]+" 후보 검증 전에 중단했습니다.")
                    return
                await db.run("UPDATE extension_drafts SET candidate=? WHERE request_id=?",(encoded(candidate),rid))
                row=await checkpoint(db,row,"testing",detail="공유 실행기 대기 중")
            remaining=row["budget"]-row["elapsed"]
            if remaining<=0:
                raise TimeoutError()

            async def waiting():
                async with db.lock:
                    await active(db,row)

            async def started():
                nonlocal row
                async with db.tx():
                    row=await active(db,row)
                    row=await checkpoint(db,row,"testing",running=True,detail="외부 연결 없이 합성 시험 중")

            if not invalid:
                # Watch the current revision, including the transition on controller admission.
                test=asyncio.create_task(sdk.verify(runtime,row["owner_id"],candidate,base,remaining,waiting,started))
                try:
                    while not test.done():
                        await asyncio.wait([test],timeout=.5)
                        await waiting()
                    report=test.result()
                finally:
                    test.cancel()
                    await asyncio.gather(test,return_exceptions=True)
            else:
                report={"check":"invalid_manifest","kind":invalid}
            async with db.tx():
                row=await active(db,row)
                row=await checkpoint(db,row,"testing",detail="독립 검증 결과 확인 중")
                if row["elapsed"]>=row["budget"]:
                    raise TimeoutError()
            if report.get("check")=="passed" and report.get("count")==len(candidate["tests"]):
                break
            failure=encoded({key:str(report[key])[:72] for key in ("check","index","kind") if key in report})
            async with db.tx():
                row=await active(db,row)
                if error==failure and draft["candidate"]==encoded(candidate):
                    await checkpoint(db,row,"failed",failure_code="repeated_failure",detail="같은 변경본에서 동일한 오류가 반복되었습니다. "+report.get("check",""))
                    return
                await db.run("UPDATE extension_drafts SET failure=? WHERE request_id=?",(failure,rid))
                row=await checkpoint(db,row,"developing",running=True,detail="시험 실패 원인 검토 중")
        stage="baseline"
        if await sdk.baseline(runtime,row["owner_id"])!=base:
            raise Stale()
        manifest={"request":rid,"revision":row["revision"],"capability":row["capability"],"candidate":candidate,"base":base,
                  "report":report,"format":1}
        dependencies=[v for v in packages if v["digest"] in candidate.get("wheels",[])]
        if dependencies:
            metadata=(await runtime.api("GET","/packages")).get("items",[])
            catalog={item["digest"]:item for item in metadata}
            manifest["dependencies"]=[catalog[sha] for sha in candidate["wheels"]]
            if any(any(v[k]!=catalog[v["digest"]][k] for k in v) for v in dependencies):
                raise Stale()
        release=checksum(canonical(manifest))
        review={"packages":"\n\n".join(
                    f'{v["name"]} {v["version"]} · {v["bytes"]} bytes\n{v["digest"]}\n출처 {v["source"]}\n사유 {v["reason"]}\n검증 {v["tests"]}'
                    for v in manifest.get("dependencies",[])) or "추가 패키지 없음",
                "changes":candidate["contract"]+"\n\n"+candidate["source"]+"\n\n"+json.dumps(candidate["tests"],ensure_ascii=False,indent=2),
                "environment":"격리 Python · "+base["image"]+"\n호스트 권한 변경 없음\n"+("\n".join(v["name"]+" "+v["version"]+" "+v["digest"] for v in dependencies) or "추가 패키지 없음"),
                "direct":candidate["transport"]=="direct",
                "impact":("도구 전체가 외부·LAN에 직접 연결 · 목적지와 프로토콜 제한 없음 · 개별 전송 확인 없음 · 승인한 도구만 보관함 사용" if candidate["transport"]=="direct"
                          else "외부 통신 없음")+" · SDK "+row["capability"]+"\n서버 공통 등록 · 요청 키에만 실행 허가 · 연결 및 인증 별도",
                "tests":"합성 예제 "+str(report["count"])+"건 통과 · 입력 보존·순서·반복 결과 검사"+(" · 거절·시간 초과·연결 실패 무재전송 검사" if candidate["transport"]!="none" else "")+" · 실기기 미확인",
                "rollback":"추가된 SDK 비활성화 · 기존 실행 이미지 유지"}
        async with db.tx():
            row=await active(db,row)
            await db.run("INSERT INTO extension_releases VALUES(?,?,?)",(release,encoded(manifest),time.time()))
            await checkpoint(db,row,"review",review=review,release=release)
    except Exception as exc:
        async with db.tx():
            current=await flow.get(db,rid)
            if not current or current["revision"]!=row["revision"]:
                return
            if isinstance(exc,TimeoutError):
                await checkpoint(db,current,"paused",detail="개발 또는 검증 시간이 만료되었습니다.")
            else:
                log.warning("Extension development halted: %s", type(exc).__name__)
                if isinstance(exc,Stale):
                    stage="changed"
                reason={"environment":"실행 이미지 또는 패키지 목록 조회에 실패했습니다.",
                        "model":"개발 모델의 응답을 받지 못했습니다.",
                        "validation":"후보 처리 또는 격리 시험 중 오류가 발생했습니다.",
                        "baseline":"검증 후 실행 환경을 다시 확인하지 못했습니다.",
                        "changed":"개발 중 권한, 연결 또는 기준 버전이 변경되었습니다."}[stage]
                await checkpoint(db,current,"failed",failure_code=stage,detail=reason)


async def worker(service):
    db=service.db
    await recover(db)
    while True:
        try:
            async with db.lock:
                row=await db.one("SELECT request_id FROM extension_workflows WHERE state='queued' ORDER BY updated LIMIT 1")
            if row:
                await develop(service,row["request_id"])
                continue
        except Exception as exc:
            log.warning("Extension queue unavailable: %s",type(exc).__name__)
        await asyncio.sleep(2)
