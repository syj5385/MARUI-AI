"""One-turn bridge between the normal model tool dispatcher and a signed Android SSE reader."""
import asyncio
from dataclasses import dataclass, field
import secrets
from uuid import uuid4

from . import mobile_contract, tool_policy
from .store import encoded


@dataclass
class Channel:
    owner: str
    session: str
    device: str
    pending: dict = field(default_factory=dict)
    scheduling: int = 0
    proposed: bool = False
    inventory: dict = field(default_factory=dict)
    bound: dict = field(default_factory=dict)

    def next_event(self, device):
        if device != self.device:
            return None
        for payload, future in self.pending.values():
            if not future.done() and not payload.get("sent"):
                payload["sent"] = True
                return {k: v for k, v in payload.items() if k != "sent"}

    def close(self):
        for _, future in self.pending.values():
            if not future.done():
                future.set_result({"error": "mobile_session_ended"})


def available(service, turn):
    channel = service.mobile_channels.get(turn["turn_id"])
    return bool(channel and channel.owner == turn["owner_id"] and channel.session == turn["session_id"]
                and not any(turn.get(k) for k in ("ephemeral", "read_only_plan", "automation_kind",
                    "archived")))


def shared_scheduling(service, turn):
    return available(service,turn) and service.mobile_channels[turn["turn_id"]].scheduling in (2, 3, 4)


def schedule_spec(service, turn, spec):
    if not shared_scheduling(service,turn):
        return spec
    from .schedule_contract import DEVICE_LIMIT
    guide = mobile_contract.PHONE_GUIDE
    version = service.mobile_channels[turn["turn_id"]].scheduling
    if version == 4:
        from copy import deepcopy
        from .phone_edits import GUIDE
        spec = deepcopy(spec)
        spec["inputSchema"]["properties"]["action"]["enum"].extend(["phone_list","phone_edit"])
        spec["inputSchema"]["properties"]["offset"]={"type":"integer","minimum":0}
        guide += GUIDE
    if version >= 3:
        guide += mobile_contract.AUTOMATION_GUIDE + " "
    return dict(spec,description=guide + spec["description"].removeprefix(DEVICE_LIMIT))


def specs(service, turn):
    if not available(service, turn):
        return []
    if service.mobile_channels[turn["turn_id"]].scheduling == 1:
        return [*mobile_contract.CHAT_SPECS, mobile_contract.SCHEDULE_SPEC]
    return mobile_contract.CHAT_SPECS


async def schedule_allowed(db, channel, kind):
    from .schedules import config
    settings = await config(db, channel.owner)
    if not channel.scheduling or not settings.enabled or not settings.chat:
        return False
    if await db.one("SELECT 1 FROM session_notifications WHERE session_id=? AND enabled=0", (channel.session,)):
        return False
    policy = await tool_policy.general_settings(db, channel.owner)
    if channel.scheduling==4 and tool_policy.mode(policy,"gateway.schedule_tools","general")=="disabled":
        return False
    kinds = ("sms", "notification") if kind == "both" else (kind,)
    return all(tool_policy.mode(policy, "gateway."+k+"_list", "general") != "disabled" for k in kinds)


async def allowed(db, channel, name):
    row = await db.one("""SELECT 1 FROM sessions s JOIN clients c USING(owner_id)
        WHERE s.session_id=? AND s.owner_id=? AND c.enabled=1 AND s.ephemeral=0
        AND s.status IN ('active','idle') AND s.archived=0
        AND NOT EXISTS (SELECT 1 FROM friendships WHERE shared_session_id=s.session_id)
        AND NOT EXISTS (SELECT 1 FROM mobile_sessions m WHERE m.session_id=s.session_id AND m.device<>?)""",
        (channel.session, channel.owner, channel.device))
    return bool(row and tool_policy.mode(await tool_policy.general_settings(db, channel.owner),
                                         "gateway."+name, "general") != "disabled")


