"""Owner settings control exposure, never grant an operation or a connection."""
import json
import time
import os
from dataclasses import dataclass

from . import tool_capabilities
from . import tool_library as library
from .store import encoded, utc, digest
from .tool_history import fingerprint

DEFAULT = {"key": "always", "general": "inherit", "instant": "inherit",
           "services": {}, "links": [], "protected": False, "timeout": 300}
CHAT_CHANNELS = ("general", "instant")
NATIVE = {s["name"]: s for s in library.NATIVE}


def chat_install_rule():
    return {"links": list(CHAT_CHANNELS), "key": "on_demand"}


async def upgrade_chat_links(db):
    """Only the old AI installer wrote this sparse rule. Settings saves a full ToolRule."""
    for row in await db.all("SELECT owner_id,rules FROM tool_rules"):
        owner = row["owner_id"]
        rules = json.loads(row["rules"])
        candidates = {tid for tid, rule in rules.items()
                      if any(rule == {"links": [ch], "key": "on_demand"} for ch in CHAT_CHANNELS)}
        if not candidates:
            continue
        installed = {r["tool_id"] for r in await db.all(
            "SELECT DISTINCT tool_id FROM tool_activations WHERE owner_id=? AND reason='ai_build'", (owner,))}
        pending = candidates & installed
        if pending:
            from . import skill_files, tool_history
            catalog = await skill_files.load(db, owner)
            changed = False
            for item in tool_history.scripts(owner, catalog["skills"]):
                if item.tool_id in pending and set(item.entry.get("operations", [])) <= tool_capabilities.GENERAL:
                    rules[item.tool_id] = chat_install_rule()
                    changed = True
            if changed:
                await db.run("UPDATE tool_rules SET rules=?,revision=revision+1 WHERE owner_id=?",
                             (encoded(rules), owner))


async def settings(db, owner):
    row = await db.one("SELECT revision,rules FROM tool_rules WHERE owner_id=?", (owner,))
    rules = json.loads(row["rules"]) if row else {}
    memory = await library.preferences(db, owner)
    rules[library.SEARCH_ID] = rules.get(library.SEARCH_ID, {}) | {k: memory[k] for k in library.DEFAULTS}
    dev = await db.one("SELECT retries,auto_register FROM tool_development_settings WHERE owner_id=?",(owner,))
    automatic={}
    for auto in await db.all("SELECT tool_id,channel FROM tool_auto_load WHERE owner_id=?",(owner,)):
        automatic.setdefault(auto["tool_id"],[]).append(auto["channel"])
    switch = await db.one("SELECT enabled FROM tool_switch WHERE owner_id=?",(owner,))
    return {"automatic": automatic, "revision": row["revision"] if row else 0, "memory_revision": memory["revision"], "rules": rules,
            "retries":dev["retries"] if dev else 3,"auto_register":bool(dev["auto_register"]) if dev else True,
            "enabled": bool(switch["enabled"]) if switch else True}


def rule(config, tid):
    return DEFAULT | config["rules"].get(tid, {})


def mode(config, tid, channel):
    if not config.get("enabled",True) and tid.startswith("skill."):
        return "disabled"
    item = rule(config, tid)
    value = item["services"].get(channel[8:], "inherit") if channel.startswith("service:") else item[channel]
    if value=="inherit" and item["key"]=="on_demand" and channel in config.get("automatic",{}).get(tid,[]):
        return "always"
    return item["key"] if value == "inherit" else value


