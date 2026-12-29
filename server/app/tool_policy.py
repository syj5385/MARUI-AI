"""Owner settings control exposure, never grant an operation or a connection."""
import json
import logging
import time
import os
from dataclasses import dataclass

from . import skill_format, tool_capabilities
from .sheets_mcp_client import SheetsMcpError
from . import tool_library as library
from .store import encoded, utc, digest
from .tool_history import fingerprint, script_id, target

DEFAULT = {"key": "always", "general": "inherit",
           "services": {}, "links": [], "protected": False, "timeout": 300}
CHAT_CHANNELS = ("general",)
NATIVE = {s["name"]: s for s in library.NATIVE}


def chat_install_rule():
    return {"links": list(CHAT_CHANNELS), "key": "on_demand"}


async def general_settings(db, owner):
    row = await db.one("SELECT revision,rules FROM tool_rules WHERE owner_id=?", (owner,))
    rules = json.loads(row["rules"]) if row else {}
    dev = await db.one("SELECT retries FROM tool_development_settings WHERE owner_id=?",(owner,))
    automatic={}
    for auto in await db.all("SELECT tool_id,channel FROM tool_auto_load WHERE owner_id=?",(owner,)):
        automatic.setdefault(auto["tool_id"],[]).append(auto["channel"])
    return {"automatic": automatic, "revision": row["revision"] if row else 0, "rules": rules,
            "retries": dev["retries"] if dev else 3}


async def settings(db, owner):
    config = await general_settings(db, owner)
    dev = await db.one("SELECT service_register FROM tool_development_settings WHERE owner_id=?", (owner,))
    switch = await db.one("SELECT enabled FROM service_tool_switch WHERE owner_id=?", (owner,))
    return dict(config, service_register=bool(dev["service_register"]) if dev else True,
                service_enabled=bool(switch["enabled"]) if switch else True)


async def execution_settings(db, owner, registration):
    return await (settings if registration else general_settings)(db, owner)


def execution_channel(session):
    # Derive the execution scope from the persisted session, never from tool arguments.
    registration = session["managed_service_id"]
    return "service:" + registration if registration else "general"



def rule(config, tid):
    return DEFAULT | config["rules"].get(tid, {})


def mode(config, tid, channel):
    if channel.startswith("service:") and not config.get("service_enabled",True) and tid.startswith("skill."):
        return "disabled"
    item = rule(config, tid)
    value = item["services"].get(channel[8:], "inherit") if channel.startswith("service:") else item[channel]
    if value=="inherit" and item["key"]=="on_demand" and channel in config.get("automatic",{}).get(tid,[]):
        return "always"
    return item["key"] if value == "inherit" else value


