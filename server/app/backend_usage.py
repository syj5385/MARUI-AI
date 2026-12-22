"""Report only provider-issued quota buckets, never tokens or private account fields."""
import asyncio
import math
import time
from datetime import datetime

from .backend import BackendError


def percent(value, scale):
    if type(value) in (int, float) and 0 <= value <= scale and math.isfinite(value):
        return round(value / scale * 100, 1)


def codex_rows(data):
    limits = dict(data.get("rateLimitsByLimitId") or {})
    default = data.get("rateLimits")
    if default:
        limits.setdefault(default.get("limitId") or "codex", default)
    rows = []
    for key, limit in limits.items():
        group = limit.get("limitName") or ("계정 공통" if key == "codex" else key)
        for slot in ("primary", "secondary"):
            bucket = limit.get(slot) or {}
            used = percent(bucket.get("usedPercent"), 100)
            if used is None:
                continue
            minutes = bucket.get("windowDurationMins")
            label = "기본 한도" if slot == "primary" else "추가 한도"
            if type(minutes) is int and minutes > 0:
                label = {300: "5시간", 10080: "주간"}.get(minutes) or (
                    f"{minutes//60}시간" if minutes % 60 == 0 else f"{minutes}분")
            reset = bucket.get("resetsAt")
            rows.append(dict(group=group, window=label, remaining=round(100-used, 1),
                             reset=reset if type(reset) is int and reset > 0 else None))
    return rows


def antigravity_rows(data):
    rows = []
    for group in data.get("groups", []):
        for bucket in group.get("buckets", []):
            remaining = percent(bucket.get("remaining_fraction"), 1)
            if remaining is None:
                continue
            window = bucket.get("window")
            label = {"5h": "5시간", "weekly": "주간"}.get(window) or window or "한도"
            try:
                reset = int(datetime.fromisoformat(bucket.get("reset_time")).timestamp())
            except (TypeError, ValueError, OverflowError, OSError):
                reset = 0
            rows.append(dict(group=group["name"], window=label, remaining=remaining,
                             reset=reset if reset > 0 else None))
    return rows


class Usage:
    def __init__(self, manager):
        self.manager = manager
        self.cache = {}
        self.locks = {key: asyncio.Lock() for key in ("codex", "antigravity")}

    async def read(self, provider, owner=None):
        if provider == "claude":
            rows = []
            checked = int(time.time())
            try:
                data = await self.manager.resolve(provider).request({"op":"usage", "owner":owner}, 5)
                windows = data.get("windows", {})
                for name, group in (("five_hour", "계정 공통"), ("seven_day", "계정 공통"),
                                    ("seven_day_opus", "Opus"), ("seven_day_sonnet", "Sonnet")):
                    item = windows.get(name)
                    if not isinstance(item, dict) or item["reset"] <= time.time():
                        continue
                    checked = min(checked, item["checked_at"])
                    rows.append(dict(group=group, window="5시간" if name=="five_hour" else "주간",
                                     reset=item["reset"], remaining=item["remaining"]))
            except (BackendError, TimeoutError, ValueError, TypeError, KeyError, AttributeError, OSError):
                rows = []
            return dict(provider=provider, rows=rows, checked_at=checked)
        adapter = self.manager.resolve(provider)
        async with self.locks[provider]:
            cached = self.cache.get(provider)
            if cached and time.monotonic() < cached[0]:
                return cached[1]
            try:
                async with asyncio.timeout(18):
                    if provider == "codex":
                        connection = await adapter.ready()
                        rows = codex_rows(await connection.call("account/rateLimits/read", {}))
                    else:
                        rows = antigravity_rows(await adapter.control({"usage": True}, timeout=16))
            except (BackendError, OSError, TimeoutError, ValueError, TypeError, KeyError, AttributeError):
                rows = []
            result = dict(provider=provider, rows=rows, checked_at=int(time.time()))
            self.cache[provider] = (time.monotonic() + (15 if rows else 3), result)
            return result
