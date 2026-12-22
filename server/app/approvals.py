"""Bind tool approvals to one authenticated conversation turn."""
import asyncio
from weakref import WeakValueDictionary
from . import execution_approval as execution_policy
import json
import re
from pathlib import PurePosixPath

from .keys import can_approve_general_tools, can_approve_service_terminal
from .store import uid

POLICY_BLOCK = re.compile(r"^```marui-approval[ \t]*\r?\n(.*?)^```[ \t]*\r?$", re.MULTILINE | re.DOTALL)
POLICY_RULE = re.compile(r"(allow|deny|ask) ([a-z][a-z_]*)(?: (.+))?")
PATH_KEYS = {"path", "paths", "filepath", "filepaths", "absolutepath", "filename", "targetfile"}
APPROVAL_TIMEOUT = 90
GENERAL_SCOPES = {"general", "general_other"}


async def scheduled_turn(db,owner,tid):
    """Only the server's occurrence or its bound service task can be unattended."""
    if not tid:
        return False
    return bool(await db.one("""SELECT 1 FROM turns t JOIN sessions s USING(session_id)
        LEFT JOIN service_tasks j ON j.task_id=t.service_task_id AND j.owner_id=s.owner_id
            AND j.service_session_id=t.session_id
        JOIN automation_messages a ON a.turn_id=COALESCE(j.source_turn_id,t.turn_id)
        JOIN schedules q ON q.schedule_id=a.schedule_id
            AND q.session_id=COALESCE(j.source_session_id,t.session_id)
        WHERE t.turn_id=? AND s.owner_id=? AND a.kind IN ('ai','service')""",(tid,owner)))


def approval_policy_blocks(instructions):
    return tuple(POLICY_BLOCK.findall(instructions or ""))


def instruction_decision(instructions, tool, *, service=False):
    blocks = approval_policy_blocks(instructions)
    if len(blocks) != 1:
        return "ask"
    decisions = set()
    for line in blocks[0].splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rule = POLICY_RULE.fullmatch(line)
        if rule is None:
            return "ask"
        decision, kind, target = rule.groups()
        # Shell rules apply only to managed service profiles.
        if kind == "execute" and not service:
            continue
        path = command = None
        if target is not None:
            if target.startswith("/"):
                path = target
                if ".." in PurePosixPath(path).parts or str(PurePosixPath(path)) != path:
                    return "ask"
            elif kind == "execute" and target.startswith('"'):
                try:
                    command = json.loads(target)
                except ValueError:
                    return "ask"
                if not isinstance(command, str) or not command.strip():
                    return "ask"
            else:
                return "ask"
        if tool.get("kind") != kind:
            continue
        arguments = tool.get("rawInput")
        if command is not None and (not isinstance(arguments, dict) or arguments.get("command") != command):
            continue
        if path is not None:
            paths = [value for key, value in arguments.items() if key.replace("_", "").lower() in PATH_KEYS] if isinstance(arguments, dict) else []
            if paths != [path]:
                continue
        decisions.add(decision)
    return next((decision for decision in ("deny", "ask", "allow") if decision in decisions), "ask")


def proposal(title, details):
    if not isinstance(title, str):
        return None
    display = json.dumps(details, ensure_ascii=False, indent=2)
    if len(title) > 200 or len(display) > 12_000:
        return None
    return {"title": title, "details": display}


def runner_decision(row, job):
    # Code and arbitrary Bash can alter multiple files, regardless of the declared outputs.
    # These exact runner commands inspect state without writing user files.
    source = job["source"]
    bash = job["language"] == "bash"
    checks = [(row["runner_shell_mode"], {"kind": "execute", "rawInput": {"command": source} if bash else {}})]
    installing = job.get("pip_install") is not None
    if installing:
        command = "pip_install " + json.dumps(job["pip_install"], ensure_ascii=False)
        checks.append((row["runner_shell_mode"], {"kind": "execute", "rawInput": {"command": command}}))
    if installing or not (bash and source.strip() in {"pwd", "pwd -P", "pwd -L", "ls", "ls -l", "ls -la", "date", "whoami", "uname", "uname -a", "true", "false", ":"}):
        checks.append((row["runner_file_mode"], {"kind": "edit", "rawInput": {}}))
    outcomes = [instruction_decision(row["instructions"], tool, service=True) if mode == "conditional"
                else "allow" if mode == "auto" else "ask" for mode, tool in checks]
    return next((action for action in ("deny", "ask") if action in outcomes), "allow")


