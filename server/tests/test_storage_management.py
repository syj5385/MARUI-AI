import asyncio
import json
import sqlite3
import time
from types import SimpleNamespace

import pytest

from app import schedules, codex_worker, runner_controller, result_inbox
from app.store import digest
from test_gateway import KEY, OTHER, session, server, inbox_details
from test_runner_files import setup as setup_files, PATH

INBOX=schedules.BASE+"/inbox"
STORAGE="/v1/settings/general/storage"
pytestmark=pytest.mark.asyncio


@pytest.mark.parametrize("action",["close","delete"])
async def test_owner_inbox_after_chat_end(server,action):
    path=await session(server,model="test")
    spec=dict(title="테스트 알림",content="예약 결과",kind="message",at="2099-01-01T08:00",repeat="daily")
    key=(await server.post(path+"/schedules",headers=KEY,json=spec)).json()["schedule_id"]
    db=server.gateway.db
    res=await (server.post(path+"/close",headers=KEY) if action=="close" else server.delete(path,headers=KEY))
    assert res.is_success,res.text
    sid=(await db.one("SELECT session_id FROM schedules WHERE schedule_id=?",(key,)))["session_id"]
    assert sid!=path.split("/")[-1]
    assert (await server.post("/v1/sessions/"+sid+"/chat",headers=KEY,json={"message":"hidden"})).status_code==404
    async with db.tx():
        await db.run("UPDATE schedules SET next_run_at=? WHERE schedule_id=?",(time.time()-1,key))
    for _ in range(3):
        await schedules.tick(server.gateway)
    data=(await server.get(INBOX,headers=KEY)).json()
    item,=data["data"]
    tid=item["turn_id"]
    assert item["title"]=="테스트 알림" and data["unread"]==1
    assert (await inbox_details(server))[0]["message"]["content"]=="예약 결과"
    assert (await server.get(INBOX+"/"+tid,headers=OTHER)).status_code==404
    assert not (await server.get(INBOX,headers=OTHER)).json()["data"]
    assert (await server.post(INBOX,headers=OTHER,json=dict(ids=[tid],action="delete",confirm=True))).status_code==404
    assert (await server.post(INBOX,headers=KEY,json=dict(ids=[tid],action="read"))).json()["unread"]==0
    assert not (await server.get(INBOX+"?category=unread",headers=KEY)).json()["data"]
    assert (await server.post(INBOX,headers=KEY,json=dict(ids=[tid],action="delete"))).status_code==422
    assert (await server.post(INBOX,headers=KEY,json=dict(through=data["through"],action="delete",confirm=True))).is_success
    await schedules.tick(server.gateway)
    assert not await inbox_details(server)
    assert await db.one("SELECT 1 FROM schedules WHERE schedule_id=? AND status='active'",(key,))
    assert not any(r["session_id"]==sid for r in (await server.get("/v1/sessions",headers=KEY)).json()["data"])


async def test_storage_scopes_and_attachment_removal(server):
    path=await session(server,model="test")
    response=await server.post(path+"/chat",headers=KEY,json={"message":"test-download"})
    tid=response.json()["turn_id"]
    info=(await server.get(STORAGE,headers=KEY)).json()
    assert info["chat"]>0 and info["sessions"][0]["file_bytes"]>0
    assert not (await server.get(STORAGE,headers=OTHER)).json()["sessions"]
    payload=dict(session_id=path.split("/")[-1],action="attachments",confirm=True)
    assert (await server.post(STORAGE,headers=OTHER,json=payload)).status_code==404
    r=await server.post(STORAGE,headers=KEY,json=payload)
    assert r.is_success and r.json()["removed"]==1,r.text
    saved=(await server.get(path+"/turns/"+tid,headers=KEY)).json()["message"]
    assert saved["content"] and not saved.get("attachments")
    assert (await server.post(STORAGE,headers=KEY,json=dict(action="cache",confirm=True))).is_success


