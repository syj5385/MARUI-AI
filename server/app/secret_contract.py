"""Public, value-free credential manifest shared by import, development and runtime."""
import re
from .sheets_mcp_client import SheetsMcpError

KINDS = ("username", "password", "api_key", "access_token", "ssh_key", "certificate", "custom")
FIELD = re.compile(r"[a-z][a-z0-9_]{0,47}")
GUIDE = """For credentials declare secret_fields (1..12 objects: id, label, kind, purpose,
optional required default true and binding). Default binding=tool is a persistent vault field for accounts.
General/Instant only: binding=attachment for a single upload (declare gateway.file.input), binding=session
for a named non-file target in this session. One temporary binding kind per tool, optionally mixed with
tool fields configured separately in settings. Temporary fields require interactive consent every run.
Use a nonsecret alias as target_field (required string property in input_schema for the stable
device/account alias). Never put credentials in arguments, source, tests or mocks. Declare gateway.network
and mocks={"gateway.network":{"live":false}}. Use operation("gateway.secret", field="password")["value"]
only inside run(job, operation). It is local, never declare it in operations. Test offline with live=false.
Each tests[i] must have input and expected objects matching input_schema and output_schema; no wrappers.
Never print credentials or return them in results or attachments. No login probe on save."""
CONTRACT = {"kinds": KINDS, "target_field": "device", "secret_fields": [
    {"id":"username","kind":"username","label":"사용자 이름","purpose":"기기 로그인"},
    {"id":"password","kind":"password","label":"비밀번호","purpose":"기기 로그인"}],
    "operations":["gateway.network"],"mocks":{"gateway.network":{"live":False}},
    "input_schema":{"type":"object","required":["device"],"properties":{"device":{"type":"string"}},"additionalProperties":False},
    "output_schema":{"type":"object","required":["ok"],"properties":{"ok":{"type":"boolean"}}},
    "tests":[{"input":{"device":"fixture"},"expected":{"ok":True}}]}


def binding(entry):
    return next((f["binding"] for f in entry.get("secret_fields",[]) if f.get("binding","tool")!="tool"),None)


def validate(entry):
    if "secret_fields" not in entry and "target_field" not in entry:
        return
    def check(ok):
        if not ok:
            raise SheetsMcpError("invalid_secret_contract")
    fields, target = entry.get("secret_fields"), entry.get("target_field")
    schema = entry.get("input_schema", {})
    check(isinstance(fields,list) and 1 <= len(fields) <= 12 and isinstance(target,str)
          and FIELD.fullmatch(target) and target in schema.get("required",[])
          and schema.get("properties",{}).get(target,{}).get("type")=="string")
    ops=entry.get("operations",[])
    check("gateway.network" in ops and "gateway.secret" not in ops
          and isinstance(entry.get("mocks"),dict) and set(entry["mocks"])==set(ops)
          and entry["mocks"].get("gateway.network")=={"live":False}
          and entry.get("tests"))
    seen=set()
    for f in fields:
        check(isinstance(f,dict) and not set(f)-{"id","kind","label","purpose","required","binding"}
              and f.get("binding","tool") in ("tool","session","attachment")
              and f.get("kind") in KINDS and isinstance(f.get("required",True),bool)
              and isinstance(f.get("id"),str) and FIELD.fullmatch(f["id"])
              and f["id"] not in seen and f["id"] not in schema.get("properties",{})
              and all(isinstance(f.get(k),str) and f[k].strip() and f[k].isprintable()
                      and len(f[k])<=n for k,n in (("label",64),("purpose",180))))
        seen.add(f["id"])
    kinds={f.get("binding","tool") for f in fields}-{"tool"}
    check(len(kinds)<=1)
    if kinds:
        check(("gateway.file.input" in ops)==("attachment" in kinds))


def mismatch(value, schema, path):
    from .tool_schema import matches
    if isinstance(value,dict):
        for k in schema.get("required",[]):
            if k not in value:
                return {"path":path+"."+k,"expected":"required"}
        for k,v in value.items():
            child=schema.get("properties",{}).get(k,schema.get("additionalProperties",True))
            if child is False:
                return {"path":path,"expected":"declared properties only"}
            if isinstance(child,dict) and not matches(v,child):
                return mismatch(v,child,path+"."+k if k in schema.get("properties",{}) else path+".*")
    if isinstance(value,list):
        for i,v in enumerate(value):
            child=schema.get("items",{})
            if not matches(v,child):
                return mismatch(v,child,f"{path}[{i}]")
    return {"path":path,"expected":schema.get("type","schema constraints")}