async def authorize_binding(service, owner, sid, device, data):
    """Check the pending user confirmation inside the existing bind transaction."""
    channel = service.mobile_channels.get(data["turn"])
    if data.get("edit") is True:
        from . import phone_edits
        if not channel or (owner,device)!=(channel.owner,channel.device) or channel.scheduling!=4:
            raise PermissionError
        payload,future=channel.pending.get(data["call"],(None,None))
        if (not payload or payload.get("operation")!="phone_edit" or not payload.get("sent")
                or future.done() or not await allowed(service.db,channel,mobile_contract.SCHEDULE)):
            raise PermissionError
        return await phone_edits.authorize(service.db,channel,payload,sid,data)
    if not channel or (owner, sid, device) != (channel.owner, channel.session, channel.device):
        raise PermissionError
    payload, future = channel.pending.get(data["call"], (None, None))
    spec = data["schedule"]
    if (not payload or not payload.get("sent") or future.done()
            or payload.get("operation") or payload["name"] != mobile_contract.SCHEDULE
            or payload["schedule_id"] != spec["id"]
            or not await allowed(service.db, channel, mobile_contract.SCHEDULE)
            or not await schedule_allowed(service.db, channel, data["kind"])):
        raise PermissionError
    args = payload["arguments"]
    if (args.get("automate", False) != spec.get("automate", False)
            or args["kind"] != data["kind"] or args["goal"] != data["goal"]
            or args["clock"] != spec["clock"] or args["notify"] != spec["notify"]
            or args.get("date") != spec.get("date") or args.get("rule") != spec.get("rule")
            or ("rule" in args and (spec["missed"],spec["hours"],spec["multiple"]) != (2,6,1))
            or data.get("skill")):
        raise PermissionError


async def reply(service, owner, sid, device, data):
    # Called inside the mobile endpoint transaction, after signature and nonce verification.
    channel = service.mobile_channels.get(data["turn"])
    if not channel or (owner, sid, device) != (channel.owner, channel.session, channel.device):
        raise PermissionError
    payload, future = channel.pending[data["call"]]
    if not payload.get("sent") or future.done() or not await allowed(service.db, channel, payload["name"]):
        raise PermissionError
    result = data["result"]
    if not isinstance(result, dict):
        raise ValueError
    if data["action"] == "chat_check" and not payload["name"].endswith("_delete"):
        raise PermissionError
    if "error" not in result and payload.get("operation"):
        from . import phone_edits
        result = await phone_edits.receipt(service.db,channel,payload,result)
    elif "error" not in result and payload["name"] == mobile_contract.SCHEDULE:
        args = payload["arguments"]
        if (result.get("saved") is not True or result.get("id") != payload["schedule_id"]
                or not await service.db.one(
                    """SELECT 1 FROM mobile_schedules JOIN mobile_executions USING(owner,device,sid,id)
                       WHERE owner=? AND device=? AND origin=? AND id=? AND clock=? AND paused=0""",
                    (owner, device, sid, payload["schedule_id"], args["clock"]))):
            raise PermissionError
    if "error" not in result:
        await service.db.run("INSERT OR IGNORE INTO mobile_sessions VALUES(?,?)", (sid, device))
    return future, result


async def create_on_phone(service,turn,signal,arguments):
    from .schedule_contract import Request
    from .general_instructions import general_session_message
    if (not shared_scheduling(service,turn) or general_session_message(turn) is None
            or turn.get("plan_target") not in (None,"general")):
        return tool_policy.denied("mobile_schedule_unavailable")
    if arguments.get("action") in ("phone_list","phone_edit"):
        if service.mobile_channels[turn["turn_id"]].scheduling != 4:
            return tool_policy.denied("mobile_schedule_unavailable")
        return await invoke(service,turn,signal,mobile_contract.SCHEDULE,arguments,shared=True,
                            operation=arguments["action"])
    try:
        request = Request.model_validate(arguments)
        if request.action != "create" or len(request.specs) != 1:
            raise ValueError
        proposal = mobile_contract.PhoneSchedule.model_validate(request.specs[0]).proposal()
    except ValueError:
        return tool_policy.denied("invalid_tool_arguments")
    return await invoke(service,turn,signal,mobile_contract.SCHEDULE,proposal,shared=True)


