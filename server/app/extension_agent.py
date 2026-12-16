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
    try:
        base=await sdk.baseline(runtime,row["owner_id"])
        while True:
            async with db.tx():
                row=await active(db,row)
                draft=await db.one("SELECT * FROM extension_drafts WHERE request_id=?",(rid,))
                error=draft["failure"]
                if error and row["repairs"]>=5:
                    await checkpoint(db,row,"failed",detail="자동 수정 5회를 소진했습니다.")
                    return
                if error:
                    await db.run("UPDATE extension_workflows SET repairs=repairs+1 WHERE request_id=?",(rid,))
                row=await checkpoint(db,row,"developing",running=True,
                                     detail="자동 수정 "+str(row["repairs"]+1)+" / 5" if error else "SDK 변경본 작성 중")
            task={"capability":row["capability"],"reason":row["reason"],"tool":row["tool_name"],
                  "previous":json.loads(draft["candidate"]) if draft["candidate"] else None,"failure":error}
            text=await monitor(db,row,generate(service,session,task),row["budget"]-row["elapsed"])
            invalid=None
            try:
                candidate=sdk.parse(text)
            except ValidationError as exc:
                issue=exc.errors(include_input=False,include_context=False)[0]
                allowed=set(sdk.Adapter.model_fields)|set(sdk.Example.model_fields)
                field=".".join(str(v) if v in allowed or isinstance(v,int) else "extra" for v in issue["loc"])
                invalid=field+" "+issue["type"]
            except (TypeError,ValueError,OverflowError,RecursionError) as exc:
                invalid=str(exc) if str(exc) in ("size","unsafe_contract","private","examples","fixture","unexpected_fixture") else "invalid_json"
            if invalid:
                candidate={"invalid_digest":checksum(text.encode())}
                log.info("SDK candidate validation: %s",invalid)
            async with db.tx():
                row=await active(db,row)
                if candidate is None:
                    await checkpoint(db,row,"failed",detail="모델이 현재 규격이나 권한으로는 구현할 수 없다고 판단했습니다.")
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
            if report.get("check")=="passed" and report.get("count")==len(candidate["tests"]):
                break
            failure=encoded({key:str(report[key])[:72] for key in ("check","index","kind") if key in report})
            async with db.tx():
                row=await active(db,row)
                if error==failure and draft["candidate"]==encoded(candidate):
                    await checkpoint(db,row,"failed",detail="같은 변경본에서 동일한 오류가 반복되었습니다. "+report.get("check",""))
                    return
                await db.run("UPDATE extension_drafts SET failure=? WHERE request_id=?",(failure,rid))
                row=await checkpoint(db,row,"developing",running=True,detail="시험 실패 원인 검토 중")
        if await sdk.baseline(runtime,row["owner_id"])!=base:
            raise Stale()
        manifest={"request":rid,"revision":row["revision"],"capability":row["capability"],"candidate":candidate,"base":base,
                  "report":report,"format":1}
        release=checksum(canonical(manifest))
        review={"changes":candidate["contract"]+"\n\n"+candidate["source"]+"\n\n"+json.dumps(candidate["tests"],ensure_ascii=False,indent=2),
                "environment":"격리 Python · "+base["image"]+"\n추가 패키지 및 호스트 권한 변경 없음",
                "impact":("등록된 HTTPS 연결만 허용 · 호출마다 별도 동의" if candidate["transport"]=="registered_https"
                          else "외부 통신 없음")+" · SDK "+row["capability"],
                "tests":"합성 예제 "+str(report["count"])+"건 통과 · 실기기 미확인",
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
                await checkpoint(db,current,"failed",detail="권한, 모델, 실행 환경 또는 기준 버전을 확인하세요.")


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