async def save(db, owner, report, edits, revision, memory_revision, enabled=None, retries=None, auto_register=None):
    async with db.tx():
        current = await settings(db, owner)
        if (current["revision"], current["memory_revision"]) != (revision, memory_revision):
            raise library.CatalogChanged
        row = await db.one("""SELECT c.owner_id,COALESCE(s.revision,0) rev FROM clients c
            LEFT JOIN skill_catalogs s USING(owner_id) WHERE c.owner_id=? AND enabled=1""", (owner,))
        if not row or row["rev"] != report["revision"]:
            raise library.CatalogChanged
        if retries is not None or auto_register is not None:
            await db.run("INSERT OR REPLACE INTO tool_development_settings VALUES(?,?,?)",
                         (owner,retries if retries is not None else current["retries"],
                          int(auto_register if auto_register is not None else current["auto_register"])))
        if enabled is not None:
            await db.run("INSERT OR REPLACE INTO tool_switch VALUES(?,?)",(owner,int(enabled)))
            if not enabled:
                await db.run("UPDATE tool_jobs SET cancel=1 WHERE owner_id=? AND finished IS NULL",(owner,))
                await db.run("UPDATE execution_preferences SET stamp='',revision=hex(randomblob(16)) WHERE owner_id=?",(owner,))
        await include_remote(db,owner,report)
        allowed = {t["id"]: t for t in report["tools"]}
        services = {s["registration_id"] for s in report["services"]}
        for tid, edit in edits.items():
            if tid not in allowed or not set(edit["services"]) <= services:
                raise ValueError
            if allowed[tid]["kind"] in {"script","mcp"}:
                if edit["links"] and (allowed[tid]["kind"]=="mcp" or not set(allowed[tid]["operations"])<=tool_capabilities.GENERAL):
                    raise ValueError
                linked = {b["registration_id"] for b in allowed[tid]["bindings"]}
                if not set(edit["services"]) <= linked:
                    raise ValueError
            if tid == library.SEARCH_ID:
                prefs = {k: edit[k] for k in library.DEFAULTS}
                if any(current["rules"][tid][k] != prefs[k] for k in prefs):
                    await db.run("""INSERT INTO tool_library_preferences VALUES(?,?,?)
                        ON CONFLICT(owner_id) DO UPDATE SET revision=excluded.revision,settings=excluded.settings""",
                                 (owner, memory_revision + 1, encoded(prefs)))
            old=rule(current,tid)
            if set(old["links"])-set(edit["links"]) or any(
                    edit[k]=="disabled" and old[k]!="disabled" for k in ("key","general","instant")):
                await db.run("UPDATE execution_preferences SET stamp='',revision=hex(randomblob(16)) WHERE owner_id=? AND tool_id=?",
                             (owner,tid))
            for channel in current["automatic"].get(tid,[]):
                if (edit["key"]!="on_demand" or channel in old["links"] and channel not in edit["links"]
                        or (edit["services"].get(channel[8:],"inherit") if channel.startswith("service:")
                            else edit[channel])!="inherit"):
                    await db.run("DELETE FROM tool_auto_load WHERE owner_id=? AND tool_id=? AND channel=?",
                                 (owner,tid,channel))
            current["rules"][tid] = edit
        await db.run("""INSERT INTO tool_rules VALUES(?,?,?) ON CONFLICT(owner_id)
            DO UPDATE SET revision=excluded.revision,rules=excluded.rules""",
                     (owner, revision + 1, encoded(current["rules"])))
        return await settings(db, owner)