async def invoke(service, turn, signal, name, arguments, *, shared=False, operation=None):
    if not available(service, turn) or signal.is_set():
        return tool_policy.denied()
    tid = turn["turn_id"]
    channel = service.mobile_channels[tid]
    schedule = name == mobile_contract.SCHEDULE
    try:
        if operation:
            from . import phone_edits
            async with service.db.lock:
                arguments = await phone_edits.prepare(service.db,channel,arguments)
        elif schedule:
            if shared != shared_scheduling(service,turn) or (arguments.get("automate") and channel.scheduling < 3):
                return tool_policy.denied("mobile_schedule_unavailable")
            query = mobile_contract.PhoneReview.model_validate(
                {k: arguments[k] for k in ("goal","kind")}) if shared else mobile_contract.ScheduleRequest.model_validate(arguments)
        else:
            query = mobile_contract.ChatQuery.model_validate(arguments)
            if query.to is not None and (query.start or 0) >= query.to:
                raise ValueError
    except PermissionError:
        return tool_policy.denied("mobile_schedule_changed")
    except (ValueError,TypeError,KeyError,OverflowError):
        return tool_policy.denied("invalid_tool_arguments")
    async with service.db.lock:
        if not await allowed(service.db, channel, name):
            return tool_policy.denied()
        if schedule:
            if channel.proposed or turn.get("_schedule_written") or await service.db.one(
                    "SELECT 1 FROM automation_cards WHERE turn_id=?", (tid,)):
                return tool_policy.denied("mobile_schedule_already_requested")
            if operation:
                from .schedules import config
                cfg = await config(service.db,channel.owner)
                policy = await tool_policy.general_settings(service.db,channel.owner)
                if not cfg.enabled or not cfg.chat or tool_policy.mode(policy,"gateway.schedule_tools","general")=="disabled":
                    return tool_policy.denied("mobile_schedule_unavailable")
            elif not await schedule_allowed(service.db, channel, query.kind):
                return tool_policy.denied("mobile_schedule_unavailable")
            if operation!="phone_list":
                channel.proposed = True
                turn["_mobile_schedule_proposed"] = True
    token = secrets.token_urlsafe(24)
    future = asyncio.get_running_loop().create_future()
    payload = dict(call=token, name=name, analyze=not schedule and bool(query.analysis),
                   arguments=arguments if shared else query.model_dump(by_alias=True, exclude_none=True, exclude={"analysis"}))
    if operation:
        payload["operation"]=operation
    elif schedule:
        payload["schedule_id"] = str(uuid4())
    channel.pending[token] = (payload, future)
    cancelled = asyncio.create_task(signal.wait())
    try:
        done, _ = await asyncio.wait((cancelled, future), timeout=180 if schedule else 90, return_when=asyncio.FIRST_COMPLETED)
        if signal.is_set() or future not in done:
            return False, encoded({"error":"mobile_unconfirmed", "retry":False})
        result = future.result()
        if "error" in result:
            code = result["error"]
            return tool_policy.denied(code if code in ("mobile_permission_denied", "mobile_cancelled",
                "mobile_too_large", "mobile_session_ended") else "mobile_unconfirmed")
        if operation:
            if operation=="phone_edit":
                turn["_schedule_written"]=True
            return True,encoded(result)
        if schedule:
            turn["_schedule_written"] = True
            if shared:
                return True, encoded(dict(saved=True,schedule_id=payload["schedule_id"],location="this_phone",
                                          kind=query.kind,automate=arguments.get("automate", False),
                                          notify=arguments["notify"],**arguments["rule"]))
            return True, encoded(dict(saved=True, schedule_id=payload["schedule_id"], kind=query.kind,
                                      clock=query.clock, timezone="Asia/Seoul", repeat=query.repeat, date=query.date,
                                      notify=query.notify, location="this_phone"))
        count = result["count"]
        if type(count) is not int or count < 0:
            raise ValueError
        # Only a projection goes back to the persistent thread, never the transport payload.
        if name.endswith("_delete"):
            return True, encoded(dict(deleted=count, scope="local_copies_only"))
        response = dict(count=count, possibly_more=result.get("more") is True,
                        local_records=count > 0 and name != "mobile_summary")
        if name == "mobile_summary":
            sources = result["sources"]
            if not isinstance(sources,dict) or not set(sources) <= {"notification","sms"}:
                raise ValueError
            if any(type(n) is not int or n<0 for group in sources.values() for n in group.values()):
                raise ValueError
            response["sources"] = sources
        elif query.analysis and count:
            from . import auxiliary, mobile_data
            evidence = [dict(name=name, rows=result["rows"], possibly_more=response["possibly_more"])]
            if len(result["rows"]) != count:
                raise ValueError
            async with service.db.lock:
                session = await service.db.one("SELECT * FROM sessions WHERE session_id=?", (channel.session,))
            session["sdk_signal"] = signal
            summary = await auxiliary.auxiliary(service, session, encoded(dict(goal=query.analysis, results=evidence)),
                                              instructions=mobile_data.REVIEW)
            response["analysis"] = mobile_data.sanitized_answer(summary, evidence)
        return True, encoded(response)
    except Exception:
        return False, encoded({"error":"mobile_unconfirmed", "retry":False})
    finally:
        channel.pending.pop(token, None)
        cancelled.cancel()
        await asyncio.gather(cancelled, return_exceptions=True)