async def test_admin_preview_and_clean(server):
    path="/v1/admin/log-storage"
    assert (await server.get(path,headers=OTHER)).status_code==403
    db=server.gateway.db
    async with db.tx():
        for age in [2,0]:
            await db.run("INSERT INTO tool_invocations VALUES('first','abc','v','general',?,1,1)",(time.time()-age*86400,))
    preview=await server.get(path+"?days=1",headers=KEY)
    assert preview.is_success,preview.text
    p=preview.json()
    row=next(r for r in p["data"] if r["key"]=="calls")
    assert row["bytes"]>row["eligible"]>0
    body=dict(ticket=p["ticket"],days=1,categories=["calls"],confirm=True,action="clean")
    assert (await server.post(path,headers=OTHER,json=body)).status_code==403
    assert (await server.post(path,headers=KEY,json=body)).json()["removed"]=={"calls":1}
    assert (await server.post(path,headers=KEY,json=body)).status_code==409
    assert (await db.one("SELECT COUNT(*) n FROM tool_invocations"))["n"]==1


async def test_codex_log_retention_only(tmp_path):
    conn=sqlite3.connect(tmp_path/"logs_2.sqlite")
    conn.executescript("create table logs(ts,estimated_bytes);insert into logs values(1,120),(unixepoch(),105);")
    assert codex_worker.log_size(tmp_path,1,False)==dict(bytes=225,eligible=120,removed=0)
    assert codex_worker.log_size(tmp_path,1,True)["removed"]==1
    assert conn.execute("select sum(estimated_bytes) from logs").fetchone()[0]==105
    conn.close()


async def test_workspace_empty_and_reset_ticket(server,tmp_path,monkeypatch):
    root,call,ls=await setup_files(server,tmp_path,monkeypatch)
    db=server.gateway.db
    api=PATH+"maintenance"
    body=dict(mode="empty",channel="general")
    (root/"demo.txt").write_text("safe")
    assert (await server.post(api,headers=OTHER,json=body)).status_code==403
    plan=await server.post(api,headers=KEY,json=body)
    assert plan.is_success,plan.text
    (root/"demo.txt").write_text("different")
    assert (await server.post(api,headers=KEY,json=dict(**body,ticket=plan.json()["ticket"],confirm="비우기"))).status_code==409
    assert (root/"demo.txt").exists()
    ticket=(await server.post(api,headers=KEY,json=body)).json()["ticket"]
    r=await server.post(api,headers=KEY,json=dict(**body,ticket=ticket,confirm="비우기"))
    assert r.json()["moved"]==1,r.text
    assert "demo.txt" in await ls(trash=True)
    calls=[]
    async def controller(method,url,params):
        calls.append((url,params))
        return dict(state="ready")
    monkeypatch.setattr(db.tool_runtime,"api",controller)
    with monkeypatch.context() as patch:
        patch.setattr(db.tool_runtime,"loop",SimpleNamespace(done=lambda:False))
        body["mode"]="reset"
        body["ticket"]=(await server.post(api,headers=KEY,json=body)).json()["ticket"]
        body["confirm"]="완전 초기화"
        reset=await server.post(api,headers=KEY,json=body)
        assert reset.is_success and reset.json()["ready"],reset.text
        assert (await server.post(api,headers=KEY,json=body)).status_code==409
    assert len(calls)==1 and calls[0][0]=="/reset/"+digest("first")


async def test_reset_controller_enforces_scope_without_live_docker(tmp_path,monkeypatch):
    calls=[]
    ctl=runner_controller.Controller(tmp_path,"test")
    scope=digest("fixture")
    name="marui-test-"+scope
    volume=name+"-loop55"
    (tmp_path/scope).mkdir()
    ctl.disks[scope]=(10,volume)
    ctl.policies[scope]=dict(disk_gib=10,ram_gib=2,external=False)
    async def fake(*args,**kwargs):
        calls.append(args)
        return volume
    async def seed(n,s,sock,policy,states,ram):
        assert n==name and s==scope and ram==2 and policy["disk_gib"]==10 and not states
        ctl.disks[s]=(10,volume)
        return "ready"
    async def params():return dict(ticket="a"*32,disk_gib=10)
    monkeypatch.setattr(runner_controller,"command",fake)
    monkeypatch.setattr(ctl,"ensure",seed)
    request=SimpleNamespace(match_info={"scope":scope},json=params)
    assert (await ctl.reset(request)).status==200
    assert calls[1][-1]==name and calls[3][-1]==volume
    with pytest.raises(runner_controller.web.HTTPConflict):
        await ctl.reset(request)
    assert len([c for c in calls if c[1]=="stop"])==1


