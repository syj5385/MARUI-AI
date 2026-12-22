"""Owner-scoped personal events and a read-only projection of scheduled tools."""
import calendar
import json
import time
from datetime import datetime, date, timedelta

from . import scheduled_tools, schedules
from .calendar_contract import Command, Event, KST
from .store import encoded, uid

DAY = timedelta(days=1)


def local(ts):
    return datetime.fromtimestamp(ts, KST)


def stamp(value):
    return value.isoformat(timespec="minutes")[:16]


def dates(event, skip, first, stop):
    """Seek directly to the requested window. Monthly/yearly anchors clamp at month end."""
    anchor = event.start.date()
    day = max(first, anchor)
    stop = min(stop, (event.until or date(2099,12,31)) + DAY)
    if event.repeat == "once":
        if day == anchor and day < stop and str(day) not in skip:
            yield day
        return
    while day < stop:
        if (event.repeat not in ("weekly","weekdays") or
                (day.weekday() == anchor.weekday() if event.repeat == "weekly" else day.weekday() < 5)):
            if event.repeat not in ("monthly","yearly") or (
                (event.repeat == "monthly" or day.month == anchor.month)
                and day.day == min(anchor.day, calendar.monthrange(day.year, day.month)[1])
            ):
                if str(day) not in skip:
                    yield day
        day += DAY


def starts(event, skip, left, right):
    for day in dates(event,skip,(left-(event.end-event.start)).date(),right.date()+DAY):
        start = datetime.combine(day,event.start.timetz())
        if start < right and start+(event.end-event.start) > left:
            yield start


def next_alert(event, skip, now):
    if event.reminder is None:
        return None
    lead = timedelta(minutes=event.reminder)
    for day in dates(event,skip,(local(now)+lead).date(),date(2100,1,1)):
        ts = (datetime.combine(day,event.start.timetz())-lead).timestamp()
        if ts > now:
            return ts


async def alerts(service, now):
    # Advancing the cursor and inserting the Instant notification are one transaction.
    db = service.db
    rows = await db.all("""SELECT e.* FROM calendar_events e JOIN clients c USING(owner_id)
        WHERE c.enabled=1 AND e.alert_at<=? ORDER BY e.alert_at LIMIT 100""",(now,))
    for row in rows:
        owner = row["owner_id"]
        cfg = await schedules.config(db,owner)
        event = Event.model_validate_json(row["spec"])
        sid = await scheduled_tools.instant_target(db, owner)
        muted = not cfg.enabled or not sid or (not cfg.exception and schedules.quiet(cfg,now))
        if not muted:
            muted = await db.one("SELECT 1 FROM session_notifications WHERE session_id=? AND enabled=0",(sid,))
        late = now-row["alert_at"]
        expired = late > {"skip":60,"hour":3600,"latest":max(60,event.reminder*60)}[cfg.missed]
        if muted and not expired:
            continue
        if not expired:
            at = local(row["alert_at"]+event.reminder*60)
            await schedules.insert_turn(service,dict(owner_id=owner,session_id=sid,instant=1),
                "message", f"일정 알림 · {event.title}\n{at:%Y-%m-%d %H:%M} (한국 시간)")
        await db.run("UPDATE calendar_events SET alert_at=? WHERE event_id=?",
                     (next_alert(event,json.loads(row["skip"]),now),row["event_id"]))