async def decorate(db, owner, report):
    await include_remote(db,owner,report)
    config = await settings(db, owner)
    stats = {row["tool_id"]: row for row in await db.all(
        "SELECT * FROM tool_counts WHERE owner_id=?", (owner,))}
    sizes={r["tool_id"]:r["bytes"] for r in await db.all(
        "SELECT tool_id,COALESCE(SUM(length(body)),0) bytes FROM tool_records WHERE owner_id=? GROUP BY tool_id",(owner,))}
    recent={}
    for r in await db.all("""SELECT tool_id,channel,count(*) requests,count(DISTINCT day) days
               FROM tool_request_days WHERE owner_id=? AND day>? GROUP BY tool_id,channel""",
               (owner,day_number(time.time())-30)):
        recent.setdefault(r["tool_id"],[]).append(r)
    checks={(r["tool_id"],r["version"]):r for r in await db.all(
        "SELECT tool_id,version,status,error,origin FROM tool_checks WHERE owner_id=?",(owner,))}
    for tool in report["tools"]:
        if tool["kind"]=="script":
            tool["state_bytes"]=sizes.get(tool["id"],0)
            tool["general_allowed"]=set(tool["operations"])<=tool_capabilities.GENERAL
            tool["check"]=checks.get((tool["id"],tool["version"]))
            if tool_capabilities.missing(tool["operations"]):
                tool["check"]={"status":"pending","error":"gateway_capability_pending","origin":"user"}
        record = stats.get(tool["id"], {})
        count = record.get("calls", 0)
        tool["stats"] = {"recent":recent.get(tool["id"],[]),"calls": count, "successes": record.get("successes", 0),
                         "average_ms": round(record.get("elapsed", 0)*1000/max(1, count)),
                         "last": utc(record.get("last_used"))}
        tool["configurable"] = True
        if tool["kind"] == "native":
            tool["tokens"] = (len(encoded(NATIVE[tool["name"]]).encode()) + 3) // 4
    # Infrastructure is displayed after decoration, outside the editable/optimizable catalog.
    from . import key_runner, tool_development
    client=await db.one("SELECT role,general_tool_access,runner_enabled FROM clients WHERE owner_id=?",(owner,))
    connections={r["channel"] for r in await db.all(
        "SELECT channel FROM runner_channels WHERE owner_id=? AND connected=1",(owner,))}
    reasons=[]
    if not config["enabled"]:
        reasons.append("도구 라이브러리 꺼짐")
    if not client or not (client["role"]=="operator" or client["general_tool_access"]):
        reasons.append("일반 도구 승인 권한 필요")
    if not client or not client["runner_enabled"] or not key_runner.available(db,owner):
        reasons.append("키의 Runner 사용 설정 필요")
    if db.tool_runtime.loop is None:
        reasons.append("도구 실행기 미연결")
    for spec in [*library.COMMON_SPECS,tool_development.SPEC]:
        name=spec["name"]
        note="필요할 때 불러오는 도구, 연결한 스크립트 또는 도구 개발 기능이 있는 대화에 자동으로 제공됩니다."
        if name==tool_development.NAME:
            note=" · ".join(reasons) or " · ".join(
                label+(" 연결됨" if ch in connections else " Runner 연결 필요")
                for ch,label in [("general","일반"),("instant","Instant")])
            note+=". 서비스는 별도 Runner 연결이 필요합니다. 읽기 전용 계획 단계에서는 사용할 수 없습니다."
        report["tools"].append({"id":"gateway."+name,"version":fingerprint(spec),"name":name,
            "kind":"native","source":"Gateway","bindings":[],"configurable":False,
            "description":spec["description"],"management":note})
    report["configuration"] = config
    return report


DAY=86400