async def save(db, owner, report, edits, revision, retries=None):
    async with db.tx():
        current = await settings(db, owner)
        if current["revision"] != revision:
            raise library.CatalogChanged
        row = await db.one("""SELECT c.owner_id,COALESCE(s.revision,0) rev FROM clients c
            LEFT JOIN skill_catalogs s USING(owner_id) WHERE c.owner_id=? AND enabled=1""", (owner,))
        if not row or row["rev"] != report["revision"]:
            raise library.CatalogChanged
        if retries is not None:
            await db.run("""INSERT INTO tool_development_settings VALUES(?,?,1)
                ON CONFLICT(owner_id) DO UPDATE SET retries=excluded.retries""",(owner,retries))
        await include_remote(db,owner,report)
        allowed = {t["id"]: t for t in report["tools"]}
        services = {s["registration_id"] for s in report["services"]}
        for tid, edit in edits.items():
            if tid=="gateway.markdown_document" or tid not in allowed or not set(edit["services"]) <= services:
                raise ValueError
            if allowed[tid]["kind"] in {"script","mcp"}:
                if edit["links"] and (allowed[tid]["kind"]=="mcp" or not set(allowed[tid]["operations"])<=tool_capabilities.GENERAL):
                    raise ValueError
                linked = {b["registration_id"] for b in allowed[tid]["bindings"]}
                if not set(edit["services"]) <= linked:
                    raise ValueError
            old=rule(current,tid)
            if set(old["links"])-set(edit["links"]) or any(
                    edit[k]=="disabled" and old[k]!="disabled" for k in ("key","general")):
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
        return {k:v for k,v in (await settings(db, owner)).items() if not k.startswith("service_")}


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
    verification={(row["tool_id"],row["version"]):row for row in await db.all(
        "SELECT * FROM tool_verification WHERE owner_id=?",(owner,))}
    for tool in report["tools"]:
        if tool["kind"]=="script":
            v=verification.get((tool["id"],tool["version"]),{})
            tool["verification"]=dict(environment=bool(v.get("environment")),used=bool(v.get("used")))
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
        tool["configurable"] = tool["id"]!="gateway.markdown_document"
        if tool["kind"] == "native":
            tool["tokens"] = (len(encoded(NATIVE[tool["name"]]).encode()) + 3) // 4
    # Infrastructure is displayed after decoration, outside the editable/optimizable catalog.
    from . import key_runner, tool_development
    reasons=[]
    if db.tool_runtime.loop is None:
        reasons.append("도구 실행기 미연결")
    for spec in [*library.COMMON_SPECS,tool_development.SPEC]:
        name=spec["name"]
        note="필요할 때 불러오는 도구, 연결한 스크립트 또는 도구 개발 기능이 있는 대화에 자동으로 제공됩니다."
        if name==tool_development.NAME:
            note=" · ".join(reasons) or "일반 대화에서 Ubuntu 연결 없이 개발 가능"
            note+=". 서비스는 Runner 연결이 필요하며 연결된 등록 도구와 세션 도구의 소스 수정은 추가 승인이 없습니다. 읽기 전용 계획 단계에서는 사용할 수 없습니다."
        report["tools"].append({"id":"gateway."+name,"version":fingerprint(spec),"name":name,
            "kind":"native","source":"Gateway","bindings":[],"configurable":False,
            "description":spec["description"],"management":note})
    report["configuration"] = {k:v for k,v in config.items() if k not in ("service_enabled","service_register")}
    return report


DAY=86400