async def test_runner_controller_rebinds_offline_loop_after_reboot(tmp_path, monkeypatch):
    calls = []
    ctl = runner_controller.Controller(tmp_path, "test")
    scope = digest("reboot-key")
    name = "marui-test-" + scope
    old_volume = name + "-loop22"
    new_volume = name + "-loop0"
    identity_dir = tmp_path / scope / "runner-identity"
    identity_dir.mkdir(parents=True)
    (identity_dir / "host_ed25519").write_text("host")
    (identity_dir / "authorized_keys").write_text("auth")

    async def fake_root_disk(n, gib, ns):
        assert n == name and gib == 10 and ns == "test"
        return new_volume

    async def fake_ensure_network(n, ns, internal):
        calls.append(("ensure_network", n, internal))

    async def fake_seed_guest(vol):
        calls.append(("seed_guest", vol))

    async def fake_set_memory(n, ram):
        calls.append(("set_memory", n, ram))
        return True

    async def fake_command(*args, **kwargs):
        calls.append(args)
        if args[:2] == ("docker", "ps"):
            return f"{name} exited"
        if args[:2] == ("docker", "info"):
            return str(16 * 2**30)
        if args[:2] == ("docker", "inspect"):
            if "local.marui.root-volume" in args[3]:
                return old_volume
            return json.dumps({name + "-internal": {}})
        if args[:2] == ("docker", "exec"):
            return "yes"
        return ""

    class DummyListener:
        def close(self): pass
        async def wait_closed(self): pass

    async def fake_unix_server(cb, path):
        runner_controller.Path(path).touch()
        return DummyListener()

    monkeypatch.setattr(runner_controller, "root_disk", fake_root_disk)
    monkeypatch.setattr(runner_controller, "ensure_network", fake_ensure_network)
    monkeypatch.setattr(runner_controller, "seed_guest", fake_seed_guest)
    monkeypatch.setattr(runner_controller, "set_memory", fake_set_memory)
    monkeypatch.setattr(runner_controller, "command", fake_command)
    monkeypatch.setattr(runner_controller.asyncio, "start_unix_server", fake_unix_server)

    res = await ctl.apply({scope: {"ubuntu": True, "disk_gib": 10, "ram_gib": 2, "external": False, "restart": 0}})
    assert res["states"][scope] == {"ram_gib": 2, "state": "ready"}
    assert ("docker", "rm", name) in calls
    assert ("docker", "volume", "rm", old_volume) in calls
    assert any(c[:3] == ("docker", "create", "--name") and ("local.marui.root-volume=" + new_volume) in c for c in calls)
    assert ("docker", "start", name) in calls