class Approvals:
    def __init__(self, db):
        self.db = db
        self.pending = {}
        self.allowed_turns = {}
        self.specific = {}
        self.modes = {}
        self.locks = WeakValueDictionary()

    def decide(self, turn_id, approval_id, decision, *, operator, general_tools=False, service_terminal=False):
        pending = self.pending.get((turn_id, approval_id))
        if pending is None:
            return False
        future, scope, approval = pending
        permitted = {"service_terminal": service_terminal, "general": general_tools, "general_other": general_tools, "operator": operator}
        if future.done() or not permitted.get(scope) or ((scope in GENERAL_SCOPES or approval.get("single_use")) and decision == "allow_turn"):
            return False
        if decision=="vault_renew" or ((approval.get("collision") or approval.get("skill_choices") or approval.get("vault_review")) and decision!="deny"):
            return False
        if decision in {*execution_policy.MODES, "tool_turn", "read_turn"}:
            return False  # Only decide_specific may accept a server-bound grant.
        if decision == "allow_turn":
            allowed = self.allowed_turns.setdefault(turn_id, set())
            allowed.add(scope)
            for (other_turn, _), (request, other_scope, other_approval) in self.pending.items():
                if other_turn == turn_id and other_scope in allowed and not other_approval.get("single_use") and not request.done():
                    request.set_result(decision)
        else:
            future.set_result(decision)
        return True

    def choose_skills(self, turn_id, approval_id, selected):
        pending=self.pending.get((turn_id,approval_id))
        if not pending or pending[0].done() or pending[1]!="general_other":
            return False
        valid={s["id"] for s in pending[2].get("skill_choices",[])}
        if not valid or not selected or not set(selected)<=valid or len(selected)!=len(set(selected)):
            return False
        pending[0].set_result(selected)
        return True

    def resolve_name(self, turn_id, approval_id, decision, name):
        pending=self.pending.get((turn_id,approval_id))
        if not pending or pending[0].done() or pending[1]!="general_other":
            return False
        form=pending[2].get("collision")
        if not form:
            return False
        if decision=="replace" and form["replace"]:
            pending[0].set_result("replace")
        elif decision=="rename" and isinstance(name,str) and re.fullmatch("[a-z][a-z0-9_]{0,47}",name):
            pending[0].set_result("rename:"+name)
        else:
            return False
        return True

    async def decide_specific(self, owner, turn_id, approval_id, decision):
        key = (turn_id, approval_id)
        pending = self.pending.get(key)
        if not pending or key not in self.specific or pending[0].done():
            return False
        spec, state, binding = self.specific[key]
        if binding[1] != owner or pending[2].get("temporary_secret"):
            return False
        if spec is None:
            if decision != "read_turn":
                return False
            self.modes[binding] = "auto"
        else:
            if decision == "read_turn":
                return False
            current = await self.db.one("SELECT general_tool_approval_mode AS mode FROM clients WHERE owner_id=?", (owner,))
            if await execution_policy.state(self.db,owner,spec,current["mode"]) != state:
                return False
            mode = execution_policy.MODES.get(decision)
            if decision == "tool_turn":
                return False
            elif not mode:
                return False
            elif spec["library"]:
                if not await execution_policy.save(self.db,owner,spec["id"],state,mode):
                    return False
            else:
                await execution_policy.remember(self.db,owner,spec,state,mode)
        pending[0].set_result(decision)
        return True

    def vault_request(self, turn_id, approval_id):
        pending = self.pending.get((turn_id,approval_id))
        if not pending or pending[0].done() or pending[1]!="general_other":
            return None
        review = pending[2].get("vault_review")
        return (pending[0],review) if review else None

    def runner_settings_request(self, turn_id, approval_id):
        item = self.pending.get((turn_id, approval_id))
        if item is None:
            return None
        future, scope, approval = item
        if future.done() or scope != "service_terminal" or "runner_service" not in approval:
            return None
        return future, approval["runner_service"]

    def pending_for(self, turn_id, *, scopes=("service_terminal",)):
        # Service handoffs forward credential decisions to the parent chat without
        # exposing unrelated general_other management prompts.
        return [approval for (other_turn, _), (future, scope, approval) in self.pending.items()
                if other_turn == turn_id and not future.done() and
                (scope in scopes or (scope=="general_other" and "general" in scopes
                                     and (approval.get("vault_review") or approval.get("vault_confirmation"))))]

    def clear(self, turn_id):
        self.allowed_turns.pop(turn_id, None)
        for binding in list(self.modes):
            if binding[0] == turn_id:
                del self.modes[binding]
        for (other_turn, _), (future, _, _) in self.pending.items():
            if other_turn == turn_id and not future.done():
                future.set_result("deny")

    async def request(self, turn, signal, requested, *, scope="operator", tool=None, execution=None, read_scope=None):
        if execution is None and read_scope is None:
            return await self._request(turn,signal,requested,scope,tool,None,None)
        if scope != "general_other":
            return False
        # Parallel cases of the same test wait for the first decision before prompting.
        stamp = execution_policy.signature(execution) if execution else read_scope
        lock = self.locks.setdefault((turn["owner_id"],execution_policy.approval_id(execution)) if execution else (turn["turn_id"],stamp), asyncio.Lock())
        async with lock:
            return await self._request(turn,signal,requested,scope,tool,execution,read_scope)

    async def _request(self, turn, signal, requested, scope, tool, execution, read_scope):
        binding = state = None
        if requested is None or signal.is_set():
            return False
        turn_id = turn["turn_id"]
        approval_id = uid("approval")
        key = (turn_id, approval_id)
        future = asyncio.get_running_loop().create_future()
        decision = "deny"
        async with self.db.tx():
            client = await self.db.one("""
                SELECT role, shell_access, service_development_access, general_tool_approval_mode
                FROM clients WHERE owner_id=? AND enabled=1
            """, (turn["owner_id"],))
            if signal.is_set() or client is None:
                return False
            if scope in GENERAL_SCOPES:
                if not can_approve_general_tools(client):
                    return False
                mode = client["general_tool_approval_mode"] if scope == "general" else "ask"
                if execution:
                    owner = turn["owner_id"]
                    default = client["general_tool_approval_mode"]
                    state = await execution_policy.state(self.db,owner,execution,default)
                    binding = (turn_id,owner,"tool",state["stamp"],state["activation"],state["revision"],default)
                    mode = self.modes.get(binding,state["mode"])
                    tool = {"kind":"isolated_tool","rawInput":{"path":"/"+execution["name"]}}
                    # A version-specific grant may not substitute for an explicit denial.
                    requested = {**requested, "execution":{
                        "mode":mode, "library":execution["library"], "review":state["review"],
                        "operations":execution["operations"], "direct":bool(state.get("direct"))}}
                elif read_scope:
                    binding = (turn_id,turn["owner_id"],"read",read_scope)
                    mode = self.modes.get(binding,"ask")
                    requested = {**requested, "repeat_read":True}
                if mode == "auto":
                    policy = "allow"
                elif mode == "conditional":
                    instructions = await self.db.workspace_permissions(turn["owner_id"])
                    policy = instruction_decision(instructions, tool or {})
                else:
                    policy = "ask"
                if execution and (default == "conditional" or state["mode"] == "conditional"):
                    # Explicit denials also override a narrower auto/turn preference.
                    if instruction_decision(await self.db.workspace_permissions(owner),tool) == "deny":
                        policy = "deny"
                if requested.get("vault_confirmation") and policy != "deny":
                    policy = "ask"
                if policy != "ask":
                    await self.db.event(turn, "approval.resolved", approval_id=approval_id, decision=policy,
                                        reason="general_tool_policy", scope=scope,
                                        **({"tool_id":execution["id"],"version":execution["version"]} if execution else {}))
                    if policy == "deny":
                        await self.db.notice(turn, "approval_policy_denied")
                    return policy == "allow" and not signal.is_set()
            elif scope == "service_terminal":
                if not can_approve_service_terminal(client):
                    return False
                if tool is not None:
                    row = await self.db.one("""SELECT m.ubuntu_runner, m.runner_shell_mode, m.runner_file_mode,
                            m.instructions, m.registration_id, COALESCE(p.display_name,m.service_id) AS name,
                            COALESCE(p.revision,0) AS revision FROM managed_services m
                            LEFT JOIN managed_service_profiles p USING(registration_id)
                            WHERE m.registration_id=? AND m.owner_id=? AND m.enabled=1""",
                        (turn.get("managed_service_id"), turn["owner_id"]))
                    if not row:
                        return False
                    if row["ubuntu_runner"]:
                        policy = runner_decision(row, tool)
                        if policy != "ask":
                            await self.db.event(turn, "approval.resolved", approval_id=approval_id, decision=policy,
                                                reason="runner_policy", scope=scope)
                            if policy == "deny":
                                await self.db.notice(turn, "approval_policy_denied")
                            return policy == "allow"
                        requested = {**requested, "single_use": True, "runner_service": {
                            "registration_id": row["registration_id"], "name": row["name"], "revision": row["revision"]}}
            elif scope != "operator" or client["role"] != "operator":
                return False
            # Only execution prompts are covered. Do not grant administrative changes
            # (package installs, publishing, permissions) or remember an interactive grant.
            if await scheduled_turn(self.db,turn["owner_id"],turn_id):
                if requested.get("temporary_secret") or requested.get("vault_review"):
                    return False
                allowed = bool(execution or read_scope or scope in ("general","service_terminal")
                               or requested.get("vault_confirmation") or requested.get("scheduled_operation")
                               or (scope=="general_other" and tool is not None))
                await self.db.event(turn,"approval.resolved",approval_id=approval_id,
                                    decision="allow" if allowed else "deny",reason="schedule",scope=scope)
                return allowed and not signal.is_set()
            # Recheck the setting after entering the transaction so simultaneous requests agree.
            if not requested.get("single_use") and scope in self.allowed_turns.get(turn_id, ()):
                await self.db.event(turn, "approval.resolved", approval_id=approval_id, decision="allow_turn",
                                    approval=requested)
                return not signal.is_set()
            approval = {**requested, "id": approval_id, "scope": scope}
            await self.db.event(turn, "approval.requested", approval=approval)
            self.pending[key] = (future, scope, approval)
            if binding is not None:
                self.specific[key] = (execution,state,binding)
        stopped = asyncio.create_task(signal.wait())
        reason = "approval_cancelled"
        try:
            await asyncio.wait({future, stopped}, timeout=APPROVAL_TIMEOUT, return_when=asyncio.FIRST_COMPLETED)
        finally:
            stopped.cancel()
            async with self.db.tx():
                self.pending.pop(key, None)
                self.specific.pop(key, None)
                if future.done() and not future.cancelled() and not signal.is_set():
                    decision = future.result()
                    reason = "approval_user_denied" if decision == "deny" else None
                elif not signal.is_set():
                    reason = "approval_timed_out"
                future.cancel()
                await self.db.event(turn, "approval.resolved", approval_id=approval_id, decision=decision, reason=reason)
                if reason and reason != "approval_cancelled":
                    await self.db.notice(turn, reason)
        if requested.get("vault_review"):
            return decision == "vault_renew"
        if requested.get("collision") or requested.get("skill_choices"):
            return decision
        return decision != "deny"