def day_number(now):
    return int((now+9*3600)//DAY)


async def prune(db,now):
    await db.run("DELETE FROM tool_check_failures WHERE created<=?",(now-30*DAY,))
    await db.run("DELETE FROM tool_check_diagnostics WHERE created<=?",(now-30*DAY,))
    await db.run("DELETE FROM tool_install_receipts WHERE created<=? OR (created<=? AND status='installed')", (now-14*DAY,now-7*DAY))
    await db.run("DELETE FROM tool_invocations WHERE finished<=? OR (finished<=? AND success=1)",
                 (now-14*DAY,now-7*DAY))
    await db.run("""DELETE FROM tool_jobs WHERE (finished<=? OR (finished<=? AND status='completed'))
        AND NOT EXISTS(SELECT 1 FROM unfinished_tool_runs r WHERE r.job_id=tool_jobs.job_id)""",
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


# Bound the extra context and the number of live catalog lookups per search.
EXECUTION_LIMIT = 3
EXECUTION_BYTES = 12_288


def search_words(text):
    """Compare spaced product names and identifiers without rewriting the executable ID."""
    return " ".join(text.replace("_", " ").replace("-", " ").split())


def search_rank(term, names, skill, description, context):
    """Order explicit model searches without choosing an action or invoking a tool."""
    if not term or term in names:
        return 0
    if term == skill:
        return 1
    if any(term in name for name in names):
        return 2
    if term in description:
        return 3
    words = search_words(term)
    if words and (any(words in search_words(name) for name in names[:2]) or words in search_words(description)):
        return 4
    if term in skill or term in context:
        return 5
    return None


def partial_match(term, names, skill, description, context):
    """Fallback for compound searches with no literal result, including spaced tool names."""
    # Keep identifiers intact. Only free-text phrases support partial matching.
    words = set(term.split())
    if len(words) < 2:
        return None
    specific = " ".join((*names, description))
    matched = sum(word in specific for word in words)
    if not matched:
        return None
    total = sum(word in specific or word in skill or word in context for word in words)
    if total < 2:
        return None
    return (-matched, -total)


def ranked_matches(candidates, terms):
    """Keep the strongest matches per query and return each tool only once."""
    groups = [[] for _ in terms]
    fallback = [[] for _ in terms]
    for summary, metadata in candidates:
        alias = summary["name"]
        original = metadata.get("name", alias)
        skill = metadata.get("skill_name", "")
        names = (original.casefold(), alias.casefold(), summary["tool_id"].casefold())
        context = " ".join((*summary.values(), metadata.get("context", ""))).casefold()
        description = metadata.get("description", summary["description"]).casefold()
        if original != alias:
            summary["registered_name"] = original
        if skill:
            summary["skill_name"] = skill
        for term, group, partial in zip(terms, groups, fallback):
            rank = search_rank(term, names, skill.casefold(), description, context)
            if rank is not None:
                group.append((rank, summary))
            elif not group:
                score = partial_match(term, names, skill.casefold(), description, context)
                if score is not None:
                    partial.append((score, summary))

    preferred = {}
    related = {}
    ties = {}
    for group, partial in zip(groups, fallback):
        matches = sorted(group or partial, key=lambda match: match[0])
        if not matches:
            continue
        best = matches[0][0]
        # An always-loaded tool already exposes its inputs. Keep exact lookups
        # and direct-only searches intact, including full development help.
        mixed = best != 0 and any(rank == best and entry["mode"] == "on_demand"
                                  for rank, entry in matches)
        first = True
        for rank, summary in matches:
            tid = summary["tool_id"]
            if rank != best or (mixed and summary["mode"] == "always"):
                related.setdefault(tid, summary)
            elif first:
                preferred.setdefault(tid, summary)
                first = False
            else:
                ties.setdefault(tid, summary)
    primary = preferred | ties
    return list(primary.values()), [s for tid, s in related.items() if tid not in primary]


def search_metadata(script):
    return {"name": script.name, "skill_name": script.skill["name"],
            "description": script.entry.get("description") or script.name,
            "context": skill_format.description(script.skill)}


def candidate_catalog(links, config):
    """Only unique names of deferred general tools can be suggested by name."""
    from collections import Counter
    counts = Counter(item["name"] for item in links.values())
    catalog, refs = [], {}
    remaining = EXECUTION_BYTES
    for item in links.values():
        name, tid = item["name"], item["id"]
        if (counts[name] != 1 or "general" not in rule(config, tid)["links"]
                or mode(config, tid, "general") != "on_demand"):
            continue
        entry = {"name": name, "description": item["search"]["description"][:160]}
        size = len(encoded(entry).encode()) + 2
        if size <= remaining:
            catalog.append(entry)
            refs[name] = (tid, item["version"])
            remaining -= size
    return catalog, refs


class Dispatch:
    """Freeze alias-to-ID mappings for a turn and recheck live bindings before each call."""
    def __init__(self, db, owner, channel, config, specs, scripts=None, service_stamp=None, backend="codex", request=None, authoring=None):
        self.authoring = authoring
        self.request=request
        self.db, self.owner, self.channel = db, owner, channel
        self.stamp, self.backend = service_stamp, backend
        self.bindings, self.discover = {}, {}
        self.session_direct = {}
        self.search_metadata = {alias: script.get("search", {}) for alias, script in (scripts or {}).items()}
        self.sent_details = set()
        self.display_names = {alias: script["name"] for alias, script in (scripts or {}).items()
                              if script.get("name")}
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

    async def load_session_tools(self):
        """Expose only explicitly pinned session scripts, using an alias separate from library names."""
        from .skill_runtime import tool_spec
        async with self.db.lock:
            cfg=await self.live_policy()
            if not self.session_enabled(cfg):
                return
            rows=await self.db.all("""SELECT t.skill,t.name FROM session_sources t
                JOIN session_tool_settings s USING(session_id,name)
                WHERE t.session_id=? AND t.channel=? AND s.mode='always'""",
                (self.authoring.turn["session_id"],self.channel))
            if not rows:
                return
            from .tool_history import scripts
            for row in rows:
                item=next((s for s in scripts(self.owner,[json.loads(row["skill"])]) if s.name==row["name"]),None)
                if not item:
                    continue
                alias="session_"+item.tool_id[6:30]
                if alias in self.bindings or mode(cfg,item.tool_id,self.channel)=="disabled":
                    continue
                self.session_direct[alias]=(item.tool_id,item.version)
                self.display_names[alias] = item.name
                self.direct.append(tool_spec(alias,item.name+" · "+item.entry["description"],item.entry["input_schema"]))

    async def current_settings(self):
        loader = general_settings if self.channel in CHAT_CHANNELS else settings
        return await loader(self.db, self.owner)

    async def live_policy(self, *, development=False):
        # Local publications refresh authoring and progress only. Preserve the original live aliases.
        stamp = self.stamp
        if development and self.authoring and self.authoring.repair_stamp:
            stamp = self.authoring.repair_stamp
        if stamp is not None and stamp!=await service_stamp(self.db,self.owner,self.channel[8:]):
            return None
        client=await self.db.one("SELECT codex_access,claude_access,antigravity_access FROM clients WHERE owner_id=? AND enabled=1",
                                 (self.owner,))
        if not client or not (client[self.backend+"_access"] or
                              (self.backend=="antigravity" and self.owner==os.getenv("ANTIGRAVITY_OWNER_ID"))):
            return None
        return await self.current_settings()

    def allowed(self,item,current):
        return self.restriction(item,current) is None

    def restriction(self,item,current):
        if current is None:
            return "tool_binding_changed" if self.stamp is not None else "tool_not_allowed"
        if item.tid.startswith("skill.") and self.channel in CHAT_CHANNELS and self.channel not in rule(current,item.tid)["links"]:
            return "tool_not_linked"
        setting=mode(current,item.tid,self.channel)
        if setting=="disabled":
            return "tool_disabled"
        if setting!=item.mode:
            return "tool_catalog_stale"

    async def blocked(self,item):
        async with self.db.lock:
            refresh=item.tid in ("gateway.tool_develop","gateway.report_progress")
            return self.restriction(item,await self.live_policy(development=refresh))

    async def valid(self,item):
        return not await self.blocked(item)

    async def publication(self,tid):
        # Never silently rebind a direct alias. A publication is addressable by ID and version.
        from .skill_runtime import tool_spec
        async with self.db.lock:
            current=await self.live_policy(development=True)
            if not self.session_enabled(current):
                raise SheetsMcpError("tool_binding_changed" if current is None and self.stamp else "tool_not_allowed")
            item=(await self.authoring.published_scripts(self.channel,current,tid))[tid]
            spec=tool_spec(item.name,item.entry["description"],item.entry["input_schema"])
            return Binding(spec,tid,item.version,"on_demand")

    def session_enabled(self, current):
        develop = self.bindings.get("tool_develop")
        return bool(self.authoring and self.authoring.owner == self.owner and develop and self.allowed(develop, current))

    async def missing_script(self, tid, current):
        from . import skill_files
        script=target(self.owner,await skill_files.load(self.db,self.owner),tid)
        if self.channel in CHAT_CHANNELS and script:
            if self.channel not in rule(current,tid)["links"]:
                return "tool_not_linked"
            if mode(current,tid,self.channel)=="disabled":
                return "tool_disabled"
            return "tool_catalog_stale"
        if tid in current["rules"] or script:
            return "tool_not_allowed"
        # Only distinguish another conversation for this key. Never return its metadata.
        if self.channel in CHAT_CHANNELS:
            rows = await self.db.all("""SELECT t.name,json_extract(t.skill,'$.id') AS skill_id
                FROM session_tools t JOIN sessions s USING(session_id)
                WHERE s.owner_id=? AND t.channel IN ('general')
                AND (t.session_id<>? OR t.channel<>?)""",
                (self.owner, self.authoring.turn["session_id"], self.channel))
            if any(script_id(self.owner, r["skill_id"], r["name"]) == tid for r in rows):
                return "tool_session_mismatch"
        return "tool_not_found"

    async def session_call(self, name, args, *, direct=False):
        tid = args["tool_id"]
        async with self.db.lock:
            current = await self.live_policy()
            if not self.session_enabled(current):
                return denied()
            try:
                scripts = await self.authoring.session_scripts(self.channel, current)
            except SheetsMcpError as exc:
                return denied(exc.code)
            script = next((s for s in scripts if s.tool_id == tid), None)
            if script is None:
                return denied(await self.missing_script(tid, current))
            if mode(current, tid, self.channel) == "disabled":
                return denied("tool_disabled")
            alias="session_"+tid[6:30]
            pinned=self.session_direct.get(alias)==(tid,script.version)
            if direct and not pinned:
                return denied("tool_version_changed")
            if name == "tool_describe":
                from . import secret_contract
                entry = script.entry
                chat = self.channel in CHAT_CHANNELS
                ops = entry.get("operations", [])
                requires_runner = not chat or any(op.startswith("gateway.file.") and op != "gateway.file.input" for op in ops)
                return True, encoded(dict(tool_id=tid, version=script.version, name=script.name,
                    channel=self.channel, scope="session", skill_name=script.skill["name"],
                    mode="always" if pinned else "on_demand",
                    direct_name=alias if pinned else None,
                    description=entry["description"], input_schema=entry["input_schema"],
                    output_schema=entry["output_schema"], operations=ops,
                    secret_fields=entry.get("secret_fields", []), target_field=entry.get("target_field"),
                    validation={"status":"synthetic_only"},
                    constraints=dict(direct_schedule=False, requires_runner=requires_runner, network=(chat and not secret_contract.local_file(entry)) or tool_capabilities.direct(ops),
                        timeout=rule(current, tid)["timeout"],
                        approval=("configured SDK first use and separate vault grants. For temporary fields use tool_secure_input and approve each invocation" if chat else "service policy. No temporary credentials"))))
            if args["version"] != script.version:
                return denied("tool_version_changed")
            self.authoring.handles[tid] = (script, False)
        # Reuse the development path for schema validation, SDK/vault approvals and execution.
        return await self.authoring.call({"action":"run", **args})

    async def chat_call(self, turn, name, args, invoke):
        from . import work_history
        return await work_history.track(self.db, turn, work_history.describe(name, args, self),
                                        lambda: self.call(name, args, invoke))

    async def call(self, name, args, invoke):
        ok, raw = await self._call(name,args,invoke)
        if ok:
            from .skill_outcomes import feedback
            raw = await feedback(self, name, args, raw)
        if not ok and isinstance(raw,str) and len(raw)<8192:
            try:
                result=json.loads(raw)
            except (ValueError, RecursionError):
                result=None
            code=result.get("error") if isinstance(result,dict) else None
            if isinstance(code,str) and code in {
                "tool_not_allowed","tool_not_linked","tool_disabled","tool_catalog_stale","tool_binding_changed",
                "tool_action_unsupported","tool_approval_denied","tool_version_changed","use_tool_call"
            }:
                # Never log input, credentials, model-provided names or the raw result.
                route=name if name in (*library.COMMON_NAMES,"tool_develop","report_progress") else "direct"
                action=args.get("action") if route=="tool_develop" and isinstance(args,dict) else None
                if action not in ("run","submit","repair","source","history","usage","configure","promote","diagnose"):
                    action="-"
                logging.getLogger(__name__).warning("tool refusal channel=%s route=%s action=%s code=%s request=%s",
                    self.channel.split(":")[0],route,action,code,digest(str(self.request))[:12] if self.request else "-")
        return ok,raw

    async def _call(self, name, args, invoke):
        if not isinstance(name, str) or not isinstance(args, dict):
            return denied("invalid_tool_arguments")
        if name in self.session_direct:
            tid,version=self.session_direct[name]
            return await self.session_call("tool_call",dict(tool_id=tid,version=version,arguments=args),direct=True)
        if name == "tool_search":
            query,scope = args.get("query",""),args.get("scope","available")
            detail = args.get("detail", "summary")
            also = args.get("also", [])
            if (set(args)-{"query","scope","detail","also"} or not isinstance(query,str) or len(query)>200
                    or not isinstance(also, list) or len(also) > 2
                    or any(not isinstance(q, str) or not q.strip() or len(q) > 200 for q in also)
                    or (also and not query.strip())
                    or detail not in ("summary", "execution")
                    or scope not in ("available","direct","on_demand")):
                return denied("invalid_tool_arguments")
            terms = list(dict.fromkeys(q.strip().casefold() for q in (query, *also)))
            candidates = []
            async with self.db.lock:
                original=await self.live_policy()
                current=original
                if original is None and self.stamp and self.authoring and self.authoring.repair_stamp:
                    current=await self.live_policy(development=True)
                if current is None:
                    return denied("tool_binding_changed" if self.stamp else "tool_not_allowed")
                sessions, published = [], {}
                if self.session_enabled(current):
                    try:
                        if original and (scope != "direct" or self.session_direct):
                            sessions = await self.authoring.session_scripts(self.channel, current)
                        published = await self.authoring.published_scripts(self.channel,current)
                    except SheetsMcpError as exc:
                        return denied(exc.code)
                checks={(r["tool_id"],r["version"]): r["status"] for r in await self.db.all(
                    "SELECT tool_id,version,status FROM tool_checks WHERE owner_id=?", (self.owner,))}
            for item in self.bindings.values():
                if item.tid in published or (not original and item.tid not in ("gateway.tool_develop","gateway.report_progress")):
                    continue
                if item.mode=="disabled" or (scope!="available" and (scope=="direct")!=(item.mode=="always")):
                    continue
                summary={"tool_id":item.tid, "version":item.version, "name":item.spec["name"],
                         "description":item.spec["description"][:360],"mode":item.mode,
                         "validation":checks.get((item.tid,item.version),"legacy" if item.tid.startswith("skill.") else "native")}
                if self.allowed(item, current):
                    metadata = self.search_metadata.get(item.spec["name"]) or {
                        "name": self.display_names.get(item.spec["name"], item.spec["name"]),
                        "description": item.spec["description"],
                    }
                    candidates.append((summary, metadata))
            if scope!="direct":
                for script in published.values():
                    summary=dict(tool_id=script.tool_id,version=script.version,name=script.name,
                                 description=script.entry["description"][:360],scope="library",mode="on_demand",
                                 validation=checks.get((script.tool_id,script.version),"verified"))
                    candidates.append((summary, search_metadata(script)))
            for script in sessions:
                if mode(current, script.tool_id, self.channel) == "disabled":
                    continue
                alias="session_"+script.tool_id[6:30]
                pinned=self.session_direct.get(alias)==(script.tool_id,script.version)
                if scope!="available" and (scope=="direct")!=pinned:
                    continue
                summary = dict(tool_id=script.tool_id, version=script.version, name=script.name,
                               description=script.entry["description"][:360], scope="session",
                               mode="always" if pinned else "on_demand", validation="synthetic_only")
                if pinned:
                    summary["direct_name"]=alias
                candidates.append((summary, search_metadata(script)))
            primary, related = ranked_matches(candidates, terms)
            if detail == "execution":
                return await self.execution_results(primary, related)
            return True, encoded({"tools": primary + related})
        return await self.dispatch_tool(name, args, invoke)

    async def suggested_tools(self, refs):
        """Hints use the same live version, permissions and size budget as tool_search."""
        if self.channel != "general":
            return []
        summaries = []
        for tid, version in refs[:EXECUTION_LIMIT]:
            item = self.discover.get(tid)
            if item and item.version == version:
                summaries.append(dict(tool_id=tid, version=version, mode=item.mode,
                                      name=item.spec["name"], description=item.spec["description"][:360]))
        if not summaries:
            return []
        ok, raw = await self.execution_results(summaries)
        return json.loads(raw)["tools"] if ok else []

    async def execution_results(self, summaries, related=()):
        """Expand a bounded set using the same checks as standalone description."""
        remaining = EXECUTION_BYTES
        expanded = []
        for index, summary in enumerate(summaries):
            if index >= EXECUTION_LIMIT:
                summary["detail_omitted"] = "limit"
                continue
            # Search releases the DB lock before the live lookup. Never mix versions.
            ok, raw = await self.dispatch_tool("tool_describe", {"tool_id": summary["tool_id"]}, None)
            if not ok:
                return False, raw
            details = json.loads(raw)
            if details["version"] != summary["version"] or details["mode"] != summary["mode"]:
                return denied("tool_version_changed")
            signature = fingerprint(details)
            if signature in self.sent_details:
                summary["detail_omitted"] = "already_returned"
                continue
            size = len(raw.encode("utf-8"))
            if size > remaining:
                summary["detail_omitted"] = "size"
                continue
            expanded.append((index, details, signature))
            remaining -= size
        # No awaits between checking and recording: concurrent searches may finish together.
        for index, details, signature in expanded:
            if signature in self.sent_details:
                summaries[index]["detail_omitted"] = "already_returned"
            else:
                summaries[index] = details
                self.sent_details.add(signature)
        for item in related:
            if item["mode"] == "always":
                # A direct tool can be selected by its visible name.
                item = dict(item, description=item["description"][:96])
            summaries.append(dict(item, detail_omitted="related"))
        return True, encoded({"tools": summaries})

    async def dispatch_tool(self, name, args, invoke):
        if name in library.COMMON_NAMES:
            if detail := library.common_error(name, args):
                return False, encoded({"error": "invalid_tool_arguments", "detail": detail})
            tid = args["tool_id"]
            item = next((b for b in self.bindings.values() if b.tid==tid),None)
            published = bool(self.authoring and tid in self.authoring.published())
            if published:
                try:
                    item=await self.publication(tid)
                except SheetsMcpError as exc:
                    return denied(exc.code)
            if not item and tid.startswith("skill."):
                return await self.session_call(name, args)
            if not item:
                return denied("tool_not_found")
            if not published and (code:=await self.blocked(item)):
                return denied(code)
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
                        cfg=await self.current_settings()
                    details["skill_name"] = script.skill["name"]
                    if script.name != details["name"]:
                        details["registered_name"] = script.name
                    if published:
                        details.update(scope="library",same_turn=True)
                    details.update(secret_fields=script.entry.get("secret_fields",[]),target_field=script.entry.get("target_field"),output_schema=script.entry.get("output_schema"),operations=script.entry.get("operations",[]),
                                   validation=check or {"status":"legacy"})
                    from .scheduled_tools import permitted
                    if not self.channel.startswith("service:"):
                        details["constraints"]["approval"]="first-use consent by declared SDKs, shared across general; account grants separately verified"
                    from . import secret_contract
                    temporary=secret_contract.binding(script.entry)
                    if temporary:
                        details["constraints"]["approval"]="General only. Use tool_secure_input for "+temporary+" secrets. Confirm each execution. No scheduling."
                    if "gateway.preview" in details["operations"] and self.channel in CHAT_CHANNELS:
                        details["constraints"]["stream_card"]={"max_seconds":rule(cfg,tid)["timeout"],
                            "format":"preview:true .marui.json with stream {label, tool_id, version, arguments}. Public inputs only. User confirms playback on the card."}
                    details["constraints"].update(timeout=rule(cfg,tid)["timeout"], network=(self.channel in CHAT_CHANNELS and not secret_contract.local_file(script.entry)) or tool_capabilities.direct(details["operations"]),
                        requires_runner=self.channel.startswith("service:") or any(op.startswith("gateway.file.") and op!="gateway.file.input" for op in details["operations"]), direct_schedule=not temporary and permitted(details["operations"],service=self.channel.startswith("service:")) and not (details["secret_fields"] and self.channel.startswith("service:")), memory_mib=256,
                        schedule_delivery="inbox", schedule_approval="automatic")
                elif tid.startswith("gateway."):
                    key=item.spec["name"]
                    shell = key in {"ubuntu_runner_shell", "marui_terminal"}
                    details["constraints"]["requires_runner"] = shell
                    if shell and self.channel in CHAT_CHANNELS:
                        details["constraints"]["approval"] = "none"
                    elif key in {"markdown_document","send_notification"}:
                        details["constraints"]["approval"]="none"
                    elif key=="mobile_schedule":
                        details["constraints"]["approval"]="confirm_on_originating_phone"
                    elif key=="tool_secure_input":
                        details["constraints"]["approval"] = "single_use"
                return True, encoded(details)
            if item.mode!="on_demand":
                return denied("use_direct_tool")
            if args["version"] != item.version:
                return denied("tool_version_changed")
            if published:
                return await self.authoring.call({"action":"run",**args})
            name, args = item.spec["name"], args["arguments"]
        else:
            item = self.bindings.get(name)
            if not item:
                return denied()
            if code:=await self.blocked(item):
                return denied(code)
            if item.mode!="always":
                return denied("use_tool_call")
        started, ok = time.monotonic(), False
        try:
            ok, output = await invoke(name, args)
            return ok, output
        finally:
            # Script jobs (including foreground service calls) are accounted for by Runtime.finish.
            if not item.tid.startswith("skill."):
                await record(self.db,self.owner,item.tid,item.version,self.channel,ok,started,self.request)


async def service_stamp(db, owner, registration):
    row = await db.one("""SELECT m.session_id,m.registration_id,m.backend,m.model,m.ubuntu_runner,m.mcp_connection_ref,
        m.ledger_ref,m.service_id,p.skill_ids,p.mcp_bindings,p.revision,c.runner_enabled,c.shell_access,
        c.role,s.revision AS catalog_revision FROM managed_services m JOIN clients c USING(owner_id)
        LEFT JOIN managed_service_profiles p USING(registration_id) LEFT JOIN skill_catalogs s ON s.owner_id=c.owner_id
        WHERE m.registration_id=? AND m.owner_id=? AND m.enabled=1 AND c.enabled=1 AND ((m.backend='codex' AND c.codex_access=1) OR (m.backend='claude' AND c.claude_access=1))""",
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
            result[alias] = {"id": item.tool_id, "version": item.version, "name": item.name, "search": search_metadata(item)}
    return result


def exposure(config, channel):
    return {tid: mode(config, tid, channel) for tid in config["rules"]
            if tid.startswith("gateway.") and mode(config, tid, channel) != "always"}


def linked_scripts(owner, raw, config, channel):
    """Only linked scripts with general-safe operations can enter a general conversation."""
    from . import tool_history
    from .skill_runtime import default_skills, tool_spec
    from .reply_preferences import html_contract
    if not any(channel in r.get("links", []) for r in config["rules"].values()):
        return {}
    entries = {}
    for script in tool_history.scripts(owner, default_skills() if raw is None else json.loads(raw)):
        if not set(script.entry.get("operations",[]))<=tool_capabilities.GENERAL or channel not in rule(config,script.tool_id)["links"]:
            continue
        alias = "library_" + script.tool_id[6:30]
        html_result = html_contract(script.entry.get("output_schema"))
        hint = " Copy the decoded display_block or download_block verbatim for staged_html." if html_result else ""
        description=str(script.entry.get("description") or script.name)[:1000]
        purpose=skill_format.description(script.skill)
        if purpose and purpose!=description:
            description+=" · "+purpose
        spec = tool_spec(alias, script.skill["name"] + " · " + description
                         + hint + " First use follows declared SDKs. Vault permissions are separate.",
                         script.entry["input_schema"])
        entries[alias] = {"id": script.tool_id, "version": script.version, "spec": spec, "name": script.name,
                          "search": search_metadata(script), "html_result": html_result, "packages": bool(script.entry.get("packages")),
                          "operations": script.entry.get("operations", [])}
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
        mappings[alias] = {"id":tid,"version":version,"name":name}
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