async def test_runner_controller_stops_disabled_and_removes_deleted_keys(tmp_path, monkeypatch):
    calls = []
    ctl = runner_controller.Controller(tmp_path, "test")
    disabled_scope = digest("disabled-key")
    deleted_scope = digest("deleted-key")
    disabled_name = "marui-test-" + disabled_scope
    deleted_name = "marui-test-" + deleted_scope
    (tmp_path / deleted_scope).mkdir()

    async def fake_command(*args, **kwargs):
        calls.append(args)
        if args[:2] == ("docker", "ps"):
            return f"{disabled_name} running\n{deleted_name} running"
        if args[:2] == ("docker", "info"):
            return str(16 * 2**30)
        if args[:2] == ("docker", "inspect"):
            return deleted_name + "-loop7"
        if args[:3] == ("docker", "volume", "ls"):
            return f"{deleted_name}-disk\n{deleted_name}-ssh"
        if args[:3] == ("docker", "image", "ls"):
            return f"marui-deps-{deleted_scope}:abc123"
        return ""

    monkeypatch.setattr(runner_controller, "command", fake_command)

    # disabled_scope is still an active key with ubuntu=False; deleted_scope is absent.
    await ctl.apply({disabled_scope: {"ubuntu": False, "disk_gib": 10, "ram_gib": 2, "external": False, "restart": 0}})

    assert ("docker", "stop", "-t", "2", disabled_name) in calls
    assert ("docker", "rm", disabled_name) not in calls

    assert ("docker", "stop", "-t", "2", deleted_name) in calls
    assert ("docker", "rm", deleted_name) in calls
    assert ("docker", "volume", "rm", deleted_name + "-loop7") in calls
    assert ("docker", "volume", "rm", deleted_name + "-disk") in calls
    assert ("docker", "volume", "rm", deleted_name + "-ssh") in calls
    assert ("docker", "network", "rm", deleted_name + "-internal") in calls
    assert ("docker", "network", "rm", deleted_name + "-egress") in calls
    assert ("docker", "image", "rm", f"marui-deps-{deleted_scope}:abc123") in calls
    assert not (tmp_path / deleted_scope).exists()


@pytest.mark.parametrize("instant",[0,1])
async def test_legacy_migration_once_without_replay(server,instant):
    path=await session(server,model="test")
    sid=path.split("/")[-1]
    db=server.gateway.db
    from app import scheduled_tools
    async with db.tx():
        await db.run("UPDATE sessions SET instant=? WHERE session_id=?",(instant,sid))
        tid=await scheduled_tools.note(db,sid,"tool_result","보존",time.time())
        await db.run("INSERT INTO schedule_results VALUES(?,?,NULL)",(tid,sid))
        await db.run("UPDATE automation_messages SET seen=1,pushed=1 WHERE turn_id=?",(tid,))
        await result_inbox.migrate(db)
        await result_inbox.migrate(db)
    assert not (await server.get(path+"/history",headers=KEY)).json()["data"]
    assert (await server.get(INBOX,headers=KEY)).json()["unread"]==0
    saved,=await inbox_details(server)
    assert saved["message"]["content"]=="보존" and saved["turn_id"]==tid
    assert (await server.delete("/v1/sessions/instant/history" if instant else path,headers=KEY)).is_success
    assert len(await inbox_details(server))==1


async def test_workspace_linked_path_and_busy_guard(server,tmp_path,monkeypatch):
    root,call,ls=await setup_files(server,tmp_path,monkeypatch)
    path=await session(server,model="test")
    db=server.gateway.db
    sid=path.split("/")[-1]
    params=dict(mode="empty",channel="general")
    (root/"demo").mkdir()
    (root/"demo"/"test").write_text("busy")
    async with db.tx():
        await db.run("INSERT INTO turns(turn_id,session_id,request_id,status,created_at) VALUES(?,?,?,'running',?)",
                     ("turn_"+"a"*32,sid,"task",time.time()))
        await db.run("""INSERT INTO schedules(schedule_id,session_id,content,spec,status)
                        VALUES('file',?,'',?,'paused')""",(sid,json.dumps(dict(tool=dict(file=dict(path="demo/test")),title="input"))))
    assert (await server.post(PATH+"maintenance",headers=KEY,json=params)).status_code==409
    async with db.tx():
        await db.run("UPDATE turns SET status='completed'")
    preview=(await server.post(PATH+"maintenance",headers=KEY,json=params)).json()
    assert preview["linked"]==["input"]
    response=await server.post(PATH+"maintenance",headers=KEY,json=dict(**params,ticket=preview["ticket"],confirm="비우기"))
    assert response.json()=={"moved":0,"skipped":1}
    assert (root/"demo"/"test").read_text()=="busy"
