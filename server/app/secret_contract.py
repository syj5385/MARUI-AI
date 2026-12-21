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
device/account alias). Never put credentials in arguments, source, tests or mocks. For local attachment passwords use only gateway.file.input
(with a synthetic file mock), optional gateway.runtime, gateway.progress or gateway.attachment.
All fields must be password with binding=attachment. No sockets, gateway.network or live switch.
For network work declare gateway.network and its offline mock {"live":false}. Use operation("gateway.secret", field="password")["value"]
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


LOCAL_OPS = {"gateway.file.input","gateway.runtime","gateway.progress","gateway.attachment"}
ATTACHMENT = {
    "target_field":"document",
    "secret_fields":[{"id":"password","kind":"password","label":"파일 암호",
                      "purpose":"첨부 문서 열기","binding":"attachment"}],
    "operations":["gateway.file.input"],"mocks":{"gateway.file.input":{"encrypted":True}},
    "input_schema":{"type":"object","required":["document"],"properties":{"document":{"type":"string"}}},
    "output_schema":CONTRACT["output_schema"],"tests":[{"input":{"document":"fixture"},"expected":{"ok":True}}]}


def local_file(entry):
    # Validated manifests only. Existing explicitly connected tools keep their permissions.
    return bool(entry.get("secret_fields")) and "gateway.network" not in entry.get("operations",[])


def reject(path, hint, reason, *, missing=False):
    exc=SheetsMcpError("invalid_secret_contract")
    exc.detail={"stage":"definition","path":path,"hint":hint,"reason":reason,
                "missing" if missing else "invalid":[path],"executed":False}
    raise exc


def validate(entry):
    if "secret_fields" not in entry and "target_field" not in entry:
        return
    fields, target = entry.get("secret_fields"), entry.get("target_field")
    schema = entry.get("input_schema", {})
    if not isinstance(fields,list) or not 1<=len(fields)<=12:
        reject("secret_fields","Declare 1..12 secret field descriptors without values.","fields",missing=not fields)
    if not isinstance(target,str) or not FIELD.fullmatch(target):
        reject("target_field","Choose a public string property as target_field.","target",missing=not target)
    if schema.get("properties",{}).get(target,{}).get("type")!="string":
        reject("input_schema.properties","Declare target_field as a public string property.","target_type")
    if target not in schema.get("required",[]):
        reject("input_schema.required","Include target_field in required.","required",missing=True)
    seen=set()
    for i,f in enumerate(fields):
        path=f"secret_fields[{i}]"
        if not isinstance(f,dict) or set(f)-{"id","kind","label","purpose","required","binding"}:
            reject(path,"Use only id, kind, label, purpose, required and binding. Never include values.","keys")
        for key in ("id","kind","label","purpose"):
            if key not in f:
                reject(path+"."+key,"Supply the missing public descriptor without any secret value.","metadata",missing=True)
        if not isinstance(f["id"],str) or not FIELD.fullmatch(f["id"]) or f["id"] in seen or f["id"] in schema.get("properties",{}):
            reject(path+".id","Use a unique lowercase field ID outside input_schema.","id")
        seen.add(f["id"])
        if f["kind"] not in KINDS:
            reject(path+".kind","Use a kind from credential_contract.kinds.","kind")
        if f.get("binding","tool") not in ("tool","session","attachment"):
            reject(path+".binding","Use tool, session or attachment.","binding")
        if not isinstance(f.get("required",True),bool):
            reject(path+".required","Use a boolean.","boolean")
        for k,n in (("label",64),("purpose",180)):
            if not isinstance(f[k],str) or not f[k].strip() or not f[k].isprintable() or len(f[k])>n:
                reject(path+"."+k,f"Use printable text of 1..{n} characters.","text")
    kinds={f.get("binding","tool") for f in fields}-{"tool"}
    if len(kinds)>1:
        reject("secret_fields","Use only one temporary binding per tool.","mixed")
    ops=entry.get("operations",[])
    if kinds and ("gateway.file.input" in ops)!=("attachment" in kinds):
        reject("operations","Attachment binding requires gateway.file.input. Session binding excludes it.","file_binding")
    if local_file(entry) and (not set(ops)<=LOCAL_OPS or not all(
            f.get("binding")=="attachment" and f["kind"]=="password" for f in fields)):
        reject("operations","Local files require attachment passwords only and the local SDK set. For network work review gateway.network and its offline mock.","local_scope")
    mocks=entry.get("mocks")
    if "gateway.secret" in ops or not isinstance(mocks,dict) or set(mocks)!=set(ops):
        reject("mocks","Mock exactly the declared operations. Never declare or mock gateway.secret.","mocks")
    if "gateway.network" in ops and (mocks.get("gateway.network")!={"live":False} or mocks["gateway.network"]["live"] is not False):
        reject("mocks.gateway.network","Set the network mock to {live:false}.","offline")
    if not entry.get("tests"):
        reject("tests","Supply synthetic input and exact expected output.","tests",missing=True)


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

