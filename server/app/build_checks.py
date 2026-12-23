"""Bounded, permission-preserving definition fixes and value-free per-submission receipts."""
import re

from . import secret_contract
from .sheets_mcp_client import SheetsMcpError

REQUIRED = ("name","description","source","input_schema","output_schema","tests")


def definition_error(path, hint, *, code="invalid_candidate", missing=False):
    exc=SheetsMcpError(code)
    exc.detail={"stage":"definition","path":path,"hint":hint,"executed":False,
                "missing" if missing else "invalid":[path]}
    raise exc


def preflight(args):
    if "gateway.secret" in args.get("mocks",{}) and "gateway.secret" not in args.get("operations",[]):
        definition_error("mocks","Never mock gateway.secret.",code="invalid_tool_tests")
    for key in REQUIRED:
        if key not in args:
            definition_error(key,"Provide this required build field.",missing=True)
    for key in ("input_schema","output_schema"):
        schema=args[key]
        if not isinstance(schema,dict) or schema.get("type")!="object":
            definition_error(key+".type","Use an object schema.",missing=isinstance(schema,dict) and "type" not in schema)
    if not args["description"].strip() or not args["description"].isprintable() or len(args["description"])>1000:
        definition_error("description","Provide a printable description of 1..1000 characters.")
    if not args["tests"]:
        definition_error("tests","Include synthetic input and exact expected output or assertions.",missing=True)
    if not args["source"].strip():
        definition_error("source","Provide executable source.")
    for i,test in enumerate(args["tests"]):
        if "expected" not in test and "assertions" not in test:
            definition_error(f"tests[{i}].expected","Provide the expected result or supported assertions.",missing=True)
    ops=args.get("operations",[])
    if len(set(ops))!=len(ops):
        definition_error("operations","Declare each operation once.")
    if "gateway.secret" in ops:
        return  # make() issues an explicit permission denial.
    mocks=args.get("mocks",{})
    if set(ops)!=set(mocks):
        path="mocks.gateway.network" if "gateway.network" in set(ops)-set(mocks) else "mocks"
        definition_error(path,"Mock exactly the declared operations. Never mock gateway.secret.",
                         code="invalid_tool_tests",missing=bool(set(ops)-set(mocks)))


def correct(args,detail):
    """Apply one unambiguous change. Never add SDKs, change bindings or invent secret fields."""
    path=detail.get("path")
    if path in ("input_schema.type","output_schema.type"):
        schema=args[path.split(".")[0]]
        if "type" not in schema and isinstance(schema.get("properties"),dict):
            schema["type"]="object"
            return True
    if path=="operations" and len(set(args.get("operations",[])))!=len(args.get("operations",[])):
        args["operations"]=list(dict.fromkeys(args["operations"]))
        return True
    if path=="mocks.gateway.network" and "gateway.network" in args.get("operations",[]):
        mock=args.setdefault("mocks",{})
        if "gateway.network" not in mock or mock["gateway.network"] in ({},{"live":True}):
            mock["gateway.network"]={"live":False}
            return True
    if path=="target_field" and "target_field" not in args and args.get("secret_fields"):
        schema=args["input_schema"]
        names=[k for k in schema.get("required",[]) if secret_contract.FIELD.fullmatch(k)
               and schema.get("properties",{}).get(k,{}).get("type")=="string"]
        if len(names)==1:
            args["target_field"]=names[0]
            return True
    if path=="input_schema.required" and detail.get("reason")=="required":
        args["input_schema"].setdefault("required",[]).append(args["target_field"])
        return True
    if path=="input_schema.properties" and detail.get("reason")=="target_type":
        prop=args["input_schema"].get("properties",{}).get(args["target_field"])
        if isinstance(prop,dict) and "type" not in prop:
            prop["type"]="string"
            return True
    match=re.fullmatch(r"secret_fields\[(\d+)\]\.(label|purpose|required)",path or "")
    if match:
        field=args["secret_fields"][int(match[1])]
        key=match[2]
        if key=="required" and field.get(key) in ("true","false"):
            field[key]=field[key]=="true"
            return True
        if (key not in field and field.get("kind")=="password" and field.get("binding")=="attachment"
                and key in ("label","purpose")):
            field[key]="파일 암호" if key=="label" else "첨부 파일 열기"
            return True
    return False


STOPS={"repeated_candidate":"실패한 수정안 반복으로 중단","verified":"검증 통과","exhausted":"자동 수정 한도 도달","disabled":"자동 수정 꺼짐",
       "review":"설정 확인 필요","budget_exhausted":"남은 시간 부족","timeout":"자동 수정 시간 초과",
       "recheck_timeout":"재검증 시간 초과","cancelled":"취소됨","interrupted":"검증 중단",
       "backend_unavailable":"수정 모델 오류","context_unavailable":"실행 정보 부족",
       "empty_response":"수정 응답 없음","invalid_response":"수정 응답 오류",
       "approval":"승인 또는 권한 확인 필요","unsupported":"자동 수정 대상 외"}


async def report(flow, check, result=None, exc=None):
    if "limit" not in check:
        return
    detail=getattr(exc,"detail",None) or {}
    if not isinstance(detail,dict):
        detail={}
    repair=detail.get("repair") or {}
    status=repair.get("status") or check.get("stop","interrupted")
    code=getattr(exc,"code","cancelled" if exc else None)
    if result is not None:
        status="verified"
    elif code=="cancelled":
        status="cancelled"
    elif code in ("tool_not_allowed","tool_approval_denied","package_install_declined","skill_operation_denied"):
        status="approval"
    elif code=="tool_test_failed" and not repair:
        status=("disabled" if not check["limit"] else "exhausted" if check.get("source_allowed") else "unsupported")
    attempts=check["definition"]+check["fixtures"]+check["source"]
    summary=dict(status=status,attempts=attempts,limit=check["limit"],definition=check["definition"],
                 fixtures=check["fixtures"],source=check["source"],changes=check["changes"])
    if result is not None:
        result["development"]=summary
    elif isinstance(exc,SheetsMcpError) and status!="unsupported":
        exc.detail={**detail,"development":summary}
        if detail.get("stage")=="definition" and not repair:
            exc.detail["repair"]={"status":status,"attempts":attempts}
    db,turn=flow.db,flow.turn
    name=check["name"]
    async with db.tx():
        if not await db.one("SELECT 1 FROM turns WHERE turn_id=?",(turn["turn_id"],)):
            return
        row=await db.one("SELECT count(*) n FROM events WHERE turn_id=? AND event_type='tool.development_result'",(turn["turn_id"],))
        number=row["n"]+1
        message=f"‘{name}’ 개발 제출 {number} · 자동 수정 {attempts}/{check['limit']}회 · {STOPS.get(status,'중단')}"
        if code:
            message+=f" ({code})"
        if detail.get("stage")=="definition" and detail.get("path"):
            message+=" · "+detail["path"]
        await db.event(turn,"tool.development_result",name=name,submission=number,error=code,**summary)
        await db.notice(turn,"library_edit:"+message)
        await db.event(turn,"tool.library_notice",message=message)