def day_number(now):
    return int((now+9*3600)//DAY)


async def prune(db,now):
    await db.run("DELETE FROM tool_install_receipts WHERE created<=? OR (created<=? AND status='installed')", (now-14*DAY,now-7*DAY))
    await db.run("DELETE FROM tool_invocations WHERE finished<=? OR (finished<=? AND success=1)",
                 (now-14*DAY,now-7*DAY))
    await db.run("DELETE FROM tool_jobs WHERE finished<=? OR (finished<=? AND status='completed')",
                 (now-14*DAY,now-7*DAY))
    await db.run("DELETE FROM tool_daily WHERE day<=?",(day_number(now)-90,))
    await db.run("DELETE FROM tool_request_days WHERE day<=?",(day_number(now)-30,))


async def account(db,owner,tid,version,channel,ok,elapsed,now,request):
    """Caller holds the job completion transaction. One request may invoke a tool many times."""
    day=day_number(now)
    await db.run("""INSERT INTO tool_counts VALUES(?,?,1,?,?,?) ON CONFLICT(owner_id,tool_id)
        DO UPDATE SET calls=calls+1,successes=successes+excluded.successes,
        elapsed=elapsed+excluded.elapsed,last_used=max(last_used,excluded.last_used)""",(owner,tid,int(ok),elapsed,now))
    await db.run("INSERT INTO tool_invocations VALUES(?,?,?,?,?,?,?)",(owner,tid,version,channel,now,elapsed,int(ok)))
    await db.run("""INSERT INTO tool_daily VALUES(?,?,?,?,1,?,?,?) ON CONFLICT(owner_id,tool_id,channel,day)
        DO UPDATE SET calls=calls+1,successes=successes+excluded.successes,
        elapsed=elapsed+excluded.elapsed,last_used=max(last_used,excluded.last_used)""",
        (owner,tid,channel,day,int(ok),elapsed,now))
    if ok and request:
        await db.run("INSERT OR IGNORE INTO tool_request_days VALUES(?,?,?,?,?)",
                     (owner,tid,channel,day,digest(request)))


async def record(db,owner,tid,version,channel,success,started,request=None):
    async with db.tx():
        if await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1",(owner,)):
            await account(db,owner,tid,version,channel,success,max(0,time.monotonic()-started),time.time(),request)


@dataclass(frozen=True)
class Binding:
    spec: dict
    tid: str
    version: str
    mode: str


def denied(code="tool_not_allowed"):
    return False, encoded({"error": code})


class Dispatch:
    """Freeze alias-to-ID mappings for a turn and recheck live bindings before each call."""
    def __init__(self, db, owner, channel, config, specs, scripts=None, service_stamp=None, backend="codex", request=None):
        self.request=request
        self.db, self.owner, self.channel = db, owner, channel
        self.stamp, self.backend = service_stamp, backend
        self.bindings, self.discover = {}, {}
        self.direct = []
        for spec in specs:
            name = spec["name"]
            if name in library.COMMON_NAMES:
                raise ValueError("reserved_tool_name")
            script = (scripts or {}).get(name)
            if script:
                tid, version = script["id"], script["version"]
            elif name in NATIVE or name=="tool_develop":
                tid, version = "gateway."+name, fingerprint(spec)
            else:
                tid, version = "service."+fingerprint([channel, name]), fingerprint(spec)
            setting = mode(config, tid, channel)
            binding = Binding(spec, tid, version, setting)
            self.bindings[name] = binding
            if setting == "always":
                self.direct.append(spec)
            elif setting == "on_demand":
                self.discover[tid] = binding
        if self.discover or "tool_develop" in self.bindings or any(x.tid.startswith("skill.") for x in self.bindings.values()):
            self.direct.extend(library.COMMON_SPECS)

    async def live_policy(self):
        # Caller holds the DB lock. One snapshot per search, then recheck at execution.
        if self.stamp is not None and self.stamp!=await service_stamp(self.db,self.owner,self.channel[8:]):
            return None
        client=await self.db.one("SELECT codex_access,antigravity_access FROM clients WHERE owner_id=? AND enabled=1",
                                 (self.owner,))
        if not client or not (client[self.backend+"_access"] or
                              (self.backend=="antigravity" and self.owner==os.getenv("ANTIGRAVITY_OWNER_ID"))):
            return None
        return await settings(self.db,self.owner)

    def allowed(self,item,current):
        if current is None:
            return False
        if item.tid.startswith("skill.") and not self.channel.startswith("service:"):
            if self.channel not in rule(current,item.tid)["links"]:
                return False
        return mode(current,item.tid,self.channel)==item.mode!="disabled"

    async def valid(self,item):
        async with self.db.lock:
            return self.allowed(item,await self.live_policy())

    async def call(self, name, args, invoke):
        if not isinstance(name, str) or not isinstance(args, dict):
            return denied("invalid_tool_arguments")
        if name == "tool_search":
            query,scope = args.get("query",""),args.get("scope","available")
            if (set(args)-{"query","scope"} or not isinstance(query,str) or len(query)>200
                    or scope not in ("available","direct","on_demand")):
                return denied("invalid_tool_arguments")
            result = []
            async with self.db.lock:
                current=await self.live_policy()
                if current is None:
                    return denied()
                checks={(r["tool_id"],r["version"]): r["status"] for r in await self.db.all(
                    "SELECT tool_id,version,status FROM tool_checks WHERE owner_id=?", (self.owner,))}
            for item in self.bindings.values():
                if item.mode=="disabled" or (scope!="available" and (scope=="direct")!=(item.mode=="always")):
                    continue
                summary={"tool_id":item.tid, "version":item.version, "name":item.spec["name"],
                         "description":item.spec["description"][:360],"mode":item.mode,
                         "validation":checks.get((item.tid,item.version),"legacy" if item.tid.startswith("skill.") else "native")}
                text=" ".join(summary.values())+" "+item.spec["description"]
                if item.tid==library.SEARCH_ID:
                    text+=" 장기기억 검색"
                if query.strip().casefold() in text.casefold() and self.allowed(item,current):
                    result.append(summary)
            return True, encoded({"tools":result})
        if name in library.COMMON_NAMES:
            if detail := library.common_error(name, args):
                return False, encoded({"error": "invalid_tool_arguments", "detail": detail})
            tid = args["tool_id"]
            item = next((b for b in self.bindings.values() if b.tid==tid),None)
            if not item or not await self.valid(item):
                return denied()
            if name == "tool_describe":
                details={"tool_id":tid,"version":item.version,"name":item.spec["name"],"mode":item.mode,
                         "description":item.spec["description"],"input_schema":item.spec["inputSchema"],
                         "output_schema":item.spec.get("outputSchema"),"channel":self.channel,
                         "operations":[], "constraints":{"policy":"rechecked at invocation", "approval":"per operation"}}
                if tid.startswith("skill."):
                    from . import skill_files, tool_history
                    async with self.db.lock:
                        catalog=await skill_files.load(self.db,self.owner)
                        script=tool_history.target(self.owner,catalog,tid)
                        if not script or script.version!=item.version:
                            return denied("tool_version_changed")
                        check=await self.db.one("SELECT status,error FROM tool_checks WHERE owner_id=? AND tool_id=? AND version=?",
                                                (self.owner,tid,item.version))
                        cfg=await settings(self.db,self.owner)
                    details.update(secret_fields=script.entry.get("secret_fields",[]),target_field=script.entry.get("target_field"),output_schema=script.entry.get("output_schema"),operations=script.entry.get("operations",[]),
                                   validation=check or {"status":"legacy"})
                    from .scheduled_tools import permitted, READ_STATE
                    if not self.channel.startswith("service:"):
                        details["constraints"]["approval"]="first-use consent by declared SDKs, shared across general and Instant; account grants separately verified"
                    if "gateway.preview" in details["operations"] and self.channel in CHAT_CHANNELS:
                        details["constraints"]["stream_card"]={"max_seconds":rule(cfg,tid)["timeout"],
                            "format":"preview:true .marui.json with stream {label, tool_id, version, arguments}. Public inputs only. User confirms playback on the card."}
                    details["constraints"].update(timeout=rule(cfg,tid)["timeout"], network=self.channel in CHAT_CHANNELS or tool_capabilities.direct(details["operations"]),
                        requires_runner=True, direct_schedule=permitted(details["operations"],service=self.channel.startswith("service:")) and not (details["secret_fields"] and self.channel.startswith("service:")), memory_mib=256,
                        schedule_source_only=bool(READ_STATE.intersection(details["operations"])))
                elif tid.startswith("gateway."):
                    key=item.spec["name"]
                    shell = key in {"ubuntu_runner_shell", "marui_terminal"}
                    details["constraints"]["requires_runner"] = shell or key == "tool_develop"
                    if shell and self.channel in CHAT_CHANNELS:
                        details["constraints"]["approval"] = "none"
                    elif key in {"general_memory_edit", "general_memory_delete", "tool_secure_input"}:
                        details["constraints"]["approval"] = "single_use"
                return True, encoded(details)
            if item.mode!="on_demand":
                return denied("use_direct_tool")
            if args["version"] != item.version:
                return denied("tool_version_changed")
            name, args = item.spec["name"], args["arguments"]
        else:
            item = self.bindings.get(name)
            if not item or item.mode != "always" or not await self.valid(item):
                return denied()
        started, ok = time.monotonic(), False
        try:
            ok, output = await invoke(name, args)
            return ok, output
        finally:
            # Script jobs (including foreground service calls) are accounted for by Runtime.finish.
            if not item.tid.startswith("skill."):
                await record(self.db,self.owner,item.tid,item.version,self.channel,ok,started,self.request)


async def service_stamp(db, owner, registration):
    row = await db.one("""SELECT m.session_id,m.registration_id,m.ubuntu_runner,m.mcp_connection_ref,
        m.ledger_ref,m.service_id,p.skill_ids,p.mcp_bindings,p.revision,c.runner_enabled,c.shell_access,
        c.role,s.revision AS catalog_revision FROM managed_services m JOIN clients c USING(owner_id)
        LEFT JOIN managed_service_profiles p USING(registration_id) LEFT JOIN skill_catalogs s ON s.owner_id=c.owner_id
        WHERE m.registration_id=? AND m.owner_id=? AND m.enabled=1 AND c.enabled=1 AND c.codex_access=1""",
                       (registration,owner))
    return fingerprint(row) if row else None


def script_aliases(owner, skills):
    from . import tool_history
    from .service_tools import BANK_SKILL_ID, TERMINAL_SKILL_ID
    result = {}
    for position, skill in enumerate(skills, 1):
        for item in tool_history.scripts(owner, [skill]):
            reserved = skill["id"] in (BANK_SKILL_ID, TERMINAL_SKILL_ID) and item.entry.get("operations")
            alias = item.name if reserved else f"skill_{position}_{item.name[:52]}"
            result[alias] = {"id": item.tool_id, "version": item.version}
    return result


def exposure(config, channel):
    return {tid: mode(config, tid, channel) for tid in config["rules"]
            if tid.startswith("gateway.") and mode(config, tid, channel) != "always"}


def linked_scripts(owner, raw, config, channel):
    """Only linked scripts with general-safe operations can enter a general conversation."""
    from . import tool_history
    from .service_tools import default_skills, tool_spec
    if not any(channel in r.get("links", []) for r in config["rules"].values()):
        return {}
    entries = {}
    for script in tool_history.scripts(owner, default_skills() if raw is None else json.loads(raw)):
        if not set(script.entry.get("operations",[]))<=tool_capabilities.GENERAL or channel not in rule(config,script.tool_id)["links"]:
            continue
        alias = "library_" + script.tool_id[6:30]
        spec = tool_spec(alias, script.skill["name"] + " · " + str(script.entry.get("description") or script.name)[:500] + " Execution follows the isolated tool policy. External actions require separate authorization.",
                         script.entry["input_schema"])
        entries[alias] = {"id":script.tool_id,"version":script.version,"spec":spec,"name":script.name,"operations":script.entry.get("operations",[])}
    return entries


async def remember_remote(db, owner, rid, stamp, tools):
    """Cache allowed discovery metadata, never credentials or results. Alias order is not identity."""
    mappings, entries = {}, []
    for alias, tool in tools.items():
        if not tool.remote:
            continue
        connector, name, ref = tool.remote
        tid = "mcp." + fingerprint([owner,rid,connector,name])
        version = fingerprint([connector,ref,name,tool.spec["inputSchema"],tool.spec["description"]])
        mappings[alias] = {"id":tid,"version":version}
        entries.append({"id":tid,"version":version,"name":name,"source":connector,"kind":"mcp",
                        "alias":alias,"description":tool.spec["description"],"operations":[],
                        "tokens":(len(encoded(tool.spec).encode())+3)//4})
    async with db.tx():
        if not stamp or stamp != await service_stamp(db,owner,rid):
            return mappings
        if entries:
            await db.run("""INSERT INTO tool_remote VALUES(?,?,?,?) ON CONFLICT(registration_id) DO UPDATE SET
                stamp=excluded.stamp,items=excluded.items WHERE stamp<>excluded.stamp OR items<>excluded.items""",
                         (rid,owner,stamp,encoded(entries)))
        else:
            await db.run("DELETE FROM tool_remote WHERE registration_id=? AND owner_id=?",(rid,owner))
    return mappings


async def include_remote(db,owner,report):
    services = {s["registration_id"]:s for s in report["services"]}
    for row in await db.all("SELECT * FROM tool_remote WHERE owner_id=?", (owner,)):
        rid=row["registration_id"]
        if rid not in services or row["stamp"]!=await service_stamp(db,owner,rid):
            continue
        for entry in json.loads(row["items"]):
            entry["bindings"]=[{"registration_id":rid,"name":services[rid]["name"],
                               "alias":entry.pop("alias"),"enabled":True,"matched":True}]
            report["tools"].append(entry)