async def tools(db,owner,left,right):
    result = []
    rows = await db.all("""SELECT q.* FROM schedules q JOIN sessions s USING(session_id)
        WHERE s.owner_id=? AND q.status IN ('active','paused') AND json_extract(q.spec,'$.kind')='tool'""",(owner,))
    for row in rows:
        spec = schedules.StoredSpec.model_validate_json(row["spec"])
        ts = row["next_run_at"]
        remaining = row["remaining"]
        if row["status"]=="paused" and spec.repeat!="once":
            ts = spec.next_time(max(time.time(),row["pause_until"] or 0)-.001)
        if ts and ts < left.timestamp() and remaining is None:
            ts = spec.next_time(left.timestamp()-.001)
        while ts is not None and ts < right.timestamp() and remaining != 0:
            # Summarize dense intervals per day, with exact finite-count and until boundaries.
            count = 1
            if spec.repeat == "interval":
                step = spec.interval_minutes*60
                stop = left if ts < left.timestamp() else local(ts).replace(hour=0,minute=0,second=0,microsecond=0)+DAY
                bound = min(stop.timestamp()-.001, spec.until.timestamp() if spec.until else float("inf"))
                count = max(1, int((bound-ts)//step)+1)
                if remaining is not None:
                    count = min(count,remaining)
            if ts >= left.timestamp():
                result.append(dict(kind="tool",start=stamp(local(ts)),title=spec.title,
                    session_id=row["session_id"],schedule_id=row["schedule_id"],status=row["status"],
                    repeat_label=row["repeat_label"],count=count,interval=spec.interval_minutes))
            if remaining is not None:
                remaining -= count
            ts = spec.next_time(ts+(count-1)*(spec.interval_minutes or 0)*60)
    runs = await db.all("""SELECT r.title,r.state,r.detail,r.created,r.schedule_id,r.session_id,r.delivery,
            r.marker FROM scheduled_tool_runs r JOIN sessions s USING(session_id)
        WHERE s.owner_id=? AND r.created>=? AND r.created<? AND r.marker LIKE 'due:%' AND (r.history_id IS NOT NULL OR r.finished IS NULL)""",
        (owner,left.timestamp(),right.timestamp()))
    for row in runs:
        result.append(dict(kind="tool",start=stamp(local(row["created"])),title=row["title"],
            schedule_id=row["schedule_id"],session_id=row["session_id"],status=row["state"],
            detail=row["detail"][:500],delivery=row["delivery"],history=True))
    return result


async def month_data(db,owner,month):
    left = datetime.fromisoformat(month+"-01").replace(tzinfo=KST)
    right = left+timedelta(days=calendar.monthrange(left.year,left.month)[1])
    items = await tools(db,owner,left,right)
    for row in await db.all("SELECT * FROM calendar_events WHERE owner_id=?",(owner,)):
        event = Event.model_validate_json(row["spec"])
        for start in starts(event,json.loads(row["skip"]),left,right):
            items.append(dict(kind="personal",start=stamp(start),end=stamp(start+(event.end-event.start)),
                title=event.title,session_id=row["session_id"],event=event.model_dump(mode="json"),
                event_id=row["event_id"],revision=row["revision"],occurrence=str(start.date())))
    prefs = await db.one("SELECT personal,tools FROM calendar_filters WHERE owner_id=?",(owner,))
    return dict(month=month,items=sorted(items,key=lambda x:x["start"]),
                personal=bool(not prefs or prefs["personal"]),tools=bool(not prefs or prefs["tools"]))


def overlaps(event,skip,other,other_skip):
    # Single entries can be checked exactly even far in the future. For two
    # repeating series, examine one full year from their first shared date.
    if event.repeat == "once":
        return next(starts(other,other_skip,event.start,event.end),None) is not None
    if other.repeat == "once":
        return next(starts(event,skip,other.start,other.end),None) is not None
    left = max(event.start,other.start)
    stop = left + timedelta(days=366)
    a = starts(event,skip,left,stop)
    b = starts(other,other_skip,left,stop)
    x,y = next(a,None),next(b,None)
    while x and y:
        if x+(event.end-event.start)<=y:
            x = next(a,None)
        elif y+(other.end-other.start)<=x:
            y = next(b,None)
        else:
            return True
    return False


async def store_event(db,owner,sid,event,skip,key=None):
    spec = event.model_dump_json()
    alert = next_alert(event,skip,time.time())
    if key:
        await db.run("""UPDATE calendar_events SET spec=?,skip=?,alert_at=?,revision=revision+1
            WHERE owner_id=? AND event_id=?""",(spec,encoded(skip),alert,owner,key))
    else:
        key = uid("evt")
        await db.run("""INSERT INTO calendar_events(event_id,owner_id,session_id,spec,skip,alert_at)
            VALUES(?,?,?,?,?,?)""",(key,owner,sid,spec,encoded(skip),alert))
    return key,alert


class CalendarError(ValueError):
    pass


async def handle(db,owner,cmd):
    if cmd.action == "list":
        return await month_data(db,owner,cmd.month or stamp(local(time.time()))[:7])
    if cmd.action == "filters":
        if None in (cmd.personal,cmd.tools):
            raise CalendarError("표시 설정을 확인하세요.")
        await db.run("INSERT OR REPLACE INTO calendar_filters VALUES(?,?,?)",(owner,cmd.personal,cmd.tools))
        return {"saved":True}
    sid = cmd.session_id
    if sid is not None and not await db.one("SELECT 1 FROM sessions WHERE owner_id=? AND session_id=?",(owner,sid)):
        raise CalendarError("대화를 확인하세요.")
    change = cmd.change
    skip, replace = [], None
    if cmd.action != "create":
        if not change:
            raise CalendarError("변경할 일정을 선택하세요.")
        row = await db.one("SELECT * FROM calendar_events WHERE owner_id=? AND event_id=? AND revision=?",
                           (owner,change.event_id,change.revision))
        if not row:
            raise CalendarError("일정이 변경됐습니다. 다시 조회하세요.")
        old = Event.model_validate_json(row["spec"])
        sid, skip = row["session_id"],json.loads(row["skip"])
        day = change.occurrence
        if not list(dates(old,skip,day,day+DAY)):
            raise CalendarError("해당 회차를 찾을 수 없습니다.")
        if old.repeat == "once" or change.scope=="all" or (change.scope=="future" and day==old.start.date()):
            replace = change.event_id
        else:
            if change.scope == "one":
                skip.append(str(day))
                if cmd.event and cmd.event.repeat!="once":
                    raise CalendarError("이번 일정만 수정할 때는 반복을 해제하세요.")
            else:
                old.until = day-DAY
            await store_event(db,owner,sid,old,skip,change.event_id)
            skip = []
    if cmd.action == "delete":
        if replace:
            await db.run("DELETE FROM calendar_events WHERE owner_id=? AND event_id=?",(owner,replace))
        return {"deleted":change.event_id,"scope":change.scope}
    event = cmd.event
    if event is None:
        raise CalendarError("일정 내용을 확인하세요.")
    if event.reminder is not None:
        instant = await scheduled_tools.instant_target(db,owner)
        if not instant:
            raise CalendarError("알림을 받으려면 먼저 Instant 대화를 열어 주세요.")
        if await db.one("SELECT 1 FROM session_notifications WHERE session_id=? AND enabled=0",(instant,)):
            raise CalendarError("Instant 대화의 예약 메시지를 먼저 켜 주세요.")
        if not (await schedules.config(db,owner)).enabled:
            raise CalendarError("예약 및 자동 메시지 설정에서 예약을 켜 주세요.")
        if next_alert(event,skip,time.time()) is None and not (replace and old.start==event.start and old.reminder==event.reminder):
            raise CalendarError("알림 시각이 지났습니다. 시간을 바꾸거나 알림을 해제하세요.")
    for other in await db.all("SELECT * FROM calendar_events WHERE owner_id=?",(owner,)):
        if other["event_id"] == replace:
            continue
        previous = Event.model_validate_json(other["spec"])
        if previous == event and not json.loads(other["skip"]):
            raise CalendarError("동일한 일정이 이미 있습니다. 다시 조회하세요.")
        if not cmd.allow_overlap and overlaps(event,skip,previous,json.loads(other["skip"])):
            raise CalendarError("시간이 겹치는 일정이 있습니다. 그래도 저장할까요?")
    key,alert = await store_event(db,owner,sid,event,skip,replace)
    return {"event_id":key,"start":stamp(event.start),"next_alert":stamp(local(alert)) if alert else None}


async def agent_tool(service,turn,name,arguments):
    from .general_instructions import general_session_message
    if (turn.get("read_only_plan") or turn.get("automation_kind") or general_session_message(turn) is None
            or turn.get("plan_target") not in (None,"general")):
        return False,encoded({"error":"calendar_unavailable"})
    try:
        cmd = Command(action=name.removeprefix("calendar_"),session_id=turn["session_id"],**arguments)
        async with service.db.tx():
            if not (await schedules.config(service.db,turn["owner_id"])).chat:
                raise CalendarError("대화에서 예약 관리가 꺼져 있습니다.")
            result = await handle(service.db,turn["owner_id"],cmd)
        return True,encoded(result)
    except (TypeError,ValueError,OverflowError) as exc:
        return False,encoded({"error":str(exc) if isinstance(exc,CalendarError) else "일정 조건과 입력을 확인하세요."})


def routes(app,db,owner_dependency):
    @app.post(schedules.BASE+"/calendar")
    async def calendar_request(body:Command,who=owner_dependency):
        try:
            async with db.tx():
                return await handle(db,who["owner_id"],body)
        except CalendarError as exc:
            return {"error":str(exc),"overlap":str(exc).startswith("시간이 겹치는")}
