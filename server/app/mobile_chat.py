"""One-turn bridge between the normal model tool dispatcher and a signed Android SSE reader."""
import asyncio
from dataclasses import dataclass, field
import secrets

from . import mobile_contract, tool_policy
from .store import encoded


@dataclass
class Channel:
    owner: str
    session: str
    device: str
    pending: dict = field(default_factory=dict)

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
                and not any(turn.get(k) for k in ("instant", "ephemeral", "read_only_plan", "automation_kind",
                    "service_task_id", "managed_service_id", "service_connection_id", "marui_request_id")))


async def allowed(db, channel, name):
    row = await db.one("""SELECT 1 FROM sessions s JOIN clients c USING(owner_id)
        WHERE s.session_id=? AND s.owner_id=? AND c.enabled=1 AND s.instant=0 AND s.ephemeral=0
        AND s.status IN ('active','idle') AND s.managed_service_id IS NULL AND s.service_connection_id IS NULL
        AND NOT EXISTS (SELECT 1 FROM friendships WHERE shared_session_id=s.session_id)
        AND NOT EXISTS (SELECT 1 FROM mobile_sessions m WHERE m.session_id=s.session_id AND m.device<>?)""",
        (channel.session, channel.owner, channel.device))
    return bool(row and tool_policy.mode(await tool_policy.settings(db, channel.owner),
                                         "gateway."+name, "general") != "disabled")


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
    if "error" not in result:
        await service.db.run("INSERT OR IGNORE INTO mobile_sessions VALUES(?,?)", (sid, device))
    return future, result


async def invoke(service, turn, signal, name, arguments):
    if not available(service, turn) or signal.is_set():
        return tool_policy.denied()
    try:
        query = mobile_contract.ChatQuery.model_validate(arguments)
        if query.to is not None and (query.start or 0) >= query.to:
            raise ValueError
    except ValueError:
        return tool_policy.denied("invalid_tool_arguments")
    tid = turn["turn_id"]
    channel = service.mobile_channels[tid]
    async with service.db.lock:
        if not await allowed(service.db, channel, name):
            return tool_policy.denied()
    token = secrets.token_urlsafe(24)
    future = asyncio.get_running_loop().create_future()
    payload = dict(call=token, name=name, analyze=bool(query.analysis),
                   arguments=query.model_dump(by_alias=True, exclude_none=True, exclude={"analysis"}))
    channel.pending[token] = (payload, future)
    cancelled = asyncio.create_task(signal.wait())
    try:
        done, _ = await asyncio.wait((cancelled, future), timeout=90, return_when=asyncio.FIRST_COMPLETED)
        if signal.is_set() or future not in done:
            return False, encoded({"error":"mobile_unconfirmed", "retry":False})
        result = future.result()
        if "error" in result:
            code = result["error"]
            return tool_policy.denied(code if code in ("mobile_permission_denied", "mobile_cancelled",
                "mobile_too_large", "mobile_session_ended") else "mobile_unconfirmed")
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
            from . import instant, mobile_data
            evidence = [dict(name=name, rows=result["rows"], possibly_more=response["possibly_more"])]
            if len(result["rows"]) != count:
                raise ValueError
            async with service.db.lock:
                session = await service.db.one("SELECT * FROM sessions WHERE session_id=?", (channel.session,))
            session["sdk_signal"] = signal
            summary = await instant.auxiliary(service, session, encoded(dict(goal=query.analysis, results=evidence)),
                                              instructions=mobile_data.REVIEW)
            response["analysis"] = mobile_data.sanitized_answer(summary, evidence)
        return True, encoded(response)
    except Exception:
        return False, encoded({"error":"mobile_unconfirmed", "retry":False})
    finally:
        channel.pending.pop(token, None)
        cancelled.cancel()
        await asyncio.gather(cancelled, return_exceptions=True)
